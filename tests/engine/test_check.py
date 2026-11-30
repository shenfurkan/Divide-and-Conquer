"""`run_check` on synthetic repositories: each violation kind with its key, message and location."""

import pytest

from dac.adapters.store.config_file import load_policy
from dac.core.errors import ConfigError
from dac.engine.check import ViolationKind, run_check, summarize
from dac.engine.scan import scan

LAYERS = [["core"], ["engine"], ["cli"]]
CLEAN = {
    "core/__init__.py": "",
    "core/ids.py": "X = 1\n",
    "engine/__init__.py": "",
    "engine/run.py": "from ..core import ids\n",
    "cli/__init__.py": "",
    "cli/main.py": "from pkg.engine import run\n",
}


def check(project):
    policy = load_policy(project)
    return run_check(scan(project, policy), policy)


def kinds(violations):
    return {(violation.kind, violation.key) for violation in violations}


def test_clean_layered_project_passes(make_repo):
    assert check(make_repo(CLEAN, LAYERS)) == ()


def test_scan_sees_the_edges_it_should(make_repo):
    project = make_repo(CLEAN, LAYERS)
    graph = scan(project, load_policy(project))
    assert {(edge.source, edge.target) for edge in graph.edges} == {
        ("pkg.engine.run", "pkg.core.ids"), ("pkg.cli.main", "pkg.engine.run")}


def test_upward_import_is_reported_with_its_location(make_repo):
    files = {**CLEAN, "core/ids.py": "X = 1\nfrom pkg.cli import main\n"}
    violations = check(make_repo(files, LAYERS))
    upward = [v for v in violations if v.kind is ViolationKind.UPWARD]
    assert [v.key for v in upward] == ["upward:core.ids->cli.main"]
    assert [str(span) for span in upward[0].spans] == ["src/pkg/core/ids.py:2:1"]


def test_lazy_upward_import_counts_unless_only_eager_is_enforced(make_repo, tmp_path):
    files = {**CLEAN, "core/ids.py": "def f():\n    from pkg.cli import main\n"}
    assert "upward:core.ids->cli.main" in {v.key for v in check(make_repo(files, LAYERS))}
    eager_only = make_repo(files, LAYERS, extra='enforce = ["eager"]\n')
    assert check(eager_only) == ()


def test_type_checking_import_is_not_enforced_by_default(make_repo):
    files = {**CLEAN, "core/ids.py": (
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from pkg.cli import main\n")}
    assert check(make_repo(files, LAYERS)) == ()


def test_unregistered_module_and_exempt_entry_points(make_repo):
    files = {**CLEAN, "loose.py": "", "__main__.py": "from pkg.cli import main\n"}
    assert kinds(check(make_repo(files, LAYERS))) == {
        (ViolationKind.UNREGISTERED, "unregistered:loose")}


def test_module_cycle_and_package_cycle(make_repo):
    files = {**CLEAN,
             "core/ids.py": "from pkg.engine import run\n",
             "engine/run.py": "from pkg.core import ids\n"}
    found = kinds(check(make_repo(files, LAYERS)))
    assert (ViolationKind.MODULE_CYCLE, "module-cycle:core.ids,engine.run") in found
    assert (ViolationKind.PACKAGE_CYCLE, "package-cycle:core,engine") in found
    assert (ViolationKind.UPWARD, "upward:core.ids->engine.run") in found


def test_swapping_layers_turns_downward_edges_upward(make_repo):
    # Perturbing the policy must change the verdict: the check depends on the layer order.
    found = kinds(check(make_repo(CLEAN, [["cli"], ["engine"], ["core"]])))
    assert found == {(ViolationKind.UPWARD, "upward:engine.run->core.ids"),
                     (ViolationKind.UPWARD, "upward:cli.main->engine.run")}


def by_kind(violations, kind):
    return [violation for violation in violations if violation.kind is kind]


def test_upward_message_names_layers_and_gives_a_fix(make_repo):
    files = {**CLEAN, "core/ids.py": "from pkg.cli import main\n"}
    (violation,) = by_kind(check(make_repo(files, LAYERS)), ViolationKind.UPWARD)
    assert violation.message == ("core.ids imports cli.main, but cli is in layer 3, above core "
                                 "in layer 1")
    assert violation.hint.startswith("move what core.ids needs from cli.main into layer 1")


def test_upward_inside_one_layer_explains_the_listing_order(make_repo):
    files = {"a/__init__.py": "", "a/x.py": "from pkg.b import y\n", "b/__init__.py": "",
             "b/y.py": ""}
    (violation,) = by_kind(check(make_repo(files, [["a", "b"]])), ViolationKind.UPWARD)
    assert violation.message == "a.x imports b.y, but b is listed after a in layer 1"


def test_cycle_locations_are_the_imports_that_form_it(make_repo):
    files = {**CLEAN, "core/ids.py": "X = 1\nfrom pkg.engine import run\n",
             "engine/run.py": "\n\nfrom pkg.core import ids\n"}
    violations = check(make_repo(files, LAYERS))
    (module_cycle,) = by_kind(violations, ViolationKind.MODULE_CYCLE)
    assert [str(span) for span in module_cycle.spans] == [
        "src/pkg/core/ids.py:2:1", "src/pkg/engine/run.py:3:1"]
    (package_cycle,) = by_kind(violations, ViolationKind.PACKAGE_CYCLE)
    assert [str(span) for span in package_cycle.spans] == [
        "src/pkg/core/ids.py:2:1", "src/pkg/engine/run.py:3:1"]


def test_deprecated_imports_are_reported_with_their_replacement(make_repo):
    files = {**CLEAN, "legacy/__init__.py": "", "legacy/old.py": "from . import helper\n",
             "legacy/helper.py": "",
             "engine/run.py": "from ..core import ids\nfrom pkg.legacy import old\n",
             "cli/main.py": ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n"
                             "    from pkg.legacy.old import thing\n")}
    layers = [["core"], ["legacy"], ["engine"], ["cli"]]
    project = make_repo(files, layers, extra='[tool.dac.deprecated]\n"legacy" = "core"\n')
    found = by_kind(check(project), ViolationKind.DEPRECATED)
    assert [(v.key, v.hint) for v in found] == [
        ("deprecated:cli.main->legacy.old", "import core.old instead"),
        ("deprecated:engine.run->legacy.old", "import core.old instead")]
    # legacy.old importing legacy.helper is inside the deprecated package: not backsliding.


def test_misspelt_configuration_is_refused(make_repo):
    with pytest.raises(ConfigError, match="layer entry 'engin' matches no module"):
        check(make_repo(CLEAN, [["core"], ["engin"], ["cli"]]))
    with pytest.raises(ConfigError, match="exempt entry 'tools' matches no module"):
        check(make_repo(CLEAN, LAYERS, extra='exempt = ["", "__main__", "tools"]\n'))
    with pytest.raises(ConfigError, match="no module 'nowhere' exists"):
        check(make_repo(CLEAN, LAYERS, extra='[tool.dac.deprecated]\n"cli" = "nowhere"\n'))


def test_summary_counts_edges_by_kind(make_repo):
    files = {**CLEAN, "cli/main.py": "def f():\n    from pkg.engine import run\n"}
    project = make_repo(files, LAYERS)
    assert summarize(scan(project, load_policy(project))) == {
        # pkg, core, core.ids, engine, engine.run, cli, cli.main
        "modules": 7, "edges": 2, "edges_by_kind": {"eager": 1, "lazy": 1}}

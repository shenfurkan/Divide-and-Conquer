"""Discriminating project fixtures for the import, cycle and shape rules."""

import pytest

from dac.adapters.store.config_file import load_policy
from dac.core.errors import ConfigError
from dac.engine.check import run_check
from dac.engine.scan import scan


def check(project):
    policy = load_policy(project)
    return {finding.key: finding for finding in run_check(scan(project, policy), policy)}


def test_split_gate_finds_size_cycle_and_unresolved_import(make_repo):
    project = make_repo({
        "parts/a.py": "import pkg.parts.b\n" + "# padding\n" * 601,
        "parts/b.py": "import pkg.parts.a\n",
        "parts/broken.py": "from pkg.parts.missing import helper\n",
        "parts/ok.py": "from pkg.parts import b\n" + "# padding\n" * 599,
    }, [["parts"]], extra='max_module_lines = 600\nresolve_imports = ["pkg"]\n')
    found = check(project)
    assert set(found) == {"max-module-lines:parts.a", "module-cycle:parts.a,parts.b",
                          "unresolved-import:parts.broken->pkg.parts.missing"}, found
    assert "602 lines > 600" in found["max-module-lines:parts.a"].message
    assert str(found["max-module-lines:parts.a"].spans[0]) == "src/pkg/parts/a.py:601:1"
    assert str(found["unresolved-import:parts.broken->pkg.parts.missing"].spans[0]) == (
        "src/pkg/parts/broken.py:1:1")


@pytest.mark.parametrize(("statement", "target", "line"), [
    ("import vendor.runtime", "vendor.runtime", 1),
    ("def bind():\n    from vendor import api", "vendor", 2),
    ('from importlib import import_module as load\nload("vendor.engine")', "vendor.engine", 2),
    ('def bind():\n    __import__("vendor.engine")', "vendor.engine", 2),
])
def test_external_package_is_only_accessed_through_its_adapter(
        make_repo, statement, target, line):
    project = make_repo({
        "core/leak.py": statement,
        "adapter/core.py": statement,
        "adapter_extra/leak.py": statement,
    }, [["core"], ["adapter", "adapter_extra"]],
        extra='external_imports = {vendor=["pkg.adapter"]}')
    found = check(project)
    key = f"external-import:core.leak->{target}"
    assert set(found) == {key, f"external-import:adapter_extra.leak->{target}"}, found
    assert found[key].spans[0].line == line


@pytest.mark.parametrize(("statement", "target"), [
    ("import vendor._engine.module", "vendor._engine.module"),
    ("from vendor.public import _private", "vendor.public._private"),
    ('__import__("vendor.public._private")', "vendor.public._private"),
])
def test_adapter_cannot_import_private_names(make_repo, statement, target):
    project = make_repo({"adapter/entry.py": statement}, [["adapter"]],
                        extra='external_imports = {vendor=["pkg.adapter"]}')
    found = check(project)
    assert set(found) == {f"private-import:adapter.entry->{target}"}, found


@pytest.mark.parametrize(("statement", "line"), [
    ("def use():\n    from pkg.features import policy", 2),
    ('def use():\n    import_module("pkg.features.policy")', 2),
    ('def use():\n    __import__("pkg.features.policy")', 2),
    ("import pkg.features.policy", 1),
])
def test_layers_refuse_reversed_edges_including_deferred_imports(make_repo, statement, line):
    project = make_repo({"core/bad.py": statement, "features/policy.py": ""},
                        [["core"], ["features"]])
    found = check(project)
    key = "upward:core.bad->features.policy"
    assert set(found) == {key}, found
    assert found[key].spans[0].line == line


def test_unregistered_module_is_refused(make_repo):
    found = check(make_repo({"core/ok.py": "", "stray.py": ""}, [["core"]]))
    assert list(found) == ["unregistered:stray"], found
    assert found["unregistered:stray"].spans[0].path == "src/pkg/stray.py"


def test_only_the_root_lazy_public_api_is_exempt_from_module_cycles(make_repo):
    root_api = ('from importlib import import_module as load\n'
                'EXPORTS = {"one": "pkg.alpha.one"}\n'
                'def __getattr__(name):\n'
                '    path = EXPORTS.get(name)\n'
                '    return load(path)\n')
    project = make_repo({"__init__.py": root_api, "alpha/one.py": "import pkg\n",
                         "alpha/two.py": ""}, [["alpha"]])
    policy = load_policy(project)
    graph = scan(project, policy)
    assert [(edge.target, edge.public_api) for edge in graph.edges if edge.source == "pkg"] == [
        ("pkg.alpha.one", True)]
    assert not check(project)
    root = project / "src/pkg"
    (root / "alpha/one.py").write_text("from pkg.alpha import two\n", encoding="utf-8")
    (root / "alpha/two.py").write_text(
        'def use():\n    import_module("pkg.alpha.one")\n', encoding="utf-8")
    assert set(check(project)) == {"module-cycle:alpha.one,alpha.two"}
    (root / "__init__.py").write_text(root_api + "\nimport pkg.alpha.one\n", encoding="utf-8")
    (root / "alpha/one.py").write_text("import pkg\n", encoding="utf-8")
    assert set(check(project)) == {"module-cycle:pkg,alpha.one"}


def test_internal_lazy_facade_is_an_enforced_cycle(make_repo):
    project = make_repo({
        "leaf/__init__.py": ('TARGETS = {"a": ".a"}\ndef __getattr__(name):\n'
                             '    return import_module(TARGETS[name], __name__)\n'),
        "leaf/a.py": "from pkg.leaf import marker\n",
    }, [["leaf"]])
    assert set(check(project)) == {"module-cycle:leaf,leaf.a"}


def test_internal_facades_are_counted_even_without_a_cycle(make_repo):
    project = make_repo({"leaf/__init__.py": "from . import a\n", "leaf/a.py": ""},
                        [["leaf"]], extra="max_internal_facades = 0\n")
    found = check(project)
    assert set(found) == {"max-internal-facades"}, found
    assert str(found["max-internal-facades"].spans[0]) == "src/pkg/leaf/__init__.py:1:1"


def test_flat_count_includes_initialiser_and_entry_point_but_not_subpackages(make_repo):
    project = make_repo({"__main__.py": "", "core/__init__.py": "", "core/items.py": ""},
                        [["core"]], extra="max_root_modules = 2\n")
    assert not check(project)
    (project / "src/pkg/extra.py").write_text("", encoding="utf-8")
    found = check(project)["max-root-modules"]
    assert "3 direct Python files > 2" in found.message
    assert [span.path for span in found.spans] == [
        "src/pkg/__init__.py", "src/pkg/__main__.py", "src/pkg/extra.py"]


def test_shim_gate_counts_replacing_modules_and_locates_the_write(make_repo):
    project = make_repo({
        "core/shim.py": 'from sys import modules as cache\ncache[__name__] = object()\n',
        "core/read.py": "import sys\noriginal = sys.modules[__name__]\n",
    }, [["core"]], extra="max_module_shims = 0\n")
    found = check(project)
    assert set(found) == {"max-module-shims"}, found
    assert "1 modules" in found["max-module-shims"].message
    assert str(found["max-module-shims"].spans[0]) == "src/pkg/core/shim.py:2:1"


def test_deprecated_paths_refuse_recreation_outside_the_scanned_package(make_repo):
    project = make_repo({"core/items.py": ""}, [["core"]],
                        extra='deprecated = ["tests/old.py"]\n')
    assert not check(project)
    (project / "tests").mkdir()
    (project / "tests/old.py").write_text("", encoding="utf-8")
    found = check(project)
    assert set(found) == {"deprecated-path:tests/old.py"}, found
    assert str(found["deprecated-path:tests/old.py"].spans[0]) == "tests/old.py:1:1"


@pytest.mark.parametrize(("extra", "match"), [
    ('external_imports = {vendor=["pkg.typo"]}', "'pkg.typo' matches no importing module"),
    ('external_imports = {typo=["pkg.core"]}', "external_imports.typo matches no import"),
    ('resolve_imports = ["typo"]', "resolve_imports entry 'typo' matches no package"),
    ("max_module_shims = -1", "max_module_shims must be non-negative"),
    ("max_module_line = 30", "unknown keys: max_module_line"),
    ('[tool.dac.inventory]\noutput = "nav.txt"', "must be a .json file"),
])
def test_stale_or_malformed_policy_cannot_turn_into_a_pass(make_repo, extra, match):
    project = make_repo({"core/a.py": "import vendor\n"}, [["core"]], extra=extra)
    with pytest.raises(ConfigError, match=match):
        check(project)


def test_own_implicit_initialiser_is_not_an_upward_import(make_repo):
    project = make_repo({
        "area/__init__.py": "",
        "area/low/a.py": "import pkg.area.lower.b\n",
        "area/lower/b.py": "",
    }, [["area.lower", "area.low", "area"]])
    assert not check(project)

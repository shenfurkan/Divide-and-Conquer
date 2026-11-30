"""Contract verdicts on a hand-built repository: each result is derived from the import paths.

The fixture has one kept layers, forbidden and independence contract and one broken of each;
the expected kept map is written next to the import that decides it.
"""

import json

from dac.adapters.store.config_file import load_policy
from dac.adapters.store.contracts_file import read_contracts
from dac.core.plan.contracts import ContractSet, Forbidden, Layers
from dac.engine.contracts import evaluate_contracts
from dac.engine.scan import scan
from dac.interfaces.cli.main import main

FILES = {
    "core/__init__.py": "",
    "core/a.py": "",
    "core/b.py": "from pkg.core import a\n",
    "ui/__init__.py": "",
    "ui/x.py": "from pkg.core import a\n",
    "legacy/__init__.py": "",
    "legacy/old.py": "from pkg.ui import x\n",
}
EXTRA = """
[tool.importlinter]
root_package = "pkg"

[[tool.importlinter.contracts]]
name = "ui above core"
type = "layers"
layers = ["pkg.ui", "pkg.core"]

[[tool.importlinter.contracts]]
name = "a above b"
type = "layers"
layers = ["a", "b"]
containers = ["pkg.core"]

[[tool.importlinter.contracts]]
name = "legacy cannot use ui"
type = "forbidden"
source_modules = ["pkg.legacy"]
forbidden_modules = ["pkg.ui"]

[[tool.importlinter.contracts]]
name = "a and b independent"
type = "independence"
modules = ["pkg.core.a", "pkg.core.b"]

[[tool.importlinter.contracts]]
name = "core cannot use ui"
type = "forbidden"
source_modules = ["pkg.core"]
forbidden_modules = ["pkg.ui"]
"""


def fixture(make_repo):
    project = make_repo(FILES, [["core"], ["ui"], ["legacy"]], extra=EXTRA)
    policy = load_policy(project)
    return project, policy, scan(project, policy)


def test_verdicts_and_violation_pairs(make_repo):
    project, policy, graph = fixture(make_repo)
    report = evaluate_contracts(graph, policy, read_contracts(project))
    verdicts = {contract.name: contract.kept for contract in report.contracts}
    assert verdicts == {"ui above core": True, "a above b": False,
                        "legacy cannot use ui": False, "a and b independent": False,
                        "core cannot use ui": True}
    broken = {contract.name: [(v.importer, v.imported, v.path) for v in contract.violations]
              for contract in report.contracts if not contract.kept}
    # b -> a is lower -> higher inside the container; legacy.old -> ui.x is direct;
    # the independence pair is b -> a; import-linter reports these exact endpoints.
    assert broken["a above b"] == [("core.b", "core.a", ("core.b", "core.a"))]
    assert broken["legacy cannot use ui"] == [
        ("legacy.old", "ui.x", ("legacy.old", "ui.x"))]
    assert broken["a and b independent"] == [("core.b", "core.a", ("core.b", "core.a"))]


def test_indirect_forbidden_import_is_reported_by_default(make_repo):
    project = make_repo(FILES, [["core"], ["ui"], ["legacy"]])
    policy = load_policy(project)
    graph = scan(project, policy)
    # legacy -> ui -> core is an indirect import of core; only a direct one is allowed here.
    statically_forbidden = ContractSet("test", (Forbidden(
        "legacy cannot use core", ("pkg.legacy",), ("pkg.core",)),))
    assert not evaluate_contracts(graph, policy, statically_forbidden).ok
    direct_only = ContractSet("test", (Forbidden(
        "legacy cannot use core", ("pkg.legacy",), ("pkg.core",),
        allow_indirect=True),))
    assert evaluate_contracts(graph, policy, direct_only).ok


def test_wildcard_layer_and_exhaustive_container(make_repo):
    _, policy, graph = fixture(make_repo)
    wildcard = ContractSet("test", (Layers("core children", (("pkg.core.*",),)),))
    result = evaluate_contracts(graph, policy, wildcard)
    # The single layer contains both a and b; a has no import, b -> a is same-layer and the
    # single-layer contract has no higher/lower pair, so it is kept.
    assert result.ok
    exhaustive = ContractSet("test", (Layers("only core", (("core",),), ("pkg",),
                                             exhaustive=True),))
    result = evaluate_contracts(graph, policy, exhaustive)
    assert not result.ok
    assert any("not listed as a layer" in v.reason for v in result.contracts[0].violations)


def test_cli_api_and_json_agree(make_repo, capsys):
    project, _, _ = fixture(make_repo)
    assert main(["contracts", "--project", str(project), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-contracts/1"
    assert payload["ok"] is False
    from dac.api import contracts as api_contracts
    assert api_contracts(project).ok is False

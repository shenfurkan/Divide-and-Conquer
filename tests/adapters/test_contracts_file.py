"""Reading import-linter and tach configuration: documented fields, warnings, refusal."""

import pytest

from dac.adapters.store.contracts_file import read_contracts
from dac.core.errors import ConfigError
from dac.core.plan.contracts import Forbidden, Independence, Layers


def test_import_linter_layers_containers_forbidden_and_independence(make_repo, tmp_path):
    extra = """
[tool.importlinter]
root_package = "pkg"
unknown_top = true

[[tool.importlinter.contracts]]
name = "ui above core"
type = "layers"
layers = ["pkg.ui", "pkg.core"]

[[tool.importlinter.contracts]]
name = "a above b"
type = "layers"
layers = ["a", "b"]
containers = ["pkg.core"]
ignore_imports = ["pkg.core.b -> pkg.core.a"]

[[tool.importlinter.contracts]]
name = "legacy cannot use ui"
type = "forbidden"
source_modules = ["pkg.legacy"]
forbidden_modules = ["pkg.ui"]

[[tool.importlinter.contracts]]
name = "a and b"
type = "independence"
modules = ["pkg.core.a", "pkg.core.b"]
"""
    project = make_repo({"core/__init__.py": "", "core/a.py": "", "core/b.py": ""},
                        [["core"]], extra=extra)
    contracts = read_contracts(project)
    assert contracts.source == "pyproject.toml [tool.importlinter]"
    assert [type(contract) for contract in contracts.contracts] == [
        Layers, Layers, Forbidden, Independence]
    first = contracts.contracts[0]
    assert isinstance(first, Layers)
    assert (first.layers, first.containers) == ((("pkg.ui",), ("pkg.core",)), ())
    second = contracts.contracts[1]
    assert isinstance(second, Layers)
    assert (second.layers, second.containers) == ((("a",), ("b",)), ("pkg.core",))
    legacy = contracts.contracts[2]
    assert isinstance(legacy, Forbidden)
    assert legacy.allow_indirect is False
    assert "unsupported key 'unknown_top' ignored" in contracts.warnings[0]
    assert any("ignore_imports" in warning for warning in contracts.warnings)


def test_contract_type_that_dac_does_not_implement_warns_and_is_skipped(make_repo):
    extra = """
[tool.importlinter]
root_package = "pkg"
[[tool.importlinter.contracts]]
name = "private"
type = "protected"
modules = ["pkg.a"]
"""
    project = make_repo({"a.py": ""}, [["a"]], extra=extra)
    contracts = read_contracts(project)
    assert contracts.contracts == ()
    assert any("type 'protected' is not supported" in warning for warning in contracts.warnings)


def test_tach_layers_and_cannot_depend_on(make_repo):
    project = make_repo({"ui/__init__.py": "", "ui/x.py": "", "core/__init__.py": "",
                         "core/a.py": ""}, [["ui", "core"]])
    (project / "tach.toml").write_text(
        'layers = ["ui", { name = "core", closed = true }]\n'
        '[[modules]]\npath = "pkg.ui"\nlayer = "ui"\n'
        '[[modules]]\npath = "pkg.core"\nlayer = "core"\n'
        '[[modules]]\npath = "pkg.core.a"\nlayer = "core"\n'
        'cannot_depend_on = ["pkg.ui"]\n'
        'depends_on = ["pkg.core"]\n', encoding="utf-8")
    contracts = read_contracts(project)
    layers = contracts.contracts[0]
    assert isinstance(layers, Layers)
    assert layers.layers == (("pkg.ui",), ("pkg.core", "pkg.core.a"))
    assert layers.closed == frozenset({1})
    assert isinstance(contracts.contracts[1], Forbidden)
    assert contracts.contracts[1].forbidden_modules == ("pkg.ui",)
    assert any("depends_on is not enforced" in warning for warning in contracts.warnings)


def test_no_contract_configuration_is_refused(tmp_path):
    with pytest.raises(ConfigError, match=r"no \[tool.importlinter\]"):
        read_contracts(tmp_path)

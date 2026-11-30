"""Loading [tool.dac] or dac.toml: defaults, layouts, precedence, and refusal of invalid values."""

import pytest

from dac.adapters.store.config_file import load_inventory, load_policy
from dac.core.errors import ConfigError
from dac.core.model.edge import EdgeKind


def write(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")


def test_pyproject_table_is_parsed_with_defaults(tmp_path):
    write(tmp_path, "pyproject.toml",
          '[tool.dac]\nroot = "src/pkg"\nlayers = [["core"], ["cli"]]\n')
    policy = load_policy(tmp_path)
    assert (policy.source_dir, policy.root_package) == ("src", "pkg")
    assert policy.layers.layers == (("core",), ("cli",))
    assert policy.enforce == {EdgeKind.EAGER, EdgeKind.LAZY}
    assert policy.exempt == {"", "__main__"}
    assert policy.package_depth == 1


def test_flat_layout_and_standalone_file(tmp_path):
    write(tmp_path, "dac.toml", 'root = "pkg"\nlayers = [["a"]]\nenforce = ["eager"]\n')
    policy = load_policy(tmp_path)
    assert (policy.source_dir, policy.root_package, policy.enforce) == ("", "pkg",
                                                                        {EdgeKind.EAGER})


def test_dac_toml_wins_over_pyproject(tmp_path):
    write(tmp_path, "pyproject.toml", '[tool.dac]\nroot = "src/one"\nlayers = [["a"]]\n')
    write(tmp_path, "dac.toml", 'root = "src/two"\nlayers = [["a"]]\n')
    assert load_policy(tmp_path).root_package == "two"


def test_an_explicit_config_file_wins_over_both_project_files(tmp_path):
    write(tmp_path, "pyproject.toml", '[tool.dac]\nroot = "src/one"\nlayers = [["a"]]\n')
    write(tmp_path, "dac.toml", 'root = "src/two"\nlayers = [["a"]]\n')
    config = tmp_path / "policy.toml"
    config.write_text('root = "src/three"\nlayers = [["a"]]\n', encoding="utf-8")
    assert load_policy(tmp_path, config).root_package == "three"


def test_an_explicit_pyproject_reads_its_tool_dac_table(tmp_path):
    config = tmp_path / "shared.toml"
    config.write_text('[tool.dac]\nroot = "src/pkg"\nlayers = [["a"]]\n', encoding="utf-8")
    assert load_policy(tmp_path, config).root_package == "pkg"


def test_an_explicit_config_without_a_dac_table_is_refused(tmp_path):
    config = tmp_path / "shared.toml"
    config.write_text('[project]\nname = "x"\n[tool.ruff]\nline-length = 100\n',
                      encoding="utf-8")
    with pytest.raises(ConfigError, match=r"shared\.toml: no \[tool\.dac\]"):
        load_policy(tmp_path, config)


def test_an_explicit_config_is_validated_and_names_its_path(tmp_path):
    config = tmp_path / "policy.toml"
    config.write_text('root = "pkg"\nlayers = [["a"]]\ntypo = 1\n', encoding="utf-8")
    with pytest.raises(ConfigError, match=r"policy\.toml: unknown keys: typo"):
        load_policy(tmp_path, config)


@pytest.mark.parametrize(("body", "message"), [
    ('root = "src/pkg"\nlayers = [["a"]]\nlayer = 1\n', "unknown keys: layer"),
    ('root = "src/pkg"\nlayers = [["a"]]\nenforce = ["sometimes"]\n', "unknown edge kind"),
    ('root = "src/pkg"\nlayers = [["a"]]\npackage_depth = true\n', "must be an integer"),
    ('root = "/abs/pkg"\nlayers = [["a"]]\n', "relative path"),
    ('root = "src/pkg"\nlayers = [["a"], ["a"]]\n', "listed twice"),
    ('root = "src/pkg"\nlayers = "a"\n', "list of lists"),
])
def test_invalid_configuration_is_refused(tmp_path, body, message):
    write(tmp_path, "dac.toml", body)
    with pytest.raises(ConfigError, match=message):
        load_policy(tmp_path)


def test_missing_configuration_is_refused(tmp_path):
    with pytest.raises(ConfigError, match=r"no \[tool\.dac\]"):
        load_policy(tmp_path)


def test_deprecated_table_is_read_and_validated(tmp_path):
    write(tmp_path, "dac.toml", 'root = "pkg"\nlayers = [["a"]]\n[deprecated]\n"old" = "a.new"\n')
    assert dict(load_policy(tmp_path).deprecated) == {"old": "a.new"}
    write(tmp_path, "dac.toml", 'root = "pkg"\nlayers = [["a"]]\ndeprecated = 1\n')
    with pytest.raises(ConfigError, match="table of module = replacement"):
        load_policy(tmp_path)


def test_inventory_settings_are_loaded_and_validated(tmp_path):
    write(tmp_path, "dac.toml", (
        'root = "pkg"\nlayers = [["a"]]\n[inventory]\n'
        'output = "index/nav.json"\npaths = ["tests"]\n'
        'dynamic_calls = ["__import__", "import_module"]\n'
        'literal_prefixes = ["src/", "tests/"]\n'
    ))
    settings = load_inventory(tmp_path)
    assert settings.output == "index/nav.json"
    assert settings.paths == ("tests",)
    assert settings.dynamic_calls == ("__import__", "import_module")
    assert settings.literal_prefixes == ("src/", "tests/")


@pytest.mark.parametrize(("body", "message"), [
    ('root = "pkg"\nlayers = [["a"]]\n', "inventory.output is missing"),
    ('root = "pkg"\nlayers = [["a"]]\n[inventory]\noutput = "index/nav.txt"\n',
     "must be a .json file"),
    ('root = "pkg"\nlayers = [["a"]]\n[inventory]\noutput = "../nav.json"\n',
     "invalid project-relative path"),
    ('root = "pkg"\nlayers = [["a"]]\n[inventory]\noutput = "nav.json"\ntypo = 1\n',
     "unknown keys: typo"),
    (('root = "pkg"\nlayers = [["a"]]\n[inventory]\noutput = "nav.json"\n'
      'dynamic_calls = ["not a name"]\n'), "not a callable name"),
])
def test_invalid_inventory_settings_are_refused(tmp_path, body, message):
    write(tmp_path, "dac.toml", body)
    with pytest.raises(ConfigError, match=message):
        load_inventory(tmp_path)

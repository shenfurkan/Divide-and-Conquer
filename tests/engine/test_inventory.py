"""The static navigation record: definitions, import scopes and dynamic references."""

from dac.adapters.store.config_file import load_inventory, load_policy
from dac.engine.inventory import render_inventory


def test_inventory_records_definitions_import_scopes_and_references(make_repo):
    project = make_repo({
        "core/entry.py": (
            '"""Entry point.\n\nDetails."""\n'
            "from importlib import import_module\n"
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n"
            "    from pkg.core import other\n"
            "def use():\n"
            "    import pkg.core.other\n"
            '    return "tests/test_entry.py"\n'
            "class Box:\n"
            "    def method(self):\n"
            '        return import_module("pkg.core.other")\n'
        ),
    }, [["core"]], extra=(
        '[tool.dac.inventory]\noutput = "index/inventory.json"\n'
        'dynamic_calls = ["__import__", "import_module"]\n'
        'literal_prefixes = ["pkg.", "src/", "tests/"]\n'
    ))
    inventory = render_inventory(project, load_policy(project), load_inventory(project))

    assert inventory["schema"] == "dac-inventory/1"
    entry = inventory["files"]["src/pkg/core/entry.py"]
    assert entry["summary"] == "Entry point."
    assert [item["name"] for item in entry["definitions"]] == ["use", "Box", "Box.method"]
    assert [(item["code"], item["scope"]) for item in entry["imports"]] == [
        ("from importlib import import_module", "eager"),
        ("from typing import TYPE_CHECKING", "eager"),
        ("from pkg.core import other", "type-checking"),
        ("import pkg.core.other", "function-local"),
    ]
    assert entry["references"] == [
        {"line": 10, "literal": "tests/test_entry.py"},
        {"line": 13, "code": "import_module('pkg.core.other')"},
        {"line": 13, "literal": "pkg.core.other"},
    ]


def test_inventory_scans_configured_test_paths_once(make_repo):
    project = make_repo({"core/entry.py": ""}, [["core"]], extra=(
        '[tool.dac.inventory]\noutput = "index/inventory.json"\n'
        'paths = ["tests", "tests/test_one.py"]\n'
    ))
    (project / "tests").mkdir()
    (project / "tests/test_one.py").write_text("def test_one():\n    pass\n", encoding="utf-8")

    inventory = render_inventory(project, load_policy(project), load_inventory(project))

    assert "tests/test_one.py" in inventory["files"]
    assert inventory["files"]["tests/test_one.py"]["definitions"] == [
        {"name": "test_one", "line": 1, "kind": "FunctionDef", "decorators": []},
    ]

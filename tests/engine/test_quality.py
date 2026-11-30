"""`dac quality` with real subprocesses: the tool commands are tiny scripts that print the
JSON formats ruff and basedpyright document, so running, parsing, mapping and exit codes are
all exercised end to end."""

import json
import sys

from dac.core.model.diagnostic import Category
from dac.interfaces.cli.main import main

LAYERS = [["core"], ["cli"]]
FILES = {"core/__init__.py": "", "core/a.py": "", "cli/__init__.py": "", "cli/b.py": ""}

RUFF = [
    {"code": "F401", "filename": "{project}/src/pkg/cli/b.py", "location": {"row": 3, "column": 1},
     "message": "`os` imported but unused"},
    {"code": "E501", "filename": "{project}/src/pkg/core/a.py",
     "location": {"row": 9, "column": 101}, "message": "Line too long"},
]
PYRIGHT = {"generalDiagnostics": [
    {"file": "{project}/src/pkg/cli/b.py", "severity": "error", "rule": "reportMissingImports",
     "message": "Import \"pkg.core.gone\" could not be resolved",
     "range": {"start": {"line": 0, "character": 5}}},
    {"file": "{project}/src/pkg/core/a.py", "severity": "error",
     "rule": "reportArgumentType", "message": "Argument of type \"int\"...",
     "range": {"start": {"line": 4, "character": 0}}},
    {"file": "{project}/src/pkg/core/a.py", "severity": "information", "message": "ignored",
     "range": {"start": {"line": 1, "character": 0}}},
]}


def fake_tool(tmp_path, name, payload):
    script = tmp_path / f"fake_{name}.py"
    script.write_text(
        "import sys\n"
        f"print({json.dumps(json.dumps(payload))}.replace('{{project}}', sys.argv[1]))\n")
    return [sys.executable, str(script), "{project}"]


def configure(make_repo, tmp_path, ruff, pyright):
    project = make_repo(FILES, LAYERS)
    ruff_command = [part.replace("{project}", str(project)) for part in ruff]
    pyright_command = [part.replace("{project}", str(project)) for part in pyright]
    extra = (f"[tool.dac.tools]\nruff = {json.dumps(ruff_command)}\n"
             f"pyright = {json.dumps(pyright_command)}\n")
    return make_repo(FILES, LAYERS, extra=extra)


def test_findings_are_categorised_and_mapped_to_layers(make_repo, tmp_path, capsys):
    project = configure(make_repo, tmp_path, fake_tool(tmp_path, "ruff", RUFF),
                        fake_tool(tmp_path, "pyright", PYRIGHT))
    assert main(["quality", "--project", str(project), "--json"]) == 1  # a broken reference
    payload = json.loads(capsys.readouterr().out)
    assert payload["by_category"] == {"broken-reference": 1, "import-hygiene": 1, "style": 1,
                                      "type": 1}
    assert payload["by_layer"] == {"layer 1": {"style": 1, "type": 1},
                                   "layer 2": {"broken-reference": 1, "import-hygiene": 1}}
    (broken,) = payload["broken_references"]
    assert (broken["path"], broken["line"], broken["code"]) == (
        "src/pkg/cli/b.py", 1, "reportMissingImports")
    assert broken["category"] == Category.BROKEN_REFERENCE.value


def test_clean_tools_pass(make_repo, tmp_path, capsys):
    project = configure(make_repo, tmp_path, fake_tool(tmp_path, "ruff", []),
                        fake_tool(tmp_path, "pyright", {"generalDiagnostics": []}))
    assert main(["quality", "--project", str(project)]) == 0
    assert "no broken references" in capsys.readouterr().out


def test_a_missing_or_broken_tool_is_reported_not_skipped(make_repo, tmp_path, capsys):
    garbage = tmp_path / "garbage.py"
    garbage.write_text("print('this is not json')\n")
    project = configure(make_repo, tmp_path, ["no-such-ruff-binary"],
                        [sys.executable, str(garbage)])
    assert main(["quality", "--project", str(project)]) == 1
    out = capsys.readouterr().out
    assert "ruff: unavailable (command not found: no-such-ruff-binary)" in out
    assert "basedpyright: unavailable (unreadable output: this is not json)" in out


SHIM_FILES = {**FILES, "shim.py": "import sys\nfrom . import core\nsys.modules[__name__] = core\n",
              "cli/c.py": "from pkg.shim import thing\n"}


def test_findings_through_an_alias_shim_are_not_broken_references(make_repo, tmp_path, capsys):
    pyright = {"generalDiagnostics": [
        {"file": "{project}/src/pkg/cli/c.py", "severity": "error",
         "rule": "reportAttributeAccessIssue", "message": '"thing" is unknown import symbol',
         "range": {"start": {"line": 0, "character": 18}}},
        {"file": "{project}/src/pkg/cli/b.py", "severity": "error",
         "rule": "reportAttributeAccessIssue",
         "message": '"other" is not a known attribute of module "pkg.shim"',
         "range": {"start": {"line": 0, "character": 0}}}]}
    project = make_repo(SHIM_FILES, LAYERS, extra='exempt = ["", "shim"]\n')
    command = [part.replace("{project}", str(project))
               for part in fake_tool(tmp_path, "pyright", pyright)]
    ruff = [part.replace("{project}", str(project)) for part in fake_tool(tmp_path, "ruff", [])]
    project = make_repo(SHIM_FILES, LAYERS, extra=(
        'exempt = ["", "shim"]\n[tool.dac.tools]\n'
        f"ruff = {json.dumps(ruff)}\npyright = {json.dumps(command)}\n"))
    assert main(["quality", "--project", str(project)]) == 0
    out = capsys.readouterr().out
    assert "2 reference(s) through alias shims" in out
    assert "no broken references" in out


def test_only_module_level_references_inside_the_project_count_as_broken(make_repo, tmp_path,
                                                                          capsys):
    pyright = {"generalDiagnostics": [
        {"file": "{project}/src/pkg/cli/b.py", "severity": "error",
         "rule": "reportAttributeAccessIssue",
         "message": 'Cannot access attribute "path" for class "Workspace"',
         "range": {"start": {"line": 2, "character": 0}}},
        {"file": "{project}/src/pkg/cli/b.py", "severity": "error",
         "rule": "reportAttributeAccessIssue",
         "message": '"M_sun" is not a known attribute of module "astropy.constants"',
         "range": {"start": {"line": 3, "character": 0}}},
        {"file": "{project}/src/pkg/cli/b.py", "severity": "error",
         "rule": "reportAttributeAccessIssue",
         "message": '"gone" is not a known attribute of module "pkg.core.a"',
         "range": {"start": {"line": 4, "character": 0}}}]}
    project = make_repo(FILES, LAYERS)
    command = [part.replace("{project}", str(project))
               for part in fake_tool(tmp_path, "pyright", pyright)]
    ruff = [part.replace("{project}", str(project)) for part in fake_tool(tmp_path, "ruff", [])]
    project = make_repo(FILES, LAYERS, extra=(
        f"[tool.dac.tools]\nruff = {json.dumps(ruff)}\npyright = {json.dumps(command)}\n"))
    assert main(["quality", "--project", str(project), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["by_category"] == {"broken-reference": 1, "type": 2}, payload["by_category"]
    (broken,) = payload["broken_references"]
    assert broken["line"] == 5, broken

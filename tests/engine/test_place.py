"""`dac place`: a draft plan from the greedy solver, checked and never written to the project."""

import json

from dac.api import place
from dac.interfaces.cli.main import main

LAYERS = [["core"], ["ui"]]
FILES = {"core/__init__.py": "", "core/a.py": "", "ui/__init__.py": "",
         "ui/view.py": "from pkg import engine\n", "engine.py": "from pkg.core import a\n",
         "widget.py": "from pkg.ui import view\n", "util.py": ""}
EXPECTED = {"engine": "core.engine", "util": "core.util", "widget": "ui.widget"}


def test_draft_plan_is_checked_and_nothing_is_written(make_repo, capsys):
    project = make_repo(FILES, LAYERS)
    before = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}
    assert main(["place", "--project", str(project), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-place/1"
    assert {old: move["new"] for old, move in payload["moves"].items()} == EXPECTED
    assert payload["unresolved"] == []
    assert payload["target_tree"]["violations"] == []
    after = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}
    assert after == before
    report = place(project)
    assert {old: move.new for old, move in report.placement.plan.moves.items()} == EXPECTED


def test_rules_file_overrides_the_bounds(make_repo, tmp_path, capsys):
    project = make_repo(FILES, LAYERS)
    rules = tmp_path / "rules.toml"
    rules.write_text('[[rules]]\nmatch = "^(?P<leaf>util)$"\ntarget = "ui.{leaf}"\n',
                     encoding="utf-8")
    assert main(["place", "--project", str(project), "--rules", str(rules), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["moves"]["util"]["new"] == "ui.util"
    assert payload["moves"]["util"]["reason"] == "place: rule"

"""`dac verify`: seeded defects in a moved tree are caught, and a clean move passes.

Each fixture is a throwaway git repository under `tmp_path`. The move is applied by `dac move`
against the commit, so `HEAD` is the pre-move tree and the working tree is the moved tree: that
is exactly the comparison `dac verify` makes through `git archive`.
"""

import hashlib
import json
import subprocess
from pathlib import Path

from dac.interfaces.cli.main import main

FILES = {
    "core/__init__.py": "",
    "core/a.py": "VALUE = 1\n",
    "ui/__init__.py": "",
    "ui/x.py": ('"""X module."""\n\n'
                "from pkg.core import a\n\n\n"
                "def use():\n"
                '    """Return the value."""\n'
                "    return a.VALUE\n"),
    "app.py": "",
}
LAYERS = [["core", "app"], ["ui"]]
MOVES = {"ui.x": "core.x"}


def git(project: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=project, check=True, capture_output=True)


def repository(make_repo, tmp_path, files=None, layers=LAYERS) -> Path:
    project = make_repo(files or FILES, layers, project=tmp_path / "project")
    git(project, "init", "-q")
    git(project, "config", "user.email", "tests@example.com")
    git(project, "config", "user.name", "Tests")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "fixture")
    return project


def write_plan(tmp_path: Path, moves=None, layers=LAYERS, name="plan.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"schema": "dac-plan/1", "layers": layers,
                                "moves": moves or MOVES}), encoding="utf-8")
    return path


def move(project: Path, plan: Path, capsys) -> None:
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()


def verify(project: Path, plan: Path, capsys, *arguments: str) -> dict:
    assert main(["verify", str(plan), "--project", str(project), "--json", *arguments]) in (0, 1)
    return json.loads(capsys.readouterr().out)


def digest(project: Path) -> str:
    sha = hashlib.sha256()
    for path in sorted(project.rglob("*")):
        if path.is_file() and ".git" not in path.parts:
            sha.update(path.relative_to(project).as_posix().encode())
            sha.update(path.read_bytes())
    return sha.hexdigest()


def checks(report: dict) -> set[str]:
    return {finding["check"] for finding in report["findings"]}


def test_a_clean_move_passes_and_does_not_touch_the_tree(make_repo, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    before = digest(project)
    report = verify(project, plan, capsys)
    assert report["ok"] is True
    assert report["modules_compared"] == 1
    assert digest(project) == before


def test_a_changed_constant_in_a_moved_body_is_caught(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    path = project / "src/pkg/core/x.py"
    path.write_text(path.read_text(encoding="utf-8").replace("a.VALUE", "a.VALUE + 1"),
                    encoding="utf-8")
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    assert "identity" in checks(report)
    assert any("definition body changed" in finding["message"]
               for finding in report["findings"])


def test_a_dropped_docstring_is_caught(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    path = project / "src/pkg/core/x.py"
    path.write_text(path.read_text(encoding="utf-8").replace(
        '    """Return the value."""\n', ""), encoding="utf-8")
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    assert "documentation" in checks(report)
    assert any("docstring disappeared" in finding["message"]
               for finding in report["findings"])


def test_a_patch_that_still_names_an_old_module_is_caught(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    (project / "src/pkg/app.py").write_text(
        'from unittest import mock\nmock.patch("pkg.ui.x.use")\n', encoding="utf-8")
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    assert "interception" in checks(report)
    assert any("mock_patch" in finding["message"] for finding in report["findings"])


def test_an_upward_import_in_the_moved_module_is_caught(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    path = project / "src/pkg/core/x.py"
    path.write_text("from pkg import ui\n\nVALUE = 1\n", encoding="utf-8")
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    assert "architecture" in checks(report)


def test_an_import_order_dependency_is_caught(make_repo, tmp_path, capsys):
    files = {"core/__init__.py": "", "core/a.py": "", "ui/__init__.py": "",
             "ui/x.py": "from . import z\n\nX = 1\n",
             "ui/z.py": ("import sys\n\n"
                         "if 'pkg.core.ui.x' not in sys.modules:\n"
                         "    raise RuntimeError('x must be imported first')\n\n"
                         "Z = 2\n")}
    project = repository(make_repo, tmp_path, files, layers=[["core"], ["ui"]])
    plan = write_plan(tmp_path, {"ui": "core.ui"}, layers=[["core"]])
    move(project, plan, capsys)
    static = verify(project, plan, capsys, "--imports", "none")
    assert static["ok"] is True, f"static verification reported {static['findings']!r}"
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    failures = {(finding["module"], finding["message"])
                for finding in report["findings"] if finding["check"] == "fresh_import"}
    expected = {("pkg.core.ui.z", "import order reversed: RuntimeError: x must be imported first")}
    assert failures == expected, f"fresh import failures: {failures!r} != {expected!r}"


def test_a_changed_comment_is_caught(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    plan = write_plan(tmp_path)
    move(project, plan, capsys)
    path = project / "src/pkg/core/x.py"
    path.write_text(path.read_text(encoding="utf-8") + "\n# new note\n", encoding="utf-8")
    report = verify(project, plan, capsys)
    assert report["ok"] is False
    assert "documentation" in checks(report)
    assert any("comments changed" in finding["message"] for finding in report["findings"])

"""`dac trend`: each commit is measured on its own tracked tree, never on the working tree.

The fixture repository grows from a two-package tree (+1 module, +1 import per commit) into a
module cycle. Values are hand-derived: three packages (root, core, ui), so propagation cost is
reachable ordered pairs over 3 squared, and the last commit's `a <-> x` import is an upward
edge, a module cycle and a package cycle at once.
"""

import json
import subprocess

import pytest

from dac.adapters.git.history import history
from dac.api import trend
from dac.core.errors import ConfigError
from dac.interfaces.cli.main import main

PYPROJECT = '[tool.dac]\nroot = "src/pkg"\nlayers = [["core"], ["ui"]]\n'
FIRST = {"src/pkg/__init__.py": "", "src/pkg/core/__init__.py": "",
         "src/pkg/core/a.py": "", "src/pkg/ui/__init__.py": "",
         "src/pkg/ui/x.py": "from pkg.core import a\n"}
SECOND = {**FIRST, "src/pkg/ui/y.py": "from pkg.core import a\n"}
THIRD = {**SECOND, "src/pkg/core/a.py": "from pkg.ui import x\n"}


def git(repo, *arguments):
    return subprocess.run(["git", "-C", str(repo), *arguments], check=True,
                          capture_output=True, text=True).stdout


def commit(repo, message):
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=dac", "-c", "user.email=dac@example.invalid",
        "commit", "-m", message, "--no-gpg-sign")


def write(repo, files):
    for relative, text in files.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def build_repo(tmp_path, snapshots):
    repo = tmp_path / "history"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    for name, files in snapshots:
        write(repo, {"pyproject.toml": PYPROJECT, **files})
        commit(repo, name)
    return repo


def test_three_commits_give_hand_derived_metrics_in_chronological_order(tmp_path, capsys):
    repo = build_repo(tmp_path, [("one", FIRST), ("two", SECOND), ("three", THIRD)])
    assert main(["trend", "--project", str(repo), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-trend/1"
    rows = [(point["modules"], point["imports"], point["package_cycles"],
             point["violations"]) for point in payload["points"]]
    # `imports` is the runtime+init scope: each real import plus one edge to each foreign package
    # initialiser on the imported module's path (x/y -> core), so commit 1 has 2, commit 2 has 4,
    # and the cycle commit has 3 real + 3 initialiser edges.
    assert rows == [(5, 2, 0, 0), (6, 4, 0, 0), (6, 6, 1, 3)]
    assert [point["subject"] for point in payload["points"]] == ["one", "two", "three"]
    assert [round(point["propagation_cost"], 6) for point in payload["points"]] == [
        round(2 / 25, 6), round(4 / 36, 6), round(10 / 36, 6)]
    assert [point.revision for point in trend(repo)] == [
        point["revision"] for point in payload["points"]]


def test_working_tree_is_not_measured_and_history_is_newest_first(tmp_path):
    repo = build_repo(tmp_path, [("one", FIRST), ("two", SECOND)])
    write(repo, {"src/pkg/ui/z.py": "from pkg.core import a\n"})
    assert [point.subject for point in trend(repo)] == ["one", "two"]
    assert [entry.subject for entry in history(repo)] == ["two", "one"]
    assert [point.modules for point in trend(repo)] == [5, 6]


def test_a_repository_without_commits_is_refused(tmp_path):
    repo = tmp_path / "empty"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    with pytest.raises(ConfigError, match="no commits"):
        history(repo)

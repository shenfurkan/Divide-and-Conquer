"""`dac cluster`: import and co-change proposals, measured by ARI against today's packages.

The fixture has two packages with two mutually importing modules each; the import proposal must
recover those pairs (ARI 1.0). The git fixture commits each pair together, so the co-change
proposal must recover them too, from paths mapped back to modules.
"""

import json
import subprocess

from dac.api import cluster
from dac.interfaces.cli.main import main

FILES = {"core/__init__.py": "", "core/a.py": "from pkg.core import b\n",
         "core/b.py": "from pkg.core import a\n", "ui/__init__.py": "",
         "ui/x.py": "from pkg.ui import y\n", "ui/y.py": "from pkg.ui import x\n"}
PYPROJECT = '[tool.dac]\nroot = "src/pkg"\nlayers = [["core"], ["ui"]]\n'


def git(repo, *arguments):
    return subprocess.run(["git", "-C", str(repo), *arguments], check=True,
                          capture_output=True, text=True).stdout


def test_import_clustering_recovers_the_hand_packages(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["ui"]])
    assert main(["cluster", "--project", str(project), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-cluster/1"
    assert payload["source"] == "graph"
    assert payload["modules"] == 4
    assert payload["clusters"] == [["core.a", "core.b"], ["ui.x", "ui.y"]]
    assert payload["agreement"] == 1.0
    assert payload["current_packages"] == 2
    assert cluster(project).agreement == 1.0


def test_cochange_clustering_uses_paths_from_git(make_repo, tmp_path, capsys):
    project = make_repo(FILES, [["core"], ["ui"]], project=tmp_path / "repo")
    # Start from a tree without the ui package: each following commit changes two files of one
    # package, so the co-change pairs are exactly (core.a, core.b) and (ui.x, ui.y).
    for relative in ("src/pkg/ui/__init__.py", "src/pkg/ui/x.py", "src/pkg/ui/y.py"):
        (project / relative).unlink()
    git(project, "init", "-b", "main")
    git(project, "add", "-A")
    git(project, "-c", "user.name=dac", "-c", "user.email=dac@example.invalid",
        "commit", "-m", "core pair", "--no-gpg-sign")
    for relative, text in FILES.items():
        if relative.startswith("ui/"):
            path = project / "src/pkg" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    git(project, "add", "-A")
    git(project, "-c", "user.name=dac", "-c", "user.email=dac@example.invalid",
        "commit", "-m", "ui pair", "--no-gpg-sign")
    assert main(["cluster", "--project", str(project), "--cochange", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["source"] == "cochange"
    assert payload["clusters"] == [["core.a", "core.b"], ["ui.x", "ui.y"]]
    assert payload["agreement"] == 1.0

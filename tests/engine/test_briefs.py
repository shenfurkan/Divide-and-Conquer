"""`dac plan briefs`: N disjoint, generated owner briefs; nothing is written.

The fixture has two move subtrees and one importer both moves touch, so the split must cover
every move and every file, and must name the shared file for both owners.
"""

import hashlib
import json
from pathlib import Path

from dac.adapters.store.config_file import load_policy
from dac.adapters.store.plan_file import read_plan
from dac.engine.plan.briefs import build_briefs
from dac.engine.plan.check import check_plan
from dac.engine.scan import scan
from dac.interfaces.cli.main import main

FILES = {
    "core/__init__.py": "",
    "core/a.py": "VALUE = 1\n",
    "ui/__init__.py": "",
    "ui/x.py": "from pkg.core import a\n",
    "app.py": "from pkg.ui import x\n",
    "shared.py": "from pkg.ui import x\nfrom pkg import app\n",
}
LAYERS = [["core"], ["ui", "app", "shared"]]
MOVES = {"ui.x": "core.x", "app": "core.app"}
TARGET = [["core"]]


def digest(root: Path) -> str:
    sha = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            sha.update(path.relative_to(root).as_posix().encode())
            sha.update(path.read_bytes())
    return sha.hexdigest()


def build(make_repo, tmp_path):
    project = make_repo(FILES, LAYERS, project=tmp_path / "project")
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps({"schema": "dac-plan/1", "layers": TARGET,
                                     "moves": MOVES}), encoding="utf-8")
    return project, plan_path


def test_every_move_and_file_is_assigned_exactly_once(make_repo, tmp_path):
    project, plan_path = build(make_repo, tmp_path)
    policy = load_policy(project)
    graph = scan(project, policy)
    plan = read_plan(plan_path)
    checked = check_plan(graph, policy, plan, _solo=False)
    report = build_briefs(graph, policy, plan, 2)

    assigned = [old for brief in report.owners for old, _new in brief.moves]
    assert sorted(assigned) == sorted(MOVES)
    assert len(assigned) == len(set(assigned))
    files = {path for brief in report.owners for path in brief.files}
    assert files == {edit.path for edit in checked.files}
    assert set(report.shared) == {"src/pkg/app.py", "src/pkg/shared.py"}
    assert all("src/pkg/shared.py" in brief.shared for brief in report.owners)


def test_the_cli_prints_both_briefs_and_writes_nothing(make_repo, tmp_path, capsys):
    project, plan_path = build(make_repo, tmp_path)
    before = digest(project)
    assert main(["plan", "briefs", str(plan_path), "--project", str(project),
                 "--owners", "2"]) == 0
    output = capsys.readouterr().out
    assert "# owner-1" in output
    assert "# owner-2" in output
    assert "`ui.x` -> `core.x`" in output
    assert "`app` -> `core.app`" in output
    assert "src/pkg/shared.py" in output
    assert digest(project) == before


def test_the_json_payload_carries_the_same_briefs(make_repo, tmp_path, capsys):
    project, plan_path = build(make_repo, tmp_path)
    assert main(["plan", "briefs", str(plan_path), "--project", str(project),
                 "--owners", "2", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-briefs/1"
    assert [owner["owner"] for owner in payload["owners"]] == ["owner-1", "owner-2"]
    assert payload["shared"] == ["src/pkg/app.py", "src/pkg/shared.py"]
    assert all(owner["brief"].startswith(f"# {owner['owner']}") for owner in payload["owners"])

"""`dac move`: dry run, apply, byte preservation, rollback and the acceptance fixtures.

Each fixture is a throwaway git repository under `tmp_path`; git is committed before an apply so
the clean-tree precondition and the round trip are both real, not mocked. Expected texts are the
hand-applied rename of the fixture, never copied from the command's output.
"""

import hashlib
import json
import subprocess
from pathlib import Path
from stat import S_IMODE

import pytest

from dac.adapters.workspace import transaction
from dac.core.errors import ConfigError
from dac.interfaces.cli.main import main

FILES = {
    "core/__init__.py": "",
    "core/a.py": "VALUE = 1\n",
    "ui/__init__.py": "",
    "ui/helper.py": "HELPER = 2\n",
    "ui/x.py": "from pkg.core import a\n\n\ndef use():\n    return a.VALUE\n",
    "app.py": "",
}
LAYERS = [["core", "app"], ["ui"]]
TARGET = [["core", "app"], ["ui"]]


def git(project: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=project, check=True, capture_output=True)


def commit(project: Path, message: str = "fixture") -> None:
    git(project, "add", "-A")
    git(project, "commit", "-qm", message)


def source_mode(project: Path, path: Path, mode: int) -> int:
    path.chmod(mode)
    git(project, "add", str(path))
    # Git may ignore mode changes on filesystems without executable bits.
    git(project, "commit", "--allow-empty", "-qm", "file permissions")
    return S_IMODE(path.stat().st_mode)


def repository(make_repo, tmp_path, files=None, layers=LAYERS, root="pkg",
               extra="") -> Path:
    project = make_repo(files or FILES, layers, root=root, extra=extra,
                        project=tmp_path / "project")
    git(project, "init", "-q")
    git(project, "config", "user.email", "tests@example.com")
    git(project, "config", "user.name", "Tests")
    commit(project)
    return project


def write_plan(tmp_path: Path, moves: dict[str, str], layers=TARGET,
               name: str = "plan.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"schema": "dac-plan/1", "layers": layers, "moves": moves}),
                    encoding="utf-8")
    return path


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.parts and "__pycache__" not in path.parts:
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def test_dry_run_prints_a_diff_and_writes_nothing(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    before = tree_digest(project)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project)]) == 0
    output = capsys.readouterr().out
    assert "rename src/pkg/ui/x.py -> src/pkg/core/x.py" in output
    assert "dry run (nothing written)" in output
    assert tree_digest(project) == before


def test_apply_rewrites_importers_and_moves_the_file(make_repo, tmp_path, capsys):
    files = {**FILES, "app.py": "from pkg.ui import x\nfrom pkg.ui.x import use as run\n"}
    project = repository(make_repo, tmp_path, files)
    source = project / "src/pkg/ui/x.py"
    original_mode = source_mode(project, source, 0o755)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    target = project / "src/pkg/core/x.py"
    assert not source.exists()
    assert target.read_text(encoding="utf-8") == FILES["ui/x.py"]
    actual_mode = S_IMODE(target.stat().st_mode)
    assert actual_mode == original_mode, f"moved file mode: {actual_mode:o} != {original_mode:o}"
    assert (project / "src/pkg/app.py").read_text(encoding="utf-8") == (
        "from pkg.core import x\nfrom pkg.core.x import use as run\n")


def test_apply_refuses_a_dirty_tree(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    (project / "notes.txt").write_text("uncommitted\n", encoding="utf-8")
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 2
    assert "working tree is dirty" in capsys.readouterr().err
    assert (project / "src/pkg/ui/x.py").exists()


def test_apply_refuses_a_directory_that_is_not_a_git_repository(make_repo, tmp_path, capsys):
    project = make_repo(FILES, LAYERS)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 2
    assert "not a git repository" in capsys.readouterr().err


def test_round_trip_restores_the_original_bytes(make_repo, tmp_path, capsys):
    crlf = "from . import helper\r\n\r\nVALUE = 1\r\n"
    files = {**FILES, "ui/x.py": crlf, "app.py": "from .ui import x\n"}
    full = [["core"], ["ui", "app"]]
    project = repository(make_repo, tmp_path, files, layers=full)
    (project / "src/pkg/ui/x.py").write_bytes(b"\xef\xbb\xbf" + crlf.encode("utf-8"))
    commit(project, "crlf")
    before = tree_digest(project)
    only_core = [["core", "app"]]
    forward = write_plan(tmp_path, {"ui": "core.ui"}, layers=only_core, name="forward.json")
    backward = write_plan(tmp_path, {"core.ui": "ui"}, layers=full, name="backward.json")
    assert main(["move", str(forward), "--project", str(project), "--apply"]) == 0
    assert main(["move", str(forward), "--project", str(project), "--apply"]) == 0
    assert "0 file(s), 0 moved module(s)" in capsys.readouterr().out
    commit(project, "moved")
    assert main(["move", str(backward), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert tree_digest(project) == before


def test_a_package_can_become_its_own_subpackage(make_repo, tmp_path, capsys):
    files = {"a/__init__.py": "", "a/m.py": "VALUE = 7\n"}
    project = repository(make_repo, tmp_path, files, layers=[["a"]], root="pkg")
    plan = write_plan(tmp_path, {"a": "a.inner"}, layers=[["a"]])
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert (project / "src/pkg/a/inner/__init__.py").exists()
    assert (project / "src/pkg/a/inner/m.py").read_text(encoding="utf-8") == "VALUE = 7\n"
    imported = subprocess.run(
        ["python3", "-c", "import pkg.a.inner.m as m; print(m.VALUE)"],
        cwd=project, env={"PYTHONPATH": "src"}, capture_output=True, text=True, check=False)
    assert (imported.returncode, imported.stdout.strip()) == (0, "7"), imported.stderr


def test_crlf_and_bom_survive_a_move(make_repo, tmp_path, capsys):
    files = {"core/__init__.py": "", "ui/__init__.py": "", "ui/b.py": "VALUE = 1\n"}
    project = repository(make_repo, tmp_path, files, layers=[["core"], ["ui"]])
    original = b"\xef\xbb\xbfVALUE = 1\r\n"
    (project / "src/pkg/ui/b.py").write_bytes(original)
    commit(project, "bom")
    plan = write_plan(tmp_path, {"ui.b": "core.b"}, layers=[["core"], ["ui"]])
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert (project / "src/pkg/core/b.py").read_bytes() == original


def test_a_move_rewrites_imports_in_declared_source_encoding(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    original = b'# coding: latin-1\r\nfrom pkg.ui import x\r\nLABEL = "caf\xe9"\r\n'
    (project / "src/pkg/app.py").write_bytes(original)
    commit(project, "latin-1")
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert (project / "src/pkg/app.py").read_bytes() == original.replace(b"pkg.ui", b"pkg.core")


def test_an_ambiguous_string_is_reported_and_left_untouched(make_repo, tmp_path, capsys):
    files = {**FILES,
             "app.py": ('from unittest import mock\n'
                        'with mock.patch("pkg.ui.x.use"):\n    pass\n'
                        'DATA = "pkg.ui.x"\n')}
    project = repository(make_repo, tmp_path, files)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    output = capsys.readouterr().out
    app = (project / "src/pkg/app.py").read_text(encoding="utf-8")
    assert 'mock.patch("pkg.core.x.use")' in app
    assert 'DATA = "pkg.ui.x"' in app
    assert "ambiguous string" in output
    assert "pkg.ui.x" in output


def test_unresolvable_imports_abort_before_any_write(make_repo, tmp_path, capsys):
    files = {**FILES, "other/__init__.py": "", "app.py": "from pkg import ui, other\n"}
    layers = [["core", "other"], ["app"]]
    project = repository(make_repo, tmp_path, files, layers=layers)
    plan = write_plan(tmp_path, {"ui": "core.ui"}, layers=layers)
    before = tree_digest(project)
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 2
    assert "cannot rewrite every import" in capsys.readouterr().err
    assert tree_digest(project) == before


def test_a_writer_failure_rolls_the_whole_move_back(make_repo, tmp_path):
    files = {**FILES, "app.py": "from pkg.ui import x\n"}
    project = repository(make_repo, tmp_path, files)
    source = project / "src/pkg/ui/x.py"
    original_mode = source_mode(project, source, 0o751)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    from dac.adapters.store.config_file import load_policy
    from dac.adapters.store.plan_file import read_plan
    from dac.engine.move.apply import apply_move
    from dac.engine.move.compute import compute_move
    from dac.engine.scan import scan

    policy = load_policy(project)
    computation = compute_move(project, policy, scan(project, policy), read_plan(plan))
    before = tree_digest(project)
    calls = 0

    def failing_writer(path: Path, data: bytes, mode: int | None) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("disk full")
        transaction.write(path, data, mode)

    base = project / "src" / "pkg"
    with pytest.raises(ConfigError, match="rolled back"):
        apply_move(project, computation, base, writer=failing_writer)
    assert tree_digest(project) == before
    actual_mode = S_IMODE(source.stat().st_mode)
    assert actual_mode == original_mode, f"restored mode: {actual_mode:o} != {original_mode:o}"


def test_entry_point_targets_follow_the_move(make_repo, tmp_path, capsys):
    extra = '\n[project.scripts]\ndemo = "pkg.ui.x:main"\nother = "pkg.other:main"\n'
    project = repository(make_repo, tmp_path, extra=extra)
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert 'demo = "pkg.core.x:main"' in text
    assert 'other = "pkg.other:main"' in text
    assert '[tool.dac]\nroot = "src/pkg"' in text


def test_documentation_and_history_files_are_never_edited(make_repo, tmp_path, capsys):
    project = repository(make_repo, tmp_path)
    decisions = project / "docs" / "decisions.md"
    decisions.parent.mkdir()
    original = b"# Decisions\n\nThe old path was `pkg.ui.x`.\n"
    decisions.write_bytes(original)
    commit(project, "history")
    plan = write_plan(tmp_path, {"ui.x": "core.x"})
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert decisions.read_bytes() == original


def test_a_preexisting_cycle_moves_with_the_plan(make_repo, tmp_path, capsys):
    files = {"core/__init__.py": "", "ui/__init__.py": "",
             "ui/a.py": "from pkg.ui import b\n",
             "ui/b.py": "from pkg.ui import a\n"}
    layers = [["core"], ["ui"]]
    project = repository(make_repo, tmp_path, files, layers=layers)
    plan = write_plan(tmp_path, {"ui.a": "ui.inner.a"}, layers=layers)
    assert main(["move", str(plan), "--project", str(project)]) == 0
    output = capsys.readouterr().out
    assert "kept 1 pre-existing violation(s): module-cycle:ui.b,ui.inner.a" in output
    assert "rename src/pkg/ui/a.py -> src/pkg/ui/inner/a.py" in output


def test_a_move_that_creates_a_package_cycle_is_refused(make_repo, tmp_path, capsys):
    files = {"core/__init__.py": "", "core/c.py": "from pkg.ui import b\n",
             "ui/__init__.py": "", "ui/b.py": "from pkg.ui import helper\n",
             "ui/helper.py": "VALUE = 1\n"}
    layers = [["core", "ui"]]
    project = repository(make_repo, tmp_path, files, layers=layers)
    plan = write_plan(tmp_path, {"ui.helper": "core.helper"}, layers=layers)
    before = tree_digest(project)
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 2
    error = capsys.readouterr().err
    assert "creates violations" in error
    assert "packages import each other in a cycle: core, ui" in error
    assert tree_digest(project) == before


def test_a_move_that_creates_an_upward_edge_is_refused(make_repo, tmp_path, capsys):
    files = {"core/__init__.py": "", "core/a.py": "from pkg.core import b\n",
             "core/b.py": "", "ui/__init__.py": ""}
    layers = [["core"], ["ui"]]
    project = repository(make_repo, tmp_path, files, layers=layers)
    plan = write_plan(tmp_path, {"core.b": "ui.b"}, layers=layers)
    before = tree_digest(project)
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 2
    error = capsys.readouterr().err
    assert "creates violations" in error
    assert "core.a imports ui.b, but ui is in layer 2, above core in layer 1" in error
    assert tree_digest(project) == before

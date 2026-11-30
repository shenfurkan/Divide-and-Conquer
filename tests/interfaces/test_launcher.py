"""The checkout launcher works with nothing installed (Okken 2022, ch. 12: test scripts by
running them)."""

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]


def launch(*arguments, cwd):
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    return subprocess.run([sys.executable, str(REPOSITORY / "bin" / "dac"), *arguments],
                          cwd=cwd, env=environment, capture_output=True, text=True,
                          check=False)  # the tests assert the exit code themselves


def test_launcher_checks_a_project_end_to_end(make_repo, tmp_path):
    project = make_repo({"core/__init__.py": "", "core/a.py": "from pkg.cli import b\n",
                         "cli/__init__.py": "", "cli/b.py": ""}, [["core"], ["cli"]])
    completed = launch("check", cwd=project)
    assert completed.returncode == 1, completed.stderr
    assert "core.a imports cli.b" in completed.stdout


def test_launcher_reports_its_version():
    completed = launch("--version", cwd=REPOSITORY)
    assert completed.returncode == 0
    assert completed.stdout.startswith("dac ")

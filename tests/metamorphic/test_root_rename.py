"""Renaming the root package must change paths and nothing else (keys are root-relative)."""

from dac.adapters.store.config_file import load_policy
from dac.engine.check import run_check
from dac.engine.scan import scan

LAYERS = [["core"], ["cli"]]


def files(root):
    return {"core/__init__.py": "", "core/ids.py": f"from {root}.cli import main\n",
            "cli/__init__.py": "", "cli/main.py": "from ..core import ids\n", "loose.py": ""}


def keys(project):
    policy = load_policy(project)
    return [violation.key for violation in run_check(scan(project, policy), policy)]


def test_same_violation_keys_under_any_root_name(make_repo, tmp_path):
    alpha = make_repo(files("alpha"), LAYERS, root="alpha", project=tmp_path / "a")
    beta = make_repo(files("beta"), LAYERS, root="beta", project=tmp_path / "b")
    assert keys(alpha) == keys(beta) != []

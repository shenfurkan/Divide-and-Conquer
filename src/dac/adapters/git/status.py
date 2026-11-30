"""The one precondition `dac move --apply` needs from git: a clean working tree.

Git is the undo for a move, so an apply refuses when it cannot guarantee that: the target must
be inside a repository and `git status --porcelain` must be empty (staged, unstaged and
untracked changes all count). Nothing here checks out, resets or writes.
"""

import subprocess
from pathlib import Path

from ...core.errors import ConfigError

_SHOWN = 5


def require_clean(project: Path) -> None:
    """Raise `ConfigError` unless `project` is in a git repository with no local changes."""
    try:
        top = subprocess.run(["git", "-C", str(project), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=False)
    except OSError as error:
        raise ConfigError(f"{project}: cannot run git: {error}") from error
    if top.returncode != 0:
        raise ConfigError(
            f"{project}: not a git repository; `dac move --apply` needs git as the undo "
            "(initialize a repository and commit the tree first)")
    status = subprocess.run(["git", "-C", str(project), "status", "--porcelain",
                             "--untracked-files=all"], capture_output=True, text=True,
                            check=False)
    if status.returncode != 0:
        raise ConfigError(f"{project}: git status failed: {status.stderr.strip()}")
    dirty = [line for line in status.stdout.splitlines() if line.strip()]
    if dirty:
        shown = ", ".join(line[3:] for line in dirty[:_SHOWN])
        more = f" and {len(dirty) - _SHOWN} more" if len(dirty) > _SHOWN else ""
        raise ConfigError(
            f"{project}: working tree is dirty ({shown}{more}); commit or stash the changes, "
            "because git is the undo for `dac move --apply`")

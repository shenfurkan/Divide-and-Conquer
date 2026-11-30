"""Co-change pairs: which tracked files git commits change together.

`git log --name-only` is parsed without checkout or file writes. A commit touching more than
`max_files` files is skipped: a bulk reformat or dependency bump couples every file to every
other and would drown the structural signal. Pairs are unordered and counted once per commit.
"""

import subprocess
from collections import Counter
from pathlib import Path

from ...core.errors import ConfigError


def cochange_pairs(project: Path, limit: int = 200,
                   max_files: int = 30) -> Counter[tuple[str, str]]:
    """Project-relative file pairs that changed in the same commit, most recent `limit` commits."""
    if limit < 1:
        raise ConfigError("history limit must be at least 1")
    command = ["git", "-C", str(project), "log", f"-n{limit}", "--name-only",
               "--format=%x1e"]
    try:
        completed = subprocess.run(command, capture_output=True, check=False)
    except OSError as error:
        raise ConfigError(f"{project}: cannot run git: {error}") from error
    if completed.returncode != 0:
        raise ConfigError(f"{project}: git log failed: "
                          f"{completed.stderr.decode('utf-8', 'replace').strip()}")
    pairs: Counter[tuple[str, str]] = Counter()
    for record in completed.stdout.decode("utf-8", "replace").split("\x1e"):
        files = sorted({line.strip() for line in record.splitlines() if line.strip()})
        if len(files) < 2 or len(files) > max_files:
            continue
        for index, first in enumerate(files):
            for second in files[index + 1:]:
                pairs[(first, second)] += 1
    return pairs

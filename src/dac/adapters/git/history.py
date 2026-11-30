"""Read a project's git history without touching its working tree.

`history` lists commits newest first; `materialize` extracts one commit's tree into a
caller-owned directory with `git archive`. Nothing here checks out, resets or writes inside the
analysed repository, so a trend run leaves the working tree and the index exactly as they were.
"""

import subprocess
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from ...core.errors import ConfigError


@dataclass(frozen=True, slots=True)
class Commit:
    revision: str
    date: str
    subject: str


def history(project: Path, limit: int = 20) -> tuple[Commit, ...]:
    """The last `limit` commits, newest first; a repository without commits is refused."""
    if limit < 1:
        raise ConfigError("trend limit must be at least 1")
    try:
        output = _git(project, "log", f"-n{limit}", "--format=%H%x00%cI%x00%s")
    except ConfigError as error:
        if "does not have any commits yet" in str(error):
            raise ConfigError(f"{project}: git has no commits to measure") from error
        raise
    commits = []
    for line in output.splitlines():
        parts = line.split("\x00", 2)
        if len(parts) == 3:
            commits.append(Commit(*parts))
    if not commits:
        raise ConfigError(f"{project}: git has no commits to measure")
    return tuple(commits)


def materialize(project: Path, revision: str, destination: Path) -> None:
    """Extract `revision`'s tracked files into `destination` (which must exist)."""
    command = ["git", "-C", str(project), "archive", "--format=tar", revision]
    try:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            if process.stdout is None:  # PIPE was requested above; keep the type check real
                raise ConfigError(f"{project}: git archive produced no output stream")
            try:
                with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
                    # filter="data" rejects absolute paths and links that escape destination.
                    archive.extractall(destination, filter="data")
            except (tarfile.TarError, OSError) as error:
                process.kill()
                raise ConfigError(f"{project}: cannot extract {revision}: {error}") from error
            stderr = process.stderr.read() if process.stderr is not None else b""
            if process.wait() != 0:
                raise ConfigError(f"{project}: git archive {revision} failed: "
                                  f"{stderr.decode('utf-8', 'replace').strip()}")
    except OSError as error:
        raise ConfigError(f"{project}: cannot run git: {error}") from error


@contextmanager
def snapshot(project: Path, revision: str) -> Iterator[Path]:
    """A temporary directory holding `revision`'s tracked tree, removed when the block exits."""
    with TemporaryDirectory(prefix="dac-trend-") as temporary:
        destination = Path(temporary)
        materialize(project, revision, destination)
        yield destination


def _git(project: Path, *arguments: str) -> str:
    try:
        completed = subprocess.run(["git", "-C", str(project), *arguments],
                                   capture_output=True, check=False)
    except OSError as error:
        raise ConfigError(f"{project}: cannot run git: {error}") from error
    if completed.returncode != 0:
        raise ConfigError(f"{project}: git {' '.join(arguments)} failed: "
                          f"{completed.stderr.decode('utf-8', 'replace').strip()}")
    return completed.stdout.decode("utf-8", "replace")

"""Read and write file contents and modes for `dac move` and its rollback."""

from os import fstat
from pathlib import Path
from stat import S_IMODE


def write(path: Path, data: bytes, mode: int | None = None) -> None:
    """Write `data`, restoring the supplied mode after the write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if mode is not None:
        path.chmod(mode)


def read_if_exists(path: Path) -> bytes | None:
    """The bytes of `path`, or None when it does not exist."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def snapshot(path: Path) -> tuple[bytes, int] | None:
    """Read the bytes and permission bits of the same open file."""
    try:
        with path.open("rb") as source:
            return source.read(), S_IMODE(fstat(source.fileno()).st_mode)
    except FileNotFoundError:
        return None


def remove(path: Path) -> None:
    """Delete `path` if it exists."""
    path.unlink(missing_ok=True)


def prune_empty(start: Path, stop: Path) -> None:
    """Remove empty directories from `start` up to (not including) `stop`."""
    current = start
    while current != stop and stop in current.parents:
        try:
            current.rmdir()
        except OSError:
            return
        current = current.parent

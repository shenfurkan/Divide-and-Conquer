"""Apply a computed move in one writer, with git as the precondition and memory as the undo.

`require_clean` runs first, so an interrupted apply leaves a dirty tree the user can inspect and
`git` can restore. Before the first write every touched file's bytes and mode are held in memory
for rollback. The computation has already compiled and re-scanned every file, so a syntax error
never reaches disk.
"""

from collections.abc import Callable
from pathlib import Path

from ...adapters.git.status import require_clean
from ...adapters.workspace import transaction
from ...core.errors import ConfigError
from .compute import MoveComputation

Writer = Callable[[Path, bytes, int | None], None]


def apply_move(project: Path, computation: MoveComputation, base: Path, *,
               writer: Writer = transaction.write,
               remover: Callable[[Path], None] = transaction.remove) -> int:
    """Write the computation; return the number of paths changed. Refuses a dirty tree."""
    if not any(change.changed for change in computation.changes):
        return 0
    require_clean(project)
    touched = sorted({path for change in computation.changes
                      for path in (change.old_path, change.new_path) if path})
    snapshot = {path: transaction.snapshot(project / path) for path in touched}
    try:
        for change in computation.changes:
            if change.old_path and change.new_path != change.old_path:
                remover(project / change.old_path)
        for change in computation.changes:
            if change.new_path and (change.old_path != change.new_path
                                    or change.old_bytes != change.new_bytes):
                original = snapshot[change.old_path] if change.old_path else None
                writer(project / change.new_path, change.new_bytes or b"",
                       original[1] if original is not None else None)
    except OSError as error:
        _restore(project, snapshot, writer, remover)
        for change in computation.changes:
            if change.old_path:
                transaction.prune_empty((project / change.old_path).parent, base)
        raise ConfigError(f"{project}: the move failed and was rolled back: {error}") from error
    for change in computation.changes:
        if change.old_path and change.new_path != change.old_path:
            transaction.prune_empty((project / change.old_path).parent, base)
    return sum(1 for change in computation.changes if change.changed)


def _restore(project: Path, snapshot: dict[str, tuple[bytes, int] | None], writer: Writer,
             remover: Callable[[Path], None]) -> None:
    for path, original in snapshot.items():
        if original is None:
            remover(project / path)
        else:
            writer(project / path, *original)

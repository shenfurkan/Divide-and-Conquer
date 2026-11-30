"""`dac move` output: the unified diff, the ambiguous strings and the file list."""

import json

from ... import __version__
from ...engine.move.compute import MoveComputation


def render_text(computation: MoveComputation, applied: bool) -> str:
    lines = [computation.diff] if computation.diff else []
    files = [change for change in computation.changes if change.changed]
    lines.append(f"{len(files)} file(s), {computation.moved_modules} moved module(s): "
                 f"{'applied' if applied else 'dry run (nothing written)'}")
    if computation.kept:
        lines.append(f"kept {len(computation.kept)} pre-existing violation(s): "
                     + ", ".join(computation.kept))
    if computation.ambiguous:
        lines.append(f"{len(computation.ambiguous)} ambiguous string reference(s), left "
                     "untouched:")
        lines.extend(f"  {item.path}:{item.line}: {item.value!r} ({item.via})"
                     for item in computation.ambiguous)
    return "\n".join(lines)


def render_json(computation: MoveComputation, applied: bool) -> str:
    payload = {
        "schema": "dac-move/1",
        "dac_version": __version__,
        "applied": applied,
        "moved_modules": computation.moved_modules,
        "kept": list(computation.kept),
        "files": [
            {"old": change.old_path, "new": change.new_path, "status": change.status}
            for change in computation.changes if change.changed
        ],
        "ambiguous": [
            {"path": item.path, "line": item.line, "value": item.value, "via": item.via}
            for item in computation.ambiguous
        ],
        "diff": computation.diff,
    }
    return json.dumps(payload, indent=2)

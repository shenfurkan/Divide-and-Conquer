"""The ratchet file: violations accepted today, so only new ones fail.

A legacy project adopts `dac` by creating a baseline once with
`dac check --tighten-baseline`; from then on the check fails only on violations that are not in
it, and tightening only removes entries that have disappeared. It is the sole baseline writer.
Keys are root-relative, so renaming the root package keeps the baseline valid.
"""

import json
import os
from collections.abc import Iterable
from pathlib import Path

from ...core.errors import ConfigError

SCHEMA = "dac-baseline/1"


def read_baseline(path: Path | None) -> frozenset[str] | None:
    """Accepted violation keys, or None when the project has no baseline yet."""
    if path is None or not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError(f"{path}: unreadable baseline: {error}") from error
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise ConfigError(f"{path}: not a {SCHEMA} file")
    keys = payload.get("violations")
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        raise ConfigError(f"{path}: violations must be a list of strings")
    return frozenset(keys)


def write_baseline(path: Path, keys: Iterable[str]) -> None:
    """Write sorted keys atomically: a crash leaves either the old or the new file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"schema": SCHEMA, "violations": sorted(set(keys))}, indent=2) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)

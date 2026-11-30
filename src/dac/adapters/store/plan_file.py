"""Read a move plan (`dac-plan/1`, docs/SPEC.md §1.2) and validate it at the trust boundary.

A plan is often written by hand or by an agent, so every field is checked here and an unknown
key is refused (a misspelt `keeps` must not silently keep nothing).
"""

import json
from pathlib import Path
from typing import Any

from ...core.errors import ConfigError
from ...core.plan.moves import Cut, Move, MovePlan
from ...core.plan.policy import LayerSpec

SCHEMA = "dac-plan/1"
# Keys of the full plan format that this reader accepts but does not use yet.
_RESERVED = {"root", "edge_kinds_enforced", "facades", "repairs", "metrics_before", "generated"}
_KEYS = {"schema", "moves", "keep", "layers", "cuts", "deletes"} | _RESERVED


def read_plan(path: Path) -> MovePlan:
    origin = str(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ConfigError(f"{origin}: cannot read the plan: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{origin}: a plan is a JSON object")
    if data.get("schema") != SCHEMA:
        raise ConfigError(f"{origin}: schema must be {SCHEMA!r}, got {data.get('schema')!r}")
    unknown = set(data) - _KEYS
    if unknown:
        raise ConfigError(f"{origin}: unknown keys: {', '.join(sorted(unknown))}")
    moves = data.get("moves")
    moves = data.get("moves", {})
    if not isinstance(moves, dict) or not (moves or data.get("cuts") or data.get("deletes")):
        raise ConfigError(f"{origin}: moves must be a non-empty object of old -> new "
                          "(it may be empty only when the plan has cuts or deletes)")
    deletes = data.get("deletes", [])
    if not isinstance(deletes, list) or not all(isinstance(name, str) for name in deletes):
        raise ConfigError(f"{origin}: deletes must be a list of module names")
    keep = data.get("keep", [])
    if not isinstance(keep, list) or not all(isinstance(name, str) for name in keep):
        raise ConfigError(f"{origin}: keep must be a list of module names")
    return MovePlan(moves={old: _move(old, value, origin) for old, value in moves.items()},
                    keep=frozenset(keep), layers=_layers(data.get("layers"), origin),
                    cuts=_cuts(data.get("cuts", []), origin), deletes=frozenset(deletes),
                    origin=origin)


def _cuts(value: Any, origin: str) -> tuple[Cut, ...]:
    shape = '{"source": ..., "target": ..., "reason": ...}'
    if not isinstance(value, list):
        raise ConfigError(f"{origin}: cuts must be a list of {shape}")
    cuts = []
    for item in value:
        if not (isinstance(item, dict) and set(item) <= {"source", "target", "reason"}
                and isinstance(item.get("source"), str) and isinstance(item.get("target"), str)
                and isinstance(item.get("reason"), str | None)):
            raise ConfigError(f"{origin}: every cut must be {shape}")
        cuts.append(Cut(item["source"], item["target"], item.get("reason")))
    return tuple(cuts)


def _move(old: str, value: Any, origin: str) -> Move:
    if isinstance(value, str):
        return Move(value)
    if isinstance(value, dict) and isinstance(value.get("new"), str) and set(value) <= {
            "new", "owner", "reason"} and all(
            isinstance(value.get(key), str | None) for key in ("owner", "reason")):
        return Move(value["new"], value.get("owner"), value.get("reason"))
    raise ConfigError(f"{origin}: move {old!r} must be a string or "
                      '{"new": ..., "owner": ..., "reason": ...}')


def _layers(value: Any, origin: str) -> LayerSpec | None:
    if value is None:
        return None
    if isinstance(value, list) and all(isinstance(layer, dict) for layer in value):
        if any(not isinstance(layer.get("rank"), int) for layer in value):
            raise ConfigError(f"{origin}: every layer object needs an integer rank")
        value = [layer.get("packages") for layer in sorted(value, key=lambda item: item["rank"])]
    if not isinstance(value, list) or not all(
            isinstance(layer, list) and all(isinstance(name, str) for name in layer)
            for layer in value):
        raise ConfigError(f"{origin}: layers must be a list of package lists, or of "
                          '{"rank": N, "packages": [...]} objects')
    return LayerSpec(tuple(tuple(layer) for layer in value))

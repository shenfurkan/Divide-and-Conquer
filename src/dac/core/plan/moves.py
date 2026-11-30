"""A move plan: where each module goes, decided before any file changes.

Names are relative to the root package. A move whose source is a package moves the package's
whole subtree; a more specific move inside that subtree wins (longest prefix). `keep` lists
flat root modules that stay where they are on purpose, so they are not reported as unplaced.
`cuts` names imports (today's module names) the plan assumes removed, the "tearing" of DSM
tools: the projection drops them, so a plan can show what a repair would buy before it is made.
`deletes` names modules (with their subtrees) the plan assumes removed; whatever still imports
them would be left with a dangling reference.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from ..errors import ConfigError
from ..ids import is_within, validate_module_name
from .policy import LayerSpec


@dataclass(frozen=True, slots=True)
class Move:
    new: str
    owner: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True, order=True)
class Cut:
    """Every import from `source` to `target` (root-relative, today's names) is assumed gone."""

    source: str
    target: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class MovePlan:
    moves: Mapping[str, Move]
    keep: frozenset[str] = frozenset()
    layers: LayerSpec | None = None
    """Target layers; None means the project's configured layers."""
    cuts: tuple[Cut, ...] = ()
    deletes: frozenset[str] = frozenset()
    origin: str = field(default="plan")

    def __post_init__(self) -> None:
        for old, move in self.moves.items():
            validate_module_name(old)
            validate_module_name(move.new)
            if old == move.new:
                raise ConfigError(f"{self.origin}: {old!r} moves to itself")
        for name in self.keep:
            validate_module_name(name)
            if name in self.moves:
                raise ConfigError(f"{self.origin}: {name!r} is both moved and kept")
        for name in self.deletes:
            validate_module_name(name)
            if name in self.moves or name in self.keep:
                raise ConfigError(f"{self.origin}: {name!r} is deleted and also moved or kept")
        for cut in self.cuts:
            validate_module_name(cut.source)
            validate_module_name(cut.target)
        object.__setattr__(self, "moves", MappingProxyType(dict(self.moves)))

    def is_deleted(self, name: str) -> bool:
        return any(is_within(name, deleted) for deleted in self.deletes)

    def deciding_move(self, name: str) -> str | None:
        """The move key that decides where root-relative `name` goes (longest prefix)."""
        return max((old for old in self.moves if is_within(name, old)), key=len, default=None)

    def destination(self, name: str) -> str:
        """Where root-relative `name` ends up."""
        key = self.deciding_move(name)
        return name if key is None else self.moves[key].new + name[len(key):]

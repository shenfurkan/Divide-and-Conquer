"""Architecture contracts read from other tools' configuration (`import-linter`, `tach`).

`dac` already enforces one layered policy from `[tool.dac]`. These types carry the contracts a
project may already own in `import-linter` or `tach`, so adopting `dac` does not require
rewriting them first. Names are absolute module names; a layer is a group of patterns, ordered
from the highest layer to the lowest (the order both tools use).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Layers:
    """A layered architecture: higher layers may be imported by lower ones, never vice versa.

    `layers` is high-to-low; each entry is a group of module patterns. `containers` repeats the
    layer list under each parent (import-linter's containers). `closed` holds indexes of tach's
    closed layers: a layer above a closed one may not import a layer below it directly.
    """

    name: str
    layers: tuple[tuple[str, ...], ...]
    containers: tuple[str, ...] = ()
    exhaustive: bool = False
    closed: frozenset[int] = frozenset()
    optional: frozenset[str] = frozenset()
    """Layer patterns that may be absent (import-linter writes them in parentheses)."""

    def __post_init__(self) -> None:
        if not self.layers or any(not layer for layer in self.layers):
            raise ValueError(f"{self.name}: layers must be a non-empty list of non-empty groups")
        if self.closed and (min(self.closed) < 0 or max(self.closed) >= len(self.layers)):
            raise ValueError(f"{self.name}: closed layer index out of range")


@dataclass(frozen=True, slots=True)
class Forbidden:
    """`source_modules` may not import `forbidden_modules`, directly or through a chain."""

    name: str
    source_modules: tuple[str, ...]
    forbidden_modules: tuple[str, ...]
    allow_indirect: bool = False
    as_packages: bool = True


@dataclass(frozen=True, slots=True)
class Independence:
    """The modules do not import each other in any direction, even indirectly."""

    name: str
    modules: tuple[str, ...]


Contract = Layers | Forbidden | Independence


@dataclass(frozen=True, slots=True)
class ContractSet:
    """The contracts read from one configuration file, with any unsupported-key warnings."""

    source: str
    contracts: tuple[Contract, ...]
    warnings: tuple[str, ...] = ()

"""Layer ranks and the upward-edge predicate.

A rank is `(layer index, position inside the layer)`, compared as a tuple. A module takes the
rank of the longest configured prefix it lies within, so `core.model.graph` takes the rank of
`core.model` when both `core` and `core.model` are listed.
"""

from dataclasses import dataclass

from ...core.ids import is_within
from ...core.plan.policy import LayerSpec

Rank = tuple[int, int]


@dataclass(frozen=True, slots=True)
class RankTable:
    """Absolute package prefixes with their ranks, longest prefix first."""

    entries: tuple[tuple[str, Rank], ...]

    @classmethod
    def from_spec(cls, root: str, spec: LayerSpec) -> "RankTable":
        entries = [(f"{root}.{prefix}", (layer_index, position))
                   for layer_index, layer in enumerate(spec.layers)
                   for position, prefix in enumerate(layer)]
        # Longest prefix first, so the most specific package wins.
        entries.sort(key=lambda item: -item[0].count("."))
        return cls(tuple(entries))

    def owner_of(self, module: str) -> tuple[str, Rank] | None:
        """The configured prefix that contains `module` and its rank, or None."""
        for prefix, rank in self.entries:
            if is_within(module, prefix):
                return prefix, rank
        return None

    def rank_of(self, module: str) -> Rank | None:
        """The rank of `module`, or None when no configured prefix contains it."""
        owner = self.owner_of(module)
        return owner[1] if owner else None

    def is_upward(self, source: str, target: str) -> bool:
        """True when both ends have a rank and `target` ranks above `source`."""
        source_rank, target_rank = self.rank_of(source), self.rank_of(target)
        return source_rank is not None and target_rank is not None and target_rank > source_rank


def layer_label(ranks: RankTable, module: str, exempt: frozenset[str]) -> str:
    """Human label of the layer a module belongs to: "layer N", "exempt" or "unregistered"."""
    owner = ranks.owner_of(module)
    if owner is not None:
        return f"layer {owner[1][0] + 1}"
    return "exempt" if module in exempt else "unregistered"

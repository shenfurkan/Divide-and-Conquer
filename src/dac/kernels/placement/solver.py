"""Greedy placement: put every unplaced module in a package whose rank satisfies its edges.

A module's rank is bounded below by the modules it imports (it may not sit below them) and above
by its dependants (they may not sit below it); the bounds propagate until they stop changing, so
a cycle gets one shared interval. The solver then picks the lowest-ranked configured package in
the interval. A rule match wins over the bounds: classification is a human decision, and the
target tree check reports what the decision costs. Pinned modules and exempt names never move.

Only unregistered modules (no configured layer contains them) and rule targets are placed;
modules already inside a configured package stay, so a draft plan is small. Packages themselves
are not moved: their children are placed one by one.
"""

from dataclasses import dataclass

from ...core.ids import relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import Move, MovePlan
from ...core.plan.policy import CheckPolicy
from .ranks import Rank, RankTable
from .rules import PlacementRules

_UNSET: Rank = (-1, -1)


@dataclass(frozen=True, slots=True)
class Placement:
    plan: MovePlan
    by_layer: dict[str, int]
    """Target package rank ("layer N") or "rule" -> modules sent there."""
    unresolved: tuple[str, ...]
    """Modules whose bounds admit no configured package; they stay and the check shows why."""


def solve(graph: ReferenceGraph, policy: CheckPolicy, rules: PlacementRules) -> Placement:
    root = policy.root_package
    ranks = RankTable.from_spec(root, policy.layers)
    targets = sorted(ranks.entries, key=lambda item: item[1])
    exempt = {root} | {f"{root}.{name}" for name in policy.exempt if name}
    facts = {name: value for name, value in graph.modules.items() if name not in exempt}
    replaced = {name: rules.destination(relative_to(name, root)) for name in facts}
    free = {name for name, target in replaced.items()
            if target is None and ranks.rank_of(name) is None and not facts[name].is_package
            and not rules.pinned(relative_to(name, root))}
    lower: dict[str, Rank] = dict.fromkeys(free, _UNSET)
    upper: dict[str, Rank] = dict.fromkeys(free, (len(policy.layers.layers), 0))
    adjacency = graph.adjacency(policy.enforce)
    reverse: dict[str, list[str]] = {name: [] for name in graph.modules}
    for source, targets_of_source in adjacency.items():
        for target in targets_of_source:
            reverse[target].append(source)
    for _ in range(len(free)):
        changed = False
        for name in sorted(free):
            for target in adjacency[name]:
                if target in free:
                    if lower[target] > lower[name]:
                        lower[name] = lower[target]
                        changed = True
                else:
                    rank = ranks.rank_of(target)
                    if rank is not None and rank > lower[name]:
                        lower[name] = rank
                        changed = True
            for source in reverse.get(name, ()):
                if source in free:
                    if upper[source] < upper[name]:
                        upper[name] = upper[source]
                        changed = True
                else:
                    rank = ranks.rank_of(source)
                    if rank is not None and rank < upper[name]:
                        upper[name] = rank
                        changed = True
        if not changed:
            break

    moves: dict[str, Move] = {}
    by_layer: dict[str, int] = {}
    unresolved: list[str] = []
    for name in sorted(free):
        target = _package_for(lower[name], upper[name], targets)
        if target is None:
            unresolved.append(relative_to(name, root))
            continue
        prefix, rank = target
        leaf = relative_to(name, root).replace(".", "_")
        destination = f"{relative_to(prefix, root)}.{leaf}"
        moves[relative_to(name, root)] = Move(destination, reason=f"place: layer {rank[0] + 1}")
        by_layer[f"layer {rank[0] + 1}"] = by_layer.get(f"layer {rank[0] + 1}", 0) + 1
    for name, target in sorted(replaced.items()):
        if target is None or rules.pinned(relative_to(name, root)):
            continue
        relative = relative_to(name, root)
        if target != relative:
            moves[relative] = Move(target, reason="place: rule")
            by_layer["rule"] = by_layer.get("rule", 0) + 1
    staying = {relative_to(name, root) for name, value in facts.items()
               if not value.is_package and "." not in relative_to(name, root)}
    keep = frozenset(name for name in staying if name not in moves)
    return Placement(MovePlan(moves, keep=keep, origin="place"), dict(sorted(by_layer.items())),
                     tuple(unresolved))


def _package_for(lower: Rank, upper: Rank, targets: list[tuple[str, Rank]]
                 ) -> tuple[str, Rank] | None:
    """Lowest configured package whose rank is inside [lower, upper]; None when empty."""
    feasible = [(prefix, rank) for prefix, rank in targets if lower <= rank <= upper]
    if feasible:
        return min(feasible, key=lambda item: item[1])
    above = [(prefix, rank) for prefix, rank in targets if rank >= lower]
    return min(above, key=lambda item: item[1]) if above else None

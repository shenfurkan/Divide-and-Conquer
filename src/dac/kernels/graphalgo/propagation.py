"""DSM propagation cost (MacCormack, Rusnak & Baldwin 2006).

The fraction of ordered pairs (a, b) of distinct modules where a change in b can reach a
through dependencies, i.e. b is reachable from a. Computed without the diagonal: the number of
reachable ordered pairs of distinct modules divided by n squared. The value depends on the node
set and the edge kinds, so every report names the graph scope it was computed on.
"""

from collections.abc import Iterable, Mapping

from .closure import reachable_counts


def propagation_cost(graph: Mapping[str, Iterable[str]]) -> float:
    """Reachable ordered pairs of distinct nodes / n**2; 0.0 for an empty graph."""
    nodes = set(graph)
    for targets in graph.values():
        nodes.update(targets)
    if not nodes:
        return 0.0
    return sum(reachable_counts(graph).values()) / len(nodes) ** 2

"""Package coupling metrics and the stable-dependencies principle.

Martin (1994, "OO Design Quality Metrics: An Analysis of Dependencies"; the formulas jdepend
implements in `framework/JavaPackage.java`): afferent coupling `Ca` is the number of packages
that depend on a package, efferent coupling `Ce` the number it depends on, and instability
`I = Ce / (Ca + Ce)` (0 when both are 0): 0 is maximally stable (many dependants, no
dependencies), 1 maximally unstable. The stable-dependencies principle says a package should
depend only on packages at least as stable as itself; an edge to a less stable package
(dependency-cruiser's `moreUnstable` rule) is where a change will ripple upwards.

Martin's abstractness and distance from the main sequence are left out: they count abstract
classes, which a Python import graph does not see.
"""

from collections.abc import Mapping, Set
from dataclasses import dataclass

from .closure import reachable_counts


@dataclass(frozen=True, slots=True)
class LakosMetrics:
    """Cumulative coupling metrics over one graph.

    `cumulative` (CCD) sums, over every node, the number of nodes it reaches transitively
    including itself (`DependsOn`). `average` (ACD) is `CCD / n`, normalized by the same
    `CCD` of a balanced binary tree with `n` nodes (NCCD), and `relative_average` (RACD) is
    `ACD / n`. ArchUnit's `LakosMetrics.java` carries the definitions and its test file the
    worked examples used as this module's oracle; pub.dev/packages/lakos states them
    independently.
    """

    cumulative: int
    average: float
    relative_average: float
    normalized: float


def lakos_metrics(graph: Mapping[str, Set[str]]) -> LakosMetrics:
    """CCD, ACD, RACD and NCCD of the nodes of `graph`; every node counts once.

    An empty graph has no component dependency; all four values are 0.
    """
    nodes = set(graph)
    for targets in graph.values():
        nodes.update(targets)
    count = len(nodes)
    if not count:
        return LakosMetrics(0, 0.0, 0.0, 0.0)
    reached = reachable_counts(graph)
    cumulative = sum(reached[node] + 1 for node in nodes)  # +1: a component depends on itself
    average = cumulative / count
    tree = balanced_tree_cumulative(count)
    return LakosMetrics(cumulative, average, average / count, cumulative / tree)


def balanced_tree_cumulative(size: int) -> int:
    """CCD of a balanced binary tree with `size` nodes, the NCCD denominator.

    The tree is filled level by level, so a node on level `L` (0-based) reaches the
    `L + 1` components on its root path including itself. This is ArchUnit's
    `calculateCumulativeComponentDependencyOfBinaryTree` (LakosMetrics.java).
    """
    total = 0
    level = 1
    capacity = 1
    for node in range(1, size + 1):
        if node > capacity:
            level += 1
            capacity += 2 ** (level - 1)
        total += level
    return total


@dataclass(frozen=True, slots=True, order=True)
class PackageCoupling:
    package: str
    afferent: int
    efferent: int
    instability: float


def package_coupling(graph: Mapping[str, Set[str]]) -> dict[str, PackageCoupling]:
    """Ca, Ce and I of every node of a package graph (self-edges ignored)."""
    afferent = dict.fromkeys(graph, 0)
    for source, targets in graph.items():
        for target in targets:
            if target != source:
                afferent[target] = afferent.get(target, 0) + 1
    result = {}
    for node in afferent:
        efferent = sum(1 for target in graph.get(node, ()) if target != node)
        total = afferent[node] + efferent
        result[node] = PackageCoupling(node, afferent[node], efferent,
                                       efferent / total if total else 0.0)
    return result


def unstable_dependencies(graph: Mapping[str, Set[str]],
                          coupling: Mapping[str, PackageCoupling]) -> list[tuple[str, str]]:
    """Edges from a package to a strictly less stable one, sorted."""
    return sorted((source, target) for source, targets in graph.items() for target in targets
                  if target != source
                  and coupling[target].instability > coupling[source].instability)

"""Clustering proposals from the import graph or from git co-change, advisory only.

A proposal groups leaf modules (packages are containers, not members). `graph` uses the
enforced import edges; `cochange` uses file pairs that commits changed together. Both are
clustered by Louvain modularity, while TurboMQ is only the reported quality of the result
(a merge-only TurboMQ search collapses every connected graph into one cluster). `agreement` is
the adjusted Rand index against today's package assignment, the hand tree the proposal is
measured against; it is evidence about the proposal, never a quality gate.
"""

from dataclasses import dataclass
from pathlib import Path

from ..adapters.git.cochange import cochange_pairs
from ..core.ids import bucket, relative_to
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.clustering.agreement import adjusted_rand_index
from ..kernels.clustering.louvain import louvain
from ..kernels.clustering.mq import modularization_quality


@dataclass(frozen=True, slots=True)
class ClusterReport:
    source: str
    modules: int
    clusters: tuple[tuple[str, ...], ...]
    quality: float
    current_packages: int
    agreement: float


def cluster(project: Path, graph: ReferenceGraph, policy: CheckPolicy, source: str = "graph",
            limit: int = 200) -> ClusterReport:
    """Cluster the project's leaf modules; `source` is `graph` or `cochange`."""
    leaves = _leaves(graph, policy)
    if source == "graph":
        adjacency = _import_adjacency(graph, policy, leaves)
    elif source == "cochange":
        adjacency = _cochange_adjacency(project, graph, policy, leaves, limit)
    else:
        raise ValueError(f"unknown clustering source {source!r}")
    clusters = louvain(adjacency)
    current = _current_labels(leaves, policy)
    proposed = {name: index for index, group in enumerate(clusters) for name in group}

    def short(name: str) -> str:
        return relative_to(name, policy.root_package) or policy.root_package

    return ClusterReport(source=source, modules=len(leaves),
                         clusters=tuple(tuple(short(name) for name in group)
                                        for group in clusters),
                         quality=modularization_quality(adjacency, proposed),
                         current_packages=len(set(current.values())),
                         agreement=adjusted_rand_index(current, proposed))


def _leaves(graph: ReferenceGraph, policy: CheckPolicy) -> dict[str, str]:
    """Leaf module -> its project-relative path, the key git paths use."""
    return {name: facts.path for name, facts in graph.modules.items()
            if not facts.is_package and name != policy.root_package}


def _import_adjacency(graph: ReferenceGraph, policy: CheckPolicy,
                      leaves: dict[str, str]) -> dict[str, dict[str, float]]:
    adjacency: dict[str, dict[str, float]] = {name: {} for name in leaves}
    for name, targets in graph.adjacency(policy.enforce).items():
        if name not in leaves:
            continue
        for target in targets:
            if target in leaves:
                adjacency[name][target] = adjacency[name].get(target, 0.0) + 1.0
    return adjacency


def _cochange_adjacency(project: Path, graph: ReferenceGraph, policy: CheckPolicy,
                        leaves: dict[str, str], limit: int) -> dict[str, dict[str, float]]:
    by_path = {facts.path: name for name, facts in graph.modules.items() if name in leaves}
    adjacency: dict[str, dict[str, float]] = {name: {} for name in leaves}
    for (first, second), count in cochange_pairs(project, limit).items():
        source, target = by_path.get(first), by_path.get(second)
        if source is None or target is None:
            continue
        adjacency[source][target] = adjacency[source].get(target, 0.0) + count
        adjacency[target][source] = adjacency[target].get(source, 0.0) + count
    return adjacency


def _current_labels(leaves: dict[str, str], policy: CheckPolicy) -> dict[str, int]:
    depth = policy.root_package.count(".") + 1 + policy.package_depth
    packages: dict[str, int] = {}
    labels: dict[str, int] = {}
    for name in leaves:
        package = relative_to(bucket(name, depth), policy.root_package) or "<root>"
        labels[name] = packages.setdefault(package, len(packages))
    return labels

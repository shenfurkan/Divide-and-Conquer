"""Use case: architecture metrics of a project, each named with the graph scope it uses.

Three scopes, because a cycle hidden in function bodies or package initialisers is still a
cycle (docs/PRACTICES.md §1):

- `eager`: imports that run when a module is imported;
- `eager+init`: eager plus the package initialisers Python runs on the way to each import;
- `runtime+init`: eager, function-local (lazy) imports and package initialisers.

Type-only imports never run and are excluded from every scope.
"""

from collections import Counter
from dataclasses import dataclass
from statistics import median

from ..core.ids import bucket, relative_to
from ..core.model.edge import EdgeKind
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.graphalgo.layering import levels
from ..kernels.graphalgo.metrics import (
    LakosMetrics,
    PackageCoupling,
    lakos_metrics,
    package_coupling,
    unstable_dependencies,
)
from ..kernels.graphalgo.propagation import propagation_cost
from ..kernels.graphalgo.scc import cyclic_components
from ..kernels.graphalgo.views import with_package_initialisers
from ..kernels.placement.ranks import RankTable, layer_label

INSPECT_LINES = 400
FAIL_LINES = 600


@dataclass(frozen=True)
class ScopeMetrics:
    scope: str
    edges: int
    module_cycles: tuple[tuple[str, ...], ...]
    package_cycles: tuple[tuple[str, ...], ...]
    propagation_cost: float


@dataclass(frozen=True)
class Stats:
    modules: int
    packages: int
    edges_by_kind: dict[str, int]
    scopes: tuple[ScopeMetrics, ...]
    lines_by_layer: dict[str, dict[str, int]]
    oversized: tuple[tuple[str, int], ...]
    unregistered: int
    coupling: tuple[PackageCoupling, ...] = ()
    """Martin's Ca, Ce and instability per package, on the runtime+init package graph."""
    unstable_dependencies: tuple[tuple[str, str], ...] = ()
    """Package edges to a less stable package (stable-dependencies principle)."""
    levels: tuple[tuple[str, int], ...] = ()
    """Longest-path level of every package on the runtime+init package graph."""
    lakos: LakosMetrics | None = None
    """Lakos CCD/ACD/RACD/NCCD on the same package graph."""


def compute_stats(graph: ReferenceGraph, policy: CheckPolicy) -> Stats:
    root = policy.root_package
    packages = [name for name, facts in graph.modules.items() if facts.is_package]
    scopes = (
        ("eager", _graph(graph, {EdgeKind.EAGER})),
        ("eager+init", with_package_initialisers(_graph(graph, {EdgeKind.EAGER}), packages)),
        ("runtime+init", with_package_initialisers(
            _graph(graph, {EdgeKind.EAGER, EdgeKind.LAZY}), packages)),
    )
    depth = root.count(".") + 1 + policy.package_depth

    def short(name: str) -> str:
        return relative_to(name, root) or root

    scope_metrics = []
    buckets: dict[str, set[str]] = {}
    for scope, adjacency in scopes:
        buckets = {bucket(node, depth): set() for node in adjacency}
        for source, targets in adjacency.items():
            for target in targets:
                if bucket(source, depth) != bucket(target, depth):
                    buckets[bucket(source, depth)].add(bucket(target, depth))
        scope_metrics.append(ScopeMetrics(
            scope=scope,
            edges=sum(len(targets) for targets in adjacency.values()),
            module_cycles=tuple(tuple(short(n) for n in c) for c in cyclic_components(adjacency)),
            package_cycles=tuple(tuple(short(n) for n in c) for c in cyclic_components(buckets)),
            propagation_cost=propagation_cost(adjacency)))

    ranks = RankTable.from_spec(root, policy.layers)
    exempt = frozenset(f"{root}.{name}" if name else root for name in policy.exempt)
    by_layer: dict[str, list[int]] = {}
    for name, facts in graph.modules.items():
        by_layer.setdefault(layer_label(ranks, name, exempt), []).append(facts.lines)
    lines_by_layer = {label: _distribution(values) for label, values in sorted(by_layer.items())}
    oversized = tuple(sorted(((short(name), facts.lines) for name, facts in graph.modules.items()
                              if facts.lines > INSPECT_LINES), key=lambda item: -item[1]))
    # The last scope is runtime+init: the dependencies that run, which is what coupling means.
    coupling = package_coupling(buckets)
    return Stats(
        coupling=tuple(PackageCoupling(short(c.package), c.afferent, c.efferent, c.instability)
                       for c in sorted(coupling.values())),
        unstable_dependencies=tuple((short(source), short(target)) for source, target
                                    in unstable_dependencies(buckets, coupling)),
        levels=tuple(sorted((short(name), level) for name, level in levels(buckets).items())),
        lakos=lakos_metrics(buckets),
        modules=len(graph.modules), packages=len(packages),
        edges_by_kind=dict(sorted(Counter(edge.kind.value for edge in graph.edges).items())),
        scopes=tuple(scope_metrics), lines_by_layer=lines_by_layer, oversized=oversized,
        unregistered=sum(1 for name in graph.modules
                         if name not in exempt and ranks.owner_of(name) is None))


def _graph(graph: ReferenceGraph, kinds: set[EdgeKind]) -> dict[str, set[str]]:
    return {name: set(targets) for name, targets in graph.adjacency(kinds).items()}


def _distribution(values: list[int]) -> dict[str, int]:
    ordered = sorted(values)
    return {"modules": len(ordered), "median": int(median(ordered)),
            "p90": ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))],
            "max": ordered[-1]}

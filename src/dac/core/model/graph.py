"""The immutable reference graph produced by a scan."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from ..ids import bucket
from ..location import SourceSpan
from .edge import Edge, EdgeKind
from .module import ModuleFacts


@dataclass(frozen=True, slots=True, order=True)
class ImportTarget:
    """An import audited before resolution can discard its written target."""

    source: str
    target: str
    span: SourceSpan


@dataclass(frozen=True)
class ReferenceGraph:
    """Modules and the edges between them.

    Every edge endpoint must be a known module; self-edges are not stored. The graph never
    changes after construction, so every metric computed from it refers to one scan.
    """

    modules: Mapping[str, ModuleFacts]
    edges: tuple[Edge, ...]
    external_imports: tuple[ImportTarget, ...] = ()
    unresolved_imports: tuple[ImportTarget, ...] = ()
    retired_paths: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        for edge in self.edges:
            if edge.source not in self.modules or edge.target not in self.modules:
                raise ValueError(f"edge endpoint outside the graph: {edge.source} -> {edge.target}")
            if edge.source == edge.target:
                raise ValueError(f"self-edge is not stored: {edge.source}")

    def selected(self, kinds: Iterable[EdgeKind]) -> tuple[Edge, ...]:
        """Edges of the given kinds, in scan order."""
        wanted = frozenset(kinds)
        return tuple(edge for edge in self.edges if edge.kind in wanted)

    def adjacency(self, kinds: Iterable[EdgeKind],
                  exclude: frozenset[str] = frozenset()) -> dict[str, set[str]]:
        """Module -> imported modules for the given edge kinds; every module is a key."""
        result: dict[str, set[str]] = {name: set() for name in self.modules if name not in exclude}
        for edge in self.selected(kinds):
            if edge.source in exclude or edge.target in exclude:
                continue
            result[edge.source].add(edge.target)
        return result

    def collapsed(self, depth: int, kinds: Iterable[EdgeKind],
                  exclude: frozenset[str] = frozenset()) -> dict[str, set[str]]:
        """Package-level graph: modules merged into their first `depth` dotted parts.

        Edges inside one bucket disappear; this is the graph whose cycles are package cycles.
        """
        result: dict[str, set[str]] = {}
        for name in self.modules:
            if name not in exclude:
                result.setdefault(bucket(name, depth), set())
        for edge in self.selected(kinds):
            if edge.source in exclude or edge.target in exclude:
                continue
            source, target = bucket(edge.source, depth), bucket(edge.target, depth)
            if source != target:
                result[source].add(target)
        return result

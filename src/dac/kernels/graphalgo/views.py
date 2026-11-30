"""Derived graph views.

Importing `pkg.sub.mod` executes `pkg/__init__.py` and `pkg/sub/__init__.py` first (Irving et
al. 2021, §14.1), so a module that imports `pkg.sub.mod` also depends on those package
initialisers. Measuring only the module edge hides barrel cycles; this view adds them.
"""

from collections.abc import Iterable, Mapping

from ...core.model.edge import Edge, EdgeKind


def with_package_initialisers(graph: Mapping[str, Iterable[str]],
                              packages: Iterable[str]) -> dict[str, set[str]]:
    """Add an edge to every package initialiser on the path to each imported module.

    `packages` are the module names that are packages (have an `__init__.py`). The importing
    module's own ancestors are not added: they are already running when it imports anything.
    """
    package_set = set(packages)
    result: dict[str, set[str]] = {node: set(targets) for node, targets in graph.items()}
    for source, targets in graph.items():
        for target in list(targets):
            parts = target.split(".")
            for end in range(1, len(parts)):
                ancestor = ".".join(parts[:end])
                own_ancestor = source == ancestor or source.startswith(ancestor + ".")
                if ancestor in package_set and not own_ancestor:
                    result[source].add(ancestor)
                    result.setdefault(ancestor, set())
    return result


def initialiser_edges(edges: Iterable[Edge], packages: Iterable[str], *,
                      include_own: bool = False) -> tuple[Edge, ...]:
    """The package-initialiser edges `with_package_initialisers` adds, with their import span.

    An initialiser edge executes eagerly, but it keeps the kind of the import that causes it, so
    `enforce` filtering downstream sees the same kinds the import itself has.
    The architecture gate can include own package initialisers to catch eager barrels.
    """
    package_set = set(packages)
    seen = {(edge.source, edge.target, edge.kind, edge.public_api) for edge in edges}
    additions: list[Edge] = []
    for edge in edges:
        if edge.kind not in (EdgeKind.EAGER, EdgeKind.LAZY):
            continue
        parts = edge.target.split(".")
        for end in range(1, len(parts)):
            ancestor = ".".join(parts[:end])
            key = (edge.source, ancestor, edge.kind, edge.public_api)
            if (ancestor in package_set and ancestor != edge.source
                    and (include_own or not edge.source.startswith(ancestor + "."))
                    and key not in seen):
                seen.add(key)
                additions.append(Edge(edge.source, ancestor, edge.kind, edge.span,
                                      edge.public_api))
    return tuple(additions)

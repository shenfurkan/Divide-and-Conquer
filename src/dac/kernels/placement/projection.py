"""Project a reference graph through a rename map: the graph the tree would have after a move.

Every import is assumed to follow its target, which is what a correct move does. Edge spans and
module paths keep their current locations, so a violation in the projected tree points at the
file and line to edit today. Packages that the move creates get facts with `lines = 0` and the
path their `__init__.py` will have.
"""

from collections.abc import Callable
from dataclasses import replace

from ...core.model.graph import ReferenceGraph
from ...core.model.module import ModuleFacts


def project_graph(graph: ReferenceGraph, rename: Callable[[str], str],
                  planned_path: Callable[[str], str], root: str) -> ReferenceGraph:
    """The graph after renaming every module with `rename` (absolute names in and out).

    `rename` must be injective on the graph's modules (check collisions first); `planned_path`
    gives the project-relative `__init__.py` path of a package the move creates.
    """
    modules: dict[str, ModuleFacts] = {}
    for name, facts in graph.modules.items():
        new = rename(name)
        if new in modules:
            raise ValueError(f"rename is not injective: two modules become {new}")
        modules[new] = replace(facts, name=new)
    for name in list(modules):
        parts = name.split(".")
        for size in range(len(parts) - 1, root.count("."), -1):
            parent = ".".join(parts[:size])
            if parent not in modules:
                modules[parent] = ModuleFacts(parent, planned_path(parent), True, 0)
    edges = []
    for edge in graph.edges:
        source, target = rename(edge.source), rename(edge.target)
        if source != target:
            edges.append(replace(edge, source=source, target=target))
    return replace(graph, modules=modules, edges=tuple(edges),
                   external_imports=tuple(replace(ref, source=rename(ref.source))
                                          for ref in graph.external_imports),
                   unresolved_imports=tuple(replace(ref, source=rename(ref.source))
                                            for ref in graph.unresolved_imports))

"""Package dependency graphs as DOT and Mermaid text.

Both renderings share one package view: modules are collapsed into package buckets on the
enforced edge kinds, the buckets are grouped into strongly connected components, and those
components are ordered dependencies first.
"""

from dataclasses import dataclass

from ...core.ids import relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.policy import CheckPolicy
from ...kernels.graphalgo.scc import strongly_connected_components


@dataclass(frozen=True)
class PackageView:
    """The package graph in report order, one adjacent block per SCC.

    `blocks` holds absolute bucket names, each block sorted by the SCC kernel. `edges` are
    `(dependent, dependency)` pairs, deduplicated and sorted.
    """

    blocks: tuple[tuple[str, ...], ...]
    edges: tuple[tuple[str, str], ...]

    @property
    def packages(self) -> tuple[str, ...]:
        """Every package bucket, block by block, in report order."""
        return tuple(name for block in self.blocks for name in block)


def package_label(name: str, root: str) -> str:
    """Root-relative label; the root bucket keeps its own short name."""
    return relative_to(name, root) or root


def package_view(graph: ReferenceGraph, policy: CheckPolicy) -> PackageView:
    """The package graph under `policy`, in dependency-first block order."""
    root = policy.root_package
    depth = root.count(".") + 1 + policy.package_depth
    exempt = frozenset(f"{root}.{name}" if name else root for name in policy.exempt)
    adjacency = graph.collapsed(depth, policy.enforce, exclude=exempt)
    components = sorted(strongly_connected_components(adjacency), key=lambda c: c[0])
    component_of = {name: index for index, component in enumerate(components)
                    for name in component}
    successors: list[set[int]] = [set() for _ in components]
    for source, targets in adjacency.items():
        for target in targets:
            if component_of[source] != component_of[target]:
                successors[component_of[source]].add(component_of[target])
    # Post-order over the condensation puts dependencies before their dependents, so a clean
    # layering reads as a lower-triangular matrix. Components are visited by smallest member
    # to keep that order independent of module and edge insertion order.
    order: list[int] = []
    seen = [False] * len(components)
    for start in range(len(components)):
        if seen[start]:
            continue
        seen[start] = True
        stack = [(start, iter(sorted(successors[start])))]
        while stack:
            index, children = stack[-1]
            child = next(children, None)
            if child is None:
                order.append(index)
                stack.pop()
            elif not seen[child]:
                seen[child] = True
                stack.append((child, iter(sorted(successors[child]))))
    return PackageView(blocks=tuple(tuple(components[index]) for index in order),
                       edges=tuple(sorted((source, target) for source, targets
                                          in adjacency.items() for target in targets)))


def render_dot(graph: ReferenceGraph, policy: CheckPolicy) -> str:
    """A Graphviz `digraph packages` of the package view."""
    view = package_view(graph, policy)
    ids = {name: f"p{index}" for index, name in enumerate(view.packages)}
    lines = ["digraph packages {", "  rankdir=LR;"]
    lines.extend(f"  {ids[name]} [label={_dot_quote(package_label(name, policy.root_package))}];"
                 for name in view.packages)
    lines.extend(f"  {ids[source]} -> {ids[target]};" for source, target in view.edges)
    lines.append("}")
    return "\n".join(lines)


def render_mermaid(graph: ReferenceGraph, policy: CheckPolicy) -> str:
    """A Mermaid `flowchart LR` of the package view."""
    view = package_view(graph, policy)
    ids = {name: f"p{index}" for index, name in enumerate(view.packages)}
    lines = ["flowchart LR"]
    lines.extend(f'  {ids[name]}["{_mermaid_text(package_label(name, policy.root_package))}"]'
                 for name in view.packages)
    lines.extend(f"  {ids[source]} --> {ids[target]}" for source, target in view.edges)
    return "\n".join(lines)


def _dot_quote(text: str) -> str:
    """A double-quoted DOT string; backslashes, quotes and newlines cannot end it early."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _mermaid_text(text: str) -> str:
    """A Mermaid label; entity codes keep a quote or newline from breaking the node."""
    return text.replace('"', "#quot;").replace("\n", " ")

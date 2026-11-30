"""Strongly connected components (Tarjan 1972), iterative so deep graphs cannot overflow.

Results are deterministic: nodes and successors are visited in sorted order, each component is
sorted and the list of components is sorted.
"""

from collections.abc import Iterable, Mapping


def strongly_connected_components(graph: Mapping[str, Iterable[str]]) -> list[list[str]]:
    """Every SCC of `graph`; nodes that appear only as targets are included."""
    nodes: set[str] = set(graph)
    for targets in graph.values():
        nodes.update(targets)
    successors = {node: sorted(set(graph.get(node, ()))) for node in nodes}

    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    components: list[list[str]] = []
    counter = 0

    for root in sorted(nodes):
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work = [(root, 0)]
        while work:
            node, position = work[-1]
            children = successors[node]
            if position < len(children):
                work[-1] = (node, position + 1)
                child = children[position]
                if child not in index:
                    index[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, 0))
                elif child in on_stack:
                    low[node] = min(low[node], index[child])
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                components.append(sorted(component))
    return sorted(components)


def cyclic_components(graph: Mapping[str, Iterable[str]]) -> list[list[str]]:
    """Only the SCCs that contain a cycle: two or more nodes, or one node with a self-loop."""
    return [component for component in strongly_connected_components(graph)
            if len(component) > 1 or component[0] in set(graph.get(component[0], ()))]

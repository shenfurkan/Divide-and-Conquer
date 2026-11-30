"""Reachability: which nodes each node can reach through one or more edges.

Computed on the condensation DAG with Python integers as bitsets, so the whole closure of a
graph with a few thousand modules costs one pass over the components in reverse topological
order instead of one search per node.
"""

from collections.abc import Iterable, Mapping

from .scc import strongly_connected_components


def reachable_counts(graph: Mapping[str, Iterable[str]]) -> dict[str, int]:
    """For every node, the number of *other* nodes reachable from it (the diagonal excluded).

    A node inside a cycle reaches every other member of its cycle; a self-loop adds nothing,
    because a node never counts itself.
    """
    components = strongly_connected_components(graph)
    component_of = {node: index for index, component in enumerate(components)
                    for node in component}
    bit = {node: 1 << position for position, node in
           enumerate(node for component in components for node in component)}
    members = [sum(bit[node] for node in component) for component in components]

    successors: list[set[int]] = [set() for _ in components]
    for source, targets in graph.items():
        for target in targets:
            if component_of[source] != component_of[target]:
                successors[component_of[source]].add(component_of[target])

    # Post-order over the condensation DAG: a component's closure is final once every
    # successor's closure is.
    reach = [0] * len(components)
    done = [False] * len(components)
    for start in range(len(components)):
        if done[start]:
            continue
        stack = [(start, iter(sorted(successors[start])))]
        while stack:
            index, children = stack[-1]
            child = next((c for c in children if not done[c]), None)
            if child is not None:
                stack.append((child, iter(sorted(successors[child]))))
                continue
            stack.pop()
            total = 0
            for successor in successors[index]:
                total |= members[successor] | reach[successor]
            reach[index] = total
            done[index] = True

    counts: dict[str, int] = {}
    for component_index, component in enumerate(components):
        own = members[component_index] if len(component) > 1 else 0
        everything = reach[component_index] | own
        for node in component:
            counts[node] = (everything & ~bit[node]).bit_count()
    return counts

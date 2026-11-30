"""Longest-path levelization of a dependency graph (Structure101 LSM; NDepend `Level`).

A component that depends on nothing is level 0, and a component that depends on others is one
level above the highest level it depends on (NDepend states the same rule, with third-party
targets counted as level 1; `dac` levelizes the project-internal graph, so a component with only
third-party imports is level 0 here). Structure101 states the property the numbers encode: as far
as possible, items in one row do not depend on each other and the lowest row depends on nothing
in the current scope.

A dependency cycle has no strict levelization, and NDepend returns null for a cycle and for its
users. Following Structure101's tangles and Variance Authority's levelization, every member of
one strongly connected component shares the level of that component, and the component's
successors are the components it depends on. Levels are therefore computed on the condensation
DAG, which is always acyclic; same-row independence holds between components, not among the
members of one cycle.
"""

from collections.abc import Iterable, Mapping

from .scc import strongly_connected_components


def levels(graph: Mapping[str, Iterable[str]]) -> dict[str, int]:
    """The level of every node (including nodes that appear only as targets).

    Level 0 means no outgoing edge to another component; a self-loop is not a dependency on a
    different component and therefore does not raise the level.
    """
    components = strongly_connected_components(graph)
    component_of = {node: index for index, component in enumerate(components)
                    for node in component}
    successors: list[set[int]] = [set() for _ in components]
    for source, targets in graph.items():
        for target in targets:
            source_index, target_index = component_of[source], component_of[target]
            if source_index != target_index:
                successors[source_index].add(target_index)

    # The condensation is acyclic, so a post-order pass sees every successor before its parent.
    height = [-1] * len(components)
    for start in range(len(components)):
        if height[start] >= 0:
            continue
        stack = [(start, iter(sorted(successors[start])))]
        while stack:
            index, children = stack[-1]
            pending = next((child for child in children if height[child] < 0), None)
            if pending is not None:
                stack.append((pending, iter(sorted(successors[pending]))))
                continue
            stack.pop()
            height[index] = 1 + max((height[child] for child in successors[index]), default=-1)
    return {node: height[component_of[node]] for node in component_of}

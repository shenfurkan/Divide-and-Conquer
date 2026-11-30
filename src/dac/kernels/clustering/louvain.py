"""Louvain community detection on the undirected projection of a weighted graph.

Blondel et al. (2008), arXiv:0803.0476, §2: modularity is
`Q = 1/(2m) * sum_ij [A_ij - k_i*k_j/(2m)] * delta(c_i, c_j)` (eq. 1), and the heuristic repeats
two phases: move each node into the neighbouring community with the largest positive gain (eq. 2),
then aggregate each community into one weighted node, keeping internal edges as self-loops.
Node order is sorted and ties keep the smallest community label, so a run is reproducible.

The import graph is directed; community detection uses the undirected projection with both
directions summed, the standard treatment for a dependency matrix. A mutual import therefore
weighs twice.
"""

from collections.abc import Mapping


def louvain(adjacency: Mapping[str, Mapping[str, float]]) -> tuple[tuple[str, ...], ...]:
    """Communities of the undirected projection, each sorted; clusters ordered by first member."""
    nodes = sorted(set(adjacency)
                   | {target for targets in adjacency.values() for target in targets})
    if not nodes:
        return ()
    edges: dict[str, dict[str, float]] = {node: {} for node in nodes}
    for source, targets in adjacency.items():
        for target, weight in targets.items():
            if source == target or weight <= 0:
                continue
            edges[source][target] = edges[source].get(target, 0.0) + weight
            edges[target][source] = edges[target].get(source, 0.0) + weight
    loops = dict.fromkeys(nodes, 0.0)
    members = {node: (node,) for node in nodes}
    while True:
        community = _move(nodes, edges, loops)
        groups: dict[str, list[str]] = {}
        for node in nodes:
            groups.setdefault(community[node], []).extend(members[node])
        if len(groups) == len(nodes):
            return tuple(sorted(tuple(sorted(group)) for group in groups.values()))
        nodes, edges, loops = _aggregate(nodes, edges, loops, community)
        members = {node: tuple(sorted(groups[node])) for node in nodes}


def _move(nodes: list[str], edges: dict[str, dict[str, float]],
          loops: dict[str, float]) -> dict[str, str]:
    """One local-moving phase; communities are labelled by their smallest member."""
    degree = {node: sum(edges[node].values()) + 2 * loops[node] for node in nodes}
    twice_mass = sum(degree.values())
    if twice_mass <= 0:
        return {node: node for node in nodes}
    community = {node: node for node in nodes}
    totals = dict(degree)
    while True:
        changed = False
        for node in nodes:
            own = community[node]
            weight = degree[node]
            links: dict[str, float] = {}
            for neighbour, edge in edges[node].items():
                label = community[neighbour]
                links[label] = links.get(label, 0.0) + edge
            totals[own] -= weight
            # Gain of joining C is k_i,in - total(C) * k_i / 2m; the self term is constant.
            best, best_gain = own, 0.0
            for label in sorted(links):
                gain = links[label] - totals[label] * weight / twice_mass
                if gain > best_gain + 1e-12:
                    best, best_gain = label, gain
            community[node] = best
            totals[best] += weight
            changed = changed or best != own
        if not changed:
            break
    groups: dict[str, list[str]] = {}
    for node in nodes:
        groups.setdefault(community[node], []).append(node)
    return {node: min(groups[community[node]]) for node in nodes}


def _aggregate(nodes: list[str], edges: dict[str, dict[str, float]], loops: dict[str, float],
               community: dict[str, str]
               ) -> tuple[list[str], dict[str, dict[str, float]], dict[str, float]]:
    """Replace each community by one node, keeping edge weights and internal edges as loops."""
    groups: dict[str, list[str]] = {}
    for node in nodes:
        groups.setdefault(community[node], []).append(node)
    new_nodes = sorted(groups, key=lambda label: min(groups[label]))
    new_edges: dict[str, dict[str, float]] = {node: {} for node in new_nodes}
    new_loops = dict.fromkeys(new_nodes, 0.0)
    for node in nodes:
        source = community[node]
        new_loops[source] += loops[node]
        for target, weight in edges[node].items():
            if community[target] == source:
                new_loops[source] += weight / 2
            else:
                destination = community[target]
                new_edges[source][destination] = new_edges[source].get(destination, 0.0) + weight
    return new_nodes, new_edges, new_loops

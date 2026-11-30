"""Which edges to cut so a cyclic graph becomes acyclic: a small weighted feedback arc set.

The minimum feedback arc set is NP-hard. This uses the greedy ordering of Eades, Lin & Smyth
(1993, "A fast and effective heuristic for the feedback arc set problem", Information
Processing Letters 47(6), 319-323), generalised to edge weights as in Simpson et al. (2016,
PVLDB 10(3), Algorithm 1): sinks go to the end, sources to the front, otherwise the vertex with
the largest out-weight minus in-weight goes to the front; edges pointing backwards in the final
order are the cut. A last pass puts back every cut edge that no longer closes a cycle, so the
result is minimal (no edge can be dropped from it), though not always minimum.

The weight of an edge is the number of import statements behind it, so the cut prefers the
direction with fewer imports to change.
"""

from collections.abc import Mapping


def feedback_arcs(weights: Mapping[tuple[str, str], int]) -> list[tuple[str, str]]:
    """Edges whose removal leaves `weights`' graph acyclic, sorted; self-loops are ignored."""
    edges = {edge: weight for edge, weight in weights.items() if edge[0] != edge[1]}
    out: dict[str, dict[str, int]] = {}
    into: dict[str, dict[str, int]] = {}
    for (source, target), weight in edges.items():
        out.setdefault(source, {})[target] = weight
        into.setdefault(target, {})[source] = weight
        out.setdefault(target, {})
        into.setdefault(source, {})
    order = _greedy_order(out, into)
    position = {node: index for index, node in enumerate(order)}
    cut = {edge for edge in edges if position[edge[0]] > position[edge[1]]}
    # Put back cut edges, heaviest first, whenever they no longer close a cycle.
    kept = {edge for edge in edges if edge not in cut}
    for edge in sorted(cut, key=lambda item: (-edges[item], item)):
        if not _reaches(kept, edge[1], edge[0]):
            kept.add(edge)
            cut.discard(edge)
    return sorted(cut)


def _greedy_order(out: dict[str, dict[str, int]], into: dict[str, dict[str, int]]) -> list[str]:
    out = {node: dict(targets) for node, targets in out.items()}
    into = {node: dict(sources) for node, sources in into.items()}
    front: list[str] = []
    back: list[str] = []
    remaining = set(out)

    def remove(node: str) -> None:
        remaining.discard(node)
        for target in out.pop(node):
            into[target].pop(node, None)
        for source in into.pop(node):
            out[source].pop(node, None)

    while remaining:
        progress = True
        while progress:
            progress = False
            for node in sorted(remaining):
                if node in remaining and not out[node]:
                    back.append(node)
                    remove(node)
                    progress = True
            for node in sorted(remaining):
                if node in remaining and not into[node]:
                    front.append(node)
                    remove(node)
                    progress = True
        if remaining:
            best = max(sorted(remaining),
                       key=lambda node: sum(out[node].values()) - sum(into[node].values()))
            front.append(best)
            remove(best)
    return front + back[::-1]


def _reaches(edges: set[tuple[str, str]], start: str, goal: str) -> bool:
    adjacency: dict[str, list[str]] = {}
    for source, target in edges:
        adjacency.setdefault(source, []).append(target)
    stack, seen = [start], {start}
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        for nxt in adjacency.get(node, ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False

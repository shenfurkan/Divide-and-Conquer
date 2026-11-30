"""Reachability and propagation cost, checked against breadth-first search on random graphs."""

import random

from dac.kernels.graphalgo.closure import reachable_counts
from dac.kernels.graphalgo.propagation import propagation_cost
from dac.kernels.graphalgo.views import with_package_initialisers


def brute_force(graph):
    """Independent oracle: one breadth-first search per node."""
    nodes = set(graph) | {t for targets in graph.values() for t in targets}
    counts = {}
    for start in nodes:
        seen, frontier = set(), list(graph.get(start, ()))
        while frontier:
            node = frontier.pop()
            if node not in seen:
                seen.add(node)
                frontier.extend(graph.get(node, ()))
        counts[start] = len(seen - {start})
    return counts


def test_chain_cycle_and_self_loop():
    assert reachable_counts({"a": ["b"], "b": ["c"], "c": []}) == {"a": 2, "b": 1, "c": 0}
    assert reachable_counts({"a": ["b"], "b": ["a"]}) == {"a": 1, "b": 1}
    assert reachable_counts({"x": ["x"]}) == {"x": 0}


def test_matches_breadth_first_search_on_random_graphs():
    generator = random.Random(20261126)
    for _ in range(200):
        size = generator.randint(1, 25)
        nodes = [f"n{i}" for i in range(size)]
        graph = {node: [generator.choice(nodes) for _ in range(generator.randint(0, 4))]
                 for node in nodes}
        assert reachable_counts(graph) == brute_force(graph), graph


def test_propagation_cost_of_known_graphs():
    assert propagation_cost({}) == 0.0
    assert propagation_cost({"a": ["b"], "b": ["c"], "c": []}) == 3 / 9
    assert propagation_cost({"a": ["b"], "b": ["a"]}) == 2 / 4


def test_package_initialisers_are_added_except_own_ancestors():
    graph = {"p.a.x": {"p.b.y"}, "p.b.y": set()}
    view = with_package_initialisers(graph, packages={"p", "p.a", "p.b"})
    # p is p.a.x's own ancestor (already running); p.b runs on the way to p.b.y.
    assert view["p.a.x"] == {"p.b.y", "p.b"}

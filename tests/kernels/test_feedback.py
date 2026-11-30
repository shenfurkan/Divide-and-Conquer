"""Feedback arc set: the cut leaves the graph acyclic, no cut edge is redundant, and the cut
prefers the direction with fewer imports."""

import random

from dac.kernels.graphalgo.feedback import feedback_arcs
from dac.kernels.graphalgo.scc import cyclic_components


def acyclic(edges):
    adjacency = {}
    for source, target in edges:
        adjacency.setdefault(source, set()).add(target)
        adjacency.setdefault(target, set())
    return not cyclic_components(adjacency)


def test_two_cycle_cuts_the_lighter_direction():
    # a imports b in 5 places, b imports a once: changing the one import is the cheap fix.
    assert feedback_arcs({("a", "b"): 5, ("b", "a"): 1}) == [("b", "a")]


def test_one_edge_shared_by_two_cycles_is_enough():
    # Cycles a->b->c->a and a->b->d->a share a->b; cutting it alone breaks both.
    weights = {("a", "b"): 1, ("b", "c"): 1, ("c", "a"): 1, ("b", "d"): 1, ("d", "a"): 1}
    assert feedback_arcs(weights) == [("a", "b")]


def test_acyclic_graph_and_self_loops_need_no_cut():
    assert feedback_arcs({("a", "b"): 1, ("b", "c"): 1, ("c", "c"): 4}) == []


def test_random_graphs_become_acyclic_and_the_cut_is_minimal():
    rng = random.Random(7)
    for _ in range(200):
        nodes = [f"n{i}" for i in range(rng.randint(2, 9))]
        weights = {(s, t): rng.randint(1, 4) for s in nodes for t in nodes
                   if s != t and rng.random() < 0.3}
        cut = set(feedback_arcs(weights))
        kept = set(weights) - cut
        assert acyclic(kept), (weights, cut)
        for edge in cut:  # minimal: putting any single cut edge back closes a cycle
            assert not acyclic(kept | {edge}), (weights, edge)

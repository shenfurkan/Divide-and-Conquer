"""Louvain modularity, TurboMQ and the adjusted Rand index on hand-computed examples."""

import pytest

from dac.kernels.clustering.agreement import adjusted_rand_index
from dac.kernels.clustering.louvain import louvain
from dac.kernels.clustering.mq import modularization_quality


def test_louvain_keeps_two_disjoint_edges_apart():
    assert louvain({"a": {"b": 1.0}, "c": {"d": 1.0}}) == (("a", "b"), ("c", "d"))


def test_louvain_splits_a_four_node_path_into_pairs():
    # Modularity of {a,b},{c,d} on this path is 1/3; one cluster gives 0, so pairs win.
    graph = {"a": {"b": 1.0}, "b": {"c": 1.0}, "c": {"d": 1.0}}
    assert louvain(graph) == (("a", "b"), ("c", "d"))


def test_louvain_recovers_two_triangles_joined_by_a_bridge():
    graph = {"a": {"b": 1.0, "c": 1.0}, "b": {"a": 1.0, "c": 1.0},
             "c": {"a": 1.0, "b": 1.0, "d": 1.0},
             "d": {"c": 1.0, "e": 1.0, "f": 1.0},
             "e": {"d": 1.0, "f": 1.0}, "f": {"d": 1.0, "e": 1.0}}
    assert louvain(graph) == (("a", "b", "c"), ("d", "e", "f"))


def test_empty_and_single_node_graphs():
    assert louvain({}) == ()
    assert louvain({"a": {}}) == (("a",),)


def test_turbomq_splits_the_crossing_penalty_between_both_clusters():
    # Two triangles plus a bridge: mu=3 and eps=1 each, so CF = 3/(3+0.5) and MQ = 12/7.
    graph = {"a": {"b": 1.0, "c": 1.0}, "b": {"a": 1.0, "c": 1.0},
             "c": {"a": 1.0, "b": 1.0, "d": 1.0},
             "d": {"c": 1.0, "e": 1.0, "f": 1.0},
             "e": {"d": 1.0, "f": 1.0}, "f": {"d": 1.0, "e": 1.0}}
    labels = {"a": 0, "b": 0, "c": 0, "d": 1, "e": 1, "f": 1}
    assert modularization_quality(graph, labels) == pytest.approx(12 / 7)
    assert modularization_quality(graph, dict.fromkeys(labels, 0)) == 1.0


def test_adjusted_rand_index_on_hand_partitions():
    first = {"a": 0, "b": 0, "c": 1, "d": 1}
    assert adjusted_rand_index(first, {"a": 7, "b": 7, "c": 8, "d": 8}) == 1.0  # relabelling
    assert adjusted_rand_index(first, {"a": 0, "b": 1, "c": 0, "d": 1}) == pytest.approx(-0.5)
    # Split one class in two: same_both=1, A=2, B=1, n choose 2 = 6 -> (4/7).
    split = {"a": 0, "b": 0, "c": 1, "d": 2}
    assert adjusted_rand_index(first, split) == pytest.approx(4 / 7)
    # All-in-one against all-singletons is independent: 0.
    assert adjusted_rand_index({"a": 0, "b": 0}, {"a": 0, "b": 1}) == 0.0

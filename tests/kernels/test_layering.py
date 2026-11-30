"""Longest-path levelization, with hand-counted levels and the cycle rule from Structure101.

Hand values: a chain of three modules has levels 2, 1, 0 from the top; the diamond's two middle
nodes share level 1; a cycle is one component and therefore one level.
"""

from dac.kernels.graphalgo.layering import levels


def test_chain_levels_are_counted_from_the_leaf():
    assert levels({"a": {"b"}, "b": {"c"}, "c": set()}) == {"a": 2, "b": 1, "c": 0}


def test_diamond_and_target_only_nodes():
    graph = {"a": {"b", "c"}, "b": {"d"}, "c": {"d"}}
    assert levels(graph) == {"a": 2, "b": 1, "c": 1, "d": 0}


def test_cycle_members_share_one_level_and_sit_above_their_dependencies():
    graph = {"a": {"b", "c"}, "b": {"a"}, "c": set()}
    # {a, b} is one SCC depending on c, so the whole cycle is level 1.
    assert levels(graph) == {"a": 1, "b": 1, "c": 0}


def test_self_loop_does_not_add_a_level():
    assert levels({"a": {"a"}}) == {"a": 0}


def test_empty_graph_and_a_cycle_with_no_outgoing_edge():
    assert levels({}) == {}
    assert levels({"x": {"y"}, "y": {"x"}}) == {"x": 0, "y": 0}

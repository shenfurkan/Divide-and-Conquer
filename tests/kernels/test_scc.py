"""Iterative Tarjan: components, self-loops, target-only nodes, deep chains without recursion."""

from dac.kernels.graphalgo.scc import cyclic_components, strongly_connected_components


def test_components_of_a_cycle_with_a_tail():
    graph = {"a": ["b"], "b": ["c"], "c": ["a"], "d": ["a"]}
    assert strongly_connected_components(graph) == [["a", "b", "c"], ["d"]]
    assert cyclic_components(graph) == [["a", "b", "c"]]


def test_self_loop_is_a_cycle_and_a_lone_node_is_not():
    assert cyclic_components({"x": ["x"], "y": []}) == [["x"]]


def test_nodes_that_only_appear_as_targets_are_included():
    assert strongly_connected_components({"a": ["z"]}) == [["a"], ["z"]]


def test_two_separate_cycles_are_reported_separately():
    graph = {"a": ["b"], "b": ["a"], "c": ["d"], "d": ["c"], "b2": ["c"]}
    assert cyclic_components(graph) == [["a", "b"], ["c", "d"]]


def test_deep_chain_does_not_recurse():
    # A recursive Tarjan would exceed the default recursion limit here.
    chain = {f"n{i}": [f"n{i + 1}"] for i in range(5000)}
    chain["n5000"] = ["n0"]
    components = cyclic_components(chain)
    assert len(components) == 1
    assert len(components[0]) == 5001

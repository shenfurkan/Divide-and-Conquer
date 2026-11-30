"""Martin's coupling metrics and the stable-dependencies rule, on graphs small enough to count
by hand."""

from dac.kernels.graphalgo.metrics import (
    balanced_tree_cumulative,
    lakos_metrics,
    package_coupling,
    unstable_dependencies,
)

# x -> y, y -> p, y -> q, r -> x, s -> x
GRAPH = {"x": {"y"}, "y": {"p", "q"}, "r": {"x"}, "s": {"x"}, "p": set(), "q": set()}


def test_afferent_efferent_and_instability_by_hand():
    coupling = package_coupling(GRAPH)
    # x: depended on by r and s (Ca 2), depends on y (Ce 1): I = 1/3.
    assert (coupling["x"].afferent, coupling["x"].efferent) == (2, 1)
    assert abs(coupling["x"].instability - 1 / 3) < 1e-12
    # y: Ca 1 (x), Ce 2 (p, q): I = 2/3.  p: Ca 1, Ce 0: I = 0.  r: Ca 0, Ce 1: I = 1.
    assert abs(coupling["y"].instability - 2 / 3) < 1e-12
    assert coupling["p"].instability == 0.0
    assert coupling["r"].instability == 1.0


def test_only_the_edge_to_a_less_stable_package_breaks_the_rule():
    # x (1/3) -> y (2/3) is the one edge pointing at a less stable package.
    assert unstable_dependencies(GRAPH, package_coupling(GRAPH)) == [("x", "y")]


def test_isolated_package_and_self_edge():
    coupling = package_coupling({"a": {"a"}, "b": set()})
    a = coupling["a"]
    assert (a.afferent, a.efferent, a.instability) == (0, 0, 0.0)
    assert unstable_dependencies({"a": {"a"}}, coupling) == []


# Worked examples from ArchUnit's LakosMetricsTest.java (Apache-2.0), adapted to the same
# graphs: they are an independent implementation's oracle, not dac output.
def test_lakos_chain_matches_the_archunit_worked_example():
    chain = {"a": {"b"}, "b": {"c"}, "c": set()}
    metrics = lakos_metrics(chain)
    # DependsOn = 3, 2, 1 -> CCD 6; ACD 2; RACD 2/3; balanced-tree CCD for n=3 is 5.
    assert (metrics.cumulative, metrics.average) == (6, 2.0)
    assert metrics.relative_average == 2 / 3
    assert metrics.normalized == 6 / 5


def test_lakos_balanced_tree_has_nccd_one():
    tree = {"a": {"b", "c"}, "b": {"d", "e"}, "c": {"f", "g"}}
    metrics = lakos_metrics(tree)
    # ArchUnit test: 7-node balanced tree, CCD 17, NCCD 1.0.
    assert metrics.cumulative == 17
    assert metrics.normalized == 1.0


def test_lakos_cycle_is_one_component_dependency_per_member():
    graph = {"a": {"b", "z"}, "b": {"c"}, "c": {"d"}, "d": {"b"},
             "z": {"w"}, "w": {"z"}}
    metrics = lakos_metrics(graph)
    # ArchUnit test: CCD 19 over 6 nodes (cycle {b,c,d} each DependsOn 3, {z,w} each 2).
    assert metrics.cumulative == 19
    assert metrics.average == 19 / 6
    assert metrics.normalized == 19 / 14


def test_lakos_single_node_and_empty_graph():
    single = lakos_metrics({"a": set()})
    assert (single.cumulative, single.average, single.normalized) == (1, 1.0, 1.0)
    assert lakos_metrics({}).cumulative == 0


def test_balanced_tree_cumulative_fills_one_level_at_a_time():
    # n = 1, 3, 7 are complete trees with CCD 1, 5, 17; n = 4 adds one node on level 3.
    assert [balanced_tree_cumulative(n) for n in (1, 2, 3, 4, 5, 6, 7)] == [
        1, 3, 5, 8, 11, 14, 17]


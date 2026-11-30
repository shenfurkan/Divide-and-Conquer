"""Layer ranks: longest-prefix ownership, dotted boundaries, the upward-edge predicate."""

from dac.core.plan.policy import LayerSpec
from dac.kernels.placement.ranks import RankTable

TABLE = RankTable.from_spec("r", LayerSpec((("core", "core.model"), ("engine",))))


def test_longest_prefix_decides_the_rank():
    assert TABLE.rank_of("r.core.ids") == (0, 0)
    assert TABLE.rank_of("r.core.model.graph") == (0, 1)
    assert TABLE.rank_of("r.engine.scan") == (1, 0)


def test_prefix_match_respects_dotted_boundaries():
    assert TABLE.rank_of("r.coremodel") is None
    assert TABLE.rank_of("r.other") is None


def test_upward_across_layers_and_inside_a_layer():
    assert TABLE.is_upward("r.core.ids", "r.engine.scan")
    assert not TABLE.is_upward("r.engine.scan", "r.core.ids")
    # Intra-layer order: core.model is listed after core, so core may not import it.
    assert TABLE.is_upward("r.core.ids", "r.core.model.graph")
    assert not TABLE.is_upward("r.core.model.graph", "r.core.ids")


def test_unranked_ends_are_never_upward():
    assert not TABLE.is_upward("r.core.ids", "r.other")
    assert not TABLE.is_upward("r.other", "r.engine.scan")

"""Placement rules and the greedy solver on a graph whose bounds are computed by hand."""

import pytest

from dac.adapters.store.rules_file import read_rules
from dac.core.errors import ConfigError
from dac.core.location import SourceSpan
from dac.core.model.edge import Edge, EdgeKind
from dac.core.model.graph import ReferenceGraph
from dac.core.model.module import ModuleFacts
from dac.core.plan.policy import CheckPolicy, LayerSpec
from dac.kernels.placement.rules import PlacementRules, Rule
from dac.kernels.placement.solver import solve

SPAN = SourceSpan("src/r/x.py", 1, 0)


def graph() -> ReferenceGraph:
    names = {"r": True, "r.core": True, "r.core.a": False, "r.ui": True,
             "r.ui.view": False, "r.engine": False, "r.widget": False, "r.util": False}
    modules = {name: ModuleFacts(name, f"src/{name.replace('.', '/')}.py", package, 1)
               for name, package in names.items()}
    return ReferenceGraph(modules, (
        Edge("r.ui.view", "r.engine", EdgeKind.EAGER, SPAN),
        Edge("r.engine", "r.core.a", EdgeKind.EAGER, SPAN),
        Edge("r.widget", "r.ui.view", EdgeKind.EAGER, SPAN)))


POLICY = CheckPolicy(source_dir="src", root_package="r",
                     layers=LayerSpec((("core",), ("ui",))))


def test_solver_uses_dependency_bounds_and_the_lowest_feasible_package():
    placement = solve(graph(), POLICY, PlacementRules())
    # engine: below ui (importer) and above core (dependency) -> core; widget: above ui -> ui;
    # util: no edges -> the first package.
    assert {old: move.new for old, move in placement.plan.moves.items()} == {
        "engine": "core.engine", "util": "core.util", "widget": "ui.widget"}
    assert placement.by_layer == {"layer 1": 2, "layer 2": 1}
    assert placement.unresolved == ()


def test_a_rule_wins_over_the_bounds_and_a_pin_stays():
    rules = PlacementRules((Rule("^(?P<leaf>util)$", "ui.{leaf}"),))
    placement = solve(graph(), POLICY, rules)
    assert {old: move.new for old, move in placement.plan.moves.items()} == {
        "engine": "core.engine", "util": "ui.util", "widget": "ui.widget"}
    pinned = solve(graph(), POLICY, PlacementRules(pins=frozenset({"engine"})))
    assert "engine" not in pinned.plan.moves
    assert "engine" in pinned.plan.keep


def test_rules_file_reads_rules_and_pins_and_refuses_typos(tmp_path):
    path = tmp_path / "rules.toml"
    path.write_text('[[rules]]\nmatch = "^(?P<leaf>util)$"\ntarget = "ui.{leaf}"\n\n'
                    '[pins]\nengine = "keep"\n', encoding="utf-8")
    rules = read_rules(path)
    assert rules.destination("util") == "ui.util"
    assert rules.pinned("engine")
    path.write_text('[[rules]]\nmatch = "x"\ntarget = "ui.x"\nextra = 1\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="exactly match and target"):
        read_rules(path)
    with pytest.raises(ConfigError, match="no such group"):
        Rule("^x$", "ui.{leaf}")
    path.write_text('[[rule]]\nmatch = "x"\ntarget = "y"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown keys"):
        read_rules(path)

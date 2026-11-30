"""Use case: a draft move plan from the placement rules and the greedy solver (`dac place`).

The draft is checked against the same target layers as any plan: a placement that creates an
upward edge or a package cycle is reported, not hidden. Nothing is written to the project; the
plan is printed so a human or an agent can review it first.
"""

from collections.abc import Set
from dataclasses import dataclass

from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.placement.rules import PlacementRules
from ..kernels.placement.solver import Placement, solve
from .plan.check import PlanReport, check_plan


@dataclass(frozen=True, slots=True)
class PlaceReport:
    placement: Placement
    check: PlanReport


def place(graph: ReferenceGraph, policy: CheckPolicy, rules: PlacementRules,
          third_party: Set[str] = frozenset()) -> PlaceReport:
    """Solve a draft placement and check it on the projected tree."""
    placement = solve(graph, policy, rules)
    checked = check_plan(graph, policy, placement.plan, third_party)
    return PlaceReport(placement, checked)

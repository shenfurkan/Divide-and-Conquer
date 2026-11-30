"""Compare two move plans on the same project: the metrics and violations side by side.

Both plans are projected against one scan, so the difference table isolates the plans rather
than two scans. `only_a` / `only_b` name violations one plan has and the other does not.
"""

from dataclasses import dataclass

from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy
from .check import check_plan


@dataclass(frozen=True, slots=True)
class ComparedMetric:
    name: str
    a: int
    b: int

    @property
    def delta(self) -> int:
        return self.b - self.a


@dataclass(frozen=True, slots=True)
class PlanComparison:
    label_a: str
    label_b: str
    metrics: tuple[ComparedMetric, ...]
    only_a: tuple[str, ...]
    only_b: tuple[str, ...]


def compare_plans(graph: ReferenceGraph, policy: CheckPolicy, plan_a: MovePlan,
                  plan_b: MovePlan, third_party=frozenset()) -> PlanComparison:
    """A difference table of two plans checked against the same graph."""
    report_a = check_plan(graph, policy, plan_a, third_party)
    report_b = check_plan(graph, policy, plan_b, third_party)
    kinds = sorted(set(report_a.by_kind) | set(report_b.by_kind))
    metrics = [
        _metric("moves", len(plan_a.moves), len(plan_b.moves)),
        _metric("moved modules", report_a.moved_modules, report_b.moved_modules),
        _metric("violations", len(report_a.violations), len(report_b.violations)),
        *(_metric(kind, report_a.by_kind.get(kind, 0), report_b.by_kind.get(kind, 0))
          for kind in kinds),
        _metric("plan errors", len(report_a.errors), len(report_b.errors)),
        _metric("warnings", len(report_a.warnings), len(report_b.warnings)),
        _metric("flat modules before", report_a.flat_before, report_b.flat_before),
        _metric("flat modules after", report_a.flat_after, report_b.flat_after),
        _metric("imports removed by cuts", report_a.cut_imports, report_b.cut_imports),
        _metric("modules deleted", report_a.deleted_modules, report_b.deleted_modules),
        _metric("projected", int(report_a.projected), int(report_b.projected)),
    ]
    keys_a = {violation.key for violation in report_a.violations}
    keys_b = {violation.key for violation in report_b.violations}
    return PlanComparison(plan_a.origin, plan_b.origin, tuple(metrics),
                          tuple(sorted(keys_a - keys_b)), tuple(sorted(keys_b - keys_a)))


def _metric(name: str, a: int, b: int) -> ComparedMetric:
    return ComparedMetric(name, a, b)

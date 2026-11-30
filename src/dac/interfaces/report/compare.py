"""Text and JSON reports for `dac plan compare` (schema `dac-plan-compare/1`)."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.plan.compare import PlanComparison


def render_text(comparison: PlanComparison) -> str:
    lines = [f"{'metric':<26}{'A':>8}{'B':>8}{'B-A':>8}"]
    lines.extend(f"{metric.name:<26}{metric.a:>8}{metric.b:>8}{metric.delta:>+8}"
                 for metric in comparison.metrics)
    for label, keys in (("only in A", comparison.only_a), ("only in B", comparison.only_b)):
        if keys:
            lines.append(f"{label}:")
            lines.extend(f"  {key}" for key in keys)
    return "\n".join(lines)


def render_json(comparison: PlanComparison) -> str:
    payload = {"schema": "dac-plan-compare/1", "dac_version": __version__,
               **asdict(comparison)}
    payload["metrics"] = [{**asdict(metric), "delta": metric.delta}
                          for metric in comparison.metrics]
    return json.dumps(payload, indent=2)

"""`dac place` reports: a draft plan (`dac-place/1`) and its target-tree check."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.place import PlaceReport

_SHOWN = 10


def render_text(report: PlaceReport) -> str:
    placement = report.placement
    lines = [(f"draft plan: {len(placement.plan.moves)} move(s), "
              f"{len(placement.unresolved)} module(s) with no feasible package")]
    if placement.by_layer:
        lines.append("by target: " + ", ".join(f"{target} {count}"
                                               for target, count in placement.by_layer.items()))
    if placement.unresolved:
        lines.append("unresolved: " + ", ".join(placement.unresolved[:_SHOWN])
                     + (" ..." if len(placement.unresolved) > _SHOWN else ""))
    check = report.check
    if check.errors:
        lines.append(f"{len(check.errors)} plan error(s):")
        lines.extend(f"  {finding.kind}: {finding.message}" for finding in check.errors[:_SHOWN])
    if check.violations:
        lines.append(f"target tree: {len(check.violations)} violation(s) ("
                     + ", ".join(f"{count} {kind}" for kind, count in check.by_kind.items())
                     + ")")
    else:
        lines.append("target tree: no violations")
    if check.shared_files:
        lines.append(f"{len(check.shared_files)} file(s) need more than one owner")
    return "\n".join(lines)


def render_json(report: PlaceReport) -> str:
    placement = report.placement
    plan = placement.plan
    check = report.check
    payload = {
        "schema": "dac-place/1",
        "dac_version": __version__,
        "moves": {old: {"new": move.new, "owner": move.owner, "reason": move.reason}
                  for old, move in sorted(plan.moves.items())},
        "keep": sorted(plan.keep),
        "by_layer": placement.by_layer,
        "unresolved": list(placement.unresolved),
        "ok": check.ok,
        "target_tree": {
            "errors": [asdict(finding) for finding in check.errors],
            "warnings": [asdict(finding) for finding in check.warnings],
            "violations": [asdict(violation) for violation in check.violations],
            "files": [asdict(edit) for edit in check.files],
        },
    }
    return json.dumps(payload, indent=2, default=str)

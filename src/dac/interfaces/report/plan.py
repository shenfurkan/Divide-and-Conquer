"""Reports for `dac plan check` (`dac-plan-check/1`) and `dac plan status` (`dac-plan-status/1`)."""

import json
from collections import Counter, defaultdict
from dataclasses import asdict

from ... import __version__
from ...engine.plan.check import PlanFinding, PlanReport
from ...engine.plan.status import PlanStatus

_SHOWN = 10
_SPANS = 3


def render_text(report: PlanReport) -> str:
    lines = [(f"plan: {report.moves} move(s), {report.moved_modules} module(s) change path; "
              f"flat root modules {report.flat_before} -> {report.flat_after}")]
    if report.deleted_modules:
        lines.append(f"assumed deleted: {report.deleted_modules} module(s)")
    if report.cut_imports:
        lines.append(f"assumed removed by cuts: {report.cut_imports} import statement(s)")
    if report.files:
        lines.append(f"files to edit: {len(report.files)} "
                     f"({len(report.shared_files)} shared by owners)")
        lines.extend(f"  shared: {edit.path} [{', '.join(edit.owners)}]"
                     for edit in report.shared_files[:_SHOWN])
    if report.solo:
        counts = ", ".join(f"{owner} {len(keys)}" for owner, keys in sorted(report.solo.items()))
        lines.append(f"violations with one owner's moves alone: {counts}")
    if report.joint:
        lines.append(f"joint violations (no single owner produces them): {len(report.joint)}")
        lines.extend(f"  {key}" for key in report.joint[:_SHOWN])
    if report.errors:
        lines.append(f"{len(report.errors)} plan error(s):")
        lines.extend(f"  {finding.kind}: {finding.message}" for finding in report.errors)
    lines.extend(_warnings(report.warnings))
    if not report.projected:
        lines.append("the target tree was not checked: fix the plan errors first")
        return "\n".join(lines)
    if not report.violations:
        lines.append("target tree: no layer violations, no module or package cycles")
        return "\n".join(lines)
    kinds = ", ".join(f"{count} {kind}" for kind, count in report.by_kind.items())
    lines.append(f"target tree: {len(report.violations)} violation(s) ({kinds})")
    by_owner = Counter(owner for owners in report.owners.values() for owner in owners)
    lines.append("  by owner: " + ", ".join(f"{owner} {count}"
                                             for owner, count in sorted(by_owner.items())))
    for violation in report.violations:
        owners = ",".join(report.owners.get(violation.key, ()))
        lines.append(f"  [{owners}] {violation.kind.value}: {violation.message}")
        lines.extend(f"      at {span.path}:{span.line}" for span in violation.spans[:_SPANS])
        if len(violation.spans) > _SPANS:
            lines.append(f"      ... and {len(violation.spans) - _SPANS} more import(s)")
        lines.append(f"      hint: {violation.hint}")
    return "\n".join(lines)


def _warnings(warnings: tuple[PlanFinding, ...]) -> list[str]:
    grouped: dict[str, list[PlanFinding]] = defaultdict(list)
    for finding in warnings:
        grouped[finding.kind].append(finding)
    lines = []
    for kind, findings in sorted(grouped.items()):
        lines.append(f"{len(findings)} warning(s), {kind}:")
        lines.extend(f"  {finding.message}" for finding in findings[:_SHOWN])
        if len(findings) > _SHOWN:
            lines.append(f"  ... and {len(findings) - _SHOWN} more; use --json for all")
    return lines


def render_json(report: PlanReport) -> str:
    payload = {"schema": "dac-plan-check/1", "dac_version": __version__, "ok": report.ok,
               "by_kind": report.by_kind, **asdict(report)}
    return json.dumps(payload, indent=2, default=str)


def render_status_text(status: PlanStatus) -> str:
    states = ", ".join(f"{count} {state}" for state, count in status.by_state.items())
    lines = [f"{len(status.steps)} plan step(s): {states}"]
    for owner, counts in status.by_owner.items():
        lines.append(f"  {owner:<12}" + ", ".join(f"{n} {s}" for s, n in counts.items()))
    for state in ("lost", "duplicated", "pending"):
        steps = [step for step in status.steps if step.state.value == state]
        if not steps:
            continue
        lines.append(f"{state}:")
        lines.extend(f"  {step.kind} {step.subject}" + (f" -> {step.target}" if step.target else "")
                     + f"  [{step.owner}]" for step in steps[:_SHOWN])
        if len(steps) > _SHOWN:
            lines.append(f"  ... and {len(steps) - _SHOWN} more; use --json for all")
    return "\n".join(lines)


def render_status_json(status: PlanStatus) -> str:
    payload = {"schema": "dac-plan-status/1", "dac_version": __version__,
               "complete": status.complete, "by_state": status.by_state,
               "by_owner": status.by_owner, **asdict(status)}
    return json.dumps(payload, indent=2, default=str)

"""Terminal report for `dac check`.

Every new violation prints its cause, the locations that prove it and a fix. A pass always
states how much was scanned, so a pass on an empty scan cannot look like a real one.
"""


from ...engine.check import CheckResult, ScanSummary

_SHOWN_SPANS = 5


def render(result: CheckResult, summary: ScanSummary | None = None) -> str:
    lines: list[str] = []
    for violation in result.new:
        lines.append(f"error  {violation.kind.value:<13} {violation.message}")
        lines.extend(f"         at {span}" for span in violation.spans[:_SHOWN_SPANS])
        hidden = len(violation.spans) - _SHOWN_SPANS
        if hidden > 0:
            lines.append(f"         ... and {hidden} more location(s); use --json for all")
        lines.append(f"         fix: {violation.hint}")
    if summary is not None:
        kinds = ", ".join(f"{count} {kind}" for kind, count in summary["edges_by_kind"].items())
        lines.append(f"scanned {summary['modules']} modules and {summary['edges']} internal "
                     f"imports ({kinds or 'none'})")
    accepted = len(result.violations) - len(result.new)
    status = f"{len(result.new)} new violation(s)"
    if result.baseline is not None:
        status += f", {accepted} accepted by the baseline"
        if not result.partial:
            # A file subset cannot tell whether a missing baseline entry was fixed.
            status += f", {len(result.resolved)} resolved"
    if result.partial:
        status += " (only the given files)"
    lines.append(status)
    if result.resolved:
        lines.append("baseline entries no longer occur; tighten it with: "
                     "dac check --tighten-baseline")
        lines.extend(f"  resolved: {key}" for key in result.resolved)
    lines.append(f"architecture check {'passed' if result.ok else 'failed'}")
    return "\n".join(lines)

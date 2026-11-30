"""Reports for `dac quality` (text, and JSON schema `dac-quality/1`)."""

import json
import re
from collections import Counter
from dataclasses import asdict

from ... import __version__
from ...engine.quality import QualityReport

_SHOWN = 10


def render_text(report: QualityReport) -> str:
    lines: list[str] = []
    for run in report.runs:
        if run.unavailable:
            lines.append(f"{run.tool}: unavailable ({run.unavailable}); "
                         f"command: {' '.join(run.command)}")
        else:
            lines.append(f"{run.tool}: {len(run.diagnostics)} finding(s)")
    if report.by_category:
        lines.append("by category: " + ", ".join(f"{count} {category}" for category, count
                                                 in report.by_category.items()))
    for label, counts in report.by_layer.items():
        lines.append(f"  {label:<14}" + ", ".join(f"{count} {category}"
                                                  for category, count in counts.items()))
    if report.outside_root:
        lines.append(f"  {report.outside_root} finding(s) in files outside the root package")
    if report.top_codes:
        lines.append("most frequent: " + ", ".join(f"{tool} {code} x{count}"
                                                   for tool, code, count in report.top_codes))
    shims = report.via_alias_shims
    if shims:
        modules = Counter(_alias_module(d.message) for d in shims)
        lines.append(f"{len(shims)} reference(s) through alias shims (work at run time; "
                     "retarget them before deleting the shim)")
        lines.extend(f"  {count:>5}  {module}" for module, count in modules.most_common(_SHOWN))
    broken = report.broken_references
    if broken:
        lines.append(f"{len(broken)} broken reference(s) (imports or attributes that do not "
                     "resolve; after a move, references the move missed):")
        lines.extend(f"  {d.path}:{d.line}:{d.col + 1}  {d.tool} {d.code}  {d.message}"
                     for d in broken[:_SHOWN])
        if len(broken) > _SHOWN:
            lines.append(f"  ... and {len(broken) - _SHOWN} more; use --json for all")
    else:
        lines.append("no broken references")
    return "\n".join(lines)


def render_json(report: QualityReport) -> str:
    payload = {"schema": "dac-quality/1", "dac_version": __version__, **asdict(report)}
    return json.dumps(payload, indent=2, default=str)


def _alias_module(message: str) -> str:
    match = re.search(r'module "([\w.]+)"', message)
    return match.group(1) if match else "(named in the import statement)"

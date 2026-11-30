"""Reports for `dac names` (text, and JSON schema `dac-names/1`)."""

import json
from collections import defaultdict

from ... import __version__
from ...engine.naming import NamingReport
from ...kernels.naming.rules import NameProblem

_SHOWN = 15


def render_text(report: NamingReport) -> str:
    lines = [(f"{report.flat_modules} flat module(s) in {report.package}; "
              f"{len(report.proposals)} fit a family package")]
    by_package: dict[str, list[str]] = defaultdict(list)
    for old, proposal in sorted(report.proposals.items()):
        marker = "  (needs a role name: engine, api, pipeline...)" if proposal.head else ""
        by_package["/".join(proposal.packages)].append(f"{proposal.module}.py  <- {old}{marker}")
    for package, entries in sorted(by_package.items()):
        lines.append(f"  {package}/")
        lines.extend(f"      {entry}" for entry in entries)
    for problem in report.proposal_problems:
        lines.append(f"  {problem.severity.value}: {problem.name}: {problem.reason}")
    lines.extend(f"  collision: {collision}" for collision in report.collisions)
    existing = list(report.existing_problems.items())
    lines.append(f"{len(existing)} existing module name(s) with problems")
    for name, problems in existing[:_SHOWN]:
        lines.append(f"  {name}: " + "; ".join(p.reason for p in problems))
    if len(existing) > _SHOWN:
        lines.append(f"  ... and {len(existing) - _SHOWN} more; use --json for all")
    return "\n".join(lines)


def render_json(report: NamingReport) -> str:
    payload = {
        "schema": "dac-names/1", "dac_version": __version__, "package": report.package,
        "flat_modules": report.flat_modules,
        "proposals": {old: {"path": p.path, "head": p.head}
                      for old, p in sorted(report.proposals.items())},
        "proposal_problems": [vars_of(p) for p in report.proposal_problems],
        "collisions": list(report.collisions),
        "existing_problems": {name: [vars_of(p) for p in problems]
                              for name, problems in report.existing_problems.items()},
    }
    return json.dumps(payload, indent=2)


def vars_of(problem: NameProblem) -> dict[str, str]:
    return {"name": problem.name, "severity": problem.severity.value, "reason": problem.reason}

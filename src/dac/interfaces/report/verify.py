"""`dac verify` output: the checks that ran and every finding, as text or `dac-verify/1`."""

import json

from ... import __version__
from ...engine.verify.verify import Finding, VerifyReport


def render_text(report: VerifyReport, plan: str) -> str:
    lines = [(f"verify {plan} against {report.before}: {report.modules_compared} moved "
              "module(s) compared")]
    for finding in report.findings:
        location = f"{finding.path}:{finding.line}: " if finding.path else ""
        lines.append(f"  {finding.severity}: {finding.check}: {finding.module}: "
                     f"{location}{finding.message}")
    errors = sum(1 for finding in report.findings if finding.severity == "error")
    lines.append(f"{'ok' if report.ok else f'{errors} error(s)'}; "
                 f"{len(report.findings)} finding(s)")
    return "\n".join(lines)


def render_json(report: VerifyReport, plan: str) -> str:
    return json.dumps(_payload(report, plan), indent=2)


def _payload(report: VerifyReport, plan: str) -> dict:
    return {
        "schema": "dac-verify/1",
        "dac_version": __version__,
        "plan": plan,
        "before": report.before,
        "modules_compared": report.modules_compared,
        "ok": report.ok,
        "findings": [_finding(finding) for finding in report.findings],
    }


def _finding(finding: Finding) -> dict:
    return {
        "check": finding.check,
        "severity": finding.severity,
        "module": finding.module,
        "message": finding.message,
        "path": finding.path,
        "line": finding.line,
        "expected": finding.expected,
        "actual": finding.actual,
    }


def payload(report: VerifyReport, plan: str) -> dict:
    """The same object the CLI prints with `--json`, for API/MCP callers."""
    return _payload(report, plan)

"""Text and JSON reports for `dac contracts` (schema `dac-contracts/1`)."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.contracts import ContractReport


def render_text(report: ContractReport) -> str:
    lines = [(f"contracts from {report.source}: "
              f"{sum(1 for c in report.contracts if c.kept)}/{len(report.contracts)} kept")]
    for contract in report.contracts:
        status = "kept" if contract.kept else "BROKEN"
        lines.append(f"{status:<7} {contract.kind:<12} {contract.name}")
        for violation in contract.violations:
            chain = " -> ".join(violation.path) if violation.path else "-"
            lines.append(f"        {violation.reason}: {chain}")
    lines.extend(f"warning: {warning}" for warning in report.warnings)
    return "\n".join(lines)


def render_json(report: ContractReport) -> str:
    payload = {"schema": "dac-contracts/1", "dac_version": __version__, "ok": report.ok,
               **asdict(report)}
    return json.dumps(payload, indent=2)

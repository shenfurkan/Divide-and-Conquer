"""Machine-readable report for `dac check --json` (schema `dac-check/1`).

The report carries its provenance: the dac version, the Python that ran it, the effective
policy and the scan size, so a stored report can be interpreted later without guessing
(Irving et al. 2021, §13.2 "Code Provenance").
"""

import json
import platform
from collections.abc import Mapping
from typing import Any

from ... import __version__
from ...engine.check import CheckResult, ScanSummary


def render(result: CheckResult, summary: ScanSummary | None = None,
           policy: Mapping[str, Any] | None = None) -> str:
    accepted = result.baseline or frozenset()
    payload = {
        "schema": "dac-check/1",
        "dac_version": __version__,
        "python": platform.python_version(),
        "ok": result.ok,
        "partial": result.partial,
        "scan": dict(summary) if summary is not None else None,
        "policy": dict(policy) if policy is not None else None,
        "violations": [
            {"kind": violation.kind.value, "key": violation.key, "message": violation.message,
             "hint": violation.hint, "new": violation.key not in accepted,
             "spans": [str(span) for span in violation.spans]}
            for violation in result.violations
        ],
        "resolved": list(result.resolved),
    }
    return json.dumps(payload, indent=2)

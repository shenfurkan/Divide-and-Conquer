"""Text and JSON reports for `dac cluster` (schema `dac-cluster/1`)."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.cluster import ClusterReport


def render_text(report: ClusterReport) -> str:
    lines = [(f"clustering from {report.source}: {report.modules} modules in "
              f"{len(report.clusters)} clusters, TurboMQ {report.quality:.3f}"),
             (f"agreement with today's {report.current_packages} packages: "
              f"ARI {report.agreement:.3f} (advisory, not a gate)")]
    for number, group in enumerate(report.clusters, 1):
        lines.append(f"cluster {number} ({len(group)}): {', '.join(group)}")
    return "\n".join(lines)


def render_json(report: ClusterReport) -> str:
    payload = {"schema": "dac-cluster/1", "dac_version": __version__, **asdict(report)}
    return json.dumps(payload, indent=2)

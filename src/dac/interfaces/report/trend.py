"""Text and JSON reports for `dac trend` (schema `dac-trend/1`)."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.trend import TrendPoint


def render_text(points: tuple[TrendPoint, ...]) -> str:
    lines = [(f"{'commit':<10}{'date':<22}{'modules':>8}{'imports':>8}{'cycles':>7}"
              f"{'propagation':>13}{'violations':>11}  subject")]
    lines.extend(
        f"{point.revision[:9]:<10}{point.date:<22}{point.modules:>8}{point.imports:>8}"
        f"{point.package_cycles:>7}{point.propagation_cost:>13.4f}{point.violations:>11}  "
        f"{point.subject}"
        for point in points)
    return "\n".join(lines)


def render_json(points: tuple[TrendPoint, ...]) -> str:
    payload = {"schema": "dac-trend/1", "dac_version": __version__,
               "points": [asdict(point) for point in points]}
    return json.dumps(payload, indent=2)

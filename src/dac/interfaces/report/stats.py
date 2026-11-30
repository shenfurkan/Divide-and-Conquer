"""Reports for `dac stats` (text, and JSON schema `dac-stats/1`)."""

import json
from dataclasses import asdict

from ... import __version__
from ...engine.stats import FAIL_LINES, INSPECT_LINES, Stats

_SHOWN = 8
_COUPLING_SHOWN = 20


def render_text(stats: Stats) -> str:
    kinds = ", ".join(f"{count} {kind}" for kind, count in stats.edges_by_kind.items())
    lines = [(f"{stats.modules} modules ({stats.packages} packages), "
              f"{sum(stats.edges_by_kind.values())} internal imports ({kinds or 'none'})"),
             f"{stats.unregistered} module(s) in no layer", "",
             (f"{'scope':<14}{'edges':>7}{'module cycles':>15}{'largest':>9}"
              f"{'package cycles':>16}{'propagation cost':>18}")]
    for scope in stats.scopes:
        largest = max((len(cycle) for cycle in scope.module_cycles), default=0)
        lines.append(f"{scope.scope:<14}{scope.edges:>7}{len(scope.module_cycles):>15}"
                     f"{largest:>9}{len(scope.package_cycles):>16}"
                     f"{100 * scope.propagation_cost:>17.2f}%")
    for scope in stats.scopes:
        for cycle in scope.package_cycles:
            lines.append(f"package cycle ({scope.scope}): {', '.join(cycle)}")
    lines += ["", f"{'lines':<14}{'modules':>8}{'median':>8}{'p90':>7}{'max':>7}"]
    for label, values in stats.lines_by_layer.items():
        lines.append(f"{label:<14}{values['modules']:>8}{values['median']:>8}"
                     f"{values['p90']:>7}{values['max']:>7}")
    if stats.coupling:
        instability = {c.package: c.instability for c in stats.coupling}
        lines += ["", f"{'package (runtime+init)':<28}{'Ca':>5}{'Ce':>5}{'I':>7}"]
        shown = sorted(stats.coupling, key=lambda c: (-(c.afferent + c.efferent), c.package))
        lines.extend(f"{c.package:<28}{c.afferent:>5}{c.efferent:>5}{c.instability:>7.2f}"
                     for c in shown[:_COUPLING_SHOWN])
        if len(shown) > _COUPLING_SHOWN:
            lines.append(f"  ... and {len(shown) - _COUPLING_SHOWN} more; use --json for all")
        if stats.unstable_dependencies:
            lines.append(f"{len(stats.unstable_dependencies)} dependency(ies) on a less stable "
                         "package (stable-dependencies principle):")
            lines.extend(f"  {source} (I={instability[source]:.2f}) -> {target} "
                         f"(I={instability[target]:.2f})"
                         for source, target in stats.unstable_dependencies[:_SHOWN])
            if len(stats.unstable_dependencies) > _SHOWN:
                lines.append(f"  ... and {len(stats.unstable_dependencies) - _SHOWN} more")
    if stats.levels:
        by_level: dict[int, list[str]] = {}
        for package, level in stats.levels:
            by_level.setdefault(level, []).append(package)
        lines += ["", ("levels (runtime+init, 0 = depends on no project package; a cycle shares "
                       "one level, its members may depend on each other):")]
        lines.extend(f"  {level:>3}  {', '.join(packages)}"
                     for level, packages in sorted(by_level.items()))
    if stats.lakos is not None and stats.levels:
        lines.append(f"Lakos CCD {stats.lakos.cumulative}, ACD {stats.lakos.average:.3f}, "
                     f"RACD {stats.lakos.relative_average:.3f}, "
                     f"NCCD {stats.lakos.normalized:.3f}")
    if stats.oversized:
        lines.append(f"over {INSPECT_LINES} lines (inspect; fail above {FAIL_LINES}):")
        lines.extend(f"  {count:>5}  {name}" for name, count in stats.oversized[:_SHOWN])
        if len(stats.oversized) > _SHOWN:
            lines.append(f"  ... and {len(stats.oversized) - _SHOWN} more; use --json for all")
    return "\n".join(lines)


def render_json(stats: Stats) -> str:
    payload = {"schema": "dac-stats/1", "dac_version": __version__, **asdict(stats)}
    return json.dumps(payload, indent=2)

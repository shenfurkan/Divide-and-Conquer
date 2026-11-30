"""Metric history: one row per commit, measured on a snapshot of that commit.

The trend is a time series, so points are oldest first even though `git log` lists newest first.
Each point re-scans the commit's tracked tree; uncommitted changes and the working tree are not
part of it. `imports`, `package cycles` and `propagation cost` are the `runtime+init` scope of
`dac stats` (function-local imports and package initialisers included; propagation is on the
module graph), and `violations` is `dac check`'s full set for the commit, baseline ignored.
"""

from dataclasses import dataclass
from pathlib import Path

from ..adapters.git.history import history, snapshot
from ..adapters.store.config_file import load_policy
from .check import run_check
from .scan import scan
from .stats import compute_stats


@dataclass(frozen=True, slots=True)
class TrendPoint:
    revision: str
    date: str
    subject: str
    modules: int
    imports: int
    package_cycles: int
    propagation_cost: float
    violations: int


def trend(project: Path, limit: int = 20, config: Path | None = None) -> tuple[TrendPoint, ...]:
    """Metrics for the last `limit` commits, oldest first."""
    root = Path(project).resolve()
    config = Path(config).resolve() if config is not None else None
    points = []
    for commit in reversed(history(root, limit)):
        with snapshot(root, commit.revision) as folder:
            policy = load_policy(folder, config)
            graph = scan(folder, policy)
            stats = compute_stats(graph, policy)
            scope = next(scope for scope in stats.scopes if scope.scope == "runtime+init")
            points.append(TrendPoint(
                revision=commit.revision, date=commit.date, subject=commit.subject,
                modules=stats.modules, imports=scope.edges,
                package_cycles=len(scope.package_cycles),
                propagation_cost=scope.propagation_cost,
                violations=len(run_check(graph, policy))))
    return tuple(points)

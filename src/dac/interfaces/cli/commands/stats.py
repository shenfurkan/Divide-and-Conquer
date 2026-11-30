"""`dac stats`: architecture metrics; never fails on findings (exit 0 unless it cannot run)."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.scan import scan
from ....engine.stats import compute_stats
from ...report import stats as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    stats = compute_stats(scan(project, policy), policy)
    print(report.render_json(stats) if args.json else report.render_text(stats))
    return 0

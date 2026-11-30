"""`dac names`: name audit and family-package proposals (report only, exit 0)."""

import argparse
from pathlib import Path

from ....adapters.repo.environment import installed_top_level_names
from ....adapters.store.config_file import load_policy
from ....engine.naming import name_report
from ....engine.scan import scan
from ...report import naming as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    result = name_report(scan(project, policy), policy, args.package,
                         installed_top_level_names(), args.min_size)
    print(report.render_json(result) if args.json else report.render_text(result))
    return 0

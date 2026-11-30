"""`dac verify PLAN`: prove a moved tree against the commit it came from."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....adapters.store.plan_file import read_plan
from ....engine.scan import scan
from ....engine.verify.verify import verify_plan
from ...report import verify as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    plan = read_plan(Path(args.plan))
    result = verify_plan(project, policy, graph, plan, args.before, args.imports)
    print(report.render_json(result, args.plan) if args.json
          else report.render_text(result, args.plan))
    return 0 if result.ok else 1

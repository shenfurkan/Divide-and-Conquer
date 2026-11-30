"""`dac move PLAN`: preview a move as a unified diff, or apply it with `--apply`."""

import argparse
from pathlib import Path

from ....adapters.repo.environment import installed_top_level_names
from ....adapters.store.config_file import load_policy
from ....adapters.store.plan_file import read_plan
from ....engine.move.apply import apply_move
from ....engine.move.compute import compute_move
from ....engine.scan import scan
from ...report import move as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    plan = read_plan(Path(args.plan))
    computation = compute_move(project, policy, graph, plan, installed_top_level_names())
    if args.apply:
        base = project / policy.source_dir / policy.root_package if policy.source_dir \
            else project / policy.root_package
        apply_move(project, computation, base)
    print(report.render_json(computation, args.apply) if args.json
          else report.render_text(computation, args.apply))
    return 0

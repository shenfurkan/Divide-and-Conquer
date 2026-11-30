"""`dac place`: placement rules plus the greedy solver produce a draft move plan."""

import argparse
from pathlib import Path

from ....adapters.repo.environment import installed_top_level_names
from ....adapters.store.config_file import load_policy
from ....adapters.store.rules_file import read_rules
from ....engine.place import place
from ....engine.scan import scan
from ....kernels.placement.rules import PlacementRules
from ...report import place as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    rules = read_rules(Path(args.rules)) if args.rules else PlacementRules()
    result = place(scan(project, policy), policy, rules, installed_top_level_names())
    print(report.render_json(result) if args.json else report.render_text(result))
    return 0

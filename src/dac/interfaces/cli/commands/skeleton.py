"""`dac skeleton`: refresh the configured source index."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy, load_skeleton
from ....adapters.store.skeleton import write_skeleton
from ....engine.skeleton import render_skeleton


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    config = Path(args.config) if args.config else None
    policy = load_policy(project, config)
    output, cluster_map = load_skeleton(project, config)
    write_skeleton(project, output, render_skeleton(project, policy, cluster_map))
    print(f"wrote {output}")
    return 0

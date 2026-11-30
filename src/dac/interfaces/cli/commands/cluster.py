"""`dac cluster`: Louvain communities from the import graph or git co-change (advisory)."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.cluster import cluster
from ....engine.scan import scan
from ...report import cluster as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    result = cluster(project, scan(project, policy), policy,
                     "cochange" if args.cochange else "graph", args.history)
    print(report.render_json(result) if args.json else report.render_text(result))
    return 0

"""`dac dsm`: the partitioned dependency matrix as text or a standalone HTML table."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.scan import scan
from ...report import dsm


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    print(dsm.render_html(graph, policy) if args.html else dsm.render_text(graph, policy))
    return 0

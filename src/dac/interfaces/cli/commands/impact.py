"""`dac impact MODULE`: the direct and transitive dependants of a module, by layer."""

import argparse
import json
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.impact import impact, impact_text
from ....engine.scan import scan, scan_external


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    external = scan_external(project, policy, graph) if args.outside else ()
    report = impact(graph, policy, args.module, external)
    print(json.dumps(report, indent=2) if args.json else impact_text(report))
    return 0

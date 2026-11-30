"""`dac quality`: the project's ruff and basedpyright findings, mapped onto its layers.

Exit 1 when a reference does not resolve (the failure a move must never leave behind) or a
configured tool could not run; style and type findings are reported, not enforced here.
"""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.quality import assess_quality, classify_references, run_tools
from ....engine.scan import scan
from ...report import quality as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    runs = classify_references(project, policy, graph, run_tools(project, policy))
    result = assess_quality(graph, policy, runs)
    print(report.render_json(result) if args.json else report.render_text(result))
    failed = bool(result.broken_references) or any(run.unavailable for run in result.runs)
    return 1 if failed else 0

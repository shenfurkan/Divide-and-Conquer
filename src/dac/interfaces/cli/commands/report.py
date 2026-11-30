"""`dac report`: the architecture report as Markdown, DOT or Mermaid."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....engine.scan import scan
from ...report import graph as graph_report
from ...report import markdown

RENDERERS = {"markdown": markdown.render_markdown, "dot": graph_report.render_dot,
             "mermaid": graph_report.render_mermaid}


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    print(RENDERERS[args.format](scan(project, policy), policy))
    return 0

"""`dac inventory`: refresh the configured static source/test navigation."""

import argparse
import json
from pathlib import Path

from ....adapters.store.config_file import load_inventory, load_policy
from ....adapters.store.skeleton import write_configured_output
from ....engine.inventory import render_inventory


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    config = Path(args.config) if args.config else None
    policy = load_policy(project, config)
    settings = load_inventory(project, config)
    text = json.dumps(render_inventory(project, policy, settings), indent=2) + "\n"
    write_configured_output(project, settings.output, text, "inventory output")
    print(f"wrote {settings.output}")
    return 0

"""`dac map`: the project map as one self-contained HTML page, or its model as JSON."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_flow, load_policy
from ....core.errors import ConfigError
from ....engine.map import build_map
from ...report import map_html


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    config = Path(args.config) if args.config else None
    model = build_map(project, load_policy(project, config), load_flow(project, config))
    text = map_html.render_json(model) if args.json else map_html.render_html(model)
    if args.output is None:
        print(text)
        return 0
    output = Path(args.output).resolve()
    # AGENTS.md section 2: analysis never writes into the analysed project.
    if output == project or project in output.parents:
        raise ConfigError(f"{args.output}: inside the analysed project; dac map writes only "
                          "outside it (choose another --output, or use stdout)")
    output.write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0

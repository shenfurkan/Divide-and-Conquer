"""`dac trend`: architecture metrics per git commit, read without touching the working tree."""

import argparse
from pathlib import Path

from ....engine.trend import trend
from ...report import trend as report


def run(args: argparse.Namespace) -> int:
    points = trend(Path(args.project).resolve(), args.limit,
                   Path(args.config) if args.config else None)
    print(report.render_json(points) if args.json else report.render_text(points))
    return 0

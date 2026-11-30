"""`dac mcp`: the MCP server on stdin/stdout (JSON-RPC 2.0, newline-delimited)."""

import argparse
from pathlib import Path

from ...mcp.server import serve


def run(args: argparse.Namespace) -> int:
    serve(Path(args.config) if args.config else None)
    return 0

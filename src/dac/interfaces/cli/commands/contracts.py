"""`dac contracts`: evaluate import-linter or tach contracts on the scanned graph."""

import argparse
from pathlib import Path

from ....adapters.store.config_file import load_policy
from ....adapters.store.contracts_file import read_contracts
from ....engine.contracts import evaluate_contracts
from ....engine.scan import scan
from ...report import contracts as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    contract_set = read_contracts(project)
    result = evaluate_contracts(scan(project, policy), policy, contract_set)
    print(report.render_json(result) if args.json else report.render_text(result))
    return 0 if result.ok else 1

"""`dac check`: the CI and pre-commit gate, and the sole baseline writer.

`--tighten-baseline` creates the baseline on first use (a legacy project adopts the ratchet by
accepting today's violations once) and afterwards only removes entries that no longer occur.
New violations are never accepted by tightening; a partial `--files` run cannot write at all.
"""

import argparse
from dataclasses import replace
from pathlib import Path

from ....adapters.store.baseline import read_baseline, write_baseline
from ....adapters.store.config_file import load_policy
from ....core.errors import ConfigError
from ....engine.check import CheckResult, run_check, summarize
from ....engine.scan import scan
from ...report import json_report, text


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    violations = run_check(graph, policy)
    baseline_path = project / policy.baseline if policy.baseline is not None else None
    partial = args.files is not None
    if partial:
        wanted = {_project_relative(project, name) for name in args.files}
        violations = tuple(replace(violation, spans=spans) for violation in violations
                           if (spans := tuple(span for span in violation.spans
                                              if span.path in wanted)))
    if args.tighten_baseline and partial:
        # A baseline written from a file subset would silently drop accepted entries.
        raise ConfigError("--tighten-baseline needs the whole project; drop --files")
    baseline = None if args.no_baseline else read_baseline(baseline_path)
    created = False
    if args.tighten_baseline and baseline_path is None:
        raise ConfigError(f"{policy.origin}: baseline is disabled; remove --tighten-baseline")
    if args.tighten_baseline and baseline_path is not None and baseline is None:
        baseline = frozenset(violation.key for violation in violations)
        write_baseline(baseline_path, baseline)
        created = True
    result = CheckResult(violations, baseline, partial)
    summary = summarize(graph)
    if args.json:
        print(json_report.render(result, summary, policy.as_dict()))
    else:
        print(text.render(result, summary))
    if created:
        print(f"baseline created: {len(baseline or ())} violation(s) accepted in "
              f"{policy.baseline}")
    elif args.tighten_baseline and baseline_path is not None:
        present = {violation.key for violation in violations}
        kept = (baseline or frozenset()) & present
        write_baseline(baseline_path, kept)
        print(f"baseline tightened: {len((baseline or frozenset()) - kept)} resolved key(s) "
              f"removed, {len(kept)} kept, {len(present - (baseline or frozenset()))} new "
              "key(s) not accepted")
    return 0 if result.ok else 1


def _project_relative(project: Path, name: str) -> str:
    path = Path(name)
    absolute = path if path.is_absolute() else Path.cwd() / path
    try:
        return absolute.resolve().relative_to(project).as_posix()
    except ValueError:
        return path.as_posix()  # outside the project: cannot match any span

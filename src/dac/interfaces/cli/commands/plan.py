"""`dac plan check/status/compare/briefs`: plan analysis and generated owner briefs.

`check`: exit 1 when the plan has errors or the target tree has violations; warnings (unplaced
flat modules, weak names) are reported and do not fail. `status`: exit 1 when a step is lost,
or, with `--require-done`, when any step is not done. `compare`: both plans against one scan,
metrics and violations side by side; the table is an analysis, so it exits 0. `briefs`: N
disjoint owner briefs, printed as Markdown; nothing is written.
"""

import argparse
from pathlib import Path

from ....adapters.repo.environment import installed_top_level_names
from ....adapters.store.config_file import load_policy
from ....adapters.store.plan_file import read_plan
from ....engine.plan.briefs import build_briefs
from ....engine.plan.check import check_plan
from ....engine.plan.compare import compare_plans
from ....engine.plan.status import StepState, plan_status
from ....engine.scan import scan, scan_external
from ...report import briefs as briefs_report
from ...report import compare as compare_report
from ...report import plan as report


def run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    policy = load_policy(project, Path(args.config) if args.config else None)
    graph = scan(project, policy)
    if args.plan_command == "compare":
        comparison = compare_plans(graph, policy, read_plan(Path(args.plans[0])),
                                   read_plan(Path(args.plans[1])), installed_top_level_names())
        print(compare_report.render_json(comparison) if args.json
              else compare_report.render_text(comparison))
        return 0
    plan = read_plan(Path(args.plan))
    if args.plan_command == "status":
        status = plan_status(graph, policy, plan)
        print(report.render_status_json(status) if args.json
              else report.render_status_text(status))
        lost = any(step.state is StepState.LOST for step in status.steps)
        return 1 if lost or (args.require_done and not status.complete) else 0
    external = scan_external(project, policy, graph) if args.outside else ()
    if args.plan_command == "briefs":
        briefs = build_briefs(graph, policy, plan, args.owners, installed_top_level_names(),
                              external, args.runtime_init)
        print(briefs_report.render_json(briefs) if args.json
              else briefs_report.render_text(briefs))
        return 0
    result = check_plan(graph, policy, plan, installed_top_level_names(), external,
                        args.runtime_init)
    print(report.render_json(result) if args.json else report.render_text(result))
    return 0 if result.ok else 1

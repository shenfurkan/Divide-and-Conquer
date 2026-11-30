"""`dac` command line.

Commands are dispatched lazily: the parser is built here, and a command's module is imported
only when that command runs, so `dac --help` stays cheap as later commands grow heavy
dependencies (LibCST for `move`).

Exit codes: 0 passed, 1 violations found, 2 usage or configuration error, 3 internal error.
"""

import argparse
import importlib
import sys
import traceback

from ... import __version__
from ...core.errors import DacError

_HANDLERS = {"check": "dac.interfaces.cli.commands.check",
             "skeleton": "dac.interfaces.cli.commands.skeleton",
             "inventory": "dac.interfaces.cli.commands.inventory",
             "stats": "dac.interfaces.cli.commands.stats",
             "quality": "dac.interfaces.cli.commands.quality",
             "names": "dac.interfaces.cli.commands.names",
             "impact": "dac.interfaces.cli.commands.impact",
             "contracts": "dac.interfaces.cli.commands.contracts",
             "report": "dac.interfaces.cli.commands.report",
             "dsm": "dac.interfaces.cli.commands.dsm",
             "map": "dac.interfaces.cli.commands.map",
             "trend": "dac.interfaces.cli.commands.trend",
             "mcp": "dac.interfaces.cli.commands.mcp",
             "cluster": "dac.interfaces.cli.commands.cluster",
             "place": "dac.interfaces.cli.commands.place",
             "move": "dac.interfaces.cli.commands.move",
             "verify": "dac.interfaces.cli.commands.verify",
             "plan": "dac.interfaces.cli.commands.plan"}


_CONFIG = argparse.ArgumentParser(add_help=False)
_CONFIG.add_argument("--config", default=None, metavar="PATH",
                     help="policy TOML file; wins over dac.toml and pyproject.toml")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dac", description="Divide and Conquer: plan, move and prove modularisations.")
    parser.add_argument("--version", action="version", version=f"dac {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    check = commands.add_parser(
        "check", parents=[_CONFIG],
        help="check imports, layers, cycles and module shape against the project policy")
    check.add_argument("--project", default=".", help="project directory (default: .)")
    check.add_argument("--json", action="store_true", help="print the machine-readable report")
    check.add_argument("--files", nargs="*", metavar="FILE",
                       help="report only violations located in these files (pre-commit passes "
                            "the changed files); the whole project is still scanned")
    ratchet = check.add_mutually_exclusive_group()
    ratchet.add_argument("--tighten-baseline", action="store_true",
                         help="create the baseline if absent, or remove entries that no longer "
                              "occur; new violations are reported but never accepted")
    ratchet.add_argument("--no-baseline", action="store_true",
                         help="ignore the baseline and report every violation")
    skeleton = commands.add_parser(
        "skeleton", parents=[_CONFIG], help="refresh the configured text source index")
    skeleton.add_argument("--project", default=".", help="project directory (default: .)")
    inventory = commands.add_parser(
        "inventory", parents=[_CONFIG],
        help="refresh the configured static source/test navigation (JSON)")
    inventory.add_argument("--project", default=".", help="project directory (default: .)")
    stats = commands.add_parser(
        "stats", parents=[_CONFIG],
        help="print architecture metrics (cycles, propagation cost, sizes) "
             "for three graph scopes")
    stats.add_argument("--project", default=".", help="project directory (default: .)")
    stats.add_argument("--json", action="store_true", help="print the machine-readable report")
    quality = commands.add_parser(
        "quality", parents=[_CONFIG],
        help="run the project's ruff and basedpyright and map their findings onto the layers")
    quality.add_argument("--project", default=".", help="project directory (default: .)")
    quality.add_argument("--json", action="store_true", help="print the machine-readable report")
    names = commands.add_parser(
        "names", parents=[_CONFIG],
        help="audit module names and propose family packages for a package's flat modules")
    names.add_argument("--project", default=".", help="project directory (default: .)")
    names.add_argument("--package", default=None,
                       help="package whose flat modules to group (root-relative; default: root)")
    names.add_argument("--min-size", type=int, default=2,
                       help="smallest family that becomes a package (default: 2)")
    names.add_argument("--json", action="store_true", help="print the machine-readable report")
    impact = commands.add_parser(
        "impact", parents=[_CONFIG],
        help="list the modules that depend on MODULE, directly and transitively, grouped by layer")
    impact.add_argument("module", help="module name (root-relative or absolute)")
    impact.add_argument("--project", default=".", help="project directory (default: .)")
    impact.add_argument("--outside", action="store_true",
                        help="also list imports of the affected modules from import_roots "
                             "(tests, scripts)")
    impact.add_argument("--json", action="store_true", help="print the machine-readable report")
    contracts = commands.add_parser("contracts", parents=[_CONFIG],
        help="evaluate import-linter or tach contracts on the import graph")
    contracts.add_argument("--project", default=".", help="project directory (default: .)")
    contracts.add_argument("--json", action="store_true",
                           help="print the machine-readable report")
    report = commands.add_parser("report", parents=[_CONFIG],
        help="architecture report as Markdown (default), DOT or Mermaid")
    report.add_argument("--project", default=".", help="project directory (default: .)")
    report.add_argument("--format", default="markdown", choices=("markdown", "dot", "mermaid"),
                        help="output format (default: markdown)")
    dsm = commands.add_parser("dsm", parents=[_CONFIG],
        help="partitioned dependency matrix: packages as rows and columns, cycles as "
             "adjacent blocks")
    dsm.add_argument("--project", default=".", help="project directory (default: .)")
    dsm.add_argument("--html", action="store_true",
                     help="print a standalone HTML table instead of text")
    site = commands.add_parser("map", parents=[_CONFIG],
        help="one self-contained HTML page: the declared flow, packages in their layers, "
             "each package's modules and dependencies, and search")
    site.add_argument("--project", default=".", help="project directory (default: .)")
    site.add_argument("--output", metavar="FILE",
                      help="write the page to FILE (outside the project) instead of stdout")
    site.add_argument("--json", action="store_true", help="print the map model instead")
    trend = commands.add_parser("trend", parents=[_CONFIG],
        help="architecture metrics for the last commits, each measured on that "
             "commit's tracked tree (the working tree is never changed)")
    trend.add_argument("--project", default=".", help="project directory (default: .)")
    trend.add_argument("--limit", type=int, default=20,
                       help="how many commits to measure, newest first (default: 20)")
    trend.add_argument("--json", action="store_true",
                       help="print the machine-readable report")
    commands.add_parser(
        "mcp", parents=[_CONFIG],
        help="run the MCP server on stdin/stdout (tools: check, stats, impact, plan_check, move, "
             "verify, plan_briefs)")
    cluster = commands.add_parser("cluster", parents=[_CONFIG],
        help="propose package clusters from the import graph or git co-change "
             "(advisory; agreement with today's packages is reported)")
    cluster.add_argument("--project", default=".", help="project directory (default: .)")
    cluster.add_argument("--cochange", action="store_true",
                         help="cluster files that commits change together instead of imports")
    cluster.add_argument("--history", type=int, default=200,
                         help="how many commits the co-change source reads (default: 200)")
    cluster.add_argument("--json", action="store_true",
                         help="print the machine-readable report")
    place = commands.add_parser("place", parents=[_CONFIG],
        help="draft a move plan from placement rules and the import graph "
             "(nothing is written)")
    place.add_argument("--project", default=".", help="project directory (default: .)")
    place.add_argument("--rules", default=None,
                       help="TOML file of [[rules]] (match, target) and [pins]")
    place.add_argument("--json", action="store_true",
                       help="print the machine-readable draft plan")
    move = commands.add_parser("move", parents=[_CONFIG],
        help="rewrite imports and exact string references for a plan; a dry run "
             "prints a unified diff, --apply writes (git is the undo)")
    move.add_argument("plan", help="plan file (JSON, schema dac-plan/1)")
    move.add_argument("--project", default=".", help="project directory (default: .)")
    move.add_argument("--apply", action="store_true",
                      help="write the move; refused unless the target's git tree is clean")
    move.add_argument("--json", action="store_true", help="print the machine-readable report")
    verify = commands.add_parser("verify", parents=[_CONFIG],
        help="prove a moved tree against the commit before the move: definition "
             "identity, docstrings, stale imports and patch strings, layers, imports")
    verify.add_argument("plan", help="plan file (JSON, schema dac-plan/1)")
    verify.add_argument("--project", default=".", help="project directory (default: .)")
    verify.add_argument("--before", default="HEAD",
                        help="git revision to compare with, read through git archive "
                             "(default: HEAD)")
    verify.add_argument("--imports", default="moved", choices=("moved", "all", "none"),
                         help="project code to import: moved (default), all, or none (static)")
    verify.add_argument("--json", action="store_true", help="print the machine-readable report")
    plan = commands.add_parser("plan", help="work with a move plan (dac-plan/1)")
    plan_commands = plan.add_subparsers(dest="plan_command", required=True, metavar="ACTION")
    plan_check = plan_commands.add_parser("check", parents=[_CONFIG],
        help="apply the plan to the import graph (no file changes) and check the "
             "target tree: collisions, names, unplaced modules, layers and cycles")
    plan_check.add_argument("plan", help="plan file (JSON, schema dac-plan/1)")
    plan_check.add_argument("--project", default=".", help="project directory (default: .)")
    plan_check.add_argument("--runtime-init", action="store_true",
                            help="also check the package-initialiser edges Python runs on the "
                                 "way to an import")
    plan_check.add_argument("--outside", action="store_true",
                            help="also list edits in import_roots files (tests, scripts)")
    plan_check.add_argument("--json", action="store_true",
                            help="print the machine-readable report")
    plan_status = plan_commands.add_parser("status", parents=[_CONFIG],
        help="how far the plan is carried out in today's tree: each step done, "
             "pending, duplicated (both paths exist) or lost (neither exists)")
    plan_status.add_argument("plan", help="plan file (JSON, schema dac-plan/1)")
    plan_status.add_argument("--project", default=".", help="project directory (default: .)")
    plan_status.add_argument("--json", action="store_true",
                             help="print the machine-readable report")
    plan_status.add_argument("--require-done", action="store_true",
                             help="exit 1 unless every step is done (a CI gate for the end of "
                                  "a migration)")
    plan_compare = plan_commands.add_parser("compare", parents=[_CONFIG],
        help="check two plans against the same project and show their metrics and "
             "violations side by side")
    plan_compare.add_argument("plans", nargs=2, metavar="PLAN",
                              help="two plan files (JSON, schema dac-plan/1)")
    plan_compare.add_argument("--project", default=".", help="project directory (default: .)")
    plan_compare.add_argument("--json", action="store_true",
                              help="print the machine-readable report")
    plan_briefs = plan_commands.add_parser("briefs", parents=[_CONFIG],
        help="split a plan into N disjoint owner briefs (printed, nothing written)")
    plan_briefs.add_argument("plan", help="plan file (JSON, schema dac-plan/1)")
    plan_briefs.add_argument("--project", default=".", help="project directory (default: .)")
    plan_briefs.add_argument("--owners", type=int, default=1,
                             help="number of disjoint briefs (default: 1)")
    plan_briefs.add_argument("--runtime-init", action="store_true",
                             help="also account for package-initialiser edges")
    plan_briefs.add_argument("--outside", action="store_true",
                             help="also list edits in import_roots files (tests, scripts)")
    plan_briefs.add_argument("--json", action="store_true",
                             help="print the machine-readable report")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        handler = importlib.import_module(_HANDLERS[args.command])
        return handler.run(args)
    except DacError as error:
        print(f"dac: error: {error}", file=sys.stderr)
        return 2
    except Exception:  # noqa: BLE001 - the exit-code contract separates crashes from findings
        traceback.print_exc()
        return 3

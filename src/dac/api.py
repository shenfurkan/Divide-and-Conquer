"""The library interface: every `dac` command as a function that returns its result object.

    import dac.api
    result = dac.api.check("path/to/project")
    if not result.ok:
        for violation in result.new:
            print(violation.message, violation.spans[0])

Each function reads the project's `[tool.dac]` table (or `dac.toml`), exactly as the command
line does, and raises `dac.api.DacError` (a `ConfigError` or `ScanError`) when it cannot run.
Nothing here prints or exits; the result types are frozen dataclasses. The interface is
experimental until version 1.0: names may change, and the changelog will say so.
"""

from collections.abc import Set
from os import PathLike
from pathlib import Path

from .adapters.repo.environment import installed_top_level_names
from .adapters.store.baseline import read_baseline
from .adapters.store.config_file import load_flow, load_policy
from .adapters.store.contracts_file import read_contracts
from .adapters.store.plan_file import read_plan
from .adapters.store.rules_file import read_rules
from .core.errors import ConfigError, DacError, ScanError
from .core.model.graph import ReferenceGraph
from .core.plan.policy import CheckPolicy
from .engine.check import CheckResult, Violation, run_check
from .engine.cluster import ClusterReport
from .engine.cluster import cluster as _cluster
from .engine.contracts import ContractReport, evaluate_contracts
from .engine.impact import impact as _impact
from .engine.map import MapModel, build_map
from .engine.move.apply import apply_move
from .engine.move.compute import MoveComputation, compute_move
from .engine.naming import NamingReport, name_report
from .engine.place import PlaceReport
from .engine.place import place as _place
from .engine.plan.briefs import BriefsReport
from .engine.plan.briefs import build_briefs as _build_briefs
from .engine.plan.check import PlanReport, check_plan
from .engine.plan.compare import PlanComparison, compare_plans
from .engine.plan.status import PlanStatus
from .engine.plan.status import plan_status as _plan_status
from .engine.quality import QualityReport, assess_quality, classify_references, run_tools
from .engine.scan import scan as _scan
from .engine.scan import scan_external
from .engine.stats import Stats, compute_stats
from .engine.trend import TrendPoint
from .engine.trend import trend as _trend
from .engine.verify.verify import VerifyReport
from .engine.verify.verify import verify_plan as _verify_plan
from .interfaces.report import dsm as _dsm
from .interfaces.report import graph as _graph_report
from .interfaces.report import markdown as _markdown_report
from .kernels.placement.rules import PlacementRules

__all__ = [
    "BriefsReport",
    "CheckPolicy",
    "CheckResult",
    "ClusterReport",
    "ConfigError",
    "ContractReport",
    "DacError",
    "MapModel",
    "MoveComputation",
    "NamingReport",
    "PlaceReport",
    "PlanComparison",
    "PlanReport",
    "PlanStatus",
    "QualityReport",
    "ReferenceGraph",
    "ScanError",
    "Stats",
    "TrendPoint",
    "VerifyReport",
    "Violation",
    "check",
    "cluster",
    "contracts",
    "dsm",
    "impact",
    "load",
    "map_model",
    "move",
    "names",
    "place",
    "plan_briefs",
    "plan_check",
    "plan_compare",
    "plan_status",
    "quality",
    "report",
    "stats",
    "trend",
    "verify",
]

Project = str | PathLike[str]


def load(project: Project = ".") -> tuple[CheckPolicy, ReferenceGraph]:
    """The project's validated policy and its reference graph (one scan)."""
    root = Path(project).resolve()
    policy = load_policy(root)
    return policy, _scan(root, policy)


def check(project: Project = ".", *, use_baseline: bool = True) -> CheckResult:
    """`dac check`: layer, registration, deprecation and cycle violations.

    With `use_baseline`, `result.new` holds only violations not accepted in the baseline file.
    """
    root = Path(project).resolve()
    policy, graph = load(root)
    baseline = read_baseline(root / policy.baseline) if use_baseline and policy.baseline else None
    return CheckResult(run_check(graph, policy), baseline)


def stats(project: Project = ".") -> Stats:
    """`dac stats`: sizes, cycles and propagation cost in three graph scopes."""
    policy, graph = load(project)
    return compute_stats(graph, policy)


def impact(project: Project = ".", module: str = "", outside: bool = False) -> dict:
    """`dac impact`: who depends on `module`, directly and transitively, grouped by layer.

    `module` is root-relative (`kernels.metrics`) or absolute (`pkg.kernels.metrics`).
    `outside` adds imports of the affected modules from the configured `import_roots`.
    """
    policy, graph = load(project)
    external = scan_external(Path(project).resolve(), policy, graph) if outside else ()
    return _impact(graph, policy, module, external)


def contracts(project: Project = ".") -> ContractReport:
    """`dac contracts`: evaluate the project's import-linter or tach contracts."""
    policy, graph = load(project)
    return evaluate_contracts(graph, policy, read_contracts(Path(project).resolve()))


def report(project: Project = ".", fmt: str = "markdown") -> str:
    """`dac report`: the architecture report as Markdown, DOT or Mermaid text."""
    renderers = {"markdown": _markdown_report.render_markdown, "dot": _graph_report.render_dot,
                 "mermaid": _graph_report.render_mermaid}
    policy, graph = load(project)
    return renderers[fmt](graph, policy)


def dsm(project: Project = ".", html: bool = False) -> str:
    """`dac dsm`: the partitioned dependency matrix as text or a standalone HTML table."""
    policy, graph = load(project)
    return (_dsm.render_html if html else _dsm.render_text)(graph, policy)


def map_model(project: Project = ".") -> MapModel:
    """`dac map --json`: packages, modules, outlines, dependencies, layers and the flow."""
    root = Path(project).resolve()
    policy, graph = load(root)
    return build_map(root, policy, load_flow(root), graph)


def trend(project: Project = ".", limit: int = 20) -> tuple[TrendPoint, ...]:
    """`dac trend`: metrics per git commit, oldest first, read from tracked trees only."""
    return _trend(Path(project), limit)


def cluster(project: Project = ".", source: str = "graph",
            limit: int = 200) -> ClusterReport:
    """`dac cluster`: Louvain communities from imports or co-change, with TurboMQ and ARI."""
    policy, graph = load(project)
    return _cluster(Path(project), graph, policy, source, limit)


def quality(project: Project = ".") -> QualityReport:
    """`dac quality`: the project's configured ruff and basedpyright findings, by layer.

    Runs external tools in subprocesses; a tool that cannot run is reported in `runs`.
    """
    root = Path(project).resolve()
    policy, graph = load(root)
    return assess_quality(graph, policy,
                          classify_references(root, policy, graph, run_tools(root, policy)))


def names(project: Project = ".", package: str | None = None, min_size: int = 2,
          third_party: Set[str] | None = None) -> NamingReport:
    """`dac names`: name problems and family-package proposals for `package`'s flat modules.

    `third_party` defaults to the top-level names installed in the running interpreter.
    """
    policy, graph = load(project)
    installed = installed_top_level_names() if third_party is None else third_party
    return name_report(graph, policy, package, installed, min_size)


def place(project: Project = ".", rules: Project | None = None,
          third_party: Set[str] | None = None) -> PlaceReport:
    """`dac place`: a draft `dac-plan/1` from placement rules and the import graph.

    `rules` is an optional TOML file of `[[rules]]` and `[pins]`; without it the greedy solver
    places only unregistered modules from their edge bounds. Nothing is written.
    """
    policy, graph = load(project)
    parsed = read_rules(Path(rules)) if rules else PlacementRules()
    installed = installed_top_level_names() if third_party is None else third_party
    return _place(graph, policy, parsed, installed)


def plan_check(plan: Project, project: Project = ".",
               third_party: Set[str] | None = None, runtime_init: bool = False,
               outside: bool = False) -> PlanReport:
    """`dac plan check`: apply a `dac-plan/1` file to the graph and check the target tree.

    `runtime_init` adds package-initialiser edges; `outside` adds import_roots edits.
    """
    root = Path(project).resolve()
    policy = load_policy(root)
    graph = _scan(root, policy)
    installed = installed_top_level_names() if third_party is None else third_party
    external = scan_external(root, policy, graph) if outside else ()
    return check_plan(graph, policy, read_plan(Path(plan)), installed, external, runtime_init)


def plan_status(plan: Project, project: Project = ".") -> PlanStatus:
    """`dac plan status`: each plan step done, pending, duplicated or lost in today's tree."""
    policy, graph = load(project)
    return _plan_status(graph, policy, read_plan(Path(plan)))


def plan_compare(plan_a: Project, plan_b: Project, project: Project = ".",
                 third_party: Set[str] | None = None) -> PlanComparison:
    """`dac plan compare`: metrics and violation differences of two plans on one graph."""
    policy, graph = load(project)
    installed = installed_top_level_names() if third_party is None else third_party
    return compare_plans(graph, policy, read_plan(Path(plan_a)), read_plan(Path(plan_b)),
                         frozenset(installed))


def move(plan: Project, project: Project = ".", *, apply: bool = False,
         third_party: Set[str] | None = None) -> MoveComputation:
    """`dac move`: compute a plan's rewritten tree; `apply` writes it after a clean-git check.

    A dry run (`apply=False`) never writes. The computation refuses a target tree with plan
    errors or architecture violations before either path.
    """
    root = Path(project).resolve()
    policy, graph = load(root)
    installed = installed_top_level_names() if third_party is None else third_party
    computation = compute_move(root, policy, graph, read_plan(Path(plan)), frozenset(installed))
    if apply:
        base = root / policy.source_dir / policy.root_package if policy.source_dir \
            else root / policy.root_package
        apply_move(root, computation, base)
    return computation


def verify(plan: Project, project: Project = ".", *, before: str = "HEAD",
           imports: str = "moved") -> VerifyReport:
    """`dac verify`: compare the current tree with `before` and report every M4 finding.

    The old tree is read through `git archive`. Import checks run project code in the
    working tree, so use `imports="none"` for a static check. Other choices are `moved`
    (default) and `all`.
    """
    policy, graph = load(project)
    return _verify_plan(Path(project).resolve(), policy, graph, read_plan(Path(plan)),
                        before, imports)


def plan_briefs(plan: Project, project: Project = ".", *, owners: int = 1,
                outside: bool = False, runtime_init: bool = False,
                third_party: Set[str] | None = None) -> BriefsReport:
    """`dac plan briefs`: N disjoint owner briefs for a plan; nothing is written."""
    root = Path(project).resolve()
    policy = load_policy(root)
    graph = _scan(root, policy)
    installed = installed_top_level_names() if third_party is None else third_party
    external = scan_external(root, policy, graph) if outside else ()
    return _build_briefs(graph, policy, read_plan(Path(plan)), owners, frozenset(installed),
                         external, runtime_init)

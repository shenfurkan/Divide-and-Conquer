"""`dac verify`: prove a moved tree against the commit it came from.

The old tree is materialised read-only from git (`--before`, default HEAD), never checked out.
For every moved module the old and new definitions are compared (identity, docstrings), the
current tree is scanned for imports and patch strings that still name an old module, the layer
policy is checked on the real tree, and fresh processes import the moved modules in several
orders. A finding is an error; `--json` prints the `dac-verify/1` payload.
"""

from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType

from ...adapters.git.history import snapshot
from ...adapters.repo.discover import discover_external_files
from ...adapters.repo.source_text import read_source
from ...adapters.runners.imports import fresh_import
from ...adapters.store.config_file import load_policy
from ...core.errors import ConfigError
from ...core.ids import is_within, relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy
from ...syntax.imports.collect import collect_imports
from ...syntax.strings.detect import Confidence, detect_strings
from ..check import run_check
from ..scan import scan
from .documentation import compare as compare_documentation
from .identity import compare as compare_identity

_INTERCEPTION = {"mock_patch", "monkeypatch", "importlib", "dunder_import"}


@dataclass(frozen=True, slots=True, order=True)
class Finding:
    check: str
    severity: str
    module: str
    message: str
    path: str = ""
    line: int = 0
    expected: str = ""
    actual: str = ""


@dataclass(frozen=True)
class VerifyReport:
    before: str
    modules_compared: int
    findings: tuple[Finding, ...]

    @property
    def ok(self) -> bool:
        return not any(finding.severity == "error" for finding in self.findings)


def verify_plan(project: Path, policy: CheckPolicy, graph: ReferenceGraph, plan: MovePlan,
                before: str = "HEAD", imports: str = "moved",
                timeout: float = 60.0) -> VerifyReport:
    """Every M4 check on the current tree; `imports` is `moved`, `all` or `none`."""
    if imports not in ("moved", "all", "none"):
        raise ConfigError(f"imports must be moved, all or none, not {imports!r}")
    root = policy.root_package
    findings: list[Finding] = []
    compared = 0
    with snapshot(project, before) as old_root:
        old_policy = load_policy(old_root)
        old_graph = scan(old_root, old_policy)
        moved = _moved(old_graph, plan, root)
        if not moved:
            raise ConfigError(f"the plan's moves are not present in {before}")
        compared = _compare_trees(project, old_root, old_graph, graph, moved, findings)
    moved_names = set(moved)
    findings += _stale_imports(project, policy, graph, moved_names)
    findings += _interceptions(project, policy, graph, moved_names)
    findings += _architecture(graph, policy, plan)
    if imports != "none":
        modules = _import_modules(graph, moved, imports, root)
        source = project / policy.source_dir if policy.source_dir else project
        for failure in fresh_import(project, source, modules, timeout):
            findings.append(Finding("fresh_import", "error", failure.module,
                                    f"import order {failure.order}: {failure.message}"))
    return VerifyReport(before, compared, tuple(sorted(set(findings))))


def _moved(graph: ReferenceGraph, plan: MovePlan, root: str) -> dict[str, str]:
    """Old absolute module name -> new absolute name, for the modules `plan` moves."""
    result = {}
    for name in graph.modules:
        if name == root:
            continue
        short = relative_to(name, root)
        new_short = plan.destination(short)
        if new_short != short:
            result[name] = f"{root}.{new_short}"
    return result


def _compare_trees(project: Path, old_root: Path, old_graph: ReferenceGraph,
                   graph: ReferenceGraph, moved: dict[str, str],
                   findings: list[Finding]) -> int:
    compared = 0
    old_modules = sorted(moved)
    new_modules = sorted(moved.values())
    for old_name in old_modules:
        new_abs = moved[old_name]
        old_facts = old_graph.modules[old_name]
        new_facts = graph.modules.get(new_abs)
        if new_facts is None:
            findings.append(Finding("identity", "error", new_abs,
                                    f"moved module {old_name} is missing from the current tree"))
            continue
        old_text = read_source(old_root / old_facts.path)
        new_text = read_source(project / new_facts.path)
        compared += 1
        for problem in compare_identity(old_text, new_text, old_modules, new_modules, new_abs):
            findings.append(Finding("identity", "error", problem.module, problem.message,
                                    new_facts.path, expected=problem.expected,
                                    actual=problem.actual))
        for problem in compare_documentation(old_text, new_text, new_abs):
            findings.append(Finding("documentation", "error", problem.module, problem.message,
                                    new_facts.path))
    return compared


def _stale_imports(project: Path, policy: CheckPolicy, graph: ReferenceGraph,
                   moved: set[str]) -> list[Finding]:
    findings = []
    for name, facts in graph.modules.items():
        findings += _stale_in_file(project, facts.path, name, facts.is_package, moved)
    for external in discover_external_files(project, policy.import_roots, policy.exclude):
        findings += _stale_in_file(project, external.display, external.module,
                                   external.is_package, moved)
    return findings


def _stale_in_file(project: Path, path: str, module: str, is_package: bool,
                   moved: set[str]) -> list[Finding]:
    text = read_source(project / path)
    findings = []
    for reference in collect_imports(text, module, is_package, path):
        hit = next((candidate for candidate in reference.candidates if candidate in moved), None)
        if hit is not None:
            findings.append(Finding("reference", "error", module,
                                    f"still imports the moved module {hit}", path, reference.line))
    return findings


def _interceptions(project: Path, policy: CheckPolicy, graph: ReferenceGraph,
                   moved: set[str]) -> list[Finding]:
    old = {name: name for name in moved}
    findings = []
    sources = [facts.path for facts in graph.modules.values()]
    sources += [external.display
                for external in discover_external_files(project, policy.import_roots,
                                                        policy.exclude)]
    for path in sources:
        text = read_source(project / path)
        for reference in detect_strings(text, old, path):
            if reference.confidence is not Confidence.EXACT:
                continue
            if reference.via not in _INTERCEPTION:
                continue
            findings.append(Finding(
                "interception", "error", path,
                f"{reference.via} target {reference.value!r} names a moved module",
                path, reference.line))
    return findings


def _architecture(graph: ReferenceGraph, policy: CheckPolicy,
                  plan: MovePlan) -> list[Finding]:
    target = replace(policy, layers=plan.layers or policy.layers,
                     exempt=frozenset(plan.destination(name) if name else name
                                      for name in policy.exempt),
                     deprecated=MappingProxyType({}))
    return [Finding("architecture", "error", violation.key, violation.message)
            for violation in run_check(graph, target)]


def _import_modules(graph: ReferenceGraph, moved: dict[str, str], mode: str,
                    root: str) -> list[str]:
    names = [name for name in graph.modules if name != root]
    if mode == "all":
        return sorted(names)
    prefixes = tuple(sorted(set(moved.values())))
    return sorted(name for name in names
                  if any(is_within(name, prefix) for prefix in prefixes))

"""Use case: map the project's ruff and basedpyright findings onto its architecture.

The tools' own reports list files; this one answers architecture questions: which layers carry
the findings, how much of it is import noise that hides the real dependency graph, and which
references do not resolve at all (after a move, those are the references the move missed).
"""

import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from ..adapters.repo.aliases import is_alias_shim, module_file, top_level_names
from ..adapters.repo.source_text import read_source
from ..adapters.runners.tools import Runner, ToolRun, run_pyright, run_ruff, run_subprocess
from ..core.errors import ScanError
from ..core.model.diagnostic import Category, Diagnostic
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.placement.ranks import RankTable, layer_label
from ..syntax.imports.collect import ImportReference, collect_imports

_TOP_CODES = 10


@dataclass(frozen=True)
class QualityReport:
    runs: tuple[ToolRun, ...]
    by_category: dict[str, int]
    by_layer: dict[str, dict[str, int]]
    top_codes: tuple[tuple[str, str, int], ...]
    broken_references: tuple[Diagnostic, ...]
    via_alias_shims: tuple[Diagnostic, ...]
    outside_root: int


def run_tools(project: Path, policy: CheckPolicy,
              runner: Runner = run_subprocess) -> tuple[ToolRun, ...]:
    """Run each configured tool on the root package directory."""
    target = f"{policy.source_dir}/{policy.root_package}" if policy.source_dir \
        else policy.root_package
    runs = []
    if "ruff" in policy.tools:
        runs.append(run_ruff(project, policy.tools["ruff"], [target], runner))
    if "pyright" in policy.tools:
        runs.append(run_pyright(project, policy.tools["pyright"], [target], runner))
    return tuple(runs)


_MODULE_IN_MESSAGE = re.compile(r'module "([A-Za-z_][\w.]*)"')


def classify_references(project: Path, policy: CheckPolicy, graph: ReferenceGraph,
                        runs: tuple[ToolRun, ...]) -> tuple[ToolRun, ...]:
    """Keep as broken references only the unresolved references a move can cause.

    The referenced module comes from the message (`... of module "x.y"`) or from the import
    statement covering the finding's line. A reference read through an alias shim (a module
    assigning to `sys.modules[__name__]`, adapters.repo.aliases) works at run time and becomes
    `via-alias-shim`. A reference whose modules are all third-party (top-level name not the root
    package and not a package in an import root) cannot be broken by moving project code; it
    becomes `type` (dynamic third-party attributes such as `astropy.constants.M_sun`).
    """
    roots = [project / policy.source_dir if policy.source_dir else project]
    roots += [Path(root) if Path(root).is_absolute() else project / root
              for root in policy.import_roots]
    internal = {policy.root_package.split(".")[0]}
    internal |= top_level_names(roots[1:])
    module_of_path = {facts.path: name for name, facts in graph.modules.items()}
    shim_cache: dict[str, bool] = {}
    imports_cache: dict[str, list[ImportReference]] = {}

    def is_shim(module: str) -> bool:
        if module not in shim_cache:
            path = module_file(roots, module)
            shim_cache[module] = path is not None and is_alias_shim(path)
        return shim_cache[module]

    def imports_of(path: str) -> list[ImportReference]:
        if path not in imports_cache:
            try:
                source = read_source(project / path)
                module = module_of_path.get(path, Path(path).stem)
                imports_cache[path] = collect_imports(source, module, path.endswith("__init__.py"),
                                                      path)
            except ScanError:
                imports_cache[path] = []
        return imports_cache[path]

    def referenced(diagnostic: Diagnostic) -> list[str]:
        named = _MODULE_IN_MESSAGE.findall(diagnostic.message)
        if named:
            return named
        return [candidate for reference in imports_of(diagnostic.path)
                if reference.line <= diagnostic.line <= max(reference.end_line, reference.line)
                for candidate in reference.candidates]

    def category(diagnostic: Diagnostic) -> Category:
        if diagnostic.category is not Category.BROKEN_REFERENCE:
            return diagnostic.category
        modules = referenced(diagnostic)
        if any(is_shim(module) for module in modules):
            return Category.VIA_ALIAS_SHIM
        if modules and all(module.split(".")[0] not in internal for module in modules):
            return Category.TYPE
        return Category.BROKEN_REFERENCE

    return tuple(replace(run, diagnostics=tuple(replace(d, category=category(d))
                                                for d in run.diagnostics))
                 for run in runs)


def assess_quality(graph: ReferenceGraph, policy: CheckPolicy,
                   runs: tuple[ToolRun, ...]) -> QualityReport:
    """Aggregate tool findings by category, by layer and by code."""
    root = policy.root_package
    ranks = RankTable.from_spec(root, policy.layers)
    exempt = frozenset(f"{root}.{name}" if name else root for name in policy.exempt)
    module_of_path = {facts.path: name for name, facts in graph.modules.items()}

    diagnostics = [diagnostic for run in runs for diagnostic in run.diagnostics]
    by_layer: dict[str, Counter[str]] = {}
    outside = 0
    for diagnostic in diagnostics:
        module = module_of_path.get(diagnostic.path)
        if module is None:
            outside += 1
            continue
        label = layer_label(ranks, module, exempt)
        by_layer.setdefault(label, Counter())[diagnostic.category.value] += 1
    codes = Counter((diagnostic.tool, diagnostic.code) for diagnostic in diagnostics)
    return QualityReport(
        runs=runs,
        by_category=dict(sorted(Counter(d.category.value for d in diagnostics).items())),
        by_layer={label: dict(sorted(counts.items()))
                  for label, counts in sorted(by_layer.items())},
        top_codes=tuple((tool, code, count)
                        for (tool, code), count in codes.most_common(_TOP_CODES)),
        broken_references=tuple(sorted(d for d in diagnostics
                                       if d.category is Category.BROKEN_REFERENCE)),
        via_alias_shims=tuple(sorted(d for d in diagnostics
                                     if d.category is Category.VIA_ALIAS_SHIM)),
        outside_root=outside)

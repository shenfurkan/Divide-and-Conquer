"""Use case: build the reference graph of a project."""

from dataclasses import dataclass, replace
from pathlib import Path

from ..adapters.repo.aliases import module_file
from ..adapters.repo.discover import (
    discover_external_files,
    discover_modules,
    has_source_package,
    present_retired_paths,
)
from ..adapters.repo.source_text import read_source
from ..core.errors import ConfigError
from ..core.location import SourceSpan
from ..core.model.edge import Edge, EdgeKind
from ..core.model.graph import ImportTarget, ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..syntax.imports.collect import collect_imports, parse_imports, tree_imports
from ..syntax.shims import module_shim_line


@dataclass(frozen=True, slots=True)
class ExternalReference:
    """An import of a project module from a configured `import_roots` file (tests, scripts)."""

    path: str
    module: str
    line: int
    kind: EdgeKind


def scan(project_dir: Path, policy: CheckPolicy) -> ReferenceGraph:
    """Modules of the root package and the import edges between them.

    A candidate list resolves to its most specific project module. Audited third-party imports
    and unresolved local names are kept separately so they cannot become graph endpoints.
    """
    facts = discover_modules(project_dir, policy.source_dir, policy.root_package, policy.exclude)
    modules = {module.name: module for module in facts}
    edges: list[Edge] = []
    external: set[ImportTarget] = set()
    missing: set[ImportTarget] = set()
    source_root = project_dir / policy.source_dir
    for package in policy.resolve_imports:
        if not has_source_package(source_root, package):
            raise ConfigError(f"{policy.origin}: resolve_imports entry {package!r} matches no "
                              f"package under {source_root}; check the spelling or remove it")
    for module in facts:
        source = read_source(project_dir / module.path)
        tree = parse_imports(source, module.path)
        # An ASCII file without this identifier cannot contain a supported module replacement.
        shim = (module_shim_line(tree) if "__name__" in source or not source.isascii() else None)
        modules[module.name] = replace(module, lines=len(source.splitlines()),
                                       shim_line=shim)
        for reference in tree_imports(tree, module.name, module.is_package, dynamic=True):
            span = SourceSpan(module.path, reference.line, reference.col)
            required = reference.required
            package = required.split(".", 1)[0]
            if package in policy.external_imports:
                external.add(ImportTarget(module.name, required, span))
                first = reference.candidates[0]
                if first.startswith(required + ".") and first.rsplit(".", 1)[1].startswith("_"):
                    external.add(ImportTarget(module.name, first, span))
            if package in policy.resolve_imports:
                # An import from a namespace package can prove itself via the named child.
                names = {required, reference.candidates[0]}
                if not any(name in modules or module_file((source_root,), name) for name in names):
                    missing.add(ImportTarget(module.name, required, span))
            target = next((name for name in reference.candidates if name in modules), None)
            if target is None or target == module.name:
                continue
            edges.append(Edge(module.name, target, reference.kind, span, reference.public_api))
    retired = present_retired_paths(project_dir, policy.deprecated_paths)
    return ReferenceGraph(modules, tuple(edges), tuple(sorted(external)), tuple(sorted(missing)),
                          retired)


def scan_external(project_dir: Path, policy: CheckPolicy,
                  graph: ReferenceGraph) -> tuple[ExternalReference, ...]:
    """Imports of project modules written outside the root package.

    `import_roots` names the directories to read (for example the test tree). They are read
    only: a test that imports a module a plan moves must be edited too, and this is how the plan
    learns which files those are.
    """
    names = set(graph.modules)
    references: list[ExternalReference] = []
    for external in discover_external_files(project_dir, policy.import_roots, policy.exclude):
        source = read_source(external.path)
        for reference in collect_imports(source, external.module, external.is_package,
                                         external.display, dynamic=True):
            target = next((name for name in reference.candidates if name in names), None)
            if target is not None:
                references.append(ExternalReference(external.display, target, reference.line,
                                                    reference.kind))
    return tuple(references)

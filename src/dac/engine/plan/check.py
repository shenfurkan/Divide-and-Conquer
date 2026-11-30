"""Use case: check a move plan against the project before any file changes (`dac plan check`).

The plan is applied to the reference graph, not to the files (kernels.placement.projection),
and the projected tree is checked with the target layers. A large move is usually split across
several owners working in parallel; a violation that only appears after every owner's part
lands is exactly what this finds first, and each violation names the owners whose modules it
touches.

Plan errors (an unknown source, a collision, an invalid name, layers that match nothing in the
target tree) make the plan unusable. Warnings (a flat module left unplaced, a weak name) do not.
"""

from collections import Counter
from collections.abc import Iterable, Set
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from ...core.errors import ConfigError
from ...core.ids import is_within, relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy
from ...kernels.graphalgo.views import initialiser_edges
from ...kernels.naming.collisions import find_collisions
from ...kernels.naming.rules import Severity, check_name
from ...kernels.placement.projection import project_graph
from ..check import Violation, run_check
from ..scan import ExternalReference


@dataclass(frozen=True, slots=True, order=True)
class PlanFinding:
    kind: str
    subject: str
    message: str


@dataclass(frozen=True, slots=True, order=True)
class FileEdit:
    """A file the plan changes: a moved file, or one whose import must follow its target."""

    path: str
    owners: tuple[str, ...]


@dataclass(frozen=True)
class PlanReport:
    moves: int
    moved_modules: int
    errors: tuple[PlanFinding, ...]
    warnings: tuple[PlanFinding, ...]
    projected: bool
    """False when errors made the projection impossible; `violations` is then empty."""
    violations: tuple[Violation, ...]
    owners: dict[str, tuple[str, ...]]
    """Violation key -> owners of the moves whose modules the violation's imports are in."""
    flat_before: int
    flat_after: int
    cut_imports: int = 0
    """Import statements the plan's `cuts` remove from the projection."""
    deleted_modules: int = 0
    files: tuple[FileEdit, ...] = ()
    """Every file the plan changes, with the owners whose moves require the edit."""
    shared_files: tuple[FileEdit, ...] = ()
    """Files required by more than one owner: the parallel edit conflicts."""
    solo: dict[str, tuple[str, ...]] = field(default_factory=dict)
    """Owner -> violation keys that owner's moves alone produce."""
    joint: tuple[str, ...] = ()
    """Violation keys no single owner's moves produce: the plan needs them combined."""

    @property
    def ok(self) -> bool:
        return self.projected and not self.errors and not self.violations

    @property
    def by_kind(self) -> dict[str, int]:
        return dict(sorted(Counter(violation.kind.value for violation in self.violations)
                           .items()))


def check_plan(graph: ReferenceGraph, policy: CheckPolicy, plan: MovePlan,
               third_party: Set[str] = frozenset(),
               external: Iterable[ExternalReference] = (),
               runtime_init: bool = False, _solo: bool = True) -> PlanReport:
    root = policy.root_package
    existing = {relative_to(name, root): facts for name, facts in graph.modules.items()
                if name != root}
    errors: list[PlanFinding] = []
    warnings: list[PlanFinding] = []

    for old in sorted(plan.moves):
        if not any(is_within(name, old) for name in existing):
            errors.append(PlanFinding("unknown-source", old,
                                      f"{old} is moved, but no module {old} exists under {root}"))
    for name in sorted(plan.keep - existing.keys()):
        errors.append(PlanFinding("unknown-keep", name,
                                  f"{name} is kept, but no module {name} exists under {root}"))
    graph, deleted = _apply_deletes(graph, root, plan, existing, errors)
    existing = {name: facts for name, facts in existing.items() if name not in deleted}

    moved = {name: plan.destination(name) for name in existing
             if plan.destination(name) != name}
    staying = existing.keys() - moved.keys()
    packages = {plan.destination(name) for name, facts in existing.items() if facts.is_package}
    collisions = find_collisions(moved, staying, packages)
    errors += [PlanFinding("collision", text.split(" ")[0], text) for text in collisions]

    checked: set[str] = set()
    for new in sorted(set(moved.values())):
        parts = new.split(".")
        for index, part in enumerate(parts):
            path = ".".join(parts[:index + 1])
            if path in existing or path in checked:
                continue  # existing names are audited by `dac names`, not by a plan
            checked.add(path)
            for problem in check_name(part, parts[index - 1] if index else None, third_party):
                finding = PlanFinding(f"{problem.severity.value}-name", path,
                                      f"{path}: {problem.reason}")
                (errors if problem.severity is Severity.INVALID else warnings).append(finding)

    exempt = policy.exempt | {"", "__main__"}
    flat = sorted(name for name, facts in existing.items()
                  if "." not in name and not facts.is_package and name not in exempt)
    flat_before = len(flat) + sum(1 for name in deleted if "." not in name)
    unplaced = [name for name in flat if name not in moved and name not in plan.keep]
    warnings += [PlanFinding("unplaced", name, f"{name} is a flat root module the plan neither "
                             "moves nor keeps") for name in unplaced]
    flat_after = sum(1 for name in existing if "." not in plan.destination(name)
                     and not existing[name].is_package and name not in exempt)

    graph, cut_imports = _apply_cuts(graph, root, plan, errors)
    external = tuple(external)
    files = _file_edits(graph, existing, plan, root, external)
    shared = tuple(edit for edit in files if len(edit.owners) > 1)
    violations: tuple[Violation, ...] = ()
    owners: dict[str, tuple[str, ...]] = {}
    projected = not collisions and not any(f.kind == "invalid-name" for f in errors)
    if projected:
        target = _target_policy(policy, plan)
        try:
            projected_graph = project_graph(graph, _renamer(root, plan), _planned_path(policy),
                                            root)
            if runtime_init:
                packages = (name for name, facts in projected_graph.modules.items()
                            if facts.is_package)
                implicit = initialiser_edges(projected_graph.edges, packages)
                projected_graph = replace(projected_graph, edges=projected_graph.edges + implicit)
            violations = run_check(projected_graph, target, allow_empty_layers=not _solo,
                                   include_initialisers=False)
        except ConfigError as error:
            errors.append(PlanFinding("layers", "layers", str(error)))
            projected = False
        owners = _owners(graph, root, plan, violations)
    solo: dict[str, tuple[str, ...]] = {}
    joint: tuple[str, ...] = ()
    if _solo and projected and violations:
        # A violation no owner's moves produce alone needs the combination; the case study's
        # worst failures were exactly these cross-owner cycles.
        for owner in sorted({move.owner for move in plan.moves.values() if move.owner}):
            subset = MovePlan({old: move for old, move in plan.moves.items()
                               if move.owner == owner},
                              keep=plan.keep, layers=plan.layers, cuts=(),
                              deletes=frozenset())
            keys = tuple(v.key for v in check_plan(graph, policy, subset, third_party, external,
                                                   runtime_init, _solo=False).violations)
            if keys:
                solo[owner] = keys
        covered = {key for keys in solo.values() for key in keys}
        joint = tuple(v.key for v in violations if v.key not in covered)
    return PlanReport(len(plan.moves), len(moved), tuple(sorted(errors)), tuple(sorted(warnings)),
                      projected, violations, owners, flat_before, flat_after, cut_imports,
                      len(deleted), files, shared, solo, joint)


def _file_edits(graph: ReferenceGraph, existing: dict, plan: MovePlan, root: str,
                external: tuple[ExternalReference, ...]) -> tuple[FileEdit, ...]:
    """Files the plan touches: moved modules and the imports that must follow them."""
    owners: dict[str, set[str]] = {}

    def add(path: str, name: str) -> None:
        key = plan.deciding_move(name)
        owner = plan.moves[key].owner if key is not None else None
        owners.setdefault(path, set()).add(owner or "(unowned)")

    for name, facts in existing.items():
        if plan.destination(name) != name:
            add(facts.path, name)
    for edge in graph.edges:
        target = relative_to(edge.target, root) or root
        if target != root and plan.destination(target) != target:
            add(graph.modules[edge.source].path, target)
    for reference in external:
        target = relative_to(reference.module, root) or root
        if target != root and plan.destination(target) != target:
            add(reference.path, target)
    return tuple(FileEdit(path, tuple(sorted(found))) for path, found in sorted(owners.items()))


def _apply_deletes(graph: ReferenceGraph, root: str, plan: MovePlan, existing: dict,
                   errors: list[PlanFinding]) -> tuple[ReferenceGraph, set[str]]:
    """The graph without deleted modules; every import of one from outside is an error."""
    for name in sorted(plan.deletes):
        if not any(is_within(module, name) for module in existing):
            errors.append(PlanFinding(
                "unknown-delete", name,
                f"{name} is deleted, but no module {name} exists under {root}"))
    deleted = {name for name in existing if plan.is_deleted(name)}
    absolute = {f"{root}.{name}" for name in deleted}
    dangling: dict[tuple[str, str], list] = {}
    for edge in graph.edges:
        if edge.target in absolute and edge.source not in absolute:
            dangling.setdefault((edge.source, edge.target), []).append(edge.span)
    for (source, target), spans in sorted(dangling.items()):
        first = min(spans)
        short_source, short_target = relative_to(source, root) or root, relative_to(target, root)
        errors.append(PlanFinding(
            "dangling-reference", f"{short_source}->{short_target}",
            f"{short_source} imports {short_target}, which the plan deletes "
            f"({len(spans)} import(s), first at {first.path}:{first.line})"))
    modules = {name: facts for name, facts in graph.modules.items() if name not in absolute}
    edges = tuple(edge for edge in graph.edges
                  if edge.source not in absolute and edge.target not in absolute)
    return replace(graph, modules=modules, edges=edges,
                   external_imports=tuple(ref for ref in graph.external_imports
                                          if ref.source not in absolute),
                   unresolved_imports=tuple(ref for ref in graph.unresolved_imports
                                            if ref.source not in absolute)), deleted


def _apply_cuts(graph: ReferenceGraph, root: str, plan: MovePlan,
                errors: list[PlanFinding]) -> tuple[ReferenceGraph, int]:
    """The graph without the plan's cut imports; a cut that matches no import is an error."""
    def pair(source: str, target: str) -> tuple[str, str]:
        return (relative_to(source, root) or root, relative_to(target, root) or root)

    wanted = {(cut.source, cut.target) for cut in plan.cuts}
    present = {pair(edge.source, edge.target) for edge in graph.edges}
    for cut in plan.cuts:
        if (cut.source, cut.target) not in present:
            errors.append(PlanFinding("unknown-cut", f"{cut.source}->{cut.target}",
                                      f"cut {cut.source} -> {cut.target} matches no import"))
    kept = tuple(edge for edge in graph.edges if pair(edge.source, edge.target) not in wanted)
    return replace(graph, edges=kept), len(graph.edges) - len(kept)


def _renamer(root: str, plan: MovePlan):
    def rename(name: str) -> str:
        return name if name == root else f"{root}.{plan.destination(relative_to(name, root))}"
    return rename


def _planned_path(policy: CheckPolicy):
    prefix = f"{policy.source_dir}/" if policy.source_dir else ""

    def planned(name: str) -> str:
        return f"{prefix}{name.replace('.', '/')}/__init__.py"
    return planned


def _target_policy(policy: CheckPolicy, plan: MovePlan) -> CheckPolicy:
    # Exempt names follow their modules; deprecations name today's paths and do not apply to
    # the target tree.
    exempt = frozenset(plan.destination(name) if name else name for name in policy.exempt)
    return replace(policy, layers=plan.layers or policy.layers, exempt=exempt,
                   deprecated=MappingProxyType({}))


def _owners(graph: ReferenceGraph, root: str, plan: MovePlan,
            violations: tuple[Violation, ...]) -> dict[str, tuple[str, ...]]:
    module_of_path = {facts.path: name for name, facts in graph.modules.items()}
    result: dict[str, tuple[str, ...]] = {}
    for violation in violations:
        found: set[str] = set()
        for span in violation.spans:
            module = module_of_path.get(span.path)
            if module is None or module == root:
                continue
            key = plan.deciding_move(relative_to(module, root))
            if key is None:
                found.add("(not moved)")
            else:
                found.add(plan.moves[key].owner or "(unowned)")
        result[violation.key] = tuple(sorted(found))
    return result

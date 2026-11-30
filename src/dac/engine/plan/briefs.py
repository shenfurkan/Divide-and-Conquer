"""Split a plan's judgment work into disjoint, generated owner briefs (`dac plan briefs`).

A move engine can apply imports mechanically; what still needs a person or an agent is the
per-owner scope: which moves, which files, which shared files need coordination, and how the
result will be verified. The split is deterministic (largest subtree first, then the owner with
the least work) so two coordinators get the same briefs for the same plan. Nothing is written:
the briefs are text for a prompt.
"""

from dataclasses import dataclass, replace

from ...core.errors import ConfigError
from ...core.ids import is_within, relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy
from ..scan import ExternalReference
from .check import check_plan


@dataclass(frozen=True, slots=True)
class Brief:
    owner: str
    moves: tuple[tuple[str, str], ...]
    files: tuple[str, ...]
    shared: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class BriefsReport:
    owners: tuple[Brief, ...]
    shared: tuple[str, ...]


def build_briefs(graph: ReferenceGraph, policy: CheckPolicy, plan: MovePlan, owners: int,
                 third_party=frozenset(), external: tuple[ExternalReference, ...] = (),
                 runtime_init: bool = False) -> BriefsReport:
    """N disjoint briefs covering every move and every file the plan edits."""
    if owners < 1:
        raise ConfigError(f"--owners must be at least 1, got {owners}")
    if not plan.moves:
        raise ConfigError("dac plan briefs needs at least one move")
    assignment = _assign(graph, policy, plan, owners)
    labelled = _labelled(plan, assignment)
    checked = check_plan(graph, policy, labelled, third_party, external, runtime_init,
                         _solo=False)
    shared = tuple(edit.path for edit in checked.shared_files)
    briefs = []
    for index, keys in enumerate(assignment):
        name = f"owner-{index + 1}"
        mine = {name}
        files = tuple(edit.path for edit in checked.files
                      if mine & set(edit.owners))
        shared_mine = tuple(edit.path for edit in checked.shared_files
                            if mine & set(edit.owners))
        moves = tuple((key, plan.moves[key].new) for key in keys)
        briefs.append(Brief(name, moves, files, shared_mine,
                            _render(name, plan, moves, files, shared_mine, checked)))
    return BriefsReport(tuple(briefs), shared)


def _assign(graph: ReferenceGraph, policy: CheckPolicy, plan: MovePlan,
            owners: int) -> list[list[str]]:
    root = policy.root_package
    short = [relative_to(name, root) for name in graph.modules if name != root]
    weight = {key: sum(1 for name in short if is_within(name, key)) for key in plan.moves}
    assigned: list[list[str]] = [[] for _ in range(owners)]
    load = [0] * owners
    for key in sorted(plan.moves, key=lambda item: (-weight[item], item)):
        index = min(range(owners), key=lambda item: (load[item], item))
        assigned[index].append(key)
        load[index] += weight[key]
    return [sorted(keys) for keys in assigned]


def _labelled(plan: MovePlan, assignment: list[list[str]]) -> MovePlan:
    owner_of = {key: f"owner-{index + 1}" for index, keys in enumerate(assignment)
                for key in keys}
    moves = {old: replace(move, owner=owner_of[old]) for old, move in plan.moves.items()}
    return MovePlan(moves, keep=plan.keep, layers=plan.layers, cuts=plan.cuts,
                    deletes=plan.deletes, origin=plan.origin)


def _render(name: str, plan: MovePlan, moves: tuple[tuple[str, str], ...],
            files: tuple[str, ...], shared: tuple[str, ...], checked) -> str:
    lines = [f"# {name}", "",
             (f"Plan: {plan.origin}. You own {len(moves)} move(s). Change only the files "
              "listed below; do not edit history paths or other owners' files."), "",
             "## Moves", ""]
    lines += [f"- `{old}` -> `{new}`" for old, new in moves] or ["- (none)"]
    lines += ["", "## Files you edit", ""]
    lines += [f"- `{path}`" for path in files] or ["- (none)"]
    if shared:
        lines += ["", "## Shared files (coordinate before editing)", ""]
        lines += [f"- `{path}`" for path in shared]
    warnings = [finding.message for finding in checked.warnings if finding.kind == "unplaced"]
    if warnings:
        lines += ["", "## Plan warnings", ""] + [f"- {warning}" for warning in warnings]
    lines += ["", "## Done when", "",
              ("- the files above contain no import or exact string reference to an old "
               "module name;"),
              ("- `dac verify <plan>` reports no finding (`--imports none` only when the "
               "project has no importable entry points);"),
              "- you have not committed or pushed anything.", ""]
    return "\n".join(lines)

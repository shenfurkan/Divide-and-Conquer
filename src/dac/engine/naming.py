"""Use case: name audit and family-package proposals for one package's flat modules."""

from collections.abc import Set
from dataclasses import dataclass

from ..core.ids import relative_to
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.naming.collisions import find_collisions
from ..kernels.naming.prefixes import Proposal, propose_families
from ..kernels.naming.rules import NameProblem, check_name


@dataclass(frozen=True)
class NamingReport:
    package: str
    flat_modules: int
    proposals: dict[str, Proposal]
    proposal_problems: tuple[NameProblem, ...]
    collisions: tuple[str, ...]
    existing_problems: dict[str, tuple[NameProblem, ...]]


def name_report(graph: ReferenceGraph, policy: CheckPolicy, package: str | None,
                third_party: Set[str], min_size: int = 2) -> NamingReport:
    """Proposals for the flat modules directly inside `package` (default: the root package),
    plus the problems of every existing module name in the project."""
    root = policy.root_package
    target = f"{root}.{package}" if package else root
    children = {name.rpartition(".")[2]: facts for name, facts in graph.modules.items()
                if name.rpartition(".")[0] == target}
    flat = sorted(leaf for leaf, facts in children.items()
                  if not facts.is_package and leaf not in {"__init__", "__main__"})
    proposals = {name: proposal for name, proposal in propose_families(flat, min_size).items()
                 if proposal.packages}
    problems: set[NameProblem] = set()
    for proposal in proposals.values():
        parent = None
        for part in (*proposal.packages, proposal.module):
            problems.update(check_name(part, parent, third_party))
            parent = part
    staying = [leaf for leaf in children if leaf not in proposals]
    collisions = find_collisions({old: p.path for old, p in proposals.items()}, staying)

    existing: dict[str, tuple[NameProblem, ...]] = {}
    for name in sorted(graph.modules):
        parts = name.split(".")
        found = check_name(parts[-1], parts[-2] if len(parts) > 1 else None, third_party)
        if found and parts[-1] not in {"__main__"}:
            existing[relative_to(name, root) or root] = tuple(found)
    return NamingReport(relative_to(target, root) or root, len(flat), proposals,
                        tuple(sorted(problems)), tuple(collisions), existing)

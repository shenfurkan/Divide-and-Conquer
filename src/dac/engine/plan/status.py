"""Use case: how far a plan has been carried out in today's tree (`dac plan status`).

A long migration runs in waves; the plan stays the same while the tree changes under it. Each
step is judged against today's modules, as Structure101 greys out the actions already
implemented in the code:

- `done`: the source is gone and the destination exists (a delete: the module is gone; a cut:
  no import between the two modules remains, under their old or new names);
- `pending`: the source exists and the destination does not;
- `duplicated`: both exist, a forwarding module was left behind or the move was copied;
- `lost`: neither exists, so the plan names something that is nowhere (a typo or a move to
  another destination).

A move into its own subtree (`ground` -> `ground.adapter`: a module becomes a package) leaves
the old name as the new package; there the source counts as gone unless it is still a plain
module.
"""

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from ...core.ids import is_within, relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy


class StepState(StrEnum):
    DONE = "done"
    PENDING = "pending"
    DUPLICATED = "duplicated"
    LOST = "lost"


@dataclass(frozen=True, slots=True, order=True)
class Step:
    kind: str
    """`move`, `delete` or `cut`."""
    subject: str
    target: str
    owner: str
    state: StepState


@dataclass(frozen=True)
class PlanStatus:
    steps: tuple[Step, ...]

    @property
    def by_state(self) -> dict[str, int]:
        return dict(sorted(Counter(step.state.value for step in self.steps).items()))

    @property
    def by_owner(self) -> dict[str, dict[str, int]]:
        owners: dict[str, Counter[str]] = {}
        for step in self.steps:
            owners.setdefault(step.owner, Counter())[step.state.value] += 1
        return {owner: dict(sorted(counts.items())) for owner, counts in sorted(owners.items())}

    @property
    def complete(self) -> bool:
        return all(step.state is StepState.DONE for step in self.steps)


def plan_status(graph: ReferenceGraph, policy: CheckPolicy, plan: MovePlan) -> PlanStatus:
    root = policy.root_package
    names = {relative_to(name, root) for name in graph.modules if name != root}
    packages = {relative_to(name, root) for name, facts in graph.modules.items()
                if facts.is_package and name != root}

    def present(prefix: str) -> bool:
        return any(is_within(name, prefix) for name in names)

    steps = []
    for old, move in sorted(plan.moves.items()):
        destination = present(move.new)
        source = (old in names and old not in packages if is_within(move.new, old)
                  else present(old))
        state = (StepState.DUPLICATED if source and destination
                 else StepState.PENDING if source
                 else StepState.DONE if destination else StepState.LOST)
        steps.append(Step("move", old, move.new, move.owner or "(unowned)", state))
    for name in sorted(plan.deletes):
        state = StepState.PENDING if present(name) else StepState.DONE
        steps.append(Step("delete", name, "", "(unowned)", state))
    pairs = {(relative_to(edge.source, root) or root, relative_to(edge.target, root) or root)
             for edge in graph.edges}
    for cut in sorted(plan.cuts):
        old_pair = (cut.source, cut.target)
        new_pair = (plan.destination(cut.source), plan.destination(cut.target))
        state = StepState.PENDING if old_pair in pairs or new_pair in pairs else StepState.DONE
        steps.append(Step("cut", cut.source, cut.target, "(unowned)", state))
    return PlanStatus(tuple(steps))

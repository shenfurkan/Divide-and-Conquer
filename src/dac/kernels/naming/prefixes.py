"""Package proposals from the family prefixes already present in flat module names.

Flat codebases encode their structure in names: `transit_fit_mcmc_worker`,
`transit_fit_mcmc_cpu`, `transit_fit_dynesty_runner`. Splitting names on `_` gives a prefix
tree; a prefix becomes a package when it is a real branching point, and the remaining tokens
become the module name, so the package name is not repeated inside it
(`transit_fit/mcmc/worker.py`, not `transit_fit/transit_fit_mcmc_worker.py`).

A prefix node with count >= `min_size` becomes a package when it has two or more large
branches, or one large branch plus at least `min_size` loose members of its own. A node with a
single large branch and too few loose members is merged with that branch, which keeps
multi-word names together (`transit_fit` rather than `transit/fit`).
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Proposal:
    """Proposed location: package path parts and module name; `head` marks a module whose name
    equals its family (e.g. `search` itself), which needs a role name (engine, api, pipeline)."""

    packages: tuple[str, ...]
    module: str
    head: bool

    @property
    def path(self) -> str:
        return ".".join((*self.packages, self.module))


def propose_families(names: Iterable[str], min_size: int = 2) -> dict[str, Proposal]:
    """Map each flat module name to a proposed location inside family packages."""
    if min_size < 2:
        raise ValueError(f"min_size must be >= 2, got {min_size}")
    tokens = {name: tuple(name.split("_")) for name in names}
    count: Counter[tuple[str, ...]] = Counter()
    for parts in tokens.values():
        for end in range(1, len(parts) + 1):
            count[parts[:end]] += 1

    def children(prefix: tuple[str, ...]) -> set[tuple[str, ...]]:
        return {parts[:len(prefix) + 1] for parts in tokens.values()
                if len(parts) > len(prefix) and parts[:len(prefix)] == prefix}

    def is_package(prefix: tuple[str, ...]) -> bool:
        if count[prefix] < min_size:
            return False
        large = [child for child in children(prefix) if count[child] >= min_size]
        loose = count[prefix] - sum(count[child] for child in large)
        return len(large) >= 2 or (len(large) == 1 and loose >= min_size) or not large

    proposals: dict[str, Proposal] = {}
    for name, parts in tokens.items():
        packages: list[str] = []
        start = 0
        for end in range(1, len(parts) + 1):
            prefix = parts[:end]
            if is_package(prefix):
                packages.append("_".join(parts[start:end]))
                start = end
        remainder = parts[start:]
        if remainder:
            proposals[name] = Proposal(tuple(packages), "_".join(remainder), head=False)
        else:
            # The module is the family itself; keep its last chunk as a placeholder name.
            proposals[name] = Proposal(tuple(packages), packages[-1], head=True)
    return proposals

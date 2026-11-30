"""Collisions in a proposed set of module paths.

Two modules cannot share a path; a path cannot be both a module and a package; and a proposed
path must not land on a module that is staying where it is.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping


def find_collisions(proposed: Mapping[str, str], staying: Iterable[str] = (),
                    packages: Iterable[str] = ()) -> list[str]:
    """Human-readable collision descriptions for `old name -> new dotted path` proposals.

    `packages` names the paths (proposed or staying) that are packages: a module may live
    inside those, so only a plain module as parent is a module/package clash.
    """
    package_set = set(packages)
    problems: list[str] = []
    by_target: dict[str, list[str]] = defaultdict(list)
    for old, new in proposed.items():
        by_target[new].append(old)
    for target, olds in sorted(by_target.items()):
        if len(olds) > 1:
            problems.append(f"{target} would receive {', '.join(sorted(olds))}")
    staying_set = set(staying) - set(proposed)
    for target in sorted(by_target):
        if target in staying_set:
            problems.append(f"{target} is already taken by a module that stays")
    targets = set(by_target) | staying_set
    for target in sorted(targets):
        parent = target.rpartition(".")[0]
        if parent and parent in targets and parent not in package_set:
            problems.append(f"{parent} would be both a module and the package of {target}")
    return problems

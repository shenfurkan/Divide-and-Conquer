"""Use case: who depends on a module, directly and transitively, grouped by layer.

The reverse closure is the set of modules from which the target is reachable through enforced
imports; it answers "what has to be reviewed, retested or moved with this module". The layer of
each dependant comes from the same `RankTable` the check uses, so the answer speaks the
project's layer vocabulary.
"""

from collections import deque
from collections.abc import Iterable

from ..core.errors import ConfigError
from ..core.ids import relative_to
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.placement.ranks import RankTable, layer_label
from .scan import ExternalReference


def impact(graph: ReferenceGraph, policy: CheckPolicy, module: str,
           external: Iterable[ExternalReference] = ()) -> dict:
    """The direct and transitive dependants of `module` (absolute or root-relative).

    Returns `{"module", "direct", "transitive", "by_layer"}` with root-relative names, sorted.
    `transitive` includes the direct dependants. Edges are the enforced kinds: a type-only
    import does not run and does not force a retest.
    """
    root = policy.root_package
    target = module if module == root or module.startswith(root + ".") else f"{root}.{module}"
    if target not in graph.modules:
        raise ConfigError(f"{module}: no module {relative_to(target, root) or root} under {root}")
    reverse: dict[str, set[str]] = {name: set() for name in graph.modules}
    for edge in graph.selected(policy.enforce):
        reverse[edge.target].add(edge.source)
    direct = sorted(reverse[target])
    seen: set[str] = set(direct)
    queue = deque(direct)
    while queue:
        for importer in reverse[queue.popleft()]:
            if importer not in seen:
                seen.add(importer)
                queue.append(importer)
    ranks = RankTable.from_spec(root, policy.layers)
    exempt = frozenset(f"{root}.{name}" if name else root for name in policy.exempt)
    by_layer: dict[str, int] = {}
    for name in seen:
        label = layer_label(ranks, name, exempt)
        by_layer[label] = by_layer.get(label, 0) + 1

    def short(name: str) -> str:
        return relative_to(name, root) or root

    affected = seen | {target}
    outside = sorted(({"path": reference.path, "line": reference.line,
                       "module": short(reference.module)}
                      for reference in external if reference.module in affected),
                     key=lambda item: (item["path"], item["line"]))
    return {"module": short(target),
            "direct": [short(name) for name in direct],
            "transitive": sorted(short(name) for name in seen),
            "by_layer": dict(sorted(by_layer.items())),
            "outside": outside}


def impact_text(report: dict) -> str:
    """A short terminal summary of `impact`."""
    lines = [(f"{len(report['transitive'])} module(s) depend on {report['module']} "
              f"({len(report['direct'])} directly)")]
    lines.extend(f"  {label}: {count}" for label, count in report["by_layer"].items())
    lines.extend(f"  outside: {item['path']}:{item['line']} imports {item['module']}"
                 for item in report["outside"])
    lines.extend(f"  {name}" for name in report["transitive"])
    return "\n".join(lines)

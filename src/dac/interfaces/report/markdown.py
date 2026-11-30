"""Markdown architecture report: counts, layers, package cycles and a Mermaid graph.

The report is deterministic and uses root-relative names only: no timestamps, absolute paths
or machine-specific values, so two runs on the same graph diff empty.
"""

from collections import Counter

from ...core.model.graph import ReferenceGraph
from ...core.plan.policy import CheckPolicy
from ...kernels.placement.ranks import RankTable, layer_label
from .graph import package_label, package_view, render_mermaid


def render_markdown(graph: ReferenceGraph, policy: CheckPolicy) -> str:
    """A short report; package counts name the buckets the dependency graph shows."""
    view = package_view(graph, policy)
    root = policy.root_package
    exempt = frozenset(f"{root}.{name}" if name else root for name in policy.exempt)
    ranks = RankTable.from_spec(root, policy.layers)
    counts = Counter(layer_label(ranks, name, exempt) for name in graph.modules)
    lines = ["# Architecture", "",
             f"{len(graph.modules)} modules, {len(view.packages)} packages.", "",
             "## Layers", "", "| layer | modules |", "| --- | --- |"]
    lines.extend(f"| {label} | {counts[label]} |" for label in sorted(counts))
    lines += ["", "## Package cycles", ""]
    cycles = [", ".join(package_label(name, root) for name in block)
              for block in view.blocks if len(block) > 1]
    if cycles:
        lines.extend(f"- {cycle}" for cycle in cycles)
    else:
        lines.append("none")
    lines += ["", "## Dependency graph", "", "```mermaid",
              render_mermaid(graph, policy), "```"]
    return "\n".join(lines)

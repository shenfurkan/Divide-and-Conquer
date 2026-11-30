"""`render_markdown`: golden counts, layer table, cycles and embedded Mermaid graph."""

from dac.core.location import SourceSpan
from dac.core.model.edge import Edge, EdgeKind
from dac.core.model.graph import ReferenceGraph
from dac.core.model.module import ModuleFacts
from dac.core.plan.policy import CheckPolicy, LayerSpec
from dac.interfaces.report.markdown import render_markdown

POLICY = CheckPolicy(source_dir="src", root_package="pkg",
                     layers=LayerSpec((("core",), ("app",))))

MODULES = {
    "pkg": True,
    "pkg.util": True,
    "pkg.util.u": False,
    "pkg.core": True,
    "pkg.core.ids": False,
    "pkg.cli": True,
    "pkg.app": True,
}
EDGES = (
    ("pkg.core", "pkg.util"),
    ("pkg.cli", "pkg.core"),
    ("pkg.core", "pkg.cli"),
    ("pkg.app", "pkg.cli"),
    ("pkg.app", "pkg.core"),
)


def build_graph(edges: tuple[tuple[str, str], ...] = EDGES) -> ReferenceGraph:
    modules = {}
    for name, is_package in MODULES.items():
        suffix = "/__init__.py" if is_package else ".py"
        modules[name] = ModuleFacts(name=name, path=f"src/{name.replace('.', '/')}{suffix}",
                                    is_package=is_package, lines=10)
    typed = tuple(Edge(source, target, EdgeKind.EAGER, SourceSpan("src/pkg/x.py", 1, 0))
                  for source, target in edges)
    return ReferenceGraph(modules=modules, edges=typed)


EXPECTED = "\n".join([
    "# Architecture",
    "",
    "7 modules, 4 packages.",
    "",
    "## Layers",
    "",
    "| layer | modules |",
    "| --- | --- |",
    "| exempt | 1 |",
    "| layer 1 | 2 |",
    "| layer 2 | 1 |",
    "| unregistered | 3 |",
    "",
    "## Package cycles",
    "",
    "- cli, core",
    "",
    "## Dependency graph",
    "",
    "```mermaid",
    "flowchart LR",
    '  p0["util"]',
    '  p1["cli"]',
    '  p2["core"]',
    '  p3["app"]',
    "  p3 --> p1",
    "  p3 --> p2",
    "  p1 --> p2",
    "  p2 --> p1",
    "  p2 --> p0",
    "```",
])


def test_markdown_is_a_golden_report():
    assert render_markdown(build_graph(), POLICY) == EXPECTED


def test_no_cycle_is_reported_as_none():
    graph = build_graph((("pkg.app", "pkg.cli"),))
    assert "## Package cycles\n\nnone\n" in render_markdown(graph, POLICY)

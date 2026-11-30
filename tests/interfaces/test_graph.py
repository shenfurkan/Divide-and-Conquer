"""`render_dot` and `render_mermaid`: golden output in dependency-first block order."""

from dac.core.location import SourceSpan
from dac.core.model.edge import Edge, EdgeKind
from dac.core.model.graph import ReferenceGraph
from dac.core.model.module import ModuleFacts
from dac.core.plan.policy import CheckPolicy, LayerSpec
from dac.interfaces.report.graph import render_dot, render_mermaid

POLICY = CheckPolicy(source_dir="src", root_package="pkg",
                     layers=LayerSpec((("core",), ("app",))), exempt=frozenset())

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


def build_graph() -> ReferenceGraph:
    modules = {}
    for name, is_package in MODULES.items():
        suffix = "/__init__.py" if is_package else ".py"
        modules[name] = ModuleFacts(name=name, path=f"src/{name.replace('.', '/')}{suffix}",
                                    is_package=is_package, lines=10)
    edges = tuple(Edge(source, target, EdgeKind.EAGER, SourceSpan("src/pkg/x.py", 1, 0))
                  for source, target in EDGES)
    return ReferenceGraph(modules=modules, edges=edges)


def test_dot_is_a_golden_graph():
    expected = "\n".join([
        "digraph packages {",
        "  rankdir=LR;",
        '  p0 [label="pkg"];',
        '  p1 [label="util"];',
        '  p2 [label="cli"];',
        '  p3 [label="core"];',
        '  p4 [label="app"];',
        "  p4 -> p2;",
        "  p4 -> p3;",
        "  p2 -> p3;",
        "  p3 -> p2;",
        "  p3 -> p1;",
        "}",
    ])
    assert render_dot(build_graph(), POLICY) == expected


def test_mermaid_is_a_golden_graph():
    expected = "\n".join([
        "flowchart LR",
        '  p0["pkg"]',
        '  p1["util"]',
        '  p2["cli"]',
        '  p3["core"]',
        '  p4["app"]',
        "  p4 --> p2",
        "  p4 --> p3",
        "  p2 --> p3",
        "  p3 --> p2",
        "  p3 --> p1",
    ])
    assert render_mermaid(build_graph(), POLICY) == expected

"""`render_text` and `render_html`: golden matrices, block order and cycle marking."""

from dac.core.location import SourceSpan
from dac.core.model.edge import Edge, EdgeKind
from dac.core.model.graph import ReferenceGraph
from dac.core.model.module import ModuleFacts
from dac.core.plan.policy import CheckPolicy, LayerSpec
from dac.interfaces.report.dsm import render_html, render_text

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


EXPECTED_TEXT = "\n".join([
    "DSM: 5 packages, 5 dependencies",
    "X = row depends on column; each cycle is one block",
    "",
    "block 1: pkg",
    "block 2: util",
    "block 3: cli, core (cycle)",
    "block 4: app",
    "",
    "         pkg  util   cli  core   app",
    "pkg        .     .     .     .     .",
    "util       .     .     .     .     .",
    "cli        .     .     .     X     .",
    "core       .     X     X     .     .",
    "app        .     .     X     X     .",
])

EXPECTED_HTML = "\n".join([
    "<!DOCTYPE html>",
    '<html lang="en">',
    "<head>",
    '<meta charset="utf-8">',
    "<title>dac DSM</title>",
    "<style>",
    "body { font-family: sans-serif; }",
    "table.dsm { border-collapse: collapse; font-family: monospace; }",
    "table.dsm caption { font-weight: bold; margin: 0.5em 0; text-align: left; }",
    ("table.dsm th, table.dsm td { border: 1px solid #999; padding: 2px 6px; "
     "text-align: center; }"),
    "table.dsm tbody th { text-align: left; }",
    "table.dsm th.corner { border: 0; }",
    "table.dsm tr.block th { border: 0; border-bottom: 2px solid #333;",
    "  padding-top: 0.8em; text-align: left; }",
    "table.dsm td.x { background: #dde6f0; }",
    "table.dsm th.cycle { background: #f2d7d7; }",
    "</style>",
    "</head>",
    "<body>",
    '<table class="dsm">',
    "<caption>dac DSM: 5 packages, 5 dependencies</caption>",
    "<thead>",
    "<tr>",
    '<th class="corner">package</th>',
    '<th scope="col">pkg</th>',
    '<th scope="col">util</th>',
    '<th scope="col">cli</th>',
    '<th scope="col">core</th>',
    '<th scope="col">app</th>',
    "</tr>",
    "</thead>",
    "<tbody>",
    '<tr class="block"><th colspan="6">block 1: pkg</th></tr>',
    ('<tr><th scope="row">pkg</th><td>.</td><td>.</td><td>.</td><td>.</td>'
     "<td>.</td></tr>"),
    '<tr class="block"><th colspan="6">block 2: util</th></tr>',
    ('<tr><th scope="row">util</th><td>.</td><td>.</td><td>.</td><td>.</td>'
     "<td>.</td></tr>"),
    '<tr class="block"><th colspan="6">block 3: cli, core (cycle)</th></tr>',
    ('<tr><th scope="row" class="cycle">cli</th><td>.</td><td>.</td><td>.</td>'
     '<td class="x">X</td><td>.</td></tr>'),
    ('<tr><th scope="row" class="cycle">core</th><td>.</td><td class="x">X</td>'
     '<td class="x">X</td><td>.</td><td>.</td></tr>'),
    '<tr class="block"><th colspan="6">block 4: app</th></tr>',
    ('<tr><th scope="row">app</th><td>.</td><td>.</td><td class="x">X</td>'
     '<td class="x">X</td><td>.</td></tr>'),
    "</tbody>",
    "</table>",
    "</body>",
    "</html>",
])


def test_text_dsm_is_a_golden_matrix():
    assert render_text(build_graph(), POLICY) == EXPECTED_TEXT


def test_html_dsm_is_a_golden_self_contained_table():
    assert render_html(build_graph(), POLICY) == EXPECTED_HTML


def test_html_title_is_escaped():
    rendered = render_html(build_graph(), POLICY, title="A & B <dac>")
    assert "<title>A &amp; B &lt;dac&gt;</title>" in rendered
    assert "<caption>A &amp; B &lt;dac&gt;: 5 packages, 5 dependencies</caption>" in rendered

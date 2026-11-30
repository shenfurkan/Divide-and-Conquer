"""`dac map` output: the map model as JSON, or as one self-contained HTML page.

The page embeds the model as JSON and draws it with inline script and style only: it opens
from a file without network access, and nothing in it is fetched from anywhere.
"""

import html
import json

from ...engine.map import MapModel
from .map_assets import SCRIPT, STYLE
from .map_mindmap import MINDMAP_SCRIPT, MINDMAP_STYLE

NO_DOCSTRING = "(no docstring)"


def payload(model: MapModel) -> dict:
    """The model as plain data, sorted, with the placeholder for a missing docstring."""
    def described(summary: str) -> str:
        return summary or NO_DOCSTRING

    return {
        "schema": "dac-map/1",
        "root": model.root,
        "layers": [list(layer) for layer in model.layers],
        "unlayered": list(model.unlayered),
        "top_edges": [list(edge) for edge in model.top_edges],
        "top_cycles": [list(cycle) for cycle in model.top_cycles],
        "flow": [{"name": step.name, "group": step.group, "target": step.target,
                  "module": step.module, "package": step.package,
                  "summary": described(step.summary), "doc": step.doc,
                  "signature": step.signature, "line": step.line} for step in model.flow],
        "packages": [{"name": package.name, "top": package.top, "lines": package.lines,
                      "summary": described(package.summary),
                      "children": list(package.children), "modules": list(package.modules),
                      "depends_on": list(package.depends_on), "used_by": list(package.used_by),
                      "violations": package.violations} for package in model.packages],
        "modules": [{"name": module.name, "path": module.path, "package": module.package,
                     "lines": module.lines, "summary": described(module.summary),
                     "doc": module.doc, "imports": list(module.imports),
                     "violations": list(module.violations),
                     "symbols": [{"name": symbol.name, "kind": symbol.kind,
                                  "line": symbol.line, "summary": symbol.summary}
                                 for symbol in module.symbols]}
                    for module in model.modules],
    }


def render_json(model: MapModel) -> str:
    return json.dumps(payload(model), indent=2, sort_keys=True)


def render_html(model: MapModel, title: str = "") -> str:
    """One HTML document; `<` is escaped in the data, so no docstring can close the script."""
    data = json.dumps(payload(model), sort_keys=True, separators=(",", ":"))
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    heading = html.escape(title or f"{model.root} map")
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{heading}</title>",
        f"<style>{STYLE}{MINDMAP_STYLE}</style>",
        "</head>",
        "<body>",
        (f'<header><a class="home" href="#">{heading}</a>'
         '<nav class="tabs"><a href="#" data-tab="mindmap">Mind map</a>'
         '<a href="#layers" data-tab="layers">Layers</a></nav>'
         '<input id="search" type="search" placeholder="search modules, functions, docstrings"'
         ' autocomplete="off"><div id="results"></div></header>'),
        '<main id="view"></main>',
        f'<script id="map-data" type="application/json">{data}</script>',
        f"<script>{SCRIPT}{MINDMAP_SCRIPT}route();</script>",
        "</body>",
        "</html>",
    ])

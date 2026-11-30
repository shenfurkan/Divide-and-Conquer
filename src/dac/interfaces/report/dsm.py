"""DSM of the package graph: a terminal matrix and a standalone HTML table.

Rows are dependents and columns dependencies, so a clean layering is lower-triangular. The
order comes from `package_view`: dependencies first and every SCC as one adjacent block.
"""

import html

from ...core.model.graph import ReferenceGraph
from ...core.plan.policy import CheckPolicy
from .graph import package_label, package_view


def render_text(graph: ReferenceGraph, policy: CheckPolicy) -> str:
    """Matrix with `X` where the row package depends on the column package."""
    view = package_view(graph, policy)
    labels = [package_label(name, policy.root_package) for name in view.packages]
    dependencies = set(view.edges)
    lines = [f"DSM: {len(labels)} packages, {len(view.edges)} dependencies",
             "X = row depends on column; each cycle is one block", ""]
    for number, block in enumerate(view.blocks, 1):
        members = ", ".join(package_label(name, policy.root_package) for name in block)
        marker = " (cycle)" if len(block) > 1 else ""
        lines.append(f"block {number}: {members}{marker}")
    if labels:
        lines.append("")
        width = max(len(label) for label in labels) + 2
        lines.append(" " * width + "".join(f"{label:>{width}}" for label in labels))
        for name, label in zip(view.packages, labels, strict=True):
            cells = "".join(f"{'X' if (name, target) in dependencies else '.':>{width}}"
                            for target in view.packages)
            lines.append(f"{label:<{width}}{cells}".rstrip())
    return "\n".join(lines)


def render_html(graph: ReferenceGraph, policy: CheckPolicy, title: str = "dac DSM") -> str:
    """A self-contained HTML table; inline style only, so it opens without network access."""
    view = package_view(graph, policy)
    labels = [package_label(name, policy.root_package) for name in view.packages]
    dependencies = set(view.edges)
    escaped_title = html.escape(title)
    span = len(labels) + 1
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{escaped_title}</title>",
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
        (f"<caption>{escaped_title}: {len(labels)} packages, "
         f"{len(view.edges)} dependencies</caption>"),
        "<thead>",
        "<tr>",
        '<th class="corner">package</th>',
    ]
    lines.extend(f'<th scope="col">{html.escape(label)}</th>' for label in labels)
    lines += ["</tr>", "</thead>", "<tbody>"]
    for number, block in enumerate(view.blocks, 1):
        members = ", ".join(package_label(name, policy.root_package) for name in block)
        marker = " (cycle)" if len(block) > 1 else ""
        lines.append(f'<tr class="block"><th colspan="{span}">block {number}: '
                     f'{html.escape(members)}{marker}</th></tr>')
        cycle = ' class="cycle"' if len(block) > 1 else ""
        for name in block:
            label = html.escape(package_label(name, policy.root_package))
            cells = "".join(
                '<td class="x">X</td>' if (name, target) in dependencies else "<td>.</td>"
                for target in view.packages)
            lines.append(f'<tr><th scope="row"{cycle}>{label}</th>{cells}</tr>')
    lines += ["</tbody>", "</table>", "</body>", "</html>"]
    return "\n".join(lines)

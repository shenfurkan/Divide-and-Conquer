"""Static source/test navigation: definitions, imports and dynamic references per file.

The inventory is a reading aid, not a gate and not a completion claim. It parses source
text only; no project module or scientific engine is imported to produce it.
"""

import ast
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..adapters.repo.discover import discover_configured_files, discover_modules
from ..adapters.repo.source_text import read_source
from ..core.errors import ScanError
from ..core.plan.inventory import InventorySettings
from ..core.plan.policy import CheckPolicy

SCHEMA = "dac-inventory/1"


def render_inventory(project: Path, policy: CheckPolicy,
                     settings: InventorySettings) -> dict[str, Any]:
    """The navigation record for the source package and every configured extra path."""
    source = sorted(facts.path for facts in discover_modules(
        project, policy.source_dir, policy.root_package, policy.exclude))
    extra = [display for _, display in discover_configured_files(
        project, settings.paths, policy.exclude)]
    prefixes = settings.literal_prefixes
    files = {}
    for display in sorted(set(source + extra)):
        text = read_source(project / display)
        files[display] = _record(text, display, settings, prefixes)
    return {"schema": SCHEMA, "files": files}


def _record(text: str, display: str, settings: InventorySettings,
            prefixes: tuple[str, ...]) -> dict[str, Any]:
    try:
        tree = ast.parse(text, filename=display)
    except SyntaxError as error:
        raise ScanError(f"{display}:{error.lineno}: syntax error: {error.msg}; "
                        "fix the Python syntax and rerun dac") from error
    functions = [node for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    type_blocks = [node for node in ast.walk(tree)
                   if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.unparse(node.test)]
    definitions = []
    _definitions(tree.body, "", definitions)
    imports = []
    references = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append({"line": node.lineno, "scope": _scope(node, functions, type_blocks),
                            "code": ast.unparse(node)})
        elif isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in settings.dynamic_calls:
                references.append({"line": node.lineno, "code": ast.unparse(node)})
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and node.value.startswith(prefixes)):
            references.append({"line": node.lineno, "literal": node.value})
    summary = (ast.get_docstring(tree) or "").strip()
    return {
        "lines": len(text.splitlines()),
        "summary": summary.splitlines()[0] if summary else "",
        "definitions": definitions,
        "imports": sorted(imports, key=lambda item: (item["line"], item["code"])),
        "references": sorted(references,
                             key=lambda item: (item["line"], item.get("code")
                                               or item.get("literal", ""))),
    }


def _definitions(body: list[ast.stmt], prefix: str, definitions: list[dict[str, Any]]) -> None:
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            definitions.append({
                "name": name,
                "line": node.lineno,
                "kind": type(node).__name__,
                "decorators": [ast.unparse(item) for item in node.decorator_list],
            })
            if isinstance(node, ast.ClassDef):
                _definitions(node.body, name + ".", definitions)


def _scope(node: ast.expr | ast.stmt, functions: Sequence[ast.stmt],
           type_blocks: Sequence[ast.stmt]) -> str:
    if any(block.lineno <= node.lineno <= (block.end_lineno or block.lineno)
           for block in type_blocks):
        return "type-checking"
    if any(function.lineno <= node.lineno <= (function.end_lineno or function.lineno)
           for function in functions):
        return "function-local"
    return "eager"

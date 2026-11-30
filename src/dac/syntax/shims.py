"""Locate assignments that replace the current module in the import cache."""

import ast


def module_shim_line(tree: ast.Module) -> int | None:
    sys_names = {"sys"}
    modules_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            sys_names.update(alias.asname or "sys" for alias in node.names if alias.name == "sys")
        elif isinstance(node, ast.ImportFrom) and node.module == "sys" and not node.level:
            modules_names.update(alias.asname or "modules" for alias in node.names
                                 if alias.name == "modules")
    lines = [node.lineno for node in ast.walk(tree)
             if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store)
             and isinstance(node.slice, ast.Name) and node.slice.id == "__name__"
             and _cache(node.value, sys_names, modules_names)]
    return min(lines, default=None)


def _cache(value: ast.expr, sys_names: set[str], modules_names: set[str]) -> bool:
    if isinstance(value, ast.Name):
        return value.id in modules_names
    return (isinstance(value, ast.Attribute) and value.attr == "modules"
            and isinstance(value.value, ast.Name) and value.value.id in sys_names)

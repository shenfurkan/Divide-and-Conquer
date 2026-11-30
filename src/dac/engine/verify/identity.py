"""Definition identity across a move: imports and module-name strings are normalised away.

A moved function must keep its body. Import statements are removed (their destinations are the
move's job) and a string that names a moved module becomes one placeholder in both trees, so a
`mock.patch("pkg.old.f")` rewritten to `pkg.new.f` does not look like a changed constant. Every
other constant, statement and default stays comparable (`docs/ALGORITHMS.md` §6).
"""

import ast
from dataclasses import dataclass
from typing import Any

from ...core.ids import is_within


@dataclass(frozen=True, slots=True, order=True)
class IdentityProblem:
    module: str
    definition: str
    message: str
    expected: str = ""
    actual: str = ""


def definitions(source: str, old: list[str], new: list[str]) -> dict[str, str]:
    """Definition name -> normalised AST dump, in source order; docstrings are omitted."""
    tree = ast.parse(source)
    _Normalise(old, new).visit(tree)
    ast.fix_missing_locations(tree)
    result: dict[str, str] = {}
    for node in tree.body:
        name = _name(node)
        if name is not None:
            result[name] = ast.dump(node, annotate_fields=True, include_attributes=False)
    return result


def compare(old_source: str, new_source: str, old_modules: list[str], new_modules: list[str],
            module: str) -> list[IdentityProblem]:
    """Differences between two versions of one moved module."""
    try:
        before = definitions(old_source, old_modules, new_modules)
        after = definitions(new_source, old_modules, new_modules)
    except SyntaxError as error:
        return [IdentityProblem(module, "<module>", f"cannot parse: {error}")]
    problems = []
    for name in sorted(before.keys() - after.keys()):
        problems.append(IdentityProblem(module, name, "definition disappeared in the move"))
    for name in sorted(after.keys() - before.keys()):
        problems.append(IdentityProblem(module, name, "definition appeared in the move"))
    for name in sorted(before.keys() & after.keys()):
        if before[name] != after[name]:
            problems.append(IdentityProblem(module, name, "definition body changed in the move",
                                            before[name][:200], after[name][:200]))
    return problems


class _Normalise(ast.NodeTransformer):
    def __init__(self, old: list[str], new: list[str]) -> None:
        self.old = old
        self.new = new

    def visit_Import(self, node: ast.Import) -> None:
        return None

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        return None

    def visit_Expr(self, node: ast.Expr) -> Any:
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return None  # docstring or no-op string; syntax.documentation compares it
        return self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> Any:
        if isinstance(node.value, str) and any(
                is_within(node.value, prefix) for prefix in (*self.old, *self.new)):
            return ast.copy_location(ast.Constant("<moved-module>"), node)
        return node


def _name(node: ast.stmt) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [target.id for target in targets if isinstance(target, ast.Name)]
        return ",".join(names) if names else None
    return None

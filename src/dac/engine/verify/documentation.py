"""Documentation integrity: module, class and function docstrings must survive a move.

AST identity removes docstrings so a missing one is a finding of its own with the qualified name
that lost it. Comments are compared as a multiset: a move must not delete or invent one, and a
reflow is still a change a reviewer should see.
"""

import ast
import tokenize
from dataclasses import dataclass

from ...syntax.source_lines import readline


@dataclass(frozen=True, slots=True, order=True)
class DocumentationProblem:
    module: str
    definition: str
    message: str


def compare(old_source: str, new_source: str, module: str) -> list[DocumentationProblem]:
    """Docstring and comment differences between two versions of one module."""
    try:
        before = _docstrings(old_source)
        after = _docstrings(new_source)
        old_comments = _comments(old_source)
        new_comments = _comments(new_source)
    except (SyntaxError, tokenize.TokenError) as error:
        return [DocumentationProblem(module, "<module>", f"cannot parse: {error}")]
    problems = []
    for name in sorted(before.keys() - after.keys()):
        problems.append(DocumentationProblem(module, name, "docstring disappeared"))
    for name in sorted(before.keys() & after.keys()):
        if before[name] != after[name]:
            message = "docstring disappeared" if after[name] is None else "docstring changed"
            problems.append(DocumentationProblem(module, name, message))
    if old_comments != new_comments:
        problems.append(DocumentationProblem(
            module, "<module>",
            f"comments changed ({len(old_comments)} before, {len(new_comments)} after)"))
    return problems


def _docstrings(source: str) -> dict[str, str | None]:
    tree = ast.parse(source)
    result: dict[str, str | None] = {"<module>": ast.get_docstring(tree)}
    _collect(tree, "", result)
    return result


def _collect(node: ast.AST, prefix: str, result: dict[str, str | None]) -> None:
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = f"{prefix}{child.name}"
            result[name] = ast.get_docstring(child)
            _collect(child, f"{name}.", result)
        else:
            _collect(child, prefix, result)


def _comments(source: str) -> list[str]:
    comments = []
    for token in tokenize.generate_tokens(readline(source)):
        if token.type == tokenize.COMMENT:
            comments.append(token.string)
    return sorted(comments)

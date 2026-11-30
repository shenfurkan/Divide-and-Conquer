"""Module outline: the docstring summary and the top-level definitions, read from source text."""

import ast
from dataclasses import dataclass

from ..core.errors import ScanError

# A summary is a pointer into the code, not its documentation: long first paragraphs are cut
# at a word boundary so one verbose module cannot dominate a page.
SUMMARY_LIMIT = 240


@dataclass(frozen=True, slots=True)
class Symbol:
    """A top-level function or class; `members` holds a class's method names, `signature` a
    function's parameter list as written, `doc` the whole cleaned docstring."""

    name: str
    kind: str
    line: int
    summary: str
    members: tuple[str, ...] = ()
    signature: str = ""
    doc: str = ""

    @property
    def public(self) -> bool:
        return not self.name.startswith("_")


@dataclass(frozen=True, slots=True)
class Outline:
    """What a module says about itself: `summary` and `doc` are empty without a docstring."""

    summary: str
    symbols: tuple[Symbol, ...]
    doc: str = ""


def outline(text: str, path: str) -> Outline:
    """The outline of one module's source; a file Python cannot parse raises `ScanError`."""
    tree = _parse(text, path)
    symbols: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node) or ""
            symbols.append(Symbol(node.name, "function", node.lineno, summarize(doc),
                                  signature=f"({ast.unparse(node.args)})", doc=doc))
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node) or ""
            members = tuple(child.name for child in node.body
                            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)))
            symbols.append(Symbol(node.name, "class", node.lineno, summarize(doc), members,
                                  doc=doc))
    doc = ast.get_docstring(tree) or ""
    return Outline(summarize(doc), tuple(symbols), doc)


def module_summary(text: str, path: str) -> str:
    """The first line of the module docstring, without parsing signatures for display."""
    doc = ast.get_docstring(_parse(text, path)) or ""
    return doc.splitlines()[0] if doc else ""


def _parse(text: str, path: str) -> ast.Module:
    try:
        return ast.parse(text, filename=path)
    except SyntaxError as error:
        raise ScanError(f"{path}:{error.lineno}: cannot parse: {error.msg}; "
                        "fix the Python syntax") from error


def summarize(docstring: str | None) -> str:
    """The first paragraph on one line, cut at a word boundary after `SUMMARY_LIMIT` characters.

    A first sentence would be shorter, but splitting at a full stop breaks on abbreviations
    such as "et al." and "e.g.", so the paragraph is the unit.
    """
    if not docstring:
        return ""
    paragraph = " ".join(docstring.strip().split("\n\n", 1)[0].split())
    if len(paragraph) <= SUMMARY_LIMIT:
        return paragraph
    cut = paragraph[:SUMMARY_LIMIT].rsplit(" ", 1)[0]
    return cut + " ..."

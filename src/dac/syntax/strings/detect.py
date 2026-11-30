"""Find string literals that name a module being moved.

`mock.patch("pkg.old.f")`, `monkeypatch.setattr("pkg.old.f", ...)`,
`importlib.import_module("pkg.old")` and lazy/dispatch maps are references a plain import
rewrite cannot see. A literal is `exact` only when a moved module is the literal or its dotted
prefix and the literal sits in a reference position (a known call argument or a mapping value).
Any other literal that still contains a moved module is `ambiguous`: it is reported and never
rewritten, because a data string may not be a reference at all (`docs/SOURCES.md` C6-4).
"""

import ast
from dataclasses import dataclass
from enum import StrEnum

from ...core.ids import is_within


class Confidence(StrEnum):
    EXACT = "exact"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class StringReference:
    value: str
    line: int
    col: int
    confidence: Confidence
    via: str
    old_prefix: str = ""
    new_prefix: str = ""

    @property
    def replacement(self) -> str | None:
        """The new literal value for an exact reference; None for an ambiguous one."""
        if self.confidence is not Confidence.EXACT:
            return None
        changed = self.old_prefix + self.value[len(self.old_prefix):]
        return self.new_prefix + changed[len(self.old_prefix):]


def detect_strings(source: str, destinations: dict[str, str],
                   filename: str = "<source>") -> list[StringReference]:
    """Every moved-module reference in `source`, exact or ambiguous, in source order."""
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError:
        return []
    lines = source.splitlines()
    moved = sorted(destinations, key=len, reverse=True)
    found: list[StringReference] = []
    for node, context in _constants(tree):
        if not isinstance(node.value, str):
            continue
        if context.exact_via is None and context.container is None:
            continue
        old, new = _moved_prefix(node.value, moved, destinations)
        if old is None or new is None:
            continue
        line, col = context.line, _char_col(lines, node.lineno, node.col_offset)
        if context.exact_via is not None and context.container != "ambiguous":
            found.append(StringReference(node.value, line, col, Confidence.EXACT,
                                         context.exact_via, old, new))
        else:
            found.append(StringReference(node.value, line, col, Confidence.AMBIGUOUS,
                                         context.container or "data", old, new))
    return sorted(found, key=lambda item: (item.line, item.col))


class _Context:
    __slots__ = ("container", "exact_via", "line")

    def __init__(self) -> None:
        self.exact_via: str | None = None
        self.container: str | None = None
        self.line = 0


def _constants(tree: ast.AST):
    """Yield `(Constant, context)` for every string constant that is not a docstring/no-op."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node, _context(tree, node)


def _context(tree: ast.AST, target: ast.Constant) -> _Context:
    context = _Context()
    context.line = target.lineno
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            children = value if isinstance(value, list) else [value]
            if not any(child is target for child in children):
                continue
            if isinstance(parent, ast.Expr):
                return context  # docstring or a bare string: never a reference
            if isinstance(parent, ast.Call) and field == "args":
                context.exact_via = _call_kind(parent.func)
                return context
            if isinstance(parent, ast.Dict):
                if field == "values":
                    context.exact_via = "lazy_map"
                    context.container = "lazy_map"
                else:
                    context.container = "dispatch_table_key"
                return context
            context.container = "ambiguous"
            return context
    return context


def _call_kind(func: ast.expr) -> str | None:
    last = func.id if isinstance(func, ast.Name) else (
        func.attr if isinstance(func, ast.Attribute) else "")
    if last == "patch":
        return "mock_patch"
    if last == "object" and isinstance(func, ast.Attribute):
        inner = func.value
        if isinstance(inner, ast.Attribute) and inner.attr == "patch":
            return "mock_patch"
    if last == "import_module":
        return "importlib"
    if last == "__import__":
        return "dunder_import"
    if last == "setattr" and isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) \
            and func.value.id == "monkeypatch":
        return "monkeypatch"
    return None


def _moved_prefix(value: str, moved: list[str],
                  destinations: dict[str, str]) -> tuple[str | None, str | None]:
    for old in moved:
        if is_within(value, old):
            return old, destinations[old]
    return None, None


def _char_col(lines: list[str], line: int, byte_col: int) -> int:
    """AST columns count UTF-8 bytes; tokenize columns count characters."""
    if not 1 <= line <= len(lines):
        return byte_col
    prefix = lines[line - 1].encode("utf-8")[:byte_col]
    return len(prefix.decode("utf-8", "replace"))

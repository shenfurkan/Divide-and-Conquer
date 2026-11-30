"""Findings reported by external quality tools (ruff, basedpyright) about the analysed project.

`dac` does not reimplement linting or type checking; it runs the project's tools and uses their
findings as architecture evidence. Clean lint and types make module boundaries explicit, and a
type checker is the fastest independent detector of references a move has broken.
"""

from dataclasses import dataclass
from enum import StrEnum


class Category(StrEnum):
    """What a finding means for modularisation."""

    BROKEN_REFERENCE = "broken-reference"
    """An import or attribute that does not resolve: after a move, a reference that was missed."""
    VIA_ALIAS_SHIM = "via-alias-shim"
    """Read through a `sys.modules` alias shim: works at run time, invisible to type checkers;
    retarget it to the real owner before the shim is deleted."""
    IMPORT_HYGIENE = "import-hygiene"
    """Unused, duplicate, star or late imports: noise that hides the real dependency graph."""
    TYPE = "type"
    """Other type errors."""
    STYLE = "style"
    """Everything else the tools report."""


@dataclass(frozen=True, slots=True, order=True)
class Diagnostic:
    """One finding. `path` is project-relative POSIX; `line` 1-based; `col` 0-based."""

    tool: str
    code: str
    path: str
    line: int
    col: int
    message: str
    category: Category

"""Name rules: what a module or package name must not be, and what it should avoid.

Sources (docs/NAMING.md): Deissenboeck & Pizka (2006) on concise and consistent naming (one
concept, one name); Lawrie et al. (2007) on dictionary words versus single letters; PEP 8 for
module names; the case-study lesson that a package named `io` shadows the standard library.
"""

import keyword
import re
import sys
from collections.abc import Set
from dataclasses import dataclass
from enum import StrEnum


class Severity(StrEnum):
    INVALID = "invalid"
    """Cannot be imported as written, or breaks other imports."""
    WEAK = "weak"
    """Importable, but says little or misleads."""


@dataclass(frozen=True, slots=True, order=True)
class NameProblem:
    name: str
    severity: Severity
    reason: str


GENERIC = frozenset({"utils", "util", "misc", "helpers", "helper", "manager", "managers",
                     "stuff", "things", "other", "temp", "tmp", "new", "old", "common",
                     "general", "generic", "base", "lib", "functions", "functionality"})
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_STEP = re.compile(r"(?:^|_)(?:step|part|phase|stage|v)?\d+\Z")


def check_name(name: str, parent: str | None = None,
               third_party: Set[str] = frozenset()) -> list[NameProblem]:
    """Problems of one dotted-path component `name`, placed under package `parent`."""
    problems: list[NameProblem] = []

    def add(severity: Severity, reason: str) -> None:
        problems.append(NameProblem(name, severity, reason))

    if not _IDENTIFIER.match(name):
        add(Severity.INVALID, "not a Python identifier")
        return problems
    if keyword.iskeyword(name) or keyword.issoftkeyword(name):
        add(Severity.INVALID, "is a Python keyword")
    if name != name.lower():
        add(Severity.WEAK, "module names are lowercase (PEP 8)")
    if name in sys.stdlib_module_names:
        add(Severity.WEAK, f"shadows the standard-library module {name!r}")
    if name in third_party:
        add(Severity.WEAK, f"shadows the installed package {name!r}")
    if name in GENERIC:
        add(Severity.WEAK, "generic name: say what the module decides or owns")
    if _STEP.search(name):
        add(Severity.WEAK, "numbered or step name: name the responsibility, not the order")
    if len(name.strip("_")) == 1:
        add(Severity.WEAK, "single letter: use a word")
    if parent and (name == parent or name.startswith(parent + "_")):
        add(Severity.WEAK, f"repeats its package name {parent!r}")
    return problems

"""Where the static source/test navigation is written and what it looks for."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InventorySettings:
    """A project-relative JSON output plus the files and dynamic-reference heuristics to scan.

    `paths` are project-relative files or directories added to the scanned source package;
    `dynamic_calls` names callables whose arguments are navigation references, and
    `literal_prefixes` selects string constants that name source, test or resource paths.
    """

    output: str
    paths: tuple[str, ...] = ()
    dynamic_calls: tuple[str, ...] = ("__import__", "import_module")
    literal_prefixes: tuple[str, ...] = ("src/", "tests/")

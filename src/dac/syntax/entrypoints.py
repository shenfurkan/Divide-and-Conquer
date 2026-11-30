"""Rewrite `pyproject.toml` entry-point targets that name a moved module.

Entry points (`[project.scripts]`, `[project.gui-scripts]`, `[project.entry-points.*]`) hold a
`module:attribute` string that no import rewrite can see. Only the module part of such a value
is changed; keys, quotes, extras and every other line stay byte-identical. A value whose module
cannot be rewritten safely is reported, never guessed.
"""

import re

from ..core.ids import is_within

_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
_ENTRY = re.compile(r"""^(\s*[^=\[#]+?=\s*)(["'])([^"']*)\2(\s*(?:#.*)?)$""")
_SECTIONS = {"project.scripts", "project.gui-scripts"}


def rewrite_entry_points(source: str, destinations: dict[str, str]) -> tuple[str, int, list[str]]:
    """Return `(text, rewritten count, skipped reasons)`; only entry-point targets change."""
    lines = source.splitlines(keepends=True)
    section = ""
    moved = sorted(destinations, key=len, reverse=True)
    out: list[str] = []
    count = 0
    skipped: list[str] = []
    for number, line in enumerate(lines, start=1):
        new_line = line
        header = _SECTION.match(line)
        if header:
            section = header.group(1).strip().strip('"').strip("'")
        elif section in _SECTIONS or section.startswith("project.entry-points."):
            entry = _ENTRY.match(line)
            if entry:
                prefix, quote, value, suffix = entry.groups()
                head, bracket, extras = value.partition(" [")
                module, separator, attribute = head.partition(":")
                old = next((name for name in moved if is_within(module, name)), None)
                if old is not None and "\\" in value:
                    skipped.append(f"line {number}: entry point {value!r} is escaped")
                elif old is not None:
                    replacement = destinations[old] + module[len(old):]
                    new_line = (f"{prefix}{quote}{replacement}{separator}{attribute}"
                                f"{bracket}{extras}{quote}{suffix}")
                    count += 1
        out.append(new_line)
    return "".join(out), count, skipped

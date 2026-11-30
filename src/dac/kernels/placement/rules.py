"""Placement rules: the first pattern that matches a module decides its target package.

A rule is a regular expression searched in the module's root-relative dotted name and a target
template; a named group can be substituted (`^(?P<leaf>\\w+)_util$` -> `core.{leaf}`). Rules are
data, so a placement can be reviewed, diffed and re-run without touching the solver.
"""

import re
from dataclasses import dataclass
from string import Formatter

from ...core.errors import ConfigError


@dataclass(frozen=True, slots=True)
class Rule:
    pattern: str
    target: str

    def __post_init__(self) -> None:
        try:
            compiled = re.compile(self.pattern)
        except re.error as error:
            raise ConfigError(f"rule {self.pattern!r}: {error}") from error
        fields = {name for _, name, _, _ in Formatter().parse(self.target) if name}
        missing = fields - set(compiled.groupindex)
        if missing:
            raise ConfigError(f"rule {self.pattern!r}: target {self.target!r} uses "
                              f"{', '.join(sorted(missing))} but the pattern names no such group")

    def destination(self, name: str) -> str | None:
        match = re.search(self.pattern, name)
        if match is None:
            return None
        return self.target.format(**match.groupdict())


@dataclass(frozen=True, slots=True)
class PlacementRules:
    rules: tuple[Rule, ...] = ()
    pins: frozenset[str] = frozenset()
    """Root-relative module prefixes that stay where they are, whatever a rule says."""

    def destination(self, name: str) -> str | None:
        """The target of the first matching rule, or None."""
        for rule in self.rules:
            target = rule.destination(name)
            if target is not None:
                return target
        return None

    def pinned(self, name: str) -> bool:
        return any(name == pin or name.startswith(pin + ".") for pin in self.pins)

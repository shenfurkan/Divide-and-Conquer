"""Read a placement rules file (`dac place --rules`): `[[rules]]` and `[pins]` in TOML.

A rule is `{match = '<regex>', target = '<package template>'}`; a pin is
`'<module prefix>' = 'keep'`. Unknown keys and values are refused, so a misspelt rule cannot
silently place nothing.
"""

import tomllib
from pathlib import Path
from typing import Any

from ...core.errors import ConfigError
from ...kernels.placement.rules import PlacementRules, Rule


def read_rules(path: Path) -> PlacementRules:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path}: cannot read placement rules: {error}") from error
    unknown = set(data) - {"rules", "pins"}
    if unknown:
        raise ConfigError(f"{path}: unknown keys: {', '.join(sorted(unknown))}")
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        raise ConfigError(f"{path}: rules must be a list of tables")
    parsed = tuple(_rule(path, item) for item in rules)
    pins = data.get("pins", {})
    if not isinstance(pins, dict) or any(not isinstance(value, str) or value != "keep"
                                         for value in pins.values()):
        raise ConfigError(f"{path}: pins must map module prefixes to \"keep\"")
    return PlacementRules(parsed, frozenset(pins))


def _rule(origin: Path, value: Any) -> Rule:
    if (not isinstance(value, dict) or set(value) != {"match", "target"}
            or not isinstance(value["match"], str) or not isinstance(value["target"], str)):
        raise ConfigError(f'{origin}: every rule needs exactly match and target, e.g. '
                          'match = "^(?P<leaf>\\w+)_io$", target = "core.{leaf}"')
    return Rule(value["match"], value["target"])

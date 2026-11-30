"""Dotted module names: validation and prefix arithmetic.

Names are absolute (`pkg.sub.mod`). The empty string is never a valid module name; callers that
need "the root package itself" use the root name.
"""

import re

from .errors import ConfigError

_PART = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def validate_module_name(name: str) -> str:
    """Return `name` unchanged if every dotted part is a Python identifier, else raise."""
    if not name or not all(_PART.match(part) for part in name.split(".")):
        raise ConfigError(f"not a dotted module name: {name!r}")
    return name


def is_within(name: str, prefix: str) -> bool:
    """True when `name` is `prefix` itself or lies below it (`a.b` is within `a`, `ab` is not)."""
    return name == prefix or name.startswith(prefix + ".")


def bucket(name: str, depth: int) -> str:
    """The first `depth` dotted parts of `name` (the whole name when it is shorter)."""
    if depth < 1:
        raise ValueError(f"bucket depth must be >= 1, got {depth}")
    return ".".join(name.split(".")[:depth])


def relative_to(name: str, root: str) -> str:
    """`name` without the `root.` prefix; the root itself maps to the empty string."""
    if name == root:
        return ""
    if not name.startswith(root + "."):
        raise ValueError(f"{name!r} is not inside {root!r}")
    return name[len(root) + 1:]

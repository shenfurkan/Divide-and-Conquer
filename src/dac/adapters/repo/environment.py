"""What the running Python environment provides, for name-shadowing checks."""

import importlib.metadata


def installed_top_level_names() -> frozenset[str]:
    """Top-level import names of every installed distribution (e.g. `numpy`, `yaml`)."""
    return frozenset(importlib.metadata.packages_distributions())

"""Errors dac reports to its user.

Every expected failure is a `DacError`, so the CLI can map it to an exit code without
hiding unexpected crashes.
"""


class DacError(Exception):
    """Base class for user-facing dac errors."""


class ConfigError(DacError):
    """The project configuration is missing, malformed or inconsistent."""


class ScanError(DacError):
    """A source file could not be read or parsed."""

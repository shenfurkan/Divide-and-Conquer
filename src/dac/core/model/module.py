"""Facts about one module that do not need its imports."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModuleFacts:
    """One importable module.

    `name` is the absolute dotted name (a package's name for its `__init__.py`), `path` the
    project-relative POSIX path, `lines` the physical line count.
    """

    name: str
    path: str
    is_package: bool
    lines: int
    shim_line: int | None = None

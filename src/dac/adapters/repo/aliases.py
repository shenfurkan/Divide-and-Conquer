"""Module lookup under import roots, and modules that replace themselves in `sys.modules`.

A shim such as `sys.modules[__name__] = other_module` works at run time, but static type
checkers cannot follow the swap and report every attribute read through it as unknown. Those
findings are references to retarget before the shim is deleted, not broken references.
"""

import ast
from collections.abc import Sequence
from pathlib import Path

from ...syntax.shims import module_shim_line


def module_file(roots: Sequence[Path], module: str) -> Path | None:
    """The source file of dotted `module` under any of `roots`, or None."""
    relative = Path(*module.split("."))
    for root in roots:
        for candidate in (root / relative.with_suffix(".py"), root / relative / "__init__.py"):
            if candidate.is_file():
                return candidate
    return None


def top_level_names(roots: Sequence[Path]) -> set[str]:
    """Top-level module and package names directly under `roots` (missing roots are skipped)."""
    return {path.stem for root in roots if root.is_dir() for path in root.iterdir()
            if path.suffix == ".py" or (path / "__init__.py").is_file()}


def is_alias_shim(path: Path) -> bool:
    """True when the module assigns to `sys.modules[__name__]`."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return False
    return module_shim_line(tree) is not None

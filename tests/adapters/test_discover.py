"""Module discovery: names, packages and line counts, and a missing root package."""

import pytest

from dac.adapters.repo.discover import discover_modules
from dac.core.errors import ConfigError


def test_modules_packages_and_line_counts(tmp_path):
    root = tmp_path / "src" / "pkg"
    (root / "core" / "__pycache__").mkdir(parents=True)
    (root / "__init__.py").write_text("")
    (root / "core" / "__init__.py").write_text('"""Doc."""\n')
    (root / "core" / "ids.py").write_text("a = 1\nb = 2")  # no final newline
    (root / "core" / "__pycache__" / "ids.cpython-314.py").write_text("")
    (root / "core" / "generated_x.py").write_text("")
    found = discover_modules(tmp_path, "src", "pkg", exclude=("src/pkg/core/generated_*",))
    assert [(m.name, m.path, m.is_package, m.lines) for m in found] == [
        ("pkg", "src/pkg/__init__.py", True, 0),
        ("pkg.core", "src/pkg/core/__init__.py", True, 1),
        ("pkg.core.ids", "src/pkg/core/ids.py", False, 2),
    ]


def test_missing_root_package_is_a_configuration_error(tmp_path):
    with pytest.raises(ConfigError, match="root package not found"):
        discover_modules(tmp_path, "src", "absent")

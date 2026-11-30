"""Shared fixtures: small synthetic repositories written into a temporary directory."""

import textwrap
from pathlib import Path

import pytest


def write_files(base: Path, files: dict[str, str]) -> None:
    for relative, text in files.items():
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")


def layers_toml(layers: list[list[str]]) -> str:
    return "[" + ", ".join("[" + ", ".join(f'"{name}"' for name in layer) + "]"
                           for layer in layers) + "]"


@pytest.fixture
def make_repo(tmp_path: Path):
    """Build `<tmp>/src/<root>/...` plus a `[tool.dac]` table and return the project path."""

    def build(files: dict[str, str], layers: list[list[str]], root: str = "pkg",
              extra: str = "", project: Path | None = None) -> Path:
        project = project or tmp_path
        project.mkdir(parents=True, exist_ok=True)
        (project / "pyproject.toml").write_text(
            f'[tool.dac]\nroot = "src/{root}"\nlayers = {layers_toml(layers)}\n{extra}',
            encoding="utf-8")
        write_files(project / "src" / root, {"__init__.py": "", **files})
        return project

    return build

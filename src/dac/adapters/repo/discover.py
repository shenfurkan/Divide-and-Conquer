"""Find the modules of the configured root package."""

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from ...core.errors import ConfigError
from ...core.location import SourceSpan
from ...core.model.module import ModuleFacts
from .aliases import module_file


@dataclass(frozen=True, slots=True)
class ExternalFile:
    """A `.py` file under an `import_roots` directory, with the module name it would import as."""

    path: Path
    display: str
    module: str
    is_package: bool


def discover_modules(project_dir: Path, source_dir: str, root_package: str,
                     exclude: tuple[str, ...] = ()) -> list[ModuleFacts]:
    """Every `.py` file under `<project>/<source_dir>/<root_package>`, sorted by name.

    `exclude` holds glob patterns matched against project-relative POSIX paths. `__pycache__`
    is always skipped. A missing root package or a root without `__init__.py` is a
    configuration error, because nothing below it would be importable as a package.
    """
    base = project_dir / source_dir if source_dir else project_dir
    root_dir = base / root_package
    if not (root_dir / "__init__.py").is_file():
        raise ConfigError(f"root package not found: {root_dir / '__init__.py'}")
    modules: list[ModuleFacts] = []
    for path in sorted(root_dir.rglob("*.py")):
        relative = path.relative_to(project_dir).as_posix()
        if "__pycache__" in path.parts or any(fnmatch(relative, pattern) for pattern in exclude):
            continue
        parts = list(path.relative_to(base).with_suffix("").parts)
        is_package = parts[-1] == "__init__"
        if is_package:
            parts.pop()
        modules.append(ModuleFacts(".".join(parts), relative, is_package, _line_count(path)))
    return sorted(modules, key=lambda facts: facts.name)


def discover_configured_files(project_dir: Path, paths: tuple[str, ...],
                              exclude: tuple[str, ...] = ()) -> list[tuple[Path, str]]:
    """`(absolute path, project-relative display)` for every `.py` under the configured paths.

    A path is a project-relative file or directory; a missing or non-Python entry is a
    configuration error, because a navigation command must not silently drop its input.
    """
    result = []
    for configured in paths:
        path = project_dir / configured
        if path.is_dir():
            candidates = sorted(path.rglob("*.py"))
        elif path.is_file() and path.suffix == ".py":
            candidates = [path]
        else:
            raise ConfigError(f"configured path not found or not Python: {configured}")
        for candidate in candidates:
            if any(part == "__pycache__" or part == "build" or part.endswith(".egg-info")
                   for part in candidate.parts):
                continue
            display = candidate.relative_to(project_dir).as_posix()
            if not any(fnmatch(display, pattern) for pattern in exclude):
                result.append((candidate, display))
    return result


def _line_count(path: Path) -> int:
    data = path.read_bytes()
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def has_source_package(source: Path, package: str) -> bool:
    return (source / package).is_dir() or module_file((source,), package) is not None


def present_retired_paths(project: Path, retired: tuple[str, ...]) -> tuple[SourceSpan, ...]:
    return tuple(SourceSpan(path, 1, 0) for path in sorted(set(retired))
                 if (project / path).exists() or (project / path).is_symlink())


def discover_external_files(project_dir: Path, roots: tuple[str, ...],
                            exclude: tuple[str, ...] = ()) -> list[ExternalFile]:
    """Readable `.py` files under `roots`, the directories `import_roots` names.

    A root is project-relative unless absolute; a missing root is a configuration error. The
    module name comes from the file's path inside its root, so relative imports in a test file
    resolve against the test package, not against the analysed package.
    """
    files: list[ExternalFile] = []
    for root in roots:
        base = Path(root) if Path(root).is_absolute() else project_dir / root
        if not base.is_dir():
            raise ConfigError(f"import root not found: {base}")
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            try:
                display = path.relative_to(project_dir).as_posix()
            except ValueError:
                display = path.as_posix()
            if any(fnmatch(display, pattern) for pattern in exclude):
                continue
            parts = list(path.relative_to(base).with_suffix("").parts)
            is_package = parts[-1] == "__init__"
            if is_package:
                parts.pop()
            files.append(ExternalFile(path, display, ".".join(parts), is_package))
    return files

"""Load the check policy from an explicit file, `dac.toml`, or `pyproject.toml`.

Precedence: `--config PATH`, then `dac.toml`, then `pyproject.toml [tool.dac]`, so a shared
policy can live outside the analysed project. Every value is validated here; nothing downstream
sees raw TOML.
"""

import tomllib
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from ...core.errors import ConfigError
from ...core.ids import validate_module_name
from ...core.model.edge import EdgeKind
from ...core.model.flow import FlowStep
from ...core.plan.inventory import InventorySettings
from ...core.plan.policy import CheckPolicy, LayerSpec

_KEYS = {"root", "layers", "enforce", "exempt", "package_depth", "baseline", "exclude",
         "deprecated", "tools", "import_roots", "map", "skeleton", "inventory",
         "external_imports", "resolve_imports", "max_module_lines", "max_root_modules",
         "max_module_shims", "max_internal_facades"}
_MAP_KEYS = {"flow"}
_STEP_KEYS = {"name", "target", "group"}


def load_policy(project_dir: Path, config: Path | None = None) -> CheckPolicy:
    """The validated policy of the project in `project_dir`, or of the explicit `config` file."""
    table, origin = _find_table(project_dir, config)
    unknown = set(table) - _KEYS
    if unknown:
        raise ConfigError(f"{origin}: unknown keys: {', '.join(sorted(unknown))}")
    root = PurePosixPath(_string(table, "root", origin))
    if root.is_absolute() or ".." in root.parts or not root.name:
        raise ConfigError(f"{origin}: root must be a relative path to the package directory")
    layers = table.get("layers")
    if not isinstance(layers, list) or not all(
            isinstance(layer, list) and all(isinstance(name, str) for name in layer)
            for layer in layers):
        raise ConfigError(f"{origin}: layers must be a list of lists of package names")
    defaults = CheckPolicy.__dataclass_fields__
    deprecated = table.get("deprecated", {})
    retired = ()
    if isinstance(deprecated, list):
        retired = tuple(project_path(path, f"{origin}: deprecated")
                        for path in _strings(table, "deprecated", origin, []))
    resolve = tuple(_strings(table, "resolve_imports", origin, []))
    for package in resolve:
        _top_level(package, f"{origin}: resolve_imports")
    boundary = _external_imports(table, origin, root.name)
    _skeleton(table, origin)
    _inventory(table, origin)
    return CheckPolicy(
        source_dir=str(root.parent) if str(root.parent) != "." else "",
        root_package=root.name,
        layers=LayerSpec(tuple(tuple(layer) for layer in layers)),
        enforce=frozenset(_edge_kind(kind, origin) for kind in _strings(
            table, "enforce", origin, [kind.value for kind in defaults["enforce"].default])),
        exempt=frozenset(_strings(table, "exempt", origin, sorted(defaults["exempt"].default))),
        package_depth=_integer(table, "package_depth", origin, defaults["package_depth"].default),
        baseline=None if table.get("baseline") is False else
        _string(table, "baseline", origin, defaults["baseline"].default),
        exclude=tuple(_strings(table, "exclude", origin, [])),
        deprecated={} if isinstance(deprecated, list) else _mapping(table, "deprecated", origin),
        tools=_tools(table, origin, defaults["tools"].default_factory()),
        import_roots=tuple(_strings(table, "import_roots", origin, [])),
        external_imports=boundary,
        deprecated_paths=retired,
        resolve_imports=resolve,
        max_module_lines=_limit(table, "max_module_lines", origin),
        max_root_modules=_limit(table, "max_root_modules", origin),
        max_module_shims=_limit(table, "max_module_shims", origin),
        max_internal_facades=_limit(table, "max_internal_facades", origin),
        origin=origin,
    )


def load_flow(project_dir: Path, config: Path | None = None) -> tuple[FlowStep, ...]:
    """The program flow declared in `[tool.dac.map] flow`; empty when none is declared.

    Only the shape is checked here; whether each target names a real function is a question
    about the scanned code, answered where the map is built.
    """
    table, origin = _find_table(project_dir, config)
    section = _table(table.get("map", {}), f"{origin}: map")
    unknown = set(section) - _MAP_KEYS
    if unknown:
        raise ConfigError(f"{origin}: map: unknown keys: {', '.join(sorted(unknown))}")
    steps = section.get("flow", [])
    if not isinstance(steps, list):
        raise ConfigError(f"{origin}: map.flow must be a list of tables")
    result: list[FlowStep] = []
    for number, raw in enumerate(steps, 1):
        where = f"{origin}: map.flow step {number}"
        step = _table(raw, where)
        unknown = set(step) - _STEP_KEYS
        if unknown:
            raise ConfigError(f"{where}: unknown keys: {', '.join(sorted(unknown))}")
        target = _string(step, "target", where)
        module, _, qualified = target.partition(":")
        if not module or not qualified:
            raise ConfigError(f"{where}: target must be module:function or module:Class.method, "
                              f"got {target!r}")
        group = step.get("group", "")
        if not isinstance(group, str):
            raise ConfigError(f"{where}: group must be a string")
        result.append(FlowStep(_string(step, "name", where), target, group))
    return tuple(result)


def load_skeleton(project_dir: Path, config: Path | None = None) -> tuple[str, str | None]:
    table, origin = _find_table(project_dir, config)
    settings = _skeleton(table, origin)
    if settings is None:
        raise ConfigError(f"{origin}: skeleton.output is missing; set a project-relative "
                          "path for the generated text")
    return settings


def _skeleton(table: dict[str, Any], origin: str) -> tuple[str, str | None] | None:
    if "skeleton" not in table:
        return None
    where = f"{origin}: skeleton"
    section = _table(table["skeleton"], where)
    unknown = section.keys() - {"output", "cluster_map"}
    if unknown:
        raise ConfigError(f"{where}: unknown keys: {', '.join(sorted(unknown))}")
    output = project_path(_string(section, "output", where), where)
    cluster_map = (project_path(_string(section, "cluster_map", where), where)
                   if "cluster_map" in section else None)
    if PurePosixPath(output).suffix != ".txt":
        raise ConfigError(f"{where}: output must be a .txt file; choose a text index path")
    return output, cluster_map


def load_inventory(project_dir: Path, config: Path | None = None) -> InventorySettings:
    """The static navigation settings of the project, or of the explicit `config` file."""
    table, origin = _find_table(project_dir, config)
    settings = _inventory(table, origin)
    if settings is None:
        raise ConfigError(f"{origin}: inventory.output is missing; set a project-relative "
                          "path for the generated JSON navigation")
    return settings


def _inventory(table: dict[str, Any], origin: str) -> InventorySettings | None:
    if "inventory" not in table:
        return None
    where = f"{origin}: inventory"
    section = _table(table["inventory"], where)
    unknown = section.keys() - {"output", "paths", "dynamic_calls", "literal_prefixes"}
    if unknown:
        raise ConfigError(f"{where}: unknown keys: {', '.join(sorted(unknown))}")
    output = project_path(_string(section, "output", where), where)
    if PurePosixPath(output).suffix != ".json":
        raise ConfigError(f"{where}: output must be a .json file; choose a JSON path")
    paths = tuple(project_path(path, where) for path in _strings(section, "paths", where, []))
    dynamic = tuple(_strings(section, "dynamic_calls", where, ["__import__", "import_module"]))
    for name in dynamic:
        if not name.isidentifier():
            raise ConfigError(f"{where}: dynamic_calls entry {name!r} is not a callable name")
    prefixes = tuple(_strings(section, "literal_prefixes", where, ["src/", "tests/"]))
    if not all(prefixes):
        raise ConfigError(f"{where}: literal_prefixes entries must be non-empty strings")
    return InventorySettings(output, paths, dynamic, prefixes)


def _find_table(project_dir: Path, config: Path | None) -> tuple[dict[str, Any], str]:
    if config is not None:
        data = _read(config)
        tool = data.get("tool")
        if isinstance(tool, dict) and "dac" in tool:
            return _table(tool["dac"], f"{config}: [tool.dac]"), f"{config}: [tool.dac]"
        if tool is not None:
            raise ConfigError(f"{config}: no [tool.dac] table")
        return _table(data, str(config)), str(config)
    standalone = project_dir / "dac.toml"
    if standalone.is_file():
        return _read(standalone), "dac.toml"
    pyproject = project_dir / "pyproject.toml"
    if pyproject.is_file():
        table = _read(pyproject).get("tool", {}).get("dac")
        if table is not None:
            return _table(table, "pyproject.toml [tool.dac]"), "pyproject.toml [tool.dac]"
    raise ConfigError(f"no [tool.dac] in pyproject.toml and no dac.toml in {project_dir}")


def _read(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path}: {error}") from error


def _table(value: Any, origin: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{origin} must be a table")
    return value


def project_path(value: str, where: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.name or "\\" in value:
        raise ConfigError(f"{where}: invalid project-relative path {value!r}; use a path "
                          "inside the project without '..'")
    return path.as_posix()


def _top_level(name: str, where: str) -> None:
    if not name.isidentifier():
        raise ConfigError(f"{where}: {name!r} is not a top-level package name; use one identifier")


def _external_imports(table: dict[str, Any], origin: str,
                      root: str) -> dict[str, tuple[str, ...]]:
    where = f"{origin}: external_imports"
    rules = _table(table.get("external_imports", {}), where)
    result = {}
    for package in rules:
        _top_level(package, where)
        if package == root or package.startswith("_"):
            raise ConfigError(f"{where}: {package!r} must be a public external package")
        prefixes = _strings(rules, package, where, [])
        for prefix in prefixes:
            validate_module_name(prefix)
        result[package] = tuple(prefixes)
    return result


def _limit(table: dict[str, Any], key: str, origin: str) -> int | None:
    if key not in table:
        return None
    value = _integer(table, key, origin, 0)
    if value < 0:
        raise ConfigError(f"{origin}: {key} must be non-negative; use zero to forbid it")
    return value


def _string(table: dict[str, Any], key: str, origin: str, default: str | None = None) -> str:
    value = table.get(key, default)
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{origin}: {key} must be a non-empty string")
    return value


def _strings(table: dict[str, Any], key: str, origin: str, default: list[str]) -> list[str]:
    value = table.get(key, default)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{origin}: {key} must be a list of strings")
    return value


def _mapping(table: dict[str, Any], key: str, origin: str) -> dict[str, str]:
    value = table.get(key, {})
    if not isinstance(value, dict) or not all(
            isinstance(old, str) and isinstance(new, str) for old, new in value.items()):
        raise ConfigError(f"{origin}: {key} must be a table of module = replacement strings")
    return value


def _tools(table: dict[str, Any], origin: str,
           default: Mapping[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    value = table.get("tools", {})
    if not isinstance(value, dict) or not all(
            isinstance(command, list) and all(isinstance(part, str) for part in command)
            for command in value.values()):
        raise ConfigError(f"{origin}: tools must map ruff/pyright to command lists, "
                          'e.g. pyright = ["uvx", "basedpyright"]')
    return {**default, **{tool: tuple(command) for tool, command in value.items()}}


def _integer(table: dict[str, Any], key: str, origin: str, default: int) -> int:
    value = table.get(key, default)
    # bool is an int subclass; `package_depth = true` is a mistake, not 1.
    if not isinstance(value, int) or isinstance(value, bool):
        raise ConfigError(f"{origin}: {key} must be an integer")
    return value


def _edge_kind(value: str, origin: str) -> EdgeKind:
    try:
        return EdgeKind(value)
    except ValueError:
        choices = ", ".join(kind.value for kind in EdgeKind)
        raise ConfigError(
            f"{origin}: unknown edge kind {value!r} (choose from {choices})") from None

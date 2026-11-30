"""Read `import-linter` and `tach` contracts from their documented configuration files.

Both tools keep their contract list in TOML: import-linter in `[tool.importlinter]` of
`pyproject.toml` (docs/get_started/configure.md), tach in `tach.toml` or `[tool.tach]`
(docs/usage/configuration.md). Every key this reader does not implement is reported as a
warning with the contract it belongs to; nothing is silently dropped.
"""

import tomllib
from pathlib import Path
from typing import Any

from ...core.errors import ConfigError
from ...core.plan.contracts import Contract, ContractSet, Forbidden, Independence, Layers

_IMPORT_LINTER_KEYS = {"root_package", "root_packages", "include_external_packages",
                       "exclude_type_checking_imports", "contracts"}
_LAYER_KEYS = {"name", "type", "layers", "containers", "exhaustive"}
_FORBIDDEN_KEYS = {"name", "type", "source_modules", "forbidden_modules",
                   "allow_indirect_imports", "as_packages"}
_INDEPENDENCE_KEYS = {"name", "type", "modules"}
_IGNORED_CONTRACT_KEYS = {"ignore_imports", "unmatched_ignore_imports_alerting",
                          "broken_contract_guidance", "exhaustive_ignores", "id"}
_UNSUPPORTED_OPTIONS = {"ignore_imports", "unmatched_ignore_imports_alerting",
                        "broken_contract_guidance", "exhaustive_ignores"}
_TACH_KEYS = {"exclude", "ignore_type_checking_imports", "exact", "forbid_circular_dependencies",
              "layers_explicit_depends_on", "respect_gitignore", "root_module", "rules",
              "source_roots", "modules", "interfaces", "layers", "cache", "external", "plugins",
              "use"}
_TACH_MODULE_KEYS = {"path", "paths", "depends_on", "cannot_depend_on", "layer", "visibility",
                     "utility", "unchecked", "exclude"}


def read_contracts(project_dir: Path) -> ContractSet:
    """Contracts from `[tool.importlinter]`, then `[tool.tach]`, then `tach.toml`."""
    pyproject = project_dir / "pyproject.toml"
    data = _read(pyproject) if pyproject.is_file() else {}
    import_linter = data.get("tool", {}).get("importlinter")
    if import_linter is not None:
        return _import_linter(_table(import_linter, "pyproject.toml [tool.importlinter]"),
                              "pyproject.toml [tool.importlinter]")
    tach = data.get("tool", {}).get("tach")
    if tach is not None:
        return _tach(_table(tach, "pyproject.toml [tool.tach]"),
                     "pyproject.toml [tool.tach]")
    standalone = project_dir / "tach.toml"
    if standalone.is_file():
        return _tach(_read(standalone), "tach.toml")
    raise ConfigError(f"{project_dir}: no [tool.importlinter], [tool.tach] or tach.toml to read")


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


def _warn_unknown(table: dict[str, Any], known: set[str], origin: str) -> list[str]:
    return [f"{origin}: unsupported key {key!r} ignored" for key in sorted(set(table) - known)]


def _warn_options(contract: dict[str, Any], origin: str) -> list[str]:
    return [f"{origin}: option {key!r} is not enforced by dac contracts"
            for key in sorted(set(contract) & _UNSUPPORTED_OPTIONS)]


def _string_list(value: Any, key: str, origin: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{origin}: {key} must be a non-empty list of strings")
    return tuple(value)


def _import_linter(table: dict[str, Any], origin: str) -> ContractSet:
    warnings = _warn_unknown(table, _IMPORT_LINTER_KEYS, origin)
    if table.get("include_external_packages"):
        warnings.append(f"{origin}: include_external_packages is not scanned by dac; "
                        "external imports are outside the graph")
    contracts = table.get("contracts", [])
    if not isinstance(contracts, list) or not all(isinstance(item, dict) for item in contracts):
        raise ConfigError(f"{origin}: contracts must be a list of tables")
    parsed: list[Contract] = []
    for index, contract in enumerate(contracts):
        parsed_contract, contract_warnings = _import_linter_contract(contract, origin, index)
        warnings.extend(contract_warnings)
        if parsed_contract is not None:
            parsed.append(parsed_contract)
    return ContractSet(origin, tuple(parsed), tuple(warnings))


def _import_linter_contract(contract: dict[str, Any], origin: str,
                            index: int) -> tuple[Contract | None, list[str]]:
    name = contract.get("name")
    kind = contract.get("type")
    if not isinstance(name, str) or not name or not isinstance(kind, str):
        raise ConfigError(f"{origin}: contract #{index + 1} needs string name and type")
    where = f"{origin}: contract {name!r}"
    if kind == "layers":
        warnings = _warn_unknown(contract, _LAYER_KEYS | _IGNORED_CONTRACT_KEYS, where)
        warnings += _warn_options(contract, where)
        layers, optional = _layers(contract.get("layers"), where)
        containers = contract.get("containers", [])
        if not isinstance(containers, list) or not all(isinstance(item, str)
                                                       for item in containers):
            raise ConfigError(f"{where}: containers must be a list of strings")
        exhaustive = contract.get("exhaustive", False)
        if not isinstance(exhaustive, bool):
            raise ConfigError(f"{where}: exhaustive must be true or false")
        return Layers(name, layers, tuple(containers), exhaustive,
                      optional=frozenset(optional)), warnings
    if kind == "forbidden":
        warnings = _warn_unknown(contract, _FORBIDDEN_KEYS | _IGNORED_CONTRACT_KEYS, where)
        warnings += _warn_options(contract, where)
        return Forbidden(
            name, _string_list(contract.get("source_modules"), "source_modules", where),
            _string_list(contract.get("forbidden_modules"), "forbidden_modules", where),
            allow_indirect=bool(contract.get("allow_indirect_imports", False)),
            as_packages=bool(contract.get("as_packages", True))), warnings
    if kind == "independence":
        warnings = _warn_unknown(contract, _INDEPENDENCE_KEYS | _IGNORED_CONTRACT_KEYS, where)
        warnings += _warn_options(contract, where)
        return Independence(name, _string_list(contract.get("modules"), "modules", where)), warnings
    warnings = [f"{where}: contract type {kind!r} is not supported; skipped"]
    return None, warnings


def _layers(value: Any, where: str) -> tuple[tuple[tuple[str, ...], ...], set[str]]:
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}: layers must be a non-empty list")
    groups: list[tuple[str, ...]] = []
    optional: set[str] = set()
    for entry in value:
        if not isinstance(entry, str) or not entry.strip():
            raise ConfigError(f"{where}: every layer must be a non-empty string")
        text = entry.strip()
        was_optional = text.startswith("(") and text.endswith(")")
        if was_optional:
            text = text[1:-1].strip()
        separator = "|" if "|" in text else ":" if ":" in text else None
        names = tuple(part.strip() for part in text.split(separator)) if separator else (text,)
        if not all(names):
            raise ConfigError(f"{where}: empty module in layer {entry!r}")
        if was_optional:
            optional.update(names)
        groups.append(names)
    return tuple(groups), optional


def _tach(table: dict[str, Any], origin: str) -> ContractSet:
    warnings = _warn_unknown(table, _TACH_KEYS, origin)
    for key in ("interfaces", "exact", "forbid_circular_dependencies", "root_module",
                "layers_explicit_depends_on", "rules", "cache", "external", "plugins", "use"):
        if key in table:
            warnings.append(f"{origin}: tach {key} is not enforced by dac contracts")
    layers_value = table.get("layers", [])
    if not isinstance(layers_value, list):
        raise ConfigError(f"{origin}: layers must be a list")
    labels: list[str] = []
    closed: set[int] = set()
    for entry in layers_value:
        if isinstance(entry, str):
            labels.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
            if entry.get("closed") is True:
                closed.add(len(labels))
            labels.append(entry["name"])
        else:
            raise ConfigError(f"{origin}: a tach layer must be a string or "
                              '{name = "...", closed = ...}')
    modules = table.get("modules", [])
    if not isinstance(modules, list) or not all(isinstance(item, dict) for item in modules):
        raise ConfigError(f"{origin}: modules must be a list of tables")
    by_layer: dict[str, list[str]] = {label: [] for label in labels}
    contracts: list[Contract] = []
    for index, module in enumerate(modules):
        where = f"{origin}: module #{index + 1}"
        warnings += _warn_unknown(module, _TACH_MODULE_KEYS, where)
        paths = module.get("paths", [module.get("path")])
        if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
            raise ConfigError(f'{where}: path/paths must be a string or a list of strings')
        for key in ("depends_on", "visibility", "utility", "unchecked", "exclude"):
            if key in module:
                warnings.append(f"{where}: tach {key} is not enforced by dac contracts; "
                                "only layer direction and cannot_depend_on are")
        for path in paths:
            if "*" in path:
                warnings.append(f"{where}: glob module path {path!r} is not expanded")
            layer = module.get("layer")
            if isinstance(layer, str):
                if layer not in by_layer:
                    raise ConfigError(f"{where}: layer {layer!r} is not in the top-level layers")
                by_layer[layer].append(path)
            forbidden = module.get("cannot_depend_on")
            if isinstance(forbidden, list) and forbidden:
                contracts.append(Forbidden(f"{path} cannot depend on its list", (path,),
                                           _string_list(forbidden, "cannot_depend_on", where)))
    kept = [label for label in labels if by_layer[label]]
    index = {label: position for position, label in enumerate(kept)}
    groups = tuple(tuple(by_layer[label]) for label in kept)
    if groups:
        contracts.insert(0, Layers("tach layers", groups,
                                   closed=frozenset(index[labels[old]] for old in closed
                                                    if labels[old] in index)))
    return ContractSet(origin, tuple(contracts), tuple(warnings))

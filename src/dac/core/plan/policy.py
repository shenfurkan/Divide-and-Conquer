"""The architecture policy a check enforces.

Layers are ordered lowest first. Inside a layer the listed packages are ordered too: a package
may import packages listed before it, never after it. Ordering siblings is what turns "no
upward imports" into "no package cycles".
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from ..errors import ConfigError
from ..ids import validate_module_name
from ..model.edge import EdgeKind


@dataclass(frozen=True, slots=True)
class LayerSpec:
    """Ordered layers of package prefixes, relative to the root package."""

    layers: tuple[tuple[str, ...], ...]

    def __post_init__(self) -> None:
        if not self.layers or any(not layer for layer in self.layers):
            raise ConfigError("layers must be a non-empty list of non-empty lists")
        seen: set[str] = set()
        for layer in self.layers:
            for prefix in layer:
                validate_module_name(prefix)
                if prefix in seen:
                    raise ConfigError(f"package listed twice in layers: {prefix!r}")
                seen.add(prefix)


@dataclass(frozen=True, slots=True)
class CheckPolicy:
    """Everything `check` needs, already validated.

    `source_dir` is the project-relative directory that contains `root_package`; `exempt`
    holds root-relative module names ("" is the root package) that need no layer;
    `package_depth` is how many dotted parts below the root form one package bucket;
    `deprecated` maps root-relative module prefixes that must not be imported any more to
    their replacements (the cleanup step of a large-scale change: no backsliding).
    """

    source_dir: str
    root_package: str
    layers: LayerSpec
    enforce: frozenset[EdgeKind] = frozenset({EdgeKind.EAGER, EdgeKind.LAZY})
    exempt: frozenset[str] = frozenset({"", "__main__"})
    package_depth: int = 1
    baseline: str | None = ".dac/baseline.json"
    exclude: tuple[str, ...] = field(default=())
    deprecated: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    tools: Mapping[str, tuple[str, ...]] = field(default_factory=lambda: MappingProxyType(
        {"ruff": ("ruff",), "pyright": ("basedpyright",)}))
    import_roots: tuple[str, ...] = ()
    """Extra directories (project-relative or absolute) where modules outside the root package
    are looked up, e.g. the source tree a test suite imports; the source directory is always
    searched."""
    external_imports: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    deprecated_paths: tuple[str, ...] = ()
    resolve_imports: tuple[str, ...] = ()
    max_module_lines: int | None = None
    max_root_modules: int | None = None
    max_module_shims: int | None = None
    max_internal_facades: int | None = None
    origin: str = "policy"

    def __post_init__(self) -> None:
        validate_module_name(self.root_package)
        if self.package_depth < 1:
            raise ConfigError(f"package_depth must be >= 1, got {self.package_depth}")
        if not self.enforce:
            raise ConfigError("enforce must name at least one edge kind")
        for old, new in self.deprecated.items():
            validate_module_name(old)
            validate_module_name(new)
            if old == new:
                raise ConfigError(f"deprecated {old!r} cannot replace itself")
        for tool, command in self.tools.items():
            if tool not in ("ruff", "pyright") or not command:
                raise ConfigError(f"tools: unknown tool {tool!r} or empty command; "
                                  "configure ruff and/or pyright")

    def as_dict(self) -> dict[str, Any]:
        """The effective policy, for reports (configuration should be visible, not implied)."""
        return {
            "root": f"{self.source_dir}/{self.root_package}" if self.source_dir
            else self.root_package,
            "layers": [list(layer) for layer in self.layers.layers],
            "enforce": sorted(kind.value for kind in self.enforce),
            "exempt": sorted(self.exempt),
            "package_depth": self.package_depth,
            "baseline": self.baseline if self.baseline is not None else False,
            "exclude": list(self.exclude),
            "deprecated": dict(sorted(self.deprecated.items())),
            "tools": {tool: list(command) for tool, command in sorted(self.tools.items())},
            "import_roots": list(self.import_roots),
            "external_imports": {name: list(prefixes)
                                 for name, prefixes in sorted(self.external_imports.items())},
            "deprecated_paths": list(self.deprecated_paths),
            "resolve_imports": list(self.resolve_imports),
            "max_module_lines": self.max_module_lines,
            "max_root_modules": self.max_root_modules,
            "max_module_shims": self.max_module_shims,
            "max_internal_facades": self.max_internal_facades,
        }

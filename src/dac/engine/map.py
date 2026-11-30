"""Use case: the map model of a project: packages, modules, outlines, dependencies and flow.

The model answers three questions at three zoom levels (Brown, the C4 model): what the
program does (the declared flow), where code lives (top-level packages in their layers) and
what one package holds and touches (its modules, symbols, dependencies and dependents).
"""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..adapters.repo.source_text import read_source
from ..core.errors import ConfigError
from ..core.ids import is_within
from ..core.model.flow import FlowStep
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.graphalgo.scc import cyclic_components
from ..syntax.outline import Outline, Symbol, outline
from .check import run_check
from .scan import scan


@dataclass(frozen=True, slots=True)
class MapModule:
    """One module: `package` is the nearest package that contains it (itself for a package);
    `imports` are the project modules it imports under the policy's edge kinds."""

    name: str
    path: str
    package: str
    lines: int
    summary: str
    symbols: tuple[Symbol, ...]
    violations: tuple[str, ...]
    doc: str = ""
    imports: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MapPackage:
    """One package; `lines` and `violations` count its whole subtree.

    `depends_on` and `used_by` name the nearest packages of imports that cross the subtree
    boundary, so a parent never lists its own children.
    """

    name: str
    top: str
    lines: int
    summary: str
    children: tuple[str, ...]
    modules: tuple[str, ...]
    depends_on: tuple[str, ...]
    used_by: tuple[str, ...]
    violations: int


@dataclass(frozen=True, slots=True)
class MapStep:
    """A resolved flow step: the module and package that perform it, and what the target's
    docstring says (a method falls back to its class's docstring)."""

    name: str
    group: str
    target: str
    module: str
    package: str
    summary: str
    doc: str = ""
    signature: str = ""
    line: int = 0


@dataclass(frozen=True, slots=True)
class MapModel:
    """Everything the map shows. `tops` are the root's direct packages (the root itself stands
    for its flat modules); `layers` holds, lowest first, the tops each policy layer contains;
    `top_edges` and `top_cycles` are the import graph between tops."""

    root: str
    layers: tuple[tuple[str, ...], ...]
    unlayered: tuple[str, ...]
    packages: tuple[MapPackage, ...]
    modules: tuple[MapModule, ...]
    top_edges: tuple[tuple[str, str], ...]
    top_cycles: tuple[tuple[str, ...], ...]
    flow: tuple[MapStep, ...]


def build_map(project_dir: Path, policy: CheckPolicy, flow: tuple[FlowStep, ...] = (),
              graph: ReferenceGraph | None = None) -> MapModel:
    """The map of the project; an unresolvable flow target raises `ConfigError`."""
    graph = graph if graph is not None else scan(project_dir, policy)
    outlines = {name: outline(read_source(project_dir / facts.path), facts.path)
                for name, facts in graph.modules.items()}
    root = policy.root_package
    packages = sorted({root} | {name for name, facts in graph.modules.items()
                                if facts.is_package})
    owner = {name: _nearest(name, facts.is_package, set(packages))
             for name, facts in graph.modules.items()}
    violations = _violations_by_path(graph, policy)
    imports: dict[str, set[str]] = defaultdict(set)
    for edge in graph.selected(policy.enforce):
        imports[edge.source].add(edge.target)
    modules = tuple(MapModule(name, facts.path, owner[name], facts.lines,
                              outlines[name].summary,
                              tuple(symbol for symbol in outlines[name].symbols if symbol.public),
                              violations.get(facts.path, ()), outlines[name].doc,
                              tuple(sorted(imports[name])))
                    for name, facts in sorted(graph.modules.items()))
    edges = {(owner[edge.source], owner[edge.target]) for edge in graph.selected(policy.enforce)}
    tops = _tops(root, packages)
    top_of = {name: _top(name, root, tops) for name in packages}
    top_adjacency: dict[str, set[str]] = {top: set() for top in tops}
    for source, target in edges:
        if top_of[source] != top_of[target]:
            top_adjacency[top_of[source]].add(top_of[target])
    layers, unlayered = _layers(policy, root, tops)
    return MapModel(
        root=root,
        layers=layers,
        unlayered=unlayered,
        packages=_packages(packages, modules, edges, outlines, top_of),
        modules=modules,
        top_edges=tuple(sorted((source, target) for source, targets in top_adjacency.items()
                               for target in targets)),
        top_cycles=tuple(tuple(sorted(component))
                         for component in sorted(cyclic_components(top_adjacency))),
        flow=_resolve_flow(flow, outlines, owner),
    )


def _nearest(name: str, is_package: bool, packages: set[str]) -> str:
    candidate = name if is_package else name.rpartition(".")[0]
    while candidate not in packages and "." in candidate:
        candidate = candidate.rpartition(".")[0]
    return candidate


def _tops(root: str, packages: list[str]) -> tuple[str, ...]:
    depth = root.count(".") + 2
    return tuple([root] + [name for name in packages if name.count(".") + 1 == depth])


def _top(name: str, root: str, tops: tuple[str, ...]) -> str:
    return next((top for top in tops[1:] if is_within(name, top)), root)


def _layers(policy: CheckPolicy, root: str,
            tops: tuple[str, ...]) -> tuple[tuple[tuple[str, ...], ...], tuple[str, ...]]:
    """Each top in the first layer that names it or one of its subpackages."""
    placed: set[str] = set()
    layers: list[tuple[str, ...]] = []
    for layer in policy.layers.layers:
        members = tuple(top for top in tops[1:] if top not in placed and any(
            is_within(f"{root}.{prefix}", top) for prefix in layer))
        placed.update(members)
        layers.append(members)
    return tuple(layers), tuple(top for top in tops if top not in placed)


def _violations_by_path(graph: ReferenceGraph, policy: CheckPolicy) -> dict[str, tuple[str, ...]]:
    found: dict[str, set[str]] = defaultdict(set)
    for violation in run_check(graph, policy):
        for span in violation.spans:
            found[span.path].add(violation.message)
    return {path: tuple(sorted(messages)) for path, messages in found.items()}


def _packages(names: list[str], modules: tuple[MapModule, ...], edges: set[tuple[str, str]],
              outlines: dict[str, Outline], top_of: dict[str, str]) -> tuple[MapPackage, ...]:
    result = []
    for name in names:
        subtree = [module for module in modules if is_within(module.package, name)]
        out = {target for source, target in edges
               if is_within(source, name) and not is_within(target, name)}
        into = {source for source, target in edges
                if is_within(target, name) and not is_within(source, name)}
        prefix = name.count(".") + 1
        result.append(MapPackage(
            name=name,
            top=top_of[name],
            lines=sum(module.lines for module in subtree),
            summary=outlines[name].summary if name in outlines else "",
            children=tuple(child for child in names
                           if child.count(".") == prefix and is_within(child, name)),
            modules=tuple(module.name for module in modules
                          if module.package == name and module.name != name),
            depends_on=tuple(sorted(out)),
            used_by=tuple(sorted(into)),
            violations=sum(len(module.violations) for module in subtree),
        ))
    return tuple(result)


def _resolve_flow(flow: tuple[FlowStep, ...], outlines: dict[str, Outline],
                  owner: dict[str, str]) -> tuple[MapStep, ...]:
    """Every step bound to a real definition; all unresolved targets are reported at once."""
    unresolved: list[str] = []
    steps: list[MapStep] = []
    for step in flow:
        module, _, qualified = step.target.partition(":")
        symbol = _definition(outlines[module], qualified) if module in outlines else None
        if symbol is None:
            unresolved.append(f"{step.name}: {step.target}")
            continue
        steps.append(MapStep(step.name, step.group, step.target, module, owner[module],
                             symbol.summary, symbol.doc, symbol.signature, symbol.line))
    if unresolved:
        raise ConfigError("map.flow names definitions the code does not have (renamed or "
                          "moved?):\n  " + "\n  ".join(unresolved))
    return tuple(steps)


def _definition(module: Outline, qualified: str) -> Symbol | None:
    """The definition `qualified` names in `module` (a method resolves to its class), or None."""
    name, _, member = qualified.partition(".")
    for symbol in module.symbols:
        if symbol.name == name:
            if not member or (symbol.kind == "class" and member in symbol.members):
                return symbol
            return None
    return None

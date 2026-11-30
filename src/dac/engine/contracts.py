"""Use case: evaluate import-linter / tach contracts against the scanned import graph.

The verdicts follow the tools' documented semantics: layer order is checked on import chains
(not only direct imports), a forbidden contract checks chains unless `allow_indirect_imports`
is set, and independence checks every ordered pair. A pattern without `*` covers the module and
its descendants when package semantics apply; `*` matches one dotted segment and `**` one or
more. Wildcards, containers and `exhaustive` follow import-linter's contract docs; tach layer
direction and `cannot_depend_on` follow tach's configuration docs.

Warnings are data, not silence: every unsupported key the reader saw is printed with the
contract it came from, and a layer that matches no module is a broken contract, not a pass.
"""

import re
from collections import deque
from dataclasses import dataclass

from ..core.ids import is_within, relative_to
from ..core.model.graph import ReferenceGraph
from ..core.plan.contracts import (
    Contract,
    ContractSet,
    Forbidden,
    Independence,
    Layers,
)
from ..core.plan.policy import CheckPolicy


@dataclass(frozen=True, slots=True, order=True)
class ContractViolation:
    importer: str
    imported: str
    path: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class ContractResult:
    name: str
    kind: str
    kept: bool
    violations: tuple[ContractViolation, ...]


@dataclass(frozen=True, slots=True)
class ContractReport:
    source: str
    contracts: tuple[ContractResult, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return all(contract.kept for contract in self.contracts)


def evaluate_contracts(graph: ReferenceGraph, policy: CheckPolicy,
                       contract_set: ContractSet) -> ContractReport:
    """Every contract's verdict; paths name the import chain that breaks it."""
    adjacency = {name: set(targets) for name, targets in graph.adjacency(policy.enforce).items()}
    results = tuple(_evaluate(contract, adjacency, set(graph.modules), policy.root_package)
                    for contract in contract_set.contracts)
    return ContractReport(contract_set.source, results, contract_set.warnings)


def _evaluate(contract: Contract, adjacency: dict[str, set[str]], names: set[str],
              root: str) -> ContractResult:
    if isinstance(contract, Layers):
        violations = _layers(contract, adjacency, names, root)
    elif isinstance(contract, Forbidden):
        violations = _forbidden(contract, adjacency, names, root)
    else:
        violations = _independence(contract, adjacency, names, root)
    return ContractResult(contract.name, type(contract).__name__.lower(), not violations,
                          tuple(sorted(violations)))


def _pattern(pattern: str) -> re.Pattern[str]:
    parts = []
    for part in pattern.split("."):
        if part == "**":
            parts.append(".+")
        elif part == "*":
            parts.append("[^.]+")
        else:
            parts.append(re.escape(part))
    return re.compile(r"\.".join(parts) + r"\Z")


def _expand(pattern: str, names: set[str], packages: bool) -> set[str]:
    if "*" in pattern:
        regex = _pattern(pattern)
        return {name for name in names if regex.match(name)}
    if packages:
        return {name for name in names if is_within(name, pattern)}
    return {pattern} & names


def _short(name: str, root: str) -> str:
    return relative_to(name, root) if is_within(name, root) else name


def _find_path(adjacency: dict[str, set[str]], sources: set[str], targets: set[str],
               direct: bool) -> ContractViolation | None:
    for source in sorted(sources):
        if direct:
            for target in sorted(adjacency.get(source, ())):
                if target in targets:
                    return ContractViolation(source, target, (source, target), "direct import")
            continue
        parent: dict[str, str | None] = {source: None}
        queue = deque([source])
        while queue:
            node = queue.popleft()
            for target in sorted(adjacency.get(node, ())):
                if target in parent:
                    continue
                parent[target] = node
                if target in targets:
                    path = [target]
                    while (previous := parent[path[-1]]) is not None:
                        path.append(previous)
                    path.reverse()
                    return ContractViolation(source, target, tuple(path), "import chain")
                queue.append(target)
    return None


def _layers(contract: Layers, adjacency: dict[str, set[str]], names: set[str],
            root: str) -> list[ContractViolation]:
    violations: list[ContractViolation] = []
    containers: list[str | None] = list(contract.containers) or [None]
    for container in containers:
        groups: list[set[str]] = []
        for layer in contract.layers:
            group: set[str] = set()
            for pattern in layer:
                absolute = pattern if container is None else f"{container}.{pattern}"
                found = _expand(absolute, names, packages=True)
                if not found and pattern not in contract.optional:
                    violations.append(ContractViolation(
                        _short(container or root, root), _short(absolute, root), (),
                        f"layer {absolute} matches no module"))
                group |= found
            groups.append(group)
        for higher in range(len(groups)):
            for lower in range(higher + 1, len(groups)):
                found = _find_path(adjacency, groups[lower], groups[higher], direct=False)
                if found is not None:
                    violations.append(_named(found, root, "lower layer imports a higher layer"))
        for index in sorted(contract.closed):
            above = set().union(*groups[:index]) if index else set()
            below = set().union(*groups[index + 1:]) if index + 1 < len(groups) else set()
            found = _find_path(adjacency, above, below, direct=True)
            if found is not None:
                violations.append(_named(found, root,
                                         "closed layer bypassed by a direct import"))
        if contract.exhaustive and container is not None:
            declared = {pattern.rpartition(".")[2] for layer in contract.layers
                        for pattern in layer}
            children = {name for name in names if name.rpartition(".")[0] == container}
            for child in sorted(children):
                tail = child.rpartition(".")[2]
                if tail not in declared:
                    violations.append(ContractViolation(
                        _short(container, root), _short(child, root), (),
                        f"module {child} is not listed as a layer"))
    return violations


def _forbidden(contract: Forbidden, adjacency: dict[str, set[str]], names: set[str],
               root: str) -> list[ContractViolation]:
    violations: list[ContractViolation] = []
    forbidden = set()
    for pattern in contract.forbidden_modules:
        found = _expand(pattern, names, packages=contract.as_packages)
        if not found:
            violations.append(ContractViolation("(config)", _short(pattern, root), (),
                                                f"forbidden module {pattern} matches no module"))
        forbidden |= found
    for pattern in contract.source_modules:
        sources = _expand(pattern, names, packages=contract.as_packages)
        if not sources:
            violations.append(ContractViolation("(config)", _short(pattern, root), (),
                                                f"source module {pattern} matches no module"))
            continue
        if sources & forbidden:
            continue  # import-linter allows overlapping source and forbidden packages
        found = _find_path(adjacency, sources, forbidden, direct=contract.allow_indirect)
        if found is not None:
            violations.append(_named(found, root, "forbidden import"))
    return violations


def _independence(contract: Independence, adjacency: dict[str, set[str]], names: set[str],
                  root: str) -> list[ContractViolation]:
    groups: list[tuple[str, set[str]]] = []
    violations: list[ContractViolation] = []
    for pattern in contract.modules:
        found = _expand(pattern, names, packages=True)
        if not found:
            violations.append(ContractViolation("(config)", _short(pattern, root), (),
                                                f"module {pattern} matches no module"))
        groups.append((pattern, found))
    for index, (_, source) in enumerate(groups):
        for position, (_, target) in enumerate(groups):
            if index == position or not source or not target:
                continue
            found = _find_path(adjacency, source, target, direct=False)
            if found is not None:
                violations.append(_named(found, root, "independent modules import each other"))
    return violations


def _named(violation: ContractViolation, root: str, reason: str) -> ContractViolation:
    return ContractViolation(_short(violation.importer, root), _short(violation.imported, root),
                             tuple(_short(name, root) for name in violation.path), reason)

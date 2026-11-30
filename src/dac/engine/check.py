"""Use case: check a reference graph against the layer policy.

Each violation has a stable root-relative key, a cause-first message, a fix and source locations.

Configuration that matches nothing (a misspelt layer entry) is refused instead of silently
weakening the check.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import StrEnum
from typing import TypedDict

from ..core import messages
from ..core.errors import ConfigError
from ..core.ids import bucket, is_within, relative_to
from ..core.location import SourceSpan
from ..core.model.graph import ReferenceGraph
from ..core.plan.policy import CheckPolicy
from ..kernels.graphalgo.feedback import feedback_arcs
from ..kernels.graphalgo.scc import cyclic_components
from ..kernels.graphalgo.views import initialiser_edges
from ..kernels.placement.ranks import RankTable

_DEFAULT_EXEMPT = frozenset({"", "__main__"})


class ViolationKind(StrEnum):
    UPWARD = "upward"
    UNREGISTERED = "unregistered"
    DEPRECATED = "deprecated"
    MODULE_CYCLE = "module-cycle"
    PACKAGE_CYCLE = "package-cycle"
    EXTERNAL_IMPORT = "external-import"
    PRIVATE_IMPORT = "private-import"
    MODULE_LINES = "max-module-lines"
    ROOT_MODULES = "max-root-modules"
    MODULE_SHIMS = "max-module-shims"
    INTERNAL_FACADES = "max-internal-facades"
    UNRESOLVED_IMPORT = "unresolved-import"
    DEPRECATED_PATH = "deprecated-path"


@dataclass(frozen=True, slots=True, order=True)
class Violation:
    kind: ViolationKind
    key: str
    message: str
    hint: str
    spans: tuple[SourceSpan, ...] = ()


@dataclass(frozen=True)
class CheckResult:
    """Violations found now, compared with the accepted baseline (None: no baseline).

    `partial` marks a result filtered to some files: absent baseline entries then say nothing
    about whether they were fixed, so none are reported as resolved.
    """

    violations: tuple[Violation, ...]
    baseline: frozenset[str] | None = None
    partial: bool = False

    @property
    def new(self) -> tuple[Violation, ...]:
        if self.baseline is None:
            return self.violations
        return tuple(violation for violation in self.violations
                     if violation.key not in self.baseline)

    @property
    def resolved(self) -> tuple[str, ...]:
        """Baseline keys that no longer occur: the baseline can be tightened."""
        if self.baseline is None or self.partial:
            return ()
        present = {violation.key for violation in self.violations}
        return tuple(sorted(self.baseline - present))

    @property
    def ok(self) -> bool:
        return not self.new


class ScanSummary(TypedDict):
    modules: int
    edges: int
    edges_by_kind: dict[str, int]


def summarize(graph: ReferenceGraph) -> ScanSummary:
    """Scan size, so a pass on an empty scan is visible as such."""
    kinds = Counter(edge.kind.value for edge in graph.edges)
    return {"modules": len(graph.modules), "edges": len(graph.edges),
            "edges_by_kind": dict(sorted(kinds.items()))}


def run_check(graph: ReferenceGraph, policy: CheckPolicy, *,
              allow_empty_layers: bool = False,
              include_initialisers: bool = True) -> tuple[Violation, ...]:
    """Every violation of `policy` in `graph`, sorted by kind and key.

    `allow_empty_layers` is for a partial projection (one owner's moves alone): a layer only
    another owner creates is not yet a misspelt layer.
    """
    _refuse_stale_configuration(graph, policy, allow_empty_layers)
    context = _Context(graph, policy, include_initialisers)
    violations = [*context.unregistered(), *context.upward(), *context.deprecated(),
                   *context.module_cycles(), *context.package_cycles(), *context.imports(),
                   *context.shape()]
    return tuple(sorted(violations))


def _refuse_stale_configuration(graph: ReferenceGraph, policy: CheckPolicy,
                                allow_empty_layers: bool = False) -> None:
    root = policy.root_package

    def exists(relative: str) -> bool:
        absolute = f"{root}.{relative}"
        return any(is_within(name, absolute) for name in graph.modules)

    if not allow_empty_layers:
        for layer in policy.layers.layers:
            for prefix in layer:
                if not exists(prefix):
                    raise ConfigError(messages.STALE_LAYER.format(prefix=prefix, root=root))
    for name in sorted(policy.exempt - _DEFAULT_EXEMPT):
        if f"{root}.{name}" not in graph.modules:
            raise ConfigError(messages.STALE_EXEMPT.format(name=name, root=root))
    for old, new in sorted(policy.deprecated.items()):
        if not exists(new):
            raise ConfigError(messages.MISSING_REPLACEMENT.format(old=old, new=new, root=root))
    for package, prefixes in policy.external_imports.items():
        for prefix in prefixes:
            if not any(is_within(module, prefix) for module in graph.modules):
                raise ConfigError(f"{policy.origin}: external_imports.{package}: {prefix!r} "
                                  "matches no importing module; check the prefix or remove it")
        if not any(is_within(ref.target, package) for ref in graph.external_imports):
            raise ConfigError(f"{policy.origin}: external_imports.{package} matches no import; "
                              "check the package name or remove the rule")


class _Context:
    def __init__(self, graph: ReferenceGraph, policy: CheckPolicy,
                 include_initialisers: bool) -> None:
        self.graph, self.policy = graph, policy
        self.root = policy.root_package
        self.ranks = RankTable.from_spec(self.root, policy.layers)
        self.exempt = frozenset(f"{self.root}.{name}" if name else self.root
                                for name in policy.exempt)
        self.explicit = graph.selected(policy.enforce)
        packages = [name for name, facts in graph.modules.items() if facts.is_package]
        self.implicit = (initialiser_edges(self.explicit, packages, include_own=True)
                         if include_initialisers else ())
        self.cycle_graph = ReferenceGraph(graph.modules, tuple(
            edge for edge in (*self.explicit, *self.implicit)
            if not (edge.public_api and edge.source == self.root)))

    def short(self, name: str) -> str:
        return relative_to(name, self.root) or self.root

    def first_line(self, name: str) -> SourceSpan:
        return SourceSpan(self.graph.modules[name].path, 1, 0)

    def unregistered(self):
        for name in sorted(self.graph.modules):
            if name not in self.exempt and self.ranks.rank_of(name) is None:
                yield Violation(ViolationKind.UNREGISTERED, f"unregistered:{self.short(name)}",
                                messages.UNREGISTERED.format(module=self.short(name)),
                                messages.UNREGISTERED_HINT, (self.first_line(name),))

    def upward(self):
        grouped: dict[tuple[str, str], list[SourceSpan]] = defaultdict(list)
        explicit_owners = set()
        for edge in self.explicit:
            if self.ranks.is_upward(edge.source, edge.target):
                grouped[(edge.source, edge.target)].append(edge.span)
                explicit_owners.add((edge.source, self.ranks.owner_of(edge.target), edge.span))
        # The same import can reach both a module and its initialiser in one layer.
        for edge in self.implicit:
            owner = self.ranks.owner_of(edge.target)
            if (not is_within(edge.source, edge.target)
                    and (edge.source, owner, edge.span) not in explicit_owners
                    and self.ranks.is_upward(edge.source, edge.target)):
                grouped[(edge.source, edge.target)].append(edge.span)
        for (source, target), spans in sorted(grouped.items()):
            source_owner, target_owner = self.ranks.owner_of(source), self.ranks.owner_of(target)
            if source_owner is None or target_owner is None:  # is_upward needs both ranks
                raise AssertionError(f"upward edge without ranks: {source} -> {target}")
            (source_package, (source_layer, _)), (target_package, (target_layer, _)) = (
                source_owner, target_owner)
            fields = {"source": self.short(source), "target": self.short(target),
                      "source_package": self.short(source_package),
                      "target_package": self.short(target_package),
                      "source_layer": source_layer + 1, "target_layer": target_layer + 1}
            across = source_layer != target_layer
            message = messages.UPWARD_ACROSS if across else messages.UPWARD_WITHIN
            hint = messages.UPWARD_ACROSS_HINT if across else messages.UPWARD_WITHIN_HINT
            yield Violation(ViolationKind.UPWARD,
                            f"upward:{fields['source']}->{fields['target']}",
                            message.format(**fields), hint.format(**fields), tuple(sorted(spans)))

    def deprecated(self):
        for span in self.graph.retired_paths:
            yield Violation(ViolationKind.DEPRECATED_PATH, f"deprecated-path:{span.path}",
                            messages.DEPRECATED_PATH.format(path=span.path),
                            messages.DEPRECATED_PATH_HINT, (span,))
        grouped: dict[tuple[str, str, str], list[SourceSpan]] = defaultdict(list)
        for edge in self.graph.edges:  # every kind: a type-only import is backsliding too
            for old, new in self.policy.deprecated.items():
                old_absolute = f"{self.root}.{old}"
                if is_within(edge.target, old_absolute) and not is_within(edge.source,
                                                                          old_absolute):
                    replacement = new + edge.target[len(old_absolute):]
                    grouped[(edge.source, edge.target, replacement)].append(edge.span)
        for (source, target, replacement), spans in sorted(grouped.items()):
            yield Violation(ViolationKind.DEPRECATED,
                            f"deprecated:{self.short(source)}->{self.short(target)}",
                            messages.DEPRECATED.format(source=self.short(source),
                                                       target=self.short(target)),
                            messages.DEPRECATED_HINT.format(replacement=replacement),
                            tuple(sorted(spans)))

    def module_cycles(self):
        adjacency = self.cycle_graph.adjacency(self.policy.enforce)
        for component in cyclic_components(adjacency):
            members = set(component)
            spans = sorted({edge.span for edge in self.cycle_graph.edges
                            if edge.source in members and edge.target in members})
            names = [self.short(name) for name in component]
            located = [(edge.source, edge.target, edge.span)
                       for edge in self.cycle_graph.edges
                       if edge.source in members and edge.target in members]
            yield Violation(ViolationKind.MODULE_CYCLE, "module-cycle:" + ",".join(names),
                            messages.MODULE_CYCLE.format(members=", ".join(names)),
                            self.cut_hint(located) + messages.MODULE_CYCLE_HINT, tuple(spans))

    def package_cycles(self):
        depth = self.root.count(".") + 1 + self.policy.package_depth
        # A root import is not a dependency between subpackages.
        buckets = self.cycle_graph.collapsed(depth, self.policy.enforce,
                                             exclude=frozenset({self.root}))
        for component in cyclic_components(buckets):
            members = set(component)
            spans = sorted({
                edge.span for edge in self.cycle_graph.edges
                if edge.source != self.root and edge.target != self.root
                and bucket(edge.source, depth) in members and bucket(edge.target, depth) in members
                and bucket(edge.source, depth) != bucket(edge.target, depth)})
            names = [self.short(name) for name in component]
            located = [(bucket(edge.source, depth), bucket(edge.target, depth), edge.span)
                       for edge in self.cycle_graph.edges
                        if edge.source != self.root and edge.target != self.root
                       and bucket(edge.source, depth) in members
                       and bucket(edge.target, depth) in members
                       and bucket(edge.source, depth) != bucket(edge.target, depth)]
            yield Violation(ViolationKind.PACKAGE_CYCLE, "package-cycle:" + ",".join(names),
                            messages.PACKAGE_CYCLE.format(members=", ".join(names)),
                             self.cut_hint(located) + messages.PACKAGE_CYCLE_HINT, tuple(spans))

    def imports(self):
        for ref in self.graph.external_imports:
            package = ref.target.split(".", 1)[0]
            prefixes = self.policy.external_imports[package]
            key = f"{self.short(ref.source)}->{ref.target}"
            if any(part.startswith("_") for part in ref.target.split(".")):
                yield Violation(ViolationKind.PRIVATE_IMPORT, f"private-import:{key}",
                                messages.PRIVATE_IMPORT.format(source=ref.source,
                                                               target=ref.target),
                                messages.PRIVATE_IMPORT_HINT, (ref.span,))
            if not any(is_within(ref.source, prefix) for prefix in prefixes):
                yield Violation(ViolationKind.EXTERNAL_IMPORT, f"external-import:{key}",
                                messages.EXTERNAL_IMPORT.format(
                                    source=ref.source, target=ref.target,
                                    prefixes=", ".join(prefixes) or "(none)"),
                                messages.EXTERNAL_IMPORT_HINT if prefixes else
                                "remove this dependency", (ref.span,))
        for ref in self.graph.unresolved_imports:
            yield Violation(ViolationKind.UNRESOLVED_IMPORT,
                            f"unresolved-import:{self.short(ref.source)}->{ref.target}",
                            messages.UNRESOLVED_IMPORT.format(source=ref.source, target=ref.target),
                            messages.UNRESOLVED_IMPORT_HINT, (ref.span,))

    def shape(self):
        flat, shims = [], []
        facades = {}
        for edge in self.explicit:
            if (edge.source != self.root and self.graph.modules[edge.source].is_package
                    and edge.target.startswith(edge.source + ".")):
                facades.setdefault(edge.source, edge.span)
        limit = self.policy.max_module_lines
        for name, facts in self.graph.modules.items():
            if limit is not None and facts.lines > limit:
                yield Violation(ViolationKind.MODULE_LINES, f"max-module-lines:{self.short(name)}",
                                messages.MODULE_LINES.format(module=self.short(name),
                                                            actual=facts.lines, limit=limit),
                                messages.MODULE_LINES_HINT,
                                (SourceSpan(facts.path, limit + 1, 0),))
            if name == self.root or ("." not in self.short(name) and not facts.is_package):
                flat.append(self.first_line(name))
            if facts.shim_line is not None:
                shims.append(SourceSpan(facts.path, facts.shim_line, 0))
        for kind, spans, limit, message, hint in (
            (ViolationKind.ROOT_MODULES, flat, self.policy.max_root_modules,
             messages.ROOT_MODULES, messages.ROOT_MODULES_HINT),
            (ViolationKind.MODULE_SHIMS, shims, self.policy.max_module_shims,
             messages.MODULE_SHIMS, messages.MODULE_SHIMS_HINT),
            (ViolationKind.INTERNAL_FACADES, list(facades.values()),
             self.policy.max_internal_facades,
             messages.INTERNAL_FACADES, messages.INTERNAL_FACADES_HINT),
        ):
            if limit is not None and len(spans) > limit:
                yield Violation(kind, kind.value, message.format(actual=len(spans), limit=limit),
                                hint, tuple(sorted(spans)))

    def cut_hint(self, located: list[tuple[str, str, SourceSpan]]) -> str:
        """The weighted feedback arc set of a cycle's edges, as an actionable prefix."""
        counts = Counter((source, target) for source, target, _ in located)
        first = {}
        for source, target, span in sorted(located, key=lambda item: item[2]):
            first.setdefault((source, target), span)
        items = [messages.CYCLE_CUT_ITEM.format(
                     source=self.short(source), target=self.short(target),
                     count=counts[(source, target)],
                     location=f"{first[(source, target)].path}:{first[(source, target)].line}")
                 for source, target in feedback_arcs(counts)]
        return messages.CYCLE_CUT.format(cuts="; ".join(items)) if items else ""

"""Compute a move without writing anything: every new path and every rewritten source.

The plan is applied on paper. Imports and exact string references follow the moved modules,
ambiguous strings are listed and left untouched, every touched source is compiled, and a final
import scan refuses a rewrite that still names an old module. Only `apply.py` writes.
"""

import difflib
from dataclasses import dataclass
from pathlib import Path

from ...adapters.repo.discover import discover_external_files
from ...adapters.repo.source_text import read_python
from ...adapters.store.baseline import read_baseline
from ...adapters.workspace.transaction import read_if_exists
from ...core.errors import ConfigError
from ...core.ids import relative_to
from ...core.model.graph import ReferenceGraph
from ...core.plan.moves import MovePlan
from ...core.plan.policy import CheckPolicy
from ...syntax.entrypoints import rewrite_entry_points
from ...syntax.imports.collect import collect_imports
from ...syntax.imports.rewrite import rewrite_imports
from ...syntax.strings.detect import Confidence, detect_strings
from ...syntax.strings.rewrite import rewrite_strings
from ..check import run_check
from ..plan.check import check_plan


@dataclass(frozen=True, slots=True)
class FileChange:
    """One project-relative file: move, rewrite in place, or create a package initialiser."""

    old_path: str | None
    new_path: str | None
    old_bytes: bytes | None
    new_bytes: bytes | None
    module: str = ""
    encoding: str = "utf-8"

    @property
    def status(self) -> str:
        if self.old_path is None:
            return "create"
        if self.new_path is None:
            return "delete"
        if self.old_path != self.new_path:
            return "move" if self.old_bytes == self.new_bytes else "move+rewrite"
        return "rewrite"

    @property
    def changed(self) -> bool:
        return self.old_path != self.new_path or self.old_bytes != self.new_bytes


@dataclass(frozen=True, slots=True)
class AmbiguousReference:
    path: str
    line: int
    value: str
    via: str


@dataclass(frozen=True)
class MoveComputation:
    destinations: dict[str, str]
    changes: tuple[FileChange, ...]
    ambiguous: tuple[AmbiguousReference, ...]
    diff: str
    moved_modules: int
    kept: tuple[str, ...] = ()
    """Target-tree violations that already exist now or are accepted in the baseline."""

    @property
    def files(self) -> int:
        return len(self.changes)


def compute_move(project: Path, policy: CheckPolicy, graph: ReferenceGraph, plan: MovePlan,
                 third_party=frozenset()) -> MoveComputation:
    """The complete target of `plan`, or a `ConfigError` explaining why it is unsafe."""
    if plan.cuts or plan.deletes:
        raise ConfigError("dac move executes moves only; the plan also has cuts or deletes")
    if not plan.moves:
        raise ConfigError("dac move needs at least one move")
    if _already_done(policy, graph, plan):
        return MoveComputation({}, (), (), "", 0)
    kept = _require_clean_target(project, policy, graph, plan, third_party)
    destinations = _destinations(policy, graph, plan)
    root = policy.root_package
    changes: list[FileChange] = []
    ambiguous: list[AmbiguousReference] = []
    unresolved: list[str] = []
    for name, facts in graph.modules.items():
        if name == root:
            continue
        short = relative_to(name, root)
        new_short = plan.destination(short)
        new_name = name if new_short == short else f"{root}.{new_short}"
        old_path = facts.path
        new_path = old_path if new_name == name else _module_path(policy, new_name,
                                                                  facts.is_package)
        source = read_python(_absolute(project, old_path))
        text, file_ambiguous, file_unresolved = _rewrite(source.text, name, facts.is_package,
                                                         destinations,
                                                         set(graph.modules), old_path)
        ambiguous += file_ambiguous
        unresolved += file_unresolved
        new_bytes = source.data if text == source.text else text.encode(source.encoding)
        if new_path != old_path or new_bytes != source.data:
            changes.append(FileChange(old_path, new_path, source.data, new_bytes, new_name,
                                      source.encoding))
    for external in discover_external_files(project, policy.import_roots, policy.exclude):
        source = read_python(_absolute(project, external.display))
        text, file_ambiguous, file_unresolved = _rewrite(
            source.text, external.module, external.is_package, destinations,
            set(graph.modules), external.display)
        ambiguous += file_ambiguous
        unresolved += file_unresolved
        if text != source.text:
            changes.append(FileChange(external.display, external.display, source.data,
                                      text.encode(source.encoding), external.module,
                                      source.encoding))
    entry_points = _entry_points(project, destinations)
    if entry_points is not None:
        changes.append(entry_points)
    changes += _package_initialisers(policy, graph, plan, destinations, changes)
    if unresolved:
        raise ConfigError("cannot rewrite every import; the move was not applied:\n  "
                          + "\n  ".join(sorted(set(unresolved))))
    _compile(changes)
    _require_no_stale_import(changes, set(destinations))
    return MoveComputation(destinations, tuple(sorted(changes, key=_order)),
                           tuple(sorted(ambiguous, key=lambda item: (item.path, item.line))),
                           _render_diff(changes), len(destinations), kept)


def _require_clean_target(project: Path, policy: CheckPolicy, graph: ReferenceGraph,
                          plan: MovePlan, third_party) -> tuple[str, ...]:
    """Refuse plan errors and target violations the current tree or baseline does not have.

    A real move usually carries violations that predate it; only the ones the move itself adds
    block it, mirroring `dac check`'s ratchet. Keys follow the plan's renames, so a cycle that
    moves with its modules is still the same cycle.
    """
    report = check_plan(graph, policy, plan, frozenset(third_party))
    if not report.projected or report.errors:
        problems = [finding.message for finding in report.errors] or [
            "the target tree could not be projected"]
        raise ConfigError("the target tree is not clean; fix `dac plan check` first:\n  "
                          + "\n  ".join(problems[:10]))
    accepted = _accepted_keys(project, policy, graph, plan)
    kept = tuple(sorted(_canonical_key(violation.key) for violation in report.violations
                        if _canonical_key(violation.key) in accepted))
    new = [violation for violation in report.violations
           if _canonical_key(violation.key) not in accepted]
    if new:
        raise ConfigError("the move creates violations the current tree does not have; "
                          "fix `dac plan check` first:\n  "
                          + "\n  ".join(violation.message for violation in new[:10]))
    return kept


def _accepted_keys(project: Path, policy: CheckPolicy, graph: ReferenceGraph,
                   plan: MovePlan) -> set[str]:
    """Target-tree keys already present now or accepted in the baseline, after the plan's moves."""
    baseline = (read_baseline(project / policy.baseline) or frozenset()
                if policy.baseline is not None else frozenset())
    # A move may leave the project configuration pointing at a layer that only the target
    # tree has; that is not a violation to compare against, so empty layers are allowed here.
    current = {violation.key for violation in run_check(graph, policy, allow_empty_layers=True)}
    return {_canonical_key(_renamed_key(key, plan)) for key in current | baseline}


def _renamed_key(key: str, plan: MovePlan) -> str:
    """A current-tree violation key written in the target tree's module names."""
    kind, _, body = key.partition(":")
    if kind in ("upward", "deprecated"):
        source, _, target = body.partition("->")
        return f"{kind}:{plan.destination(source)}->{plan.destination(target)}"
    if kind in ("module-cycle", "package-cycle"):
        return f"{kind}:" + ",".join(plan.destination(name) for name in body.split(","))
    return f"{kind}:{plan.destination(body)}"


def _canonical_key(key: str) -> str:
    """Cycle keys compare by members: the component order is not stable across a projection."""
    kind, _, body = key.partition(":")
    if kind in ("module-cycle", "package-cycle"):
        return f"{kind}:" + ",".join(sorted(body.split(",")))
    return key


def _already_done(policy: CheckPolicy, graph: ReferenceGraph, plan: MovePlan) -> bool:
    """Every source is gone and every destination exists: the plan ran already."""
    names = set(graph.modules)

    def present(short: str) -> bool:
        absolute = f"{policy.root_package}.{short}"
        return any(name == absolute or name.startswith(absolute + ".") for name in names)

    return all(not present(old) and present(move.new) for old, move in plan.moves.items())


def _destinations(policy: CheckPolicy, graph: ReferenceGraph, plan: MovePlan) -> dict[str, str]:
    root = policy.root_package
    result = {}
    for name in graph.modules:
        if name == root:
            continue
        short = relative_to(name, root)
        new_short = plan.destination(short)
        if new_short != short:
            result[name] = f"{root}.{new_short}"
    return result


def _rewrite(text: str, module: str, is_package: bool, destinations: dict[str, str],
             modules: set[str], path: str):
    imports = rewrite_imports(text, module, is_package, destinations, modules)
    references = detect_strings(imports.text, destinations, path)
    rewritten, _count, skipped = rewrite_strings(imports.text, references)
    unresolved = list(imports.unresolved)
    unresolved += [f"{path}: {reason}" for reason in skipped]
    ambiguous = [AmbiguousReference(path, reference.line, reference.value, reference.via)
                 for reference in references
                 if reference.confidence is Confidence.AMBIGUOUS]
    return rewritten, ambiguous, unresolved


def _entry_points(project: Path, destinations: dict[str, str]) -> FileChange | None:
    """The `pyproject.toml` rewrite, if an entry point names a moved module."""
    path = project / "pyproject.toml"
    data = read_if_exists(path)
    if data is None:
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path}: cannot decode as UTF-8: {error}") from error
    rewritten, _count, skipped = rewrite_entry_points(text, destinations)
    if skipped:
        raise ConfigError("cannot rewrite every entry point; the move was not applied:\n  "
                          + "\n  ".join(skipped))
    if rewritten == text:
        return None
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    return FileChange("pyproject.toml", "pyproject.toml", data, rewritten.encode(encoding),
                      "pyproject")


def _module_path(policy: CheckPolicy, absolute: str, is_package: bool) -> str:
    short = relative_to(absolute, policy.root_package)
    parts = short.split(".")
    base = f"{policy.source_dir}/{policy.root_package}" if policy.source_dir \
        else policy.root_package
    path = "/".join([base, *parts])
    return f"{path}/__init__.py" if is_package else f"{path}.py"


def _package_initialisers(policy: CheckPolicy, graph: ReferenceGraph, plan: MovePlan,
                          destinations: dict[str, str],
                          changes: list[FileChange]) -> list[FileChange]:
    """Empty `__init__.py` for a destination package no module or move creates."""
    root = policy.root_package
    base = f"{policy.source_dir}/{root}" if policy.source_dir else root
    known_packages = {facts.path.rpartition("/")[0] for facts in graph.modules.values()
                      if facts.is_package}
    moved_away = {name for name, new in destinations.items() if name != new}
    provided = {change.new_path.rpartition("/")[0] for change in changes
                if change.new_path and change.new_path.endswith("/__init__.py")}
    created: list[FileChange] = []
    for change in list(changes):
        if change.new_path is None:
            continue
        directory = change.new_path.rpartition("/")[0]
        while directory == base or directory.startswith(base + "/"):
            if directory in known_packages or directory in provided or directory in {
                    item.new_path.rpartition("/")[0] for item in created if item.new_path}:
                break
            parent_name = root if directory == base else (
                f"{root}.{directory[len(base) + 1:].replace('/', '.')}")
            if parent_name not in moved_away and parent_name not in destinations:
                created.append(FileChange(None, f"{directory}/__init__.py", None, b"",
                                          parent_name))
            directory = directory.rpartition("/")[0]
    return created


def _compile(changes: list[FileChange]) -> None:
    for change in changes:
        if change.new_bytes is None:
            continue
        path = change.new_path or change.old_path or "<move>"
        if not path.endswith(".py"):
            continue
        try:
            text = change.new_bytes.decode(change.encoding)
        except (UnicodeDecodeError, LookupError):
            text = change.new_bytes.decode("latin-1")
        try:
            compile(text, path, "exec")
        except SyntaxError as error:
            raise ConfigError(f"{path}:{error.lineno}: the rewritten file does not parse: "
                              f"{error.msg}") from error


def _require_no_stale_import(changes: list[FileChange], moved: set[str]) -> None:
    stale = []
    for change in changes:
        if change.new_bytes is None or change.new_path is None \
                or not change.new_path.endswith(".py"):
            continue
        try:
            text = change.new_bytes.decode(change.encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        for reference in collect_imports(text, change.module or change.new_path,
                                         change.new_path.endswith("/__init__.py"),
                                         change.new_path):
            hit = next((name for name in reference.candidates if name in moved), None)
            if hit is not None:
                stale.append(f"{change.new_path}:{reference.line}: import still names {hit}")
    if stale:
        raise ConfigError("the rewritten tree still imports a moved module:\n  "
                          + "\n  ".join(sorted(stale)[:10]))


def _render_diff(changes: list[FileChange]) -> str:
    lines: list[str] = []
    for change in changes:
        old_text = _text(change.old_bytes)
        new_text = _text(change.new_bytes)
        if change.old_path != change.new_path and old_text == new_text:
            lines.append(f"rename {change.old_path} -> {change.new_path}")
            continue
        old_label = f"a/{change.old_path}" if change.old_path else "/dev/null"
        new_label = f"b/{change.new_path}" if change.new_path else "/dev/null"
        lines.extend(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(),
                                          fromfile=old_label, tofile=new_label, lineterm=""))
    return "\n".join(lines)


def _text(data: bytes | None) -> str:
    if data is None:
        return ""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _absolute(project: Path, relative: str) -> Path:
    return project / relative


def _order(change: FileChange) -> tuple[str, str]:
    return (change.old_path or "", change.new_path or "")

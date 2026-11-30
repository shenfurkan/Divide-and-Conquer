"""Run the project's quality tools and turn their JSON output into `Diagnostic`s.

The tools are not dependencies of `dac`: the command lines come from the project's
configuration (default `ruff` and `basedpyright` on PATH). A tool that cannot be started or that
produces unreadable output is reported as unavailable with the reason, never silently skipped.
"""

import json
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.model.diagnostic import Category, Diagnostic

# Ruff codes that are about imports. F401 unused, F403/F405 star imports, F811 redefinition,
# E402 import not at top, I001 unsorted block, TID252 relative import beyond policy.
_RUFF_IMPORT_CODES = {"F401", "F403", "F405", "F811", "E402", "I001", "TID252"}
# Ruff codes for names that cannot resolve at all.
_RUFF_BROKEN_CODES = {"F821", "F822"}
# Pyright rules that mean a reference does not resolve.
_PYRIGHT_BROKEN_RULES = {"reportMissingImports", "reportUndefinedVariable",
                         "reportMissingModuleSource"}
# reportAttributeAccessIssue also covers attributes of class instances, which are type errors a
# move cannot cause; only these two message shapes are module-level references (on the first
# real trial, 431 of 489 attribute findings were the class-instance kind).
_PYRIGHT_MODULE_ATTRIBUTE = re.compile(
    r"is not a known attribute of module|is unknown import symbol")
_PYRIGHT_IMPORT_RULES = {"reportUnusedImport", "reportWildcardImportFromLibrary",
                         "reportImportCycles", "reportPrivateImportUsage"}

TIMEOUT_SECONDS = 900


@dataclass(frozen=True, slots=True)
class ToolRun:
    """Outcome of one tool: its diagnostics, or why it could not be used."""

    tool: str
    command: tuple[str, ...]
    diagnostics: tuple[Diagnostic, ...] = ()
    unavailable: str | None = None


Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


def run_subprocess(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a tool; its exit code is not an error, because lint tools exit non-zero on findings."""
    return subprocess.run(list(command), cwd=cwd, capture_output=True, text=True,
                          timeout=TIMEOUT_SECONDS, check=False)


def run_ruff(project: Path, command: Sequence[str], targets: Sequence[str],
             runner: Runner = run_subprocess) -> ToolRun:
    full = (*command, "check", "--output-format", "json", "--exit-zero", *targets)
    output = _execute("ruff", full, project, runner)
    if isinstance(output, ToolRun):
        return output
    diagnostics = []
    for item in output:
        code = item.get("code") or "syntax"
        category = (Category.BROKEN_REFERENCE if code in _RUFF_BROKEN_CODES
                    else Category.IMPORT_HYGIENE if code in _RUFF_IMPORT_CODES
                    else Category.STYLE)
        location = item.get("location") or {}
        diagnostics.append(Diagnostic(
            "ruff", code, _relative(project, item.get("filename", "")),
            int(location.get("row", 0)), max(int(location.get("column", 1)) - 1, 0),
            str(item.get("message", "")), category))
    return ToolRun("ruff", full, tuple(sorted(diagnostics)))


def run_pyright(project: Path, command: Sequence[str], targets: Sequence[str],
                runner: Runner = run_subprocess) -> ToolRun:
    full = (*command, "--outputjson", *targets)
    output = _execute("basedpyright", full, project, runner)
    if isinstance(output, ToolRun):
        return output
    if not isinstance(output, dict):
        return ToolRun("basedpyright", full, unavailable="output is not a pyright JSON report")
    diagnostics = []
    for item in output.get("generalDiagnostics", []):
        if item.get("severity") not in ("error", "warning"):
            continue
        rule = item.get("rule") or item.get("severity")
        message = str(item.get("message", "")).splitlines()[0] if item.get("message") else ""
        broken = rule in _PYRIGHT_BROKEN_RULES or (
            rule == "reportAttributeAccessIssue" and _PYRIGHT_MODULE_ATTRIBUTE.search(message))
        category = (Category.BROKEN_REFERENCE if broken
                    else Category.IMPORT_HYGIENE if rule in _PYRIGHT_IMPORT_RULES
                    else Category.TYPE)
        start = (item.get("range") or {}).get("start") or {}
        diagnostics.append(Diagnostic(
            "basedpyright", str(rule), _relative(project, item.get("file", "")),
            int(start.get("line", 0)) + 1, int(start.get("character", 0)),
            message, category))
    return ToolRun("basedpyright", full, tuple(sorted(diagnostics)))


def _execute(tool: str, command: tuple[str, ...], project: Path, runner: Runner) -> Any:
    try:
        completed = runner(command, project)
    except FileNotFoundError:
        return ToolRun(tool, command, unavailable=f"command not found: {command[0]}")
    except subprocess.TimeoutExpired:
        return ToolRun(tool, command, unavailable=f"timed out after {TIMEOUT_SECONDS} s")
    try:
        return json.loads(completed.stdout)
    except ValueError:
        detail = (completed.stderr or completed.stdout).strip().splitlines()
        reason = detail[-1] if detail else f"exit code {completed.returncode}, no output"
        return ToolRun(tool, command, unavailable=f"unreadable output: {reason}")


def _relative(project: Path, filename: str) -> str:
    path = Path(filename)
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return path.as_posix()

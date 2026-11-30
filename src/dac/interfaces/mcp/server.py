"""MCP server over stdio: analysis, move, verify and brief tools for an agent.

Protocol: Model Context Protocol 2025-06-18, JSON-RPC 2.0 messages delimited by newlines on
stdin/stdout (stdio transport). Nothing but a JSON-RPC message is written to stdout; diagnostics
go to stderr. Each tool returns the same JSON object as the corresponding `dac ... --json`
command, both as a text content block and as `structuredContent`. `move` writes only when the
call sets `apply: true`; `verify` and `plan_briefs` never write.

`handle` is a pure function from one decoded message to one response (or None for a
notification), so tests drive the protocol without a subprocess.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ... import __version__
from ...adapters.repo.environment import installed_top_level_names
from ...adapters.store.baseline import read_baseline
from ...adapters.store.config_file import load_policy
from ...adapters.store.plan_file import read_plan
from ...core.errors import DacError
from ...engine.check import CheckResult, run_check, summarize
from ...engine.impact import impact as compute_impact
from ...engine.move.apply import apply_move
from ...engine.move.compute import compute_move
from ...engine.plan.briefs import build_briefs
from ...engine.plan.check import check_plan
from ...engine.scan import scan, scan_external
from ...engine.stats import compute_stats
from ...engine.verify.verify import verify_plan
from ...interfaces.report import briefs as briefs_report
from ...interfaces.report import json_report
from ...interfaces.report import move as move_report
from ...interfaces.report import plan as plan_report
from ...interfaces.report import stats as stats_report
from ...interfaces.report import verify as verify_report

PROTOCOL_VERSION = "2025-06-18"

Handler = Callable[[dict[str, Any], Path | None], dict[str, Any]]


def _project(arguments: dict[str, Any]) -> Path:
    return Path(str(arguments.get("project", "."))).resolve()


def _check(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    graph = scan(project, policy)
    baseline = read_baseline(project / policy.baseline if policy.baseline is not None else None)
    result = CheckResult(run_check(graph, policy), baseline)
    return json.loads(json_report.render(result, summarize(graph), policy.as_dict()))


def _stats(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    return json.loads(stats_report.render_json(compute_stats(scan(project, policy), policy)))


def _impact(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    return compute_impact(scan(project, policy), policy, str(arguments.get("module", "")))


def _plan_check(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    plan = read_plan(Path(str(arguments.get("plan", ""))))
    return json.loads(plan_report.render_json(
        check_plan(scan(project, policy), policy, plan, installed_top_level_names())))


def _move(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    plan = read_plan(Path(str(arguments.get("plan", ""))))
    apply = bool(arguments.get("apply", False))
    computation = compute_move(project, policy, scan(project, policy), plan,
                               installed_top_level_names())
    if apply:
        base = project / policy.source_dir / policy.root_package if policy.source_dir \
            else project / policy.root_package
        apply_move(project, computation, base)
    return json.loads(move_report.render_json(computation, apply))


def _verify(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    plan = read_plan(Path(str(arguments.get("plan", ""))))
    report = verify_plan(project, policy, scan(project, policy), plan,
                         str(arguments.get("before", "HEAD")),
                         str(arguments.get("imports", "moved")))
    return verify_report.payload(report, str(arguments.get("plan", "")))


def _plan_briefs(arguments: dict[str, Any], config: Path | None = None) -> dict[str, Any]:
    project = _project(arguments)
    policy = load_policy(project, config)
    graph = scan(project, policy)
    plan = read_plan(Path(str(arguments.get("plan", ""))))
    outside = bool(arguments.get("outside", False))
    external = scan_external(project, policy, graph) if outside else ()
    report = build_briefs(graph, policy, plan, int(arguments.get("owners", 1)),
                          installed_top_level_names(), external,
                          bool(arguments.get("runtime_init", False)))
    return briefs_report.payload(report)


_PROJECT = {"type": "string", "description": "project directory (default: .)"}
_PLAN = {"type": "string", "description": "plan file path (schema dac-plan/1)"}
_TOOLS: dict[str, tuple[str, dict[str, Any], Handler]] = {
    "check": ("Check the import graph against the project's layer policy (dac check --json)",
              {"type": "object", "properties": {"project": _PROJECT}}, _check),
    "stats": ("Architecture metrics in three graph scopes (dac stats --json)",
              {"type": "object", "properties": {"project": _PROJECT}}, _stats),
    "impact": (("Modules that depend on a module, directly and transitively "
                "(dac impact MODULE --json)"),
               {"type": "object", "properties": {
                   "project": _PROJECT,
                   "module": {"type": "string",
                              "description": "root-relative or absolute module"}},
                "required": ["module"]}, _impact),
    "plan_check": (("Apply a dac-plan/1 file to the graph and check the target tree "
                    "(dac plan check PLAN --json)"),
                   {"type": "object", "properties": {
                       "project": _PROJECT, "plan": _PLAN},
                    "required": ["plan"]}, _plan_check),
    "move": (("Rewrite imports and exact string references for a plan; a dry run prints a diff, "
              "`apply: true` writes after a clean-git check (dac move --json)"),
             {"type": "object", "properties": {
                 "project": _PROJECT, "plan": _PLAN,
                 "apply": {"type": "boolean",
                           "description": "write the move (default false: dry run)"}},
              "required": ["plan"]}, _move),
    "verify": (("Prove a moved tree against the commit before the move (dac verify --json)"),
               {"type": "object", "properties": {
                   "project": _PROJECT, "plan": _PLAN,
                   "before": {"type": "string", "description": "git revision (default HEAD)"},
                   "imports": {"type": "string", "enum": ["moved", "all", "none"],
                               "description": "modules imported in fresh processes"}},
                "required": ["plan"]}, _verify),
    "plan_briefs": (("Split a plan into disjoint owner briefs (dac plan briefs --json)"),
                    {"type": "object", "properties": {
                        "project": _PROJECT, "plan": _PLAN,
                        "owners": {"type": "integer", "minimum": 1,
                                   "description": "number of briefs (default 1)"},
                        "outside": {"type": "boolean",
                                    "description": "include import_roots files"},
                        "runtime_init": {"type": "boolean",
                                         "description": "include initialiser edges"}},
                     "required": ["plan"]}, _plan_briefs),
}


def handle(message: Any, config: Path | None = None) -> dict[str, Any] | None:
    """One decoded JSON-RPC message in, one response out (None for a notification)."""
    if not isinstance(message, dict):
        return _error(None, -32600, "Invalid Request: a message is a JSON object")
    identifier = message.get("id")
    method = message.get("method")
    if not isinstance(method, str):
        return _error(identifier, -32600, "Invalid Request: method must be a string")
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _error(identifier, -32602, "Invalid params: params must be an object")
    if "id" not in message:
        return None  # notifications (e.g. notifications/initialized) have no response
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested == PROTOCOL_VERSION else PROTOCOL_VERSION
        return _result(identifier, {"protocolVersion": version,
                                    "capabilities": {"tools": {}},
                                    "serverInfo": {"name": "dac", "version": __version__}})
    if method == "ping":
        return _result(identifier, {})
    if method == "tools/list":
        return _result(identifier, {"tools": [
            {"name": name, "description": description, "inputSchema": schema}
            for name, (description, schema, _) in _TOOLS.items()]})
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in _TOOLS:
            return _error(identifier, -32602, f"Unknown tool: {name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(identifier, -32602, "Invalid params: arguments must be an object")
        try:
            payload = _TOOLS[name][2](arguments, config)
        except DacError as error:
            return _result(identifier, _content(str(error), error=True))
        except Exception as error:  # noqa: BLE001 - request boundary: one bad call must not
            # kill the server; the failure still reaches the client as a JSON-RPC error.
            return _error(identifier, -32603, f"Internal error: {error}")
        return _result(identifier, _content(json.dumps(payload), error=False, payload=payload))
    return _error(identifier, -32601, f"Method not found: {method}")


def _content(text: str, *, error: bool, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}], "isError": error}
    if payload is not None:
        result["structuredContent"] = payload
    return result


def _result(identifier: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": identifier, "result": result}


def _error(identifier: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def serve(stdin=None, stdout=None, config: Path | None = None) -> None:
    """Read newline-delimited JSON-RPC messages until stdin closes; write one line each."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as error:
            response: dict[str, Any] | None = _error(None, -32700, f"Parse error: {error}")
        else:
            response = handle(message, config)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()

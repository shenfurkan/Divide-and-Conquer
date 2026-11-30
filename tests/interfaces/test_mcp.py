"""MCP stdio server (protocol 2025-06-18): initialize, tools/list, tools/call.

Each tool must return exactly the JSON of the matching `dac ... --json` output; the test runs
both and compares the objects, so a divergence in either path fails.
"""

import io
import json

from dac.interfaces.cli.main import main
from dac.interfaces.mcp.server import handle, serve

FILES = {"core/__init__.py": "", "core/a.py": "", "ui/__init__.py": "",
         "ui/x.py": "from pkg.core import a\n"}


def call(name, **arguments):
    response = handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}})
    assert response is not None
    assert "error" not in response, response
    return response["result"]


def cli_json(capsys, *arguments, code=0):
    assert main([*arguments, "--json"]) == code
    return json.loads(capsys.readouterr().out)


def test_initialize_and_tools_list():
    response = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18",
                                  "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
    assert response is not None
    result = response["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"] == {"tools": {}}
    assert result["serverInfo"]["name"] == "dac"
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    listing_response = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert listing_response is not None
    listing = listing_response["result"]
    assert [tool["name"] for tool in listing["tools"]] == [
        "check", "stats", "impact", "plan_check", "move", "verify", "plan_briefs"]
    assert all(tool["inputSchema"]["type"] == "object" for tool in listing["tools"])


def test_stats_check_and_impact_match_the_cli(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["ui"]])
    for tool, arguments in (("stats", ()), ("check", ()), ("impact", ("core.a",))):
        result = call(tool, project=str(project), **({"module": "core.a"} if tool == "impact"
                                                     else {}))
        assert result["isError"] is False
        assert result["structuredContent"] == cli_json(capsys, tool, *arguments,
                                                       "--project", str(project))
        assert json.loads(result["content"][0]["text"]) == result["structuredContent"]


def test_plan_check_matches_the_cli(make_repo, capsys, tmp_path):
    project = make_repo(FILES, [["core"], ["ui"]])
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "layers": [["core"], ["ui"]],
                                "moves": {}, "deletes": ["core.a"]}), encoding="utf-8")
    result = call("plan_check", project=str(project), plan=str(plan))
    assert result["structuredContent"]["schema"] == "dac-plan-check/1"
    assert result["structuredContent"] == cli_json(capsys, "plan", "check", str(plan),
                                                   "--project", str(project), code=1)


def test_protocol_errors_and_a_tool_error(make_repo):
    missing = handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})
    assert missing is not None
    assert missing["error"]["code"] == -32601
    unknown = handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                      "params": {"name": "nope", "arguments": {}}})
    assert unknown is not None
    assert unknown["error"] == {"code": -32602, "message": "Unknown tool: nope"}
    result = call("check", project="/definitely/not/a/project")
    assert result["isError"] is True
    assert "error" not in result
    assert result["content"][0]["text"].startswith("no [tool.dac]")


def test_serve_reads_and_writes_newline_delimited_messages():
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = io.StringIO("".join(json.dumps(message) + "\n" for message in messages)
                        + "not json\n")
    stdout = io.StringIO()
    serve(stdin, stdout)
    responses = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [response.get("id") for response in responses] == [1, 2, None]
    assert responses[0]["result"] == {}
    assert responses[1]["result"]["tools"]
    assert responses[2]["error"]["code"] == -32700


def git(project, *arguments):
    import subprocess
    subprocess.run(["git", *arguments], cwd=project, check=True, capture_output=True)


def committed(make_repo, tmp_path, files, layers):
    project = make_repo(files, layers, project=tmp_path / "project")
    git(project, "init", "-q")
    git(project, "config", "user.email", "tests@example.com")
    git(project, "config", "user.name", "Tests")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "fixture")
    return project


def test_a_fixture_is_migrated_through_mcp_alone(make_repo, tmp_path, capsys):
    """M5 acceptance: move (dry run, then apply), briefs and verify are the only actions."""
    files = {"core/__init__.py": "", "core/a.py": "VALUE = 1\n",
             "ui/__init__.py": "",
             "ui/x.py": ('"""X."""\n\nfrom pkg.core import a\n\n\n'
                        "def use():\n    return a.VALUE\n"),
             "app.py": ""}
    layers = [["core", "app"], ["ui"]]
    project = committed(make_repo, tmp_path, files, layers)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "layers": layers,
                                "moves": {"ui.x": "core.x"}}), encoding="utf-8")

    briefs = call("plan_briefs", project=str(project), plan=str(plan), owners=1)
    assert briefs["isError"] is False
    assert "ui.x" in briefs["structuredContent"]["owners"][0]["brief"]

    preview = call("move", project=str(project), plan=str(plan))
    assert preview["structuredContent"]["applied"] is False
    assert (project / "src/pkg/ui/x.py").exists()
    assert preview["structuredContent"] == cli_json(capsys, "move", str(plan),
                                                    "--project", str(project))

    applied = call("move", project=str(project), plan=str(plan), apply=True)
    assert applied["isError"] is False
    assert applied["structuredContent"]["applied"] is True
    assert not (project / "src/pkg/ui/x.py").exists()
    assert (project / "src/pkg/core/x.py").read_text(encoding="utf-8") == files["ui/x.py"]

    verified = call("verify", project=str(project), plan=str(plan))
    assert verified["isError"] is False
    assert verified["structuredContent"]["ok"] is True
    assert verified["structuredContent"]["modules_compared"] == 1

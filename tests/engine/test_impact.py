"""`dac impact`: direct and transitive dependants of one module, checked against a BFS oracle."""

import json

import pytest

from dac.adapters.store.config_file import load_policy
from dac.core.errors import ConfigError
from dac.engine.impact import impact
from dac.engine.scan import scan, scan_external
from dac.interfaces.cli.main import main

LAYERS = [["core"], ["mid"], ["cli"]]
FILES = {
    "core/__init__.py": "",
    "core/a.py": "",
    "core/b.py": "from pkg.core import a\n",
    "mid/__init__.py": "",
    "mid/c.py": "from pkg.core import b\n",
    "cli/__init__.py": "",
    "cli/d.py": "from pkg.mid import c\nfrom pkg.core import a\n",
    "other/__init__.py": "",
    "other/e.py": "",
}


def test_reverse_closure_equals_a_breadth_first_search_oracle(make_repo):
    project = make_repo(FILES, [*LAYERS, ["other"]])
    policy = load_policy(project)
    graph = scan(project, policy)

    # Independent oracle: plain reverse BFS, no shared helper.
    reverse = {name: set() for name in graph.modules}
    for edge in graph.edges:
        reverse[edge.target].add(edge.source)
    seen, frontier = set(), ["pkg.core.a"]
    while frontier:
        for name in reverse[frontier.pop()]:
            if name not in seen:
                seen.add(name)
                frontier.append(name)
    expected = sorted(name.removeprefix("pkg.") for name in seen)

    result = impact(graph, policy, "core.a")
    assert list(result["transitive"]) == expected == ["cli.d", "core.b", "mid.c"]
    assert result["direct"] == ["cli.d", "core.b"]
    assert result["by_layer"] == {"layer 1": 1, "layer 2": 1, "layer 3": 1}


def test_unknown_module_is_a_configuration_error(make_repo):
    project = make_repo(FILES, [*LAYERS, ["other"]])
    policy = load_policy(project)
    with pytest.raises(ConfigError, match="no module missing"):
        impact(scan(project, policy), policy, "missing")


def test_cli_and_api_return_the_same_report(make_repo, capsys):
    project = make_repo(FILES, [*LAYERS, ["other"]])
    assert main(["impact", "core.a", "--project", str(project), "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    from dac.api import impact as api_impact
    assert api_impact(project, "core.a") == printed


def test_outside_references_are_listed_only_when_asked(make_repo):
    project = make_repo(FILES, [*LAYERS, ["other"]], extra='import_roots = ["tests"]\n')
    (project / "tests").mkdir()
    (project / "tests/test_core.py").write_text("from pkg.core import a\n", encoding="utf-8")
    policy = load_policy(project)
    graph = scan(project, policy)
    assert impact(graph, policy, "core.a")["outside"] == []
    result = impact(graph, policy, "core.a", scan_external(project, policy, graph))
    assert result["outside"] == [{"path": "tests/test_core.py", "line": 1,
                                  "module": "core.a"}]


def test_cli_outside_flag_matches_the_api(make_repo, capsys):
    project = make_repo(FILES, [*LAYERS, ["other"]], extra='import_roots = ["tests"]\n')
    (project / "tests").mkdir()
    (project / "tests/test_core.py").write_text("from pkg.core import a\n", encoding="utf-8")
    assert main(["impact", "core.a", "--project", str(project), "--outside", "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    from dac.api import impact as api_impact
    assert api_impact(project, "core.a", outside=True) == printed
    assert printed["outside"] == [{"path": "tests/test_core.py", "line": 1,
                                   "module": "core.a"}]

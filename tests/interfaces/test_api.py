"""The library interface returns the same results the command line prints, without printing."""

import json

import pytest

import dac.api as api
from dac.interfaces.cli.main import main

LAYERS = [["core"], ["cli"]]
FILES = {"core/__init__.py": "", "core/a.py": "from pkg.cli import b\n",
         "cli/__init__.py": "", "cli/b.py": "from pkg.core import a\n"}


def test_check_matches_the_command_line_and_prints_nothing(make_repo, capsys):
    project = make_repo(FILES, LAYERS)
    result = api.check(project)
    assert capsys.readouterr().out == ""
    assert main(["check", "--project", str(project), "--json"]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert [v.key for v in result.violations] == [v["key"] for v in printed["violations"]]
    assert not result.ok
    assert {v.kind.value for v in result.new} == {"upward", "module-cycle", "package-cycle"}


def test_the_baseline_is_used_unless_switched_off(make_repo, capsys):
    project = make_repo(FILES, LAYERS)
    assert main(["check", "--project", str(project), "--tighten-baseline"]) == 0
    capsys.readouterr()
    assert api.check(project).ok
    assert not api.check(project, use_baseline=False).ok


def test_stats_names_and_plan_check_return_result_objects(make_repo, tmp_path):
    project = make_repo({"core/__init__.py": "", "core/a.py": "", "cli/__init__.py": "",
                         "cli/b.py": "from pkg.core import a\n", "cli/run_x.py": "",
                         "cli/run_y.py": ""}, LAYERS)
    assert api.stats(project).modules == 7  # pkg, core, core.a, cli, cli.b, run_x, run_y
    report = api.names(project, package="cli", third_party=frozenset())
    assert sorted(report.proposals) == ["run_x", "run_y"]
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "moves": {"cli.run_x": "cli.run.x"}}),
                    encoding="utf-8")
    assert api.plan_check(plan, project, third_party=frozenset()).ok


def test_errors_are_raised_as_dac_errors(tmp_path):
    with pytest.raises(api.ConfigError, match=r"no \[tool\.dac\]"):
        api.check(tmp_path)
    assert issubclass(api.ConfigError, api.DacError)

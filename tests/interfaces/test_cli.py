"""The command line end to end: exit codes, baseline ratchet, --files, reports, lazy --help."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pytest

from dac.interfaces.cli.main import build_parser, main

LAYERS = [["core"], ["cli"]]
CLEAN = {"core/__init__.py": "", "core/ids.py": "", "cli/__init__.py": "",
         "cli/main.py": "from pkg.core import ids\n"}
UPWARD = {**CLEAN, "core/ids.py": "from pkg.cli import main\n"}


def run(project, *extra):
    return main(["check", "--project", str(project), *extra])


def test_exit_codes_for_pass_violation_and_configuration_error(make_repo, tmp_path, capsys):
    assert run(make_repo(CLEAN, LAYERS)) == 0
    assert "architecture check passed" in capsys.readouterr().out
    assert run(make_repo(UPWARD, LAYERS)) == 1
    assert "upward" in capsys.readouterr().out
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run(empty) == 2
    assert "no [tool.dac]" in capsys.readouterr().err


def test_baseline_ratchet(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline") == 0
    assert "baseline created" in capsys.readouterr().out
    assert run(project) == 0                      # the known violation is accepted
    assert run(project, "--no-baseline") == 1     # but still visible on demand
    (project / "src/pkg/core/extra.py").write_text("from pkg.cli import main\n")
    assert run(project) == 1                      # a new violation fails
    (project / "src/pkg/core/extra.py").unlink()
    (project / "src/pkg/core/ids.py").write_text("")
    capsys.readouterr()
    assert run(project) == 0                      # fixing it reports a resolved entry
    assert "resolved: upward:core.ids->cli.main" in capsys.readouterr().out


def test_json_report_marks_new_violations(make_repo, capsys):
    assert run(make_repo(UPWARD, LAYERS), "--json") == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-check/1"
    assert payload["ok"] is False
    # core.ids -> cli.main plus cli.main -> core.ids is also a module and a package cycle.
    assert [(v["key"], v["new"]) for v in payload["violations"]] == [
        ("module-cycle:cli.main,core.ids", True), ("package-cycle:cli,core", True),
        ("upward:core.ids->cli.main", True)]


def test_help_does_not_import_the_engine():
    source = Path(__file__).resolve().parents[2] / "src"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import dac.interfaces.cli.main as m; "
            "m.build_parser(); print(sorted(n for n in sys.modules if n.startswith('dac.engine')))")
    output = subprocess.run([sys.executable, "-c", code, str(source)], capture_output=True,
                            text=True, check=True).stdout.strip()
    assert output == "[]"


def test_files_option_reports_only_violations_in_those_files(make_repo, capsys):
    project = make_repo({**UPWARD, "core/other.py": "from pkg.cli import main\n"}, LAYERS)
    assert run(project, "--json", "--files", str(project / "src/pkg/core/other.py")) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["partial"] is True
    # core/other.py also carries one of the imports that close the core <-> cli package cycle.
    assert [v["key"] for v in payload["violations"]] == ["package-cycle:cli,core",
                                                         "upward:core.other->cli.main"]
    assert [v["spans"] for v in payload["violations"]] == [
        ["src/pkg/core/other.py:1:1"], ["src/pkg/core/other.py:1:1"]]
    assert run(project, "--files", str(project / "src/pkg/cli/__init__.py")) == 0


def test_partial_run_never_claims_resolved_entries(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline") == 0
    capsys.readouterr()
    assert run(project, "--files", str(project / "src/pkg/cli/__init__.py")) == 0
    assert "resolved" not in capsys.readouterr().out


def test_baseline_cannot_be_tightened_from_a_file_subset(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline", "--files", "x.py") == 2
    assert "drop --files" in capsys.readouterr().err


def test_tighten_baseline_drops_resolved_keys_and_never_adds_new_ones(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline") == 0
    capsys.readouterr()
    (project / "src/pkg/core/ids.py").write_text("")
    # A new violation appears at the same time as the old one is repaired.
    (project / "src/pkg/core/fresh.py").write_text("from pkg.cli import main\n")
    assert run(project, "--tighten-baseline") == 1
    assert "2 resolved key(s) removed, 1 kept, 1 new key(s) not accepted" in capsys.readouterr().out
    baseline = json.loads((project / ".dac/baseline.json").read_text())
    # The repaired upward edge and module cycle are gone; the core <-> cli package cycle
    # still exists through the new importer, so only that accepted key is kept.
    assert baseline["violations"] == ["package-cycle:cli,core"]
    # The new violation still fails on the next ordinary run.
    assert run(project) == 1


def test_tighten_baseline_keeps_the_keys_that_still_occur(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline") == 0
    capsys.readouterr()
    assert run(project, "--tighten-baseline") == 0
    baseline = json.loads((project / ".dac/baseline.json").read_text())
    assert baseline["violations"] == [
        "module-cycle:cli.main,core.ids", "package-cycle:cli,core",
        "upward:core.ids->cli.main"]


def test_tighten_baseline_creates_the_first_baseline_and_needs_the_whole_project(
        make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert run(project, "--tighten-baseline") == 0
    assert "baseline created" in capsys.readouterr().out
    baseline = json.loads((project / ".dac/baseline.json").read_text())
    assert baseline["violations"] == [
        "module-cycle:cli.main,core.ids", "package-cycle:cli,core",
        "upward:core.ids->cli.main"]
    assert run(project, "--tighten-baseline", "--files", "x.py") == 2
    assert "drop --files" in capsys.readouterr().err


def test_write_baseline_is_not_a_command_option(capsys):
    with pytest.raises(SystemExit) as error:
        main(["check", "--write-baseline"])
    assert error.value.code == 2
    assert "unrecognized arguments: --write-baseline" in capsys.readouterr().err


def test_json_report_carries_provenance_and_hints(make_repo, capsys):
    run(make_repo(UPWARD, LAYERS), "--json")
    payload = json.loads(capsys.readouterr().out)
    assert payload["dac_version"]
    assert payload["python"]
    assert payload["policy"]["layers"] == LAYERS
    assert payload["scan"]["modules"] == 5
    assert all(v["hint"] for v in payload["violations"])


def test_text_report_shows_the_fix_and_caps_long_location_lists(make_repo, capsys):
    many = "".join("from pkg.cli import main\n" for _ in range(7))
    run(make_repo({**CLEAN, "core/ids.py": many}, LAYERS))
    out = capsys.readouterr().out
    assert "fix: move what core.ids needs from cli.main" in out
    assert "... and 2 more location(s)" in out
    assert "scanned 5 modules" in out


def test_stats_command_prints_text_and_json(make_repo, capsys):
    project = make_repo(UPWARD, LAYERS)
    assert main(["stats", "--project", str(project)]) == 0
    assert "propagation cost" in capsys.readouterr().out
    assert main(["stats", "--project", str(project), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-stats/1"
    assert payload["modules"] == 5


def test_config_option_checks_a_project_without_its_own_configuration(make_repo, tmp_path,
                                                                    capsys):
    project = make_repo(CLEAN, LAYERS, project=tmp_path / "project")
    (project / "pyproject.toml").unlink()
    config = tmp_path / "policy.toml"
    config.write_text('root = "src/pkg"\nlayers = [["core"], ["cli"]]\n', encoding="utf-8")
    assert main(["check", "--project", str(project), "--config", str(config)]) == 0
    assert "architecture check passed" in capsys.readouterr().out


def test_config_option_wins_over_the_project_configuration(make_repo, tmp_path, capsys):
    project = make_repo(CLEAN, LAYERS, project=tmp_path / "project")
    (project / "pyproject.toml").write_text('[tool.dac]\nroot = "src/pkg"\n', encoding="utf-8")
    config = tmp_path / "policy.toml"
    config.write_text('root = "src/pkg"\nlayers = [["core"], ["cli"]]\n', encoding="utf-8")
    assert main(["check", "--project", str(project), "--config", str(config)]) == 0
    capsys.readouterr()
    assert main(["check", "--project", str(project)]) == 2
    assert "layers must be" in capsys.readouterr().err


def test_flagless_inventory_writes_only_its_configured_json(make_repo, monkeypatch, capsys):
    project = make_repo({"core/entry.py": '"""Entry point."""\n'}, [["core"]], extra=(
        '[tool.dac.inventory]\noutput = "index/inventory.json"\n'
    ))
    monkeypatch.chdir(project)
    assert main(["inventory"]) == 0
    assert capsys.readouterr().out == "wrote index/inventory.json\n"
    payload = json.loads((project / "index/inventory.json").read_text(encoding="utf-8"))
    assert payload["schema"] == "dac-inventory/1"
    assert payload["files"]["src/pkg/core/entry.py"]["summary"] == "Entry point."
    assert sorted(path.name for path in (project / "index").iterdir()) == ["inventory.json"]


def test_flagless_check_and_impact_discover_root_policy(make_repo, monkeypatch, capsys):
    project = make_repo(CLEAN, LAYERS)
    (project / "pyproject.toml").write_text('[tool.dac]\nroot = "src/wrong"\n', encoding="utf-8")
    (project / "dac.toml").write_text(
        'root = "src/pkg"\nlayers = [["core"], ["cli"]]\nbaseline = false\nmax_module_lines = 0\n',
        encoding="utf-8")
    baseline = project / ".dac/baseline.json"
    baseline.parent.mkdir()
    baseline.write_text('{"schema":"dac-baseline/1","violations":["max-module-lines:cli.main"]}',
                        encoding="utf-8")
    monkeypatch.chdir(project)
    assert main(["check"]) == 1
    output = capsys.readouterr().out
    assert "max-module-lines" in output
    assert "src/pkg/cli/main.py:1:1" in output
    assert "fix:" in output
    assert output.rstrip().endswith("architecture check failed")
    assert main(["check", "--files", "src/pkg/core/ids.py"]) == 0
    assert main(["impact", "core.ids"]) == 0
    assert "cli.main" in capsys.readouterr().out
    assert main(["check", "--tighten-baseline"]) == 2
    assert "baseline is disabled" in capsys.readouterr().err


def test_every_command_accepts_a_config_option():
    parser = build_parser()
    missing = []
    for name, subparser in _leaves(parser):
        if "--config" not in subparser._option_string_actions:
            missing.append(name)
    assert missing == []
    assert "check" in [name for name, _ in _leaves(parser)]


def _leaves(parser):
    found = []
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for name, subparser in action.choices.items():
            nested = [item for item in subparser._actions
                      if isinstance(item, argparse._SubParsersAction)]
            if nested:
                found += [(f"{name} {child}", child_parser)
                          for child, child_parser in nested[0].choices.items()]
            else:
                found.append((name, subparser))
    return found

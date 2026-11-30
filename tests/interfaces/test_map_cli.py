"""`dac map`: HTML and JSON output, determinism, no external resources, output placement."""

import json

from dac.interfaces.cli.main import main
from dac.interfaces.report.map_html import NO_DOCSTRING

FILES = {"core/__init__.py": '"""Core."""\n', "core/a.py": "",
         "cli/__init__.py": "", "cli/b.py": '"""CLI </script> entry."""\nfrom pkg.core import a\n'}


def project_with_flow(make_repo):
    return make_repo(FILES, [["core"], ["cli"]], extra=(
        '[tool.dac.map]\nflow = [{ name = "entry", target = "pkg.cli.b:missing" }]\n'))


def test_json_model_marks_missing_docstrings(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["cli"]])
    assert main(["map", "--json", "--project", str(project)]) == 0
    data = json.loads(capsys.readouterr().out)
    modules = {module["name"]: module for module in data["modules"]}
    assert modules["pkg.core.a"]["summary"] == NO_DOCSTRING
    assert modules["pkg.core"]["summary"] == "Core."
    assert data["layers"] == [["pkg.core"], ["pkg.cli"]]


def test_html_is_deterministic_self_contained_and_escapes_the_data(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["cli"]])
    assert main(["map", "--project", str(project)]) == 0
    first = capsys.readouterr().out
    assert main(["map", "--project", str(project)]) == 0
    assert capsys.readouterr().out == first
    assert first.startswith("<!DOCTYPE html>")
    lowered = first.lower()
    assert "http" not in lowered
    assert "<script src" not in lowered
    assert "<link" not in lowered
    # A docstring that contains a closing tag must not end the embedded data early.
    assert lowered.count("</script>") == 2


def test_output_outside_the_project_matches_stdout(make_repo, tmp_path, capsys):
    project = make_repo(FILES, [["core"], ["cli"]], project=tmp_path / "project")
    assert main(["map", "--project", str(project)]) == 0
    printed = capsys.readouterr().out
    target = tmp_path / "map.html"
    assert main(["map", "--project", str(project), "--output", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == printed


def test_output_inside_the_project_is_refused(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["cli"]])
    assert main(["map", "--project", str(project),
                 "--output", str(project / "docs" / "map.html")]) == 2
    assert "inside the analysed project" in capsys.readouterr().err
    assert not (project / "docs").exists()


def test_an_unresolved_flow_target_fails_with_its_name(make_repo, capsys):
    assert main(["map", "--project", str(project_with_flow(make_repo))]) == 2
    assert "entry: pkg.cli.b:missing" in capsys.readouterr().err

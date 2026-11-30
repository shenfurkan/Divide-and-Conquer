"""`dac report`, `dac dsm` and their `dac.api` counterparts print the same rendering."""

from dac.api import dsm, report
from dac.interfaces.cli.main import main

FILES = {"core/__init__.py": "", "core/a.py": "", "ui/__init__.py": "",
         "ui/x.py": "from pkg.core import a\n"}


def test_report_formats_and_api_agree(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["ui"]])
    assert main(["report", "--project", str(project)]) == 0
    markdown = capsys.readouterr().out
    assert markdown.startswith("# Architecture\n")
    assert "```mermaid" in markdown
    assert report(project) == markdown.rstrip("\n")
    assert main(["report", "--project", str(project), "--format", "dot"]) == 0
    dot = capsys.readouterr().out
    assert dot.startswith("digraph packages {")
    assert report(project, "dot") == dot.rstrip("\n")
    assert main(["report", "--project", str(project), "--format", "mermaid"]) == 0
    assert capsys.readouterr().out.startswith("flowchart LR")


def test_dsm_text_and_html(make_repo, capsys):
    project = make_repo(FILES, [["core"], ["ui"]])
    assert main(["dsm", "--project", str(project)]) == 0
    text = capsys.readouterr().out
    assert text.startswith("DSM: 2 packages, 1 dependencies")
    assert dsm(project) == text.rstrip("\n")
    assert main(["dsm", "--project", str(project), "--html"]) == 0
    html = capsys.readouterr().out
    assert html.startswith("<!DOCTYPE html>")
    assert '<table class="dsm">' in html
    assert dsm(project, html=True) == html.rstrip("\n")

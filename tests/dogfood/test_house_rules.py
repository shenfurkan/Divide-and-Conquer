"""AGENTS.md's rules, enforced on dac itself: each test names the rule it checks.

A rule that only lives in prose drifts; a rule with a failing test does not. Rules that no test
can check are marked "by review" in AGENTS.md instead.
"""

import ast
import hashlib
import io
import json
import subprocess
import sys
import tomllib
from pathlib import Path

from dac.interfaces.cli.main import main

REPOSITORY = Path(__file__).resolve().parents[2]
SOURCE = REPOSITORY / "src" / "dac"
INSPECT_LINES = 400  # docs/SIZE.md: above this a module needs a reason; 600 is the ceiling


def source_files() -> list[Path]:
    return sorted(SOURCE.rglob("*.py"))


def test_rule_standard_library_only_at_run_time():
    """AGENTS.md §2: no runtime dependency; every import is the standard library or dac."""
    project = tomllib.loads((REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["dependencies"] == []
    foreign = set()
    for path in source_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                if top != "dac" and top not in sys.stdlib_module_names:
                    foreign.add(f"{path.relative_to(REPOSITORY)}: {name}")
    assert not foreign, sorted(foreign)


def test_rule_package_initialisers_are_thin():
    """AGENTS.md §4: an `__init__.py` holds a docstring only (the root also holds __version__)."""
    thick = []
    for path in sorted(SOURCE.rglob("__init__.py")):
        body = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        allowed = path == SOURCE / "__init__.py" and all(
            isinstance(node, ast.Assign) and [t.id for t in node.targets
                                              if isinstance(t, ast.Name)] == ["__version__"]
            for node in body)
        if body and not allowed:
            thick.append(str(path.relative_to(REPOSITORY)))
    assert not thick, thick


def test_rule_every_module_says_what_it_owns():
    """AGENTS.md §4: every source and test module starts with a docstring."""
    files = source_files() + sorted((REPOSITORY / "tests").rglob("*.py"))
    missing = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        if path.name == "__init__.py" and not text.strip():
            continue  # an empty test-package marker owns nothing
        if ast.get_docstring(ast.parse(text)) is None:
            missing.append(str(path.relative_to(REPOSITORY)))
    assert not missing, missing


def test_rule_size_is_a_detector():
    """AGENTS.md §4 and docs/SIZE.md: no module of dac reaches the inspection threshold."""
    large = {str(path.relative_to(REPOSITORY)): lines for path in source_files()
             if (lines := len(path.read_text(encoding="utf-8").splitlines())) > INSPECT_LINES}
    assert not large, large


def tree_digest(root: Path) -> str:
    """Bytes of the analysed files; `.git` and caches are not project source."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and ".git" not in path.parts:
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def committed(make_repo, tmp_path) -> Path:
    """A git repository with a fast fake ruff and pyright, so `quality` is really exercised."""
    tools = (
        "\n[tool.dac.tools]\n"
        'ruff = ["python3", "-c", "print(\'[]\')"]\n'
        'pyright = ["python3", "-c", "print(\'{\\"generalDiagnostics\\": []}\')"]\n'
    )
    project = make_repo({"core/__init__.py": "", "core/a.py": "", "cli/__init__.py": "",
                         "cli/b.py": "from pkg.core import a\n", "app.py": ""},
                        [["core"], ["cli", "app"]], extra=tools,
                        project=tmp_path / "project")
    for arguments in (("init", "-q"), ("config", "user.email", "tests@example.com"),
                      ("config", "user.name", "Tests"), ("add", "-A"),
                      ("commit", "-qm", "fixture")):
        subprocess.run(["git", *arguments], cwd=project, check=True, capture_output=True)
    return project


def test_rule_only_named_writers_touch_the_analysed_project(
        make_repo, tmp_path, capsys, monkeypatch):
    """Read-only commands leave the analysed project byte-identical."""
    project = committed(make_repo, tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "moves": {"cli.b": "cli.c"}}),
                    encoding="utf-8")
    commands = [
        ["check"], ["check", "--json"], ["check", "--no-baseline"],
        ["stats"], ["stats", "--json"],
        ["quality"], ["quality", "--json"],
        ["names"], ["names", "--package", "cli"],
        ["impact", "cli.b"], ["impact", "cli.b", "--outside", "--json"],
        ["contracts"], ["contracts", "--json"],
        ["report"], ["report", "--format", "dot"], ["report", "--format", "mermaid"],
        ["dsm"], ["dsm", "--html"],
        ["map"], ["map", "--json"],
        ["trend", "--limit", "1"], ["trend", "--limit", "1", "--json"],
        ["cluster"], ["cluster", "--json"],
        ["place"], ["place", "--json"],
        ["plan", "check", str(plan)], ["plan", "check", str(plan), "--json"],
        ["plan", "status", str(plan)], ["plan", "status", str(plan), "--json"],
        ["plan", "compare", str(plan), str(plan)],
        ["plan", "compare", str(plan), str(plan), "--json"],
        ["plan", "briefs", str(plan), "--owners", "2"],
        ["plan", "briefs", str(plan), "--owners", "2", "--json"],
        ["move", str(plan)], ["move", str(plan), "--json"],
        ["verify", str(plan)], ["verify", str(plan), "--json"],
    ]
    for argv in commands:
        before = tree_digest(project)
        main([*argv, "--project", str(project)])
        assert tree_digest(project) == before, argv
        capsys.readouterr()
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    before = tree_digest(project)
    assert main(["mcp"]) == 0
    assert tree_digest(project) == before


def test_rule_move_apply_is_the_named_writer(make_repo, tmp_path, capsys):
    """AGENTS.md §2: `dac move --apply` writes, after a clean-git check; git is the undo."""
    project = committed(make_repo, tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "moves": {"cli.b": "cli.c"}}),
                    encoding="utf-8")
    assert main(["move", str(plan), "--project", str(project), "--apply"]) == 0
    capsys.readouterr()
    assert (project / "src/pkg/cli/c.py").exists()
    assert not (project / "src/pkg/cli/b.py").exists()


def test_rule_tighten_baseline_is_the_named_writer(make_repo, tmp_path, capsys):
    """AGENTS.md §2: `dac check --tighten-baseline` creates and then tightens the baseline."""
    project = make_repo({"core/__init__.py": "", "core/a.py": "from pkg.cli import b\n",
                         "cli/__init__.py": "", "cli/b.py": ""},
                        [["core"], ["cli"]], project=tmp_path / "project")
    before = tree_digest(project)
    assert main(["check", "--tighten-baseline", "--project", str(project)]) == 0
    assert tree_digest(project) != before
    baseline = project / ".dac/baseline.json"
    created = baseline.read_bytes()
    assert created
    assert main(["check", "--tighten-baseline", "--project", str(project)]) == 0
    assert baseline.read_bytes() == created


def test_rule_skeleton_writes_only_its_configured_index(make_repo, monkeypatch, capsys):
    project = make_repo({"core/entry.py": '"""First line.\n\nDetails."""\n'}, [["core"]])
    (project / "dac.toml").write_text(
        'root = "src/pkg"\nlayers = [["core"]]\n[skeleton]\n'
        'output = "scratch/index.txt"\ncluster_map = "map.json"\n', encoding="utf-8")
    (project / "map.json").write_text(json.dumps({
        "clusters": {"Entry": {"purpose": "Entry points.", "modules": ["pkg/core/*.py"]}},
    }), encoding="utf-8")
    before = tree_digest(project)
    monkeypatch.chdir(project)
    assert main(["skeleton"]) == 0
    assert capsys.readouterr().out == "wrote scratch/index.txt\n"
    output = project / "scratch/index.txt"
    assert output.read_bytes() == (
        b"Python source skeleton -- generated by dac skeleton; do not edit by hand.\n"
        b"Cluster membership and responsibilities: map.json.\n\n"
        b"Entry: Entry points.\n  src/pkg/core/entry.py  First line.\n")
    output.unlink()
    assert tree_digest(project) == before


def test_rule_inventory_writes_only_its_configured_json(make_repo, monkeypatch, capsys):
    project = make_repo({"core/entry.py": '"""First line."""\n'}, [["core"]])
    (project / "dac.toml").write_text(
        'root = "src/pkg"\nlayers = [["core"]]\n[inventory]\n'
        'output = "scratch/nav.json"\n', encoding="utf-8")
    before = tree_digest(project)
    monkeypatch.chdir(project)
    assert main(["inventory"]) == 0
    assert capsys.readouterr().out == "wrote scratch/nav.json\n"
    output = project / "scratch/nav.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["files"]["src/pkg/core/entry.py"]["summary"] == "First line."
    output.unlink()
    assert tree_digest(project) == before



# Path methods that read, write or list; matched as attribute calls (`p.read_text()`), so local
# functions or str/dataclass methods with other names are not mistaken for I/O.
PATH_IO = {"read_text", "read_bytes", "write_text", "write_bytes", "iterdir", "glob", "rglob",
           "is_file", "is_dir", "exists", "stat", "mkdir", "unlink", "rmdir", "touch"}
IO_MODULES = {"subprocess", "shutil", "tempfile", "os", "io", "glob"}
PURE_PACKAGES = ("core", "kernels", "syntax", "engine")


def io_offences(path: Path) -> list[str]:
    offences = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        name = path.relative_to(REPOSITORY) if path.is_relative_to(REPOSITORY) else path.name
        where = f"{name}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "open":
                offences.append(f"{where} calls open")
            if isinstance(node.func, ast.Attribute) and node.func.attr in PATH_IO:
                offences.append(f"{where} calls .{node.func.attr}()")
        elif isinstance(node, ast.Import | ast.ImportFrom):
            names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if node.level == 0 else [])
            offences += [f"{where} imports {name}" for name in names
                         if name.split(".")[0] in IO_MODULES]
    return offences


def test_rule_only_adapters_touch_files_and_processes():
    """AGENTS.md §4: core, kernels, syntax and engine never do file or process I/O."""
    offences = [offence for package in PURE_PACKAGES
                for path in sorted((SOURCE / package).rglob("*.py"))
                for offence in io_offences(path)]
    assert not offences, offences


def test_the_io_rule_can_fail(tmp_path):
    """The rule above is not vacuous: it flags the three shapes it claims to flag."""
    sample = tmp_path / "sample.py"
    sample.write_text("import subprocess\nfrom pathlib import Path\nopen('x')\n"
                      "Path('x').read_text()\n", encoding="utf-8")
    found = io_offences(sample)
    assert [offence.split(" ", 1)[1] for offence in found] == [
        "imports subprocess", "calls open", "calls .read_text()"], found

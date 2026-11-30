"""`dac plan check`: a move plan is applied to the graph, not the files, and the target tree is
checked. Each expected value below follows from the fixture by hand: which module lands where,
and which imports then point upward or close a cycle."""

import json

import pytest

from dac.adapters.store.plan_file import read_plan
from dac.core.errors import ConfigError
from dac.core.location import SourceSpan
from dac.core.model.edge import Edge, EdgeKind
from dac.core.model.graph import ReferenceGraph
from dac.core.model.module import ModuleFacts
from dac.interfaces.cli.main import main
from dac.kernels.placement.projection import project_graph

# Today: everything flat in the root, so the configured policy has one catch-all layer.
FLAT = {
    "units.py": "",
    "geometry.py": "from pkg import units\n",
    "fit.py": "from pkg import geometry\n",
    "report.py": "from pkg import fit\n",
    "cli.py": "from pkg import report\n",
    "legacy/__init__.py": "",
    "legacy/reader.py": "from pkg import units\n",
    "legacy/writer.py": "",
}
CURRENT_LAYERS = [["units", "geometry", "fit", "report", "cli", "legacy"]]
TARGET_LAYERS = [["core"], ["kernels"], ["analysis"], ["interfaces"]]
GOOD_MOVES = {
    "units": {"new": "core.units", "owner": "A"},
    "geometry": {"new": "kernels.geometry", "owner": "A"},
    "fit": {"new": "analysis.fit", "owner": "B"},
    "report": {"new": "interfaces.report", "owner": "B"},
    "cli": {"new": "interfaces.cli", "owner": "B"},
    "legacy": {"new": "core.legacy", "owner": "A"},
}


def write_plan(tmp_path, moves, layers=TARGET_LAYERS, **extra):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"schema": "dac-plan/1", "layers": layers, "moves": moves,
                                **extra}), encoding="utf-8")
    return path


def run_plan(make_repo, tmp_path, capsys, moves, files=FLAT, **extra):
    project = make_repo(files, CURRENT_LAYERS)
    code = main(["plan", "check", str(write_plan(tmp_path, moves, **extra)),
                 "--project", str(project), "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_a_clean_plan_passes_and_counts_the_flat_files(make_repo, tmp_path, capsys):
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES)
    assert (code, report["ok"], report["errors"], report["violations"]) == (0, True, [], [])
    # 5 flat modules today; all moved; legacy is a package, so its 3 modules move with it.
    assert (report["flat_before"], report["flat_after"], report["moved_modules"]) == (5, 0, 8)


def test_an_import_that_points_upward_after_the_move_is_reported_with_its_owner(
        make_repo, tmp_path, capsys):
    files = {**FLAT, "units.py": "def helper():\n    from pkg import report\n"}
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES, files=files)
    assert code == 1
    upward = [v for v in report["violations"] if v["kind"] == "upward"]
    assert [v["key"] for v in upward] == ["upward:core.units->interfaces.report"], upward
    assert upward[0]["spans"][0]["path"] == "src/pkg/units.py"  # today's file, real line
    assert upward[0]["spans"][0]["line"] == 2
    assert report["owners"]["upward:core.units->interfaces.report"] == ["A"]


def test_a_package_cycle_that_needs_both_owners_names_both(make_repo, tmp_path, capsys):
    # fit -> geometry exists and geometry -> fit is lazy. With both in analysis it is a module
    # cycle inside one package; when owner A puts geometry in kernels while owner B puts fit in
    # analysis, it becomes a package cycle that neither owner's part shows alone.
    files = {**FLAT,
             "geometry.py": "from pkg import units\n\ndef f():\n    from pkg import fit\n"}
    moves = {**GOOD_MOVES, "geometry": {"new": "analysis.geometry", "owner": "A"}}
    no_kernels = [layer for layer in TARGET_LAYERS if layer != ["kernels"]]
    code, report = run_plan(make_repo, tmp_path, capsys, moves, files=files, layers=no_kernels)
    assert (code, report["errors"]) == (1, [])
    kinds = sorted(v["kind"] for v in report["violations"])
    assert kinds == ["module-cycle"], report["violations"]  # same package: a module cycle
    moves["geometry"]["new"] = "kernels.geometry"
    code, report = run_plan(make_repo, tmp_path, capsys, moves, files=files)
    keys = {v["key"]: v for v in report["violations"]}
    assert "package-cycle:analysis,kernels" in keys, sorted(keys)
    assert report["owners"]["package-cycle:analysis,kernels"] == ["A", "B"]
    # No owner's moves alone close the cycle: it needs A's geometry and B's fit together.
    assert "package-cycle:analysis,kernels" in report["joint"]
    assert set(report["solo"]) == {"A", "B"}


def test_a_file_two_owners_must_edit_is_reported_as_shared(make_repo, tmp_path, capsys):
    # cli (owner B) imports units (owner A); cli.py needs B's move and A's rewritten import.
    files = {**FLAT, "cli.py": "from pkg import report\nfrom pkg import units\n"}
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES, files=files)
    shared = {edit["path"]: edit["owners"] for edit in report["shared_files"]}
    assert shared["src/pkg/cli.py"] == ["A", "B"], report["shared_files"]
    assert code == 0


def test_runtime_init_finds_an_initialiser_only_cycle_after_projection(make_repo, tmp_path,
                                                                        capsys):
    # a/__init__ imports b.two, b.two imports a.one. Projecting a.one to a.impl keeps the two
    # explicit edges acyclic; only b.two -> a (the initialiser Python runs for a.impl) closes it.
    files = {"a/__init__.py": "from pkg.b import two\n", "a/one.py": "",
             "b/__init__.py": "", "b/two.py": "from pkg.a import one\n"}
    project = make_repo(files, [["a"], ["b"]])
    plan = write_plan(tmp_path, {"a.one": {"new": "a.impl", "owner": "A"}},
                      layers=[["a"], ["b"]])
    assert main(["plan", "check", str(plan), "--project", str(project), "--json"]) == 1
    plain = json.loads(capsys.readouterr().out)
    assert "module-cycle" not in {v["kind"] for v in plain["violations"]}
    assert main(["plan", "check", str(plan), "--project", str(project), "--runtime-init",
                 "--json"]) == 1
    flagged = json.loads(capsys.readouterr().out)
    keys = {v["key"] for v in flagged["violations"]}
    assert "module-cycle:a,b.two" in keys, flagged["violations"]


def test_outside_references_name_the_test_file_that_must_follow_a_move(make_repo, tmp_path,
                                                                        capsys):
    files = {"core/__init__.py": "", "core/a.py": "", "ui/__init__.py": "",
             "ui/x.py": "from pkg.core import a\n"}
    project = make_repo(files, [["core"], ["ui"]], extra='import_roots = ["tests"]\n')
    (project / "tests").mkdir()
    (project / "tests/test_core.py").write_text("from pkg.core import a\n", encoding="utf-8")
    plan = write_plan(tmp_path, {"core.a": {"new": "core.impl", "owner": "A"}},
                      layers=[["core"], ["ui"]])
    assert main(["plan", "check", str(plan), "--project", str(project), "--json"]) == 0
    plain = json.loads(capsys.readouterr().out)
    assert "tests/test_core.py" not in {edit["path"] for edit in plain["files"]}
    assert main(["plan", "check", str(plan), "--project", str(project), "--outside",
                 "--json"]) == 0
    flagged = json.loads(capsys.readouterr().out)
    found = {edit["path"]: edit["owners"] for edit in flagged["files"]}
    assert found["tests/test_core.py"] == ["A"], flagged["files"]


def test_collisions_and_unknown_sources_stop_the_projection(make_repo, tmp_path, capsys):
    moves = {**GOOD_MOVES, "fit": "kernels.geometry", "nosuch": "core.nosuch"}
    code, report = run_plan(make_repo, tmp_path, capsys, moves, keep=["ghost"])
    assert (code, report["projected"]) == (1, False)
    kinds = sorted(e["kind"] for e in report["errors"])
    assert kinds == ["collision", "unknown-keep", "unknown-source"], report["errors"]


def test_a_module_cannot_become_the_package_of_another(make_repo, tmp_path, capsys):
    moves = {**GOOD_MOVES, "fit": "analysis.fit", "report": "analysis.fit.report"}
    code, report = run_plan(make_repo, tmp_path, capsys, moves)
    assert code == 1
    assert [e["message"] for e in report["errors"]] == [
        "analysis.fit would be both a module and the package of analysis.fit.report"]


def test_unplaced_modules_and_weak_names_are_warnings(make_repo, tmp_path, capsys):
    moves = {key: value for key, value in GOOD_MOVES.items() if key != "cli"}
    moves["fit"] = {"new": "analysis.utils", "owner": "B"}
    code, report = run_plan(make_repo, tmp_path, capsys, moves, keep=[])
    warnings = {(w["kind"], w["subject"]) for w in report["warnings"]}
    assert ("unplaced", "cli") in warnings, warnings
    assert ("weak-name", "analysis.utils") in warnings, warnings
    assert report["flat_after"] == 1
    # cli stays flat in the root, and no target layer covers it: that is a violation.
    assert [v["key"] for v in report["violations"]] == ["unregistered:cli"]
    assert code == 1


def test_a_specific_move_inside_a_moved_package_wins(make_repo, tmp_path, capsys):
    moves = {**GOOD_MOVES, "legacy.writer": {"new": "interfaces.writer", "owner": "B"}}
    code, report = run_plan(make_repo, tmp_path, capsys, moves)
    assert (code, report["violations"]) == (0, [])
    plan = read_plan(write_plan(tmp_path, moves))
    assert plan.destination("legacy.reader") == "core.legacy.reader"
    assert plan.destination("legacy.writer") == "interfaces.writer"


@pytest.mark.parametrize(("payload", "fragment"), [
    ({"schema": "dac-plan/0", "moves": {"a": "b"}}, "schema must be"),
    ({"schema": "dac-plan/1", "moves": {"a": "b"}, "keeps": []}, "unknown keys: keeps"),
    ({"schema": "dac-plan/1", "moves": {}}, "moves must be a non-empty"),
    ({"schema": "dac-plan/1", "moves": {"a": "a"}}, "moves to itself"),
    ({"schema": "dac-plan/1", "moves": {"a": {"new": "b", "who": "x"}}}, "must be a string"),
    ({"schema": "dac-plan/1", "moves": {"a": "b"}, "keep": ["a"]}, "both moved and kept"),
])
def test_bad_plan_files_are_refused_with_the_cause(tmp_path, payload, fragment):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError, match=fragment):
        read_plan(path)


def test_ranked_layer_objects_are_read_in_rank_order(tmp_path):
    layers = [{"rank": 1, "packages": ["kernels"]}, {"rank": 0, "packages": ["core"]}]
    plan = read_plan(write_plan(tmp_path, {"a": "core.a"}, layers=layers))
    assert plan.layers is not None
    assert plan.layers.layers == (("core",), ("kernels",))


def test_layers_that_match_nothing_in_the_target_tree_are_a_plan_error(make_repo, tmp_path,
                                                                        capsys):
    layers = [*TARGET_LAYERS, ["workflows"]]
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES, layers=layers)
    assert (code, report["projected"]) == (1, False)
    assert [e["kind"] for e in report["errors"]] == ["layers"]


def test_projection_creates_parent_packages_and_follows_every_edge():
    span = SourceSpan("src/r/a.py", 1, 0)
    graph = ReferenceGraph(
        {"r": ModuleFacts("r", "src/r/__init__.py", True, 1),
         "r.a": ModuleFacts("r.a", "src/r/a.py", False, 3),
         "r.b": ModuleFacts("r.b", "src/r/b.py", False, 4)},
        (Edge("r.a", "r.b", EdgeKind.EAGER, span),))
    renamed = {"r.a": "r.x.y.a", "r.b": "r.z.b"}
    projected = project_graph(graph, lambda name: renamed.get(name, name),
                              lambda name: name.replace(".", "/") + "/__init__.py", "r")
    assert sorted(projected.modules) == ["r", "r.x", "r.x.y", "r.x.y.a", "r.z", "r.z.b"]
    assert projected.modules["r.x"].is_package
    assert projected.modules["r.x"].lines == 0
    assert projected.modules["r.x.y.a"].path == "src/r/a.py"
    assert [(e.source, e.target, e.span) for e in projected.edges] == [
        ("r.x.y.a", "r.z.b", span)]
    with pytest.raises(ValueError, match="not injective"):
        project_graph(graph, lambda name: "r.same" if name != "r" else name,
                      lambda name: name, "r")


def test_a_cut_removes_its_imports_from_the_target_tree(make_repo, tmp_path, capsys):
    files = {**FLAT, "units.py": "def helper():\n    from pkg import report\n"}
    cut = [{"source": "units", "target": "report", "reason": "pass the report in"}]
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES, files=files, cuts=cut)
    assert (code, report["violations"], report["cut_imports"]) == (0, [], 1)


def test_a_cut_that_matches_no_import_is_a_plan_error(make_repo, tmp_path, capsys):
    cut = [{"source": "cli", "target": "units"}]  # cli imports report, never units
    code, report = run_plan(make_repo, tmp_path, capsys, GOOD_MOVES, cuts=cut)
    assert code == 1
    assert [e["kind"] for e in report["errors"]] == ["unknown-cut"]


def test_a_plan_of_cuts_only_answers_what_a_repair_would_buy(make_repo, tmp_path, capsys):
    # Today everything is one flat layer; fit -> geometry -> fit is a module cycle.
    files = {**FLAT, "geometry.py": "def f():\n    from pkg import fit\n"}
    project = make_repo(files, CURRENT_LAYERS)
    plan = tmp_path / "cuts.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1", "moves": {},
                                "cuts": [{"source": "geometry", "target": "fit"}]}),
                    encoding="utf-8")
    assert main(["check", "--project", str(project)]) == 1
    capsys.readouterr()
    assert main(["plan", "check", str(plan), "--project", str(project)]) == 0


def test_deleting_a_module_reports_whoever_still_imports_it(make_repo, tmp_path, capsys):
    # report imports fit; deleting fit leaves report with a dangling import (src/pkg/report.py:1).
    code, report = run_plan(make_repo, tmp_path, capsys,
                            {k: v for k, v in GOOD_MOVES.items() if k != "fit"},
                            deletes=["fit"])
    assert code == 1
    (dangling,) = [e for e in report["errors"] if e["kind"] == "dangling-reference"]
    assert dangling["subject"] == "report->fit"
    assert "src/pkg/report.py:1" in dangling["message"], dangling
    assert (report["deleted_modules"], report["flat_before"], report["flat_after"]) == (1, 5, 0)


def test_deleting_a_leaf_nobody_imports_is_clean(make_repo, tmp_path, capsys):
    code, report = run_plan(make_repo, tmp_path, capsys,
                            {k: v for k, v in GOOD_MOVES.items() if k != "cli"},
                            deletes=["cli"])
    assert (code, report["errors"], report["violations"]) == (0, [], [])

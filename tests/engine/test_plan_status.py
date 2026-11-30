"""`dac plan status`: every step of a plan judged against today's tree. The fixture is built so
that each state occurs once, and the expected state of each step follows from which files the
fixture writes."""

import json

from dac.interfaces.cli.main import main

LAYERS = [["core", "kernels", "analysis", "geometry", "fit", "legacy"]]
TODAY = {
    "core/__init__.py": "", "core/units.py": "",          # units moved already  -> done
    "geometry.py": "",                                    # not moved yet        -> pending
    "fit.py": "", "analysis/__init__.py": "",
    "analysis/fit.py": "",                                # both paths exist     -> duplicated
    "kernels/__init__.py": "",
    "legacy.py": "from pkg import geometry\n",            # still imports geometry
}
PLAN = {
    "schema": "dac-plan/1",
    "moves": {"units": {"new": "core.units", "owner": "A"},
              "geometry": {"new": "kernels.geometry", "owner": "A"},
              "fit": {"new": "analysis.fit", "owner": "B"},
              "report": {"new": "interfaces.report", "owner": "B"}},  # nowhere -> lost
    "deletes": ["obsolete"],                                          # absent -> done
    "cuts": [{"source": "legacy", "target": "geometry"}],             # still there -> pending
}


def run_status(make_repo, tmp_path, capsys, *extra):
    project = make_repo(TODAY, LAYERS)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(PLAN), encoding="utf-8")
    code = main(["plan", "status", str(plan), "--project", str(project), "--json", *extra])
    return code, json.loads(capsys.readouterr().out)


def test_each_step_gets_the_state_the_tree_implies(make_repo, tmp_path, capsys):
    code, status = run_status(make_repo, tmp_path, capsys)
    states = {(step["kind"], step["subject"]): step["state"] for step in status["steps"]}
    assert states == {("move", "units"): "done", ("move", "geometry"): "pending",
                      ("move", "fit"): "duplicated", ("move", "report"): "lost",
                      ("delete", "obsolete"): "done", ("cut", "legacy"): "pending"}
    assert status["by_owner"]["A"] == {"done": 1, "pending": 1}
    assert status["by_owner"]["B"] == {"duplicated": 1, "lost": 1}
    assert code == 1  # a lost step is an error in the plan itself
    assert status["complete"] is False


def test_require_done_turns_pending_work_into_a_failure(make_repo, tmp_path, capsys):
    done_plan = {"schema": "dac-plan/1", "moves": {"units": "core.units"}}
    project = make_repo(TODAY, LAYERS)
    plan = tmp_path / "done.json"
    plan.write_text(json.dumps(done_plan), encoding="utf-8")
    assert main(["plan", "status", str(plan), "--project", str(project), "--require-done"]) == 0
    pending_plan = {"schema": "dac-plan/1", "moves": {"geometry": "kernels.geometry"}}
    plan.write_text(json.dumps(pending_plan), encoding="utf-8")
    assert main(["plan", "status", str(plan), "--project", str(project)]) == 0
    assert main(["plan", "status", str(plan), "--project", str(project), "--require-done"]) == 1
    capsys.readouterr()


def test_a_module_that_became_its_own_package_is_done(make_repo, tmp_path, capsys):
    # ground.py became ground/adapter.py next to new siblings: the old name is now the package.
    project = make_repo({"ground/__init__.py": "", "ground/adapter.py": "",
                         "ground/manifest.py": ""}, [["ground"]])
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": "dac-plan/1",
                                "moves": {"ground": "ground.adapter"}}), encoding="utf-8")
    assert main(["plan", "status", str(plan), "--project", str(project), "--json"]) == 0
    (step,) = json.loads(capsys.readouterr().out)["steps"]
    assert step["state"] == "done", step

"""`dac plan compare`: two plans, one scan, a difference table.

The fixture has a clean three-step plan A. Plan B sends `units` to the top layer, so
`analysis.fit -> interfaces.units` is the one upward import B has and A does not. Plan C is A
plus a cut of `cli -> fit` today, so it removes one import without changing the verdict.
"""

import json

from dac.adapters.store.config_file import load_policy
from dac.adapters.store.plan_file import read_plan
from dac.api import plan_compare
from dac.engine.plan.compare import compare_plans
from dac.engine.scan import scan
from dac.interfaces.cli.main import main

FILES = {"base.py": "", "units.py": "", "view.py": "",
         "fit.py": "from pkg import units\n", "cli.py": "from pkg import fit\n"}
CURRENT = [["base", "units", "view", "fit", "cli"]]
TARGET = [["core"], ["analysis"], ["ui"], ["interfaces"]]
A = {"base": {"new": "core.base"}, "units": {"new": "core.units"},
     "view": {"new": "ui.view"}, "fit": {"new": "analysis.fit"},
     "cli": {"new": "interfaces.cli"}}
B = {**A, "units": {"new": "ui.units"}}
CUT = [{"source": "cli", "target": "fit"}]


def write(tmp_path, name, moves, cuts=()):
    path = tmp_path / name
    path.write_text(json.dumps({"schema": "dac-plan/1", "layers": TARGET, "moves": moves,
                                "cuts": list(cuts)}), encoding="utf-8")
    return path


def test_b_has_the_upward_import_a_lacks(make_repo, tmp_path):
    project = make_repo(FILES, CURRENT)
    policy = load_policy(project)
    comparison = compare_plans(scan(project, policy), policy,
                               read_plan(write(tmp_path, "a.json", A)),
                               read_plan(write(tmp_path, "b.json", B)))
    metrics = {metric.name: (metric.a, metric.b, metric.delta) for metric in comparison.metrics}
    assert metrics["moves"] == (5, 5, 0)
    assert metrics["moved modules"] == (5, 5, 0)
    assert metrics["violations"] == (0, 1, 1)
    assert metrics["upward"] == (0, 1, 1)
    assert metrics["flat modules after"] == (0, 0, 0)
    assert metrics["projected"] == (1, 1, 0)
    assert comparison.only_a == ()
    assert comparison.only_b == ("upward:analysis.fit->ui.units",)


def test_a_cut_changes_its_count_without_changing_the_verdict(make_repo, tmp_path):
    project = make_repo(FILES, CURRENT)
    policy = load_policy(project)
    comparison = compare_plans(scan(project, policy), policy,
                               read_plan(write(tmp_path, "a.json", A)),
                               read_plan(write(tmp_path, "c.json", A, CUT)))
    metrics = {metric.name: (metric.a, metric.b, metric.delta) for metric in comparison.metrics}
    assert metrics["imports removed by cuts"] == (0, 1, 1)
    assert metrics["violations"] == (0, 0, 0)
    assert (comparison.only_a, comparison.only_b) == ((), ())


def test_cli_json_and_api_agree(make_repo, tmp_path, capsys):
    project = make_repo(FILES, CURRENT)
    a, b = write(tmp_path, "a.json", A), write(tmp_path, "b.json", B)
    assert main(["plan", "compare", str(a), str(b), "--project", str(project), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "dac-plan-compare/1"
    assert payload["only_b"] == ["upward:analysis.fit->ui.units"]
    delta = {metric["name"]: metric["delta"] for metric in payload["metrics"]}
    assert delta["violations"] == 1
    api = plan_compare(a, b, project)
    assert [(m.name, m.delta) for m in api.metrics if m.name == "violations"] == [("violations", 1)]

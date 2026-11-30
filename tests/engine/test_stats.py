"""Architecture metrics: what each graph scope sees, cycles, propagation cost, oversized modules."""

from dac.adapters.store.config_file import load_policy
from dac.engine.scan import scan
from dac.engine.stats import compute_stats

LAYERS = [["core"], ["cli"]]


def stats_of(project):
    policy = load_policy(project)
    return compute_stats(scan(project, policy), policy)


def test_scopes_see_eager_lazy_and_initialiser_edges(make_repo):
    files = {"core/__init__.py": "", "core/a.py": "", "cli/__init__.py": "",
             "cli/b.py": "from pkg.core import a\ndef f():\n    from pkg.core import a\n"}
    stats = stats_of(make_repo(files, LAYERS))
    edges = {scope.scope: scope.edges for scope in stats.scopes}
    # eager: cli.b -> core.a ; +init adds cli.b -> core (initialiser on the way)
    assert edges == {"eager": 1, "eager+init": 2, "runtime+init": 2}
    assert stats.edges_by_kind == {"eager": 1, "lazy": 1}
    assert stats.unregistered == 0


def test_cycles_and_propagation_cost(make_repo):
    files = {"core/__init__.py": "", "core/a.py": "from pkg.cli import b\n",
             "cli/__init__.py": "", "cli/b.py": "from pkg.core import a\n"}
    (eager, *_rest) = stats_of(make_repo(files, LAYERS)).scopes
    assert eager.module_cycles == (("cli.b", "core.a"),)
    assert eager.package_cycles == (("cli", "core"),)
    # 5 modules (pkg, core, core.a, cli, cli.b); only core.a <-> cli.b reach each other.
    assert eager.propagation_cost == 2 / 25


def test_oversized_modules_are_listed(make_repo):
    files = {"core/__init__.py": "", "core/big.py": "x = 1\n" * 450, "cli/__init__.py": ""}
    assert stats_of(make_repo(files, LAYERS)).oversized == (("core.big", 450),)


def test_package_coupling_uses_the_runtime_package_graph(make_repo):
    # cli -> core eagerly, core -> util lazily, util -> nothing; app -> cli, app -> core.
    files = {"core/__init__.py": "", "core/a.py": "def f():\n    from pkg.util import u\n",
             "util/__init__.py": "", "util/u.py": "",
             "cli/__init__.py": "", "cli/b.py": "from pkg.core import a\n",
             "app/__init__.py": "", "app/m.py": "from pkg.cli import b\nfrom pkg.core import a\n"}
    project = make_repo(files, [["util", "core", "cli", "app"]])
    policy = load_policy(project)
    stats = compute_stats(scan(project, policy), policy)
    by_name = {c.package: (c.afferent, c.efferent) for c in stats.coupling}
    assert by_name == {"pkg": (0, 0), "util": (1, 0), "core": (2, 1), "cli": (1, 1),
                       "app": (0, 2)}, by_name
    # I: util 0, core 1/3, cli 1/2, app 1. Every edge points to a more stable package.
    assert stats.unstable_dependencies == ()
    # util depends on nothing; core -> util; cli -> core; app -> cli and core.
    assert stats.levels == (("app", 3), ("cli", 2), ("core", 1), ("pkg", 0), ("util", 0))
    # Package dependsOn: util 1, core 2, cli 3, app 4, pkg 1 -> CCD 11 over 5 packages.
    assert stats.lakos is not None
    assert stats.lakos.cumulative == 11
    assert stats.lakos.average == 11 / 5

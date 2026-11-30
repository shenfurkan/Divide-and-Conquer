"""`build_map`: packages, subtree sizes, crossing dependencies, layers, cycles and the flow."""

import pytest

from dac.adapters.store.config_file import load_flow, load_policy
from dac.core.errors import ConfigError
from dac.core.model.flow import FlowStep
from dac.engine.map import build_map
from dac.engine.scan import scan

FILES = {
    "core/__init__.py": '"""Core types."""\n',
    "core/ids.py": '"""Identifiers."""\n\ndef make():\n    """Make one."""\n',
    "core/deep/__init__.py": "",
    "core/deep/x.py": "from pkg.core import ids\n",
    "app/__init__.py": '"""Application."""\n',
    "app/run.py": ('"""Runs things."""\nfrom pkg.core import ids\nfrom pkg import flat\n\n'
                   "class Runner:\n    def go(self):\n        pass\n\n"
                   "def _private():\n    pass\n"),
    "flat.py": "from pkg.app import run\n",
}
LAYERS = [["core"], ["app"]]


def model(make_repo, flow=()):
    project = make_repo(FILES, LAYERS)
    policy = load_policy(project)
    return build_map(project, policy, flow), scan(project, policy)


def test_every_module_appears_once_with_its_nearest_package(make_repo):
    result, graph = model(make_repo)
    assert sorted(module.name for module in result.modules) == sorted(graph.modules)
    owner = {module.name: module.package for module in result.modules}
    assert owner["pkg.core.deep.x"] == "pkg.core.deep"
    assert owner["pkg.core.deep"] == "pkg.core.deep"
    assert owner["pkg.flat"] == "pkg"


def test_package_lines_sum_their_subtree(make_repo):
    result, graph = model(make_repo)
    packages = {package.name: package for package in result.packages}
    for name in ("pkg", "pkg.core", "pkg.core.deep", "pkg.app"):
        expected = sum(facts.lines for module, facts in graph.modules.items()
                       if module == name or module.startswith(name + "."))
        assert packages[name].lines == expected, name
    assert packages["pkg"].lines == sum(facts.lines for facts in graph.modules.values())


def test_dependencies_cross_the_subtree_boundary_only(make_repo):
    result, _ = model(make_repo)
    packages = {package.name: package for package in result.packages}
    # Hand count: app.run imports core.ids and pkg.flat; core.deep.x imports core.ids (inside
    # pkg.core, so not a dependency of pkg.core); flat imports app.run.
    assert packages["pkg.app"].depends_on == ("pkg", "pkg.core")
    assert packages["pkg.app"].used_by == ("pkg",)
    assert packages["pkg.core"].depends_on == ()
    assert packages["pkg.core"].used_by == ("pkg.app",)
    assert packages["pkg.core.deep"].depends_on == ("pkg.core",)
    assert packages["pkg"].depends_on == packages["pkg"].used_by == ()
    assert packages["pkg.core"].children == ("pkg.core.deep",)
    assert packages["pkg.core"].modules == ("pkg.core.ids",)


def test_tops_sit_in_their_layers_and_the_flat_root_is_unlayered(make_repo):
    result, _ = model(make_repo)
    assert result.layers == (("pkg.core",), ("pkg.app",))
    assert result.unlayered == ("pkg",)
    assert result.top_edges == (("pkg", "pkg.app"), ("pkg.app", "pkg"), ("pkg.app", "pkg.core"))
    assert result.top_cycles == (("pkg", "pkg.app"),)


def test_public_symbols_only_and_docstrings_kept(make_repo):
    result, _ = model(make_repo)
    modules = {module.name: module for module in result.modules}
    assert [symbol.name for symbol in modules["pkg.app.run"].symbols] == ["Runner"]
    assert modules["pkg.core.ids"].summary == "Identifiers."
    assert modules["pkg.flat"].summary == ""


def test_flow_resolves_functions_and_methods(make_repo):
    flow = (FlowStep("make", "pkg.core.ids:make", "a"), FlowStep("go", "pkg.app.run:Runner.go"))
    result, _ = model(make_repo, flow)
    assert [(step.name, step.module, step.package, step.summary) for step in result.flow] == [
        ("make", "pkg.core.ids", "pkg.core", "Make one."), ("go", "pkg.app.run", "pkg.app", "")]


@pytest.mark.parametrize("target", ["pkg.core.ids:missing", "pkg.nowhere:make",
                                    "pkg.app.run:Runner.stop", "pkg.core.ids:make.inner"])
def test_an_unresolved_flow_target_is_a_configuration_error_naming_it(make_repo, target):
    with pytest.raises(ConfigError, match=target.replace(".", r"\.")):
        model(make_repo, (FlowStep("ok", "pkg.core.ids:make"), FlowStep("bad", target)))


def test_flow_configuration_is_validated_where_it_is_read(make_repo):
    project = make_repo(FILES, LAYERS, extra=(
        '[tool.dac.map]\nflow = [{ name = "make", target = "pkg.core.ids:make", '
        'group = "g" }]\n'))
    assert load_flow(project) == (FlowStep("make", "pkg.core.ids:make", "g"),)
    assert load_policy(project).root_package == "pkg"
    for extra, message in [
        ('[tool.dac.map]\nflow = [{ name = "x", target = "no-colon" }]\n', "module:function"),
        ('[tool.dac.map]\nflow = [{ name = "x", target = "a:b", extra = 1 }]\n',
         "unknown keys: extra"),
        ('[tool.dac.map]\nflow = "x"\n', "list of tables"),
        ('[tool.dac.map]\nnodes = []\n', "unknown keys: nodes"),
    ]:
        broken = make_repo(FILES, LAYERS, extra=extra, project=project.parent / "broken")
        with pytest.raises(ConfigError, match=message):
            load_flow(broken)

"""dac must pass its own architecture check, and the check must not be vacuous."""

from pathlib import Path

from dac.adapters.store.config_file import load_policy
from dac.engine.check import run_check
from dac.engine.scan import scan

REPOSITORY = Path(__file__).resolve().parents[2]


def test_dac_obeys_its_own_layers():
    policy = load_policy(REPOSITORY)
    graph = scan(REPOSITORY, policy)
    # Guard against a scanner that sees nothing: dac's own modules import each other a lot.
    assert len(graph.edges) >= 30, f"only {len(graph.edges)} edges scanned"
    assert len(graph.modules) >= 40, f"only {len(graph.modules)} modules found"
    violations = run_check(graph, policy)
    assert violations == (), "\n".join(violation.message for violation in violations)

"""Name kernels: family-prefix proposals, name rules, path collisions."""

from dac.kernels.naming.collisions import find_collisions
from dac.kernels.naming.prefixes import propose_families
from dac.kernels.naming.rules import Severity, check_name

FLAT = ["transit_fit", "transit_fit_mcmc_worker", "transit_fit_mcmc_cpu",
        "transit_fit_dynesty_runner", "transit_fit_dynesty_prior", "transit_morphology",
        "search", "search_admission", "search_artifact", "search_bls_grid", "search_bls_jax",
        "lightcurve"]


def paths(proposals):
    return {name: (proposal.path, proposal.head) for name, proposal in proposals.items()}


def test_families_follow_branching_prefixes_and_keep_multiword_names():
    found = paths(propose_families(FLAT))
    assert found["transit_fit_mcmc_worker"] == ("transit_fit.mcmc.worker", False)
    assert found["transit_fit_dynesty_prior"] == ("transit_fit.dynesty.prior", False)
    # one large branch and a single loose member: merged, not split into transit/fit
    assert found["transit_morphology"] == ("transit_morphology", False)
    # a family with enough loose members of its own becomes a package
    assert found["search_admission"] == ("search.admission", False)
    assert found["search_bls_grid"] == ("search.bls.grid", False)
    # the family head needs a role name
    assert found["search"] == ("search.search", True)
    assert found["transit_fit"] == ("transit_fit.transit_fit", True)
    assert found["lightcurve"] == ("lightcurve", False)


def test_min_size_raises_the_bar_for_a_package():
    found = paths(propose_families(FLAT, min_size=3))
    assert found["transit_fit_mcmc_worker"] == ("transit_fit.mcmc_worker", False)


def test_rules_flag_what_a_name_must_not_be():
    reasons = {p.reason.split(":")[0] for p in check_name("utils")}
    assert "generic name" in reasons
    assert {p.severity for p in check_name("class")} == {Severity.INVALID}
    assert any("standard-library" in p.reason for p in check_name("io"))
    assert any("numbered" in p.reason for p in check_name("part2"))
    assert any("repeats its package" in p.reason for p in check_name("search_bls", "search"))
    assert any("installed package" in p.reason for p in check_name("numpy",
                                                                    third_party={"numpy"}))
    assert check_name("localization") == []


def test_collisions_are_found():
    problems = find_collisions({"a_x": "a.x", "a__x": "a.x", "b": "c.d"}, staying=["c"])
    assert "a.x would receive a__x, a_x" in problems
    assert "c would be both a module and the package of c.d" in problems

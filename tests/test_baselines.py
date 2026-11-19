"""Cross-validation of the four paradigms against brute force and against each other.

CP-SAT, MIP/CBC and the local search are independent models of the same problem: if any of
them disagreed with the SAT encoding (or with the exhaustive search) on the small graphs,
at least one of the models would be wrong. These tests therefore compare k* rather than
just checking that each solver returns a valid labeling.
"""
import math

import pytest

from src.baselines import MIP_MAX_N, solve_cpsat, solve_local_search, solve_mip
from src.benchmark import instances
from src.compare import FIELDS, agreement, load_rows, run_sat, run
from src.cyclic import brute_force_min, cyclic_bandwidth, is_labeling
from src.graph import (caterpillar, complete_graph, cycle_graph, hypercube, kary_tree, mesh2d,
                       path_graph, random_graph)

# n <= 9 so brute force is available for every one of them
SMALL = [("path_7", path_graph(7)), ("cycle_8", cycle_graph(8)), ("complete_7", complete_graph(7)),
         ("mesh2d_2x3", mesh2d(2, 3)), ("hypercube_3", hypercube(3)), ("kary_2_3", kary_tree(2, 3)),
         ("caterpillar_3_2", caterpillar(3, 2)), ("random_9_14", random_graph(9, 14, seed=5))]


def _run(paradigm, graph, limit=20.0):
    if paradigm == "sat":
        r = run_sat(graph, limit, 1)
        return r["k"], r["status"], r["labeling"]
    fn = {"cpsat": solve_cpsat, "mip": solve_mip, "local_search": solve_local_search}[paradigm]
    r = fn(graph, limit, 1)
    return r.k, r.status, r.labeling


@pytest.mark.parametrize("name,graph", SMALL, ids=[n for n, _ in SMALL])
def test_every_paradigm_matches_brute_force(name, graph):
    want = brute_force_min(graph)
    for paradigm in ("sat", "cpsat", "mip", "local_search"):
        k, status, lab = _run(paradigm, graph)
        assert k == want, (name, paradigm, k, want)
        assert status in ("OPTIMAL", "FEASIBLE"), (name, paradigm, status)
        assert is_labeling(graph, lab), (name, paradigm)
        assert cyclic_bandwidth(graph, lab) == want, (name, paradigm)


def test_paradigms_are_exact_on_a_disconnected_ish_graph():
    """Several components: the greedy/heuristic path and the models must still agree."""
    graph = random_graph(8, 6, seed=11)      # sparse, likely several components
    want = brute_force_min(graph)
    got = {p: _run(p, graph)[0] for p in ("sat", "cpsat", "mip", "local_search")}
    assert set(got.values()) == {want}


def test_cpsat_reports_feasible_when_stopped_early():
    """A tiny limit may cut CP-SAT before it proves optimality; whatever it keeps must be a
    valid labeling with k equal to its cyclic bandwidth."""
    graph = mesh2d(4, 4)
    r = solve_cpsat(graph, limit=0.001, seed=0)
    assert r.status in ("OPTIMAL", "FEASIBLE", "TIMEOUT")
    if r.labeling is not None:
        assert is_labeling(graph, r.labeling)
        assert cyclic_bandwidth(graph, r.labeling) == r.k
        assert r.valid


def test_mip_skips_graphs_above_its_size_limit():
    graph = mesh2d(MIP_MAX_N, MIP_MAX_N)     # n = MAX_N ** 2 > MAX_N
    r = solve_mip(graph, limit=1.0, seed=0)
    assert r.status == "SKIPPED" and r.k is None
    assert f"MAX_N={MIP_MAX_N}" in r.extra["reason"]


def test_local_search_returns_upper_bound_within_the_limit():
    graph = mesh2d(4, 4)
    limit = 0.5
    r = solve_local_search(graph, limit=limit, seed=3)
    assert r.status in ("OPTIMAL", "FEASIBLE")
    assert r.t_total <= limit + 0.5
    assert r.t_best is not None and 0 <= r.t_best <= r.t_total
    assert is_labeling(graph, r.labeling) and cyclic_bandwidth(graph, r.labeling) == r.k
    # same seed, same answer: the search is deterministic
    again = solve_local_search(graph, limit=limit, seed=3)
    assert again.k == r.k


def test_compare_schema_and_agreement(tmp_path):
    out = tmp_path / "results"
    run(str(out), limit=3.0, reps=1, graphs="quick", paradigms=("sat", "cpsat", "mip",
                                                               "local_search"))
    rows = load_rows(str(out / "compare.csv"))
    assert rows and set(rows[0]) == set(FIELDS)
    # the quick subset is the 8 smallest instances, four paradigms, one repeat
    assert len(rows) == 8 * 4
    names = {name for name, _, _ in instances()[:8]}
    assert {r["graph"] for r in rows} == names
    for r in rows:
        assert r["status"] != "ERROR", r
        if r["k"]:
            assert r["valid"] == "True", r
    audit = agreement(rows)
    assert audit["problems"] == []
    assert audit["graphs_compared"] >= 6

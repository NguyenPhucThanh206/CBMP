"""CP-SAT / Gurobi models must reach the brute-force optimum on small graphs.
Skipped automatically when ortools / gurobipy (or a working Gurobi licence) are missing."""
import itertools
import random

import pytest

from src.cyclic import cyc_dist
from src.graph import Graph


def brute_opt(g):
    n = g.n
    return min(max(cyc_dist(p[u], p[v], n) for u, v in g.edges)
               for p in itertools.permutations(range(1, n + 1)))


def small_graphs():
    rng = random.Random(0)
    out = [Graph.from_edges(6, [(i, (i + 1) % 6) for i in range(6)]),
           Graph.from_edges(7, [(0, i) for i in range(1, 7)])]          # star: optimum 3
    for n, m in [(6, 8), (7, 10), (7, 12)]:
        pairs = list(itertools.combinations(range(n), 2))
        out.append(Graph.from_edges(n, rng.sample(pairs, m)))
    return out


def test_cpsat_matches_brute_force():
    pytest.importorskip("ortools")
    from src.cp_models import solve_cpsat
    for g in small_graphs():
        for sym in (True, False):
            r = solve_cpsat(g, limit=60, sym=sym)
            assert r["status"] == "OPTIMAL"
            assert r["k"] == brute_opt(g)


@pytest.mark.parametrize("form", ["bigm", "window"])
def test_gurobi_matches_brute_force(form):
    pytest.importorskip("gurobipy")
    from src.cp_models import solve_gurobi
    g = small_graphs()[0]
    r = solve_gurobi(g, form, limit=60)
    if r["status"] in ("ERROR", "LICENSE_LIMIT"):
        pytest.skip(f"Gurobi not usable here: {r.get('error')}")
    for g in small_graphs():
        r = solve_gurobi(g, form, limit=60)
        assert r["status"] == "OPTIMAL" and r["k"] == brute_opt(g)


def test_bigm_logic():
    """Pure-Python check of the big-M system (no solver): for every n, k and difference d
    = f_u - f_v, some choice of (s0, s1, s2) satisfies all four constraints iff d_n <= k."""
    for n in range(3, 16):
        M = 2 * n
        for k in range(1, n // 2 + 1):
            for fu, fv in itertools.permutations(range(n), 2):
                d = fu - fv
                ok = False
                for s in range(3):
                    s0, s1, s2 = (int(s == j) for j in range(3))
                    if (d <= k + M * (1 - s0) and d >= -k - M * (1 - s0)
                            and d >= n - k - M * (1 - s1) and d <= -(n - k) + M * (1 - s2)):
                        ok = True
                assert ok == (cyc_dist(fu, fv, n) <= k), (n, k, d)

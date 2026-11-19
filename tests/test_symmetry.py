"""Symmetry breaking (fix1, fix1+reflect) and the top-down incremental minimizer.

The symmetry tests compare solution *orbits*, not raw solution sets: fixing a vertex to
label 1 keeps one representative per rotation orbit, so after canonicalizing both sides
(over rotations, plus reflections for fix1+reflect) the sets must agree with brute force.
"""
import itertools
import random

import pytest

from src.cyclic import brute_force_min, cyc_dist, cyclic_bandwidth
from src.encodings import ENCODERS
from src.graph import Graph, random_graph
from src.solve import minimize, minimize_incremental, solve_decision

from test_encodings import CONFIGS, decode_lits_fn, labelings_within, projected_models


def rotate(perm, c):
    n = len(perm)
    return tuple((p - 1 + c) % n + 1 for p in perm)


def mirror(perm, n=None):
    """The reflection a -> ((n + 1 - a) mod n) + 1, which fixes label 1."""
    n = len(perm) if n is None else n
    return tuple((n + 1 - p) % n + 1 for p in perm)


def canonical(perm, reflections=False):
    """Lexicographically smallest image of `perm` under the rotation group, or under the
    dihedral group when `reflections` is set."""
    images = [rotate(perm, c) for c in range(len(perm))]
    if reflections:
        images += [rotate(mirror(perm), c) for c in range(len(perm))]
    return min(images)


def canonical_models(enc, reflections):
    return {canonical(tuple(lab[v] for v in range(enc.n)), reflections)
            for lab in projected_models(enc)}


def test_mirror_fixes_label_1_and_is_an_isometry():
    n = 9
    assert mirror(tuple(range(1, n + 1)))[0] == 1
    assert sorted(mirror(tuple(range(1, n + 1)))) == list(range(1, n + 1))
    for a, b in itertools.permutations(range(1, n + 1), 2):
        assert cyc_dist(mirror((a,), n)[0], mirror((b,), n)[0], n) == cyc_dist(a, b, n)


@pytest.mark.parametrize("symmetry,reflections", [("fix1", False), ("fix1+reflect", True)])
@pytest.mark.parametrize("n", [3, 4, 5])
def test_symmetry_keeps_one_representative_per_orbit(n, symmetry, reflections):
    """Every graph on n <= 5 vertices, every k: the canonical solution set of the broken
    CNF equals the canonical set of all labelings with CB <= k."""
    pairs = list(itertools.combinations(range(n), 2))
    for mask in range(1 << len(pairs)):
        g = Graph.from_edges(n, [p for i, p in enumerate(pairs) if mask >> i & 1])
        for k in range(0, n // 2 + 1):
            want = {canonical(p, reflections) for p in labelings_within(g, k)}
            for name in ("pairwise", "order"):
                enc = decode_lits_fn(ENCODERS[name](g, k, symmetry=symmetry))
                assert canonical_models(enc, reflections) == want, (name, symmetry, g.edges, k)


def test_fix1_puts_a_maximum_degree_vertex_at_label_1():
    g = Graph.from_edges(6, [(0, 1), (0, 2), (0, 3), (1, 2), (4, 5)])  # vertex 0 has degree 3
    for name in ("pairwise", "order"):
        res = solve_decision(g, 2, name, symmetry="fix1")
        assert res.status == "SAT" and res.valid and res.labeling[0] == 1


def test_default_symmetry_adds_nothing():
    g = random_graph(9, 14, seed=2)
    for name in ("pairwise", "order"):
        base = ENCODERS[name](g, 2).n_clauses
        assert ENCODERS[name](g, 2, symmetry="none").n_clauses == base
        assert ENCODERS[name](g, 2, symmetry="fix1").n_clauses == base + 1
        # one clause for f(v0) = 1, plus at most one reflection clause
        assert ENCODERS[name](g, 2, symmetry="fix1+reflect").n_clauses in (base + 1, base + 2)


def test_unknown_symmetry_mode_is_rejected():
    g = random_graph(6, 7, seed=1)
    for name in ("pairwise", "order"):
        with pytest.raises(ValueError):
            ENCODERS[name](g, 2, symmetry="fix0")


@pytest.mark.parametrize("n", [5, 6, 7, 8])
def test_incremental_matches_iterative_for_every_config(n):
    rng = random.Random(200 + n)
    for t in range(3):
        g = random_graph(n, rng.randint(n - 1, 2 * n), seed=t)
        best = brute_force_min(g)
        for name, opt in CONFIGS:
            k_ref, lab_ref, _ = minimize(g, name, **opt)
            assert k_ref == best, (name, opt, g.edges)
            for symmetry in ("none", "fix1"):
                inc = minimize_incremental(g, name, "cadical195", symmetry, **opt)
                assert inc.k == k_ref, (name, opt, symmetry, g.edges)
                assert inc.valid and cyclic_bandwidth(g, inc.labeling) == k_ref
                # the descent tests n//2, n//2 - 1, ... and stops right after the first UNSAT
                tested = list(range(n // 2, inc.k - 1, -1))
                if inc.k > 0:
                    tested.append(inc.k - 1)
                assert [s["k"] for s in inc.steps] == tested
                assert inc.steps[-1]["status"] == ("SAT" if inc.k == 0 else "UNSAT")
                assert all(s["status"] == "SAT" for s in inc.steps[:-1])
                assert inc.t_encode >= 0 and inc.t_solve >= 0
                assert inc.stats["decisions"] >= 0 and inc.stats["conflicts"] >= 0


def test_incremental_reports_encode_and_solve_time_separately():
    g = random_graph(12, 24, seed=4)
    inc = minimize_incremental(g, "pairwise", "cadical195", "fix1")
    assert inc.t_encode > 0 and inc.t_solve > 0
    assert inc.t_total == pytest.approx(inc.t_encode + inc.t_solve)
    # one step per k from n//2 down to k*, plus the UNSAT step at k* - 1
    assert len(inc.steps) == g.n // 2 - inc.k + (2 if inc.k > 0 else 1)

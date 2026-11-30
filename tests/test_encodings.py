import itertools
import random
from math import comb

import pytest
from pysat.solvers import Solver

from src.cyclic import brute_force_min, cyc_dist, cyclic_bandwidth
from src.encodings import ENCODERS
from src.encodings.order import encode_order
from src.encodings.pairwise import encode_pairwise
from src.graph import Graph, complete_graph, cycle_graph, mesh2d, path_graph, random_graph
from src.solve import lower_bound, minimize, solve_decision

CONFIGS = [
    ("pairwise", {}),
    ("pairwise", {"amo": "seqcounter"}),
    ("pairwise", {"amo": "bitwise"}),
    ("pairwise", {"amo": "ladder"}),
    ("pairwise", {"amo": "commander"}),
    ("pairwise", {"amo": "product"}),
    ("pairwise", {"alo": "binary"}),
    ("pairwise", {"alo": "product"}),
    ("pairwise", {"amo": "commander", "alo": "binary"}),
    ("order", {}),
    ("order", {"edges": "pairs"}),
    ("order", {"card": "totalizer"}),
    ("order", {"card": "sortnetwrk"}),
]


def labelings_within(graph, k):
    n = graph.n
    out = set()
    for perm in itertools.permutations(range(1, n + 1)):
        if all(cyc_dist(perm[u], perm[v], n) <= k for u, v in graph.edges):
            out.add(perm)
    return out


def projected_models(enc):
    """All labelings that extend to a model of the CNF, found by enumeration with blocking."""
    found = set()
    with Solver(name="cadical195", bootstrap_with=enc.clauses) as s:
        while s.solve():
            lab = enc.decode(s.get_model())
            key = tuple(lab[v] for v in range(enc.n))
            assert key not in found
            found.add(key)
            # block this labeling: exclude every model that decodes to it
            s.add_clause([-l for l in enc.decode_lits(lab)])
    return found


def decode_lits_fn(enc):
    n = enc.n
    if enc.name == "pairwise":
        enc.decode_lits = lambda lab: [v * n + lab[v] for v in range(n)]
    else:
        # a labeling is fixed by the y variables (y[v,i] true iff i >= label); y is fully
        # determined by the label, so blocking all of them removes exactly that labeling
        enc.decode_lits = lambda lab: [(v * (n - 1) + i) if i >= lab[v] else -(v * (n - 1) + i)
                                       for v in range(n) for i in range(1, n)]
    return enc


def test_solution_sets_equal_brute_force_all_graphs_n4():
    n = 4
    pairs = list(itertools.combinations(range(n), 2))
    for mask in range(1 << len(pairs)):
        g = Graph.from_edges(n, [p for i, p in enumerate(pairs) if mask >> i & 1])
        for k in range(0, n // 2 + 1):
            want = labelings_within(g, k)
            for name, opt in CONFIGS:
                enc = decode_lits_fn(ENCODERS[name](g, k, **opt))
                assert projected_models(enc) == want, (name, opt, g.edges, k)


@pytest.mark.parametrize("n", [5, 6])
def test_solution_sets_equal_brute_force_random(n):
    rng = random.Random(n)
    for t in range(6):
        g = random_graph(n, rng.randint(n - 1, n + 4), seed=t)
        for k in range(1, n // 2 + 1):
            want = labelings_within(g, k)
            for name, opt in CONFIGS[:1] + CONFIGS[4:6]:
                enc = decode_lits_fn(ENCODERS[name](g, k, **opt))
                assert projected_models(enc) == want, (name, opt, g.edges, k)


@pytest.mark.parametrize("n", [5, 6, 7, 8])
def test_sat_unsat_matches_brute_force_minimum(n):
    rng = random.Random(100 + n)
    for t in range(8):
        g = random_graph(n, rng.randint(n - 1, 2 * n), seed=t)
        best = brute_force_min(g)
        for k in range(0, n // 2 + 1):
            for name, opt in CONFIGS:
                res = solve_decision(g, k, name, **opt)
                assert (res.status == "SAT") == (best <= k), (name, opt, g.edges, k)
                if res.status == "SAT":
                    assert res.valid and cyclic_bandwidth(g, res.labeling) <= k


def test_encodings_agree_on_larger_graphs():
    rng = random.Random(7)
    graphs = [random_graph(n, rng.randint(n, 2 * n), seed=n) for n in (9, 10, 11, 12, 13)]
    graphs += [mesh2d(3, 4), mesh2d(4, 4), cycle_graph(13), path_graph(14), complete_graph(9)]
    for g in graphs:
        for k in range(1, g.n // 2 + 1):
            a = solve_decision(g, k, "pairwise")
            b = solve_decision(g, k, "order")
            c = solve_decision(g, k, "order", edges="pairs")
            assert a.status == b.status == c.status, (g.n, g.m, k)
            for r in (a, b, c):
                assert r.status == "UNSAT" or r.valid


def test_minimize_equals_brute_force():
    rng = random.Random(5)
    for n in (5, 6, 7, 8):
        for t in range(5):
            g = random_graph(n, rng.randint(n - 1, 2 * n), seed=t)
            for name in ("pairwise", "order"):
                k, lab, hist = minimize(g, name)
                assert k == brute_force_min(g)
                assert hist[-1].status == "SAT" and all(h.status == "UNSAT" for h in hist[:-1])
                assert cyclic_bandwidth(g, lab) <= k


def test_lower_bound_is_valid():
    rng = random.Random(11)
    for n in (5, 6, 7, 8):
        for t in range(10):
            g = random_graph(n, rng.randint(1, 2 * n), seed=t)
            assert lower_bound(g) <= brute_force_min(g)


@pytest.mark.parametrize("n,m,k", [(6, 5, 1), (8, 9, 2), (9, 12, 3), (10, 15, 2), (11, 8, 4)])
def test_pairwise_clause_and_variable_counts(n, m, k):
    g = random_graph(n, m, seed=n)
    enc = encode_pairwise(g, k)
    far_per_label = max(0, n - (2 * k + 1))
    expected = 2 * n + 2 * n * comb(n, 2) + g.m * n * far_per_label
    assert enc.n_vars == n * n
    assert enc.n_clauses == expected


def test_order_variable_counts():
    g = random_graph(9, 12, seed=1)
    enc = encode_order(g, 2)
    assert enc.info["main_vars"] == 9 * 8
    assert enc.n_vars >= 9 * 8


def test_trivial_threshold_adds_no_edge_clauses():
    g = complete_graph(7)
    for name in ("pairwise", "order"):
        base = ENCODERS[name](Graph.from_edges(7, []), 3)
        full = ENCODERS[name](g, 3)
        assert base.n_clauses == full.n_clauses  # k = n // 2: every pair is within distance k


# --- the worked example n = 8, k = 2 from the specification ---------------------------------

N8, K2 = 8, 2
WINDOW = {1: {7, 8, 1, 2, 3}, 4: {2, 3, 4, 5, 6}, 8: {6, 7, 8, 1, 2}}


def allowed_labels_of_v(enc_name, a, **opt):
    g = Graph.from_edges(N8, [(0, 1)])
    enc = ENCODERS[enc_name](g, K2, **opt)
    if enc_name == "pairwise":
        assume = [0 * N8 + a]
    else:
        y = lambda v, i: v * (N8 - 1) + i
        assume = ([y(0, a)] if a < N8 else []) + ([-y(0, a - 1)] if a > 1 else [])
    out = set()
    with Solver(name="cadical195", bootstrap_with=enc.clauses) as s:
        while s.solve(assumptions=assume):
            lab = enc.decode(s.get_model())
            assert lab[0] == a
            out.add(lab[1])
            # block this label of v (decode-based, via the main variables)
            if enc_name == "pairwise":
                s.add_clause([-(1 * N8 + lab[1])])
            else:
                b = lab[1]
                s.add_clause(([-(1 * (N8 - 1) + b)] if b < N8 else []) + ([1 * (N8 - 1) + b - 1] if b > 1 else []))
    return out


@pytest.mark.parametrize("name,opt", [("pairwise", {}), ("order", {}), ("order", {"edges": "pairs"})])
@pytest.mark.parametrize("a", sorted(WINDOW))
def test_spec_example_windows(name, opt, a):
    # v may take any label in the window W_k(a) except a itself (labels are distinct)
    assert allowed_labels_of_v(name, a, **opt) == WINDOW[a] - {a}


def test_spec_example_labels_1_and_7_are_compatible():
    # |1 - 7| = 6 > 2, but the cyclic distance is 2: an absolute-difference rule would be wrong
    g = Graph.from_edges(N8, [(0, 1)])
    for name in ("pairwise", "order"):
        assert 7 in allowed_labels_of_v(name, 1) and 6 not in allowed_labels_of_v(name, 1)
        res = solve_decision(g, K2, name)
        assert res.status == "SAT"


def test_spec_example_threshold_clause_for_label_1():
    # not EQ(u,1) or y[v,3] or not y[v,6]; with y[u,0] = false it reduces to three literals
    g = Graph.from_edges(N8, [(0, 1)])
    enc = encode_order(g, K2)
    y = lambda v, i: v * (N8 - 1) + i
    want = sorted([-y(0, 1), y(1, 3), -y(1, 6)])
    assert want in [sorted(c) for c in enc.clauses]


def test_spec_order_example_f_equals_3_gives_threshold_sequence():
    # f(v) = 3 corresponds to y = 0,0,1,1,1,...,1 for thresholds 1..n
    g = Graph.from_edges(4, [])
    enc = encode_order(g, 0)
    with Solver(name="cadical195", bootstrap_with=enc.clauses) as s:
        assert s.solve(assumptions=[-1, -2, 3])  # y[0,1]=0, y[0,2]=0, y[0,3]=1
        lab = enc.decode(s.get_model())
        assert lab[0] == 3


@pytest.mark.parametrize("n,m,k", [(8, 9, 2), (9, 12, 3), (10, 15, 2), (11, 8, 1), (12, 20, 5), (9, 7, 0)])
def test_edge_clause_counts_per_edge(n, m, k):
    g = random_graph(n, m, seed=n + k)
    empty = Graph.from_edges(n, [])
    base_order = encode_order(empty, k).n_clauses
    # threshold window: 2n - 2k - 2 clauses per edge (boundary constants removed)
    assert encode_order(g, k).n_clauses - base_order == g.m * (2 * n - 2 * k - 2)
    # exact listing: one clause per ordered forbidden label pair, n (n - 2k - 1) per edge
    assert encode_order(g, k, edges="pairs").n_clauses - base_order == g.m * n * (n - 2 * k - 1)
    assert encode_pairwise(g, k).n_clauses - encode_pairwise(empty, k).n_clauses == g.m * n * (n - 2 * k - 1)

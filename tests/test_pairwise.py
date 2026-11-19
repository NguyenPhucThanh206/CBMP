import itertools
import random
from math import comb

import pytest
from pysat.solvers import Solver

from src.cyclic import cyc_dist
from src.encodings.pairwise import encode_pairwise
from src.graph import Graph


def brute(graph, k, fix0=False):
    n = graph.n
    out = set()
    for p in itertools.permutations(range(1, n + 1)):
        if fix0 and p[0] != 1:
            continue
        if all(cyc_dist(p[u], p[v], n) <= k for u, v in graph.edges):
            out.add(p)
    return out


def sat_labelings(graph, k, **opts):
    """All labelings (tuples f(0..n-1)) allowed by the CNF; amo='pairwise' means no aux vars."""
    n = graph.n
    enc = encode_pairwise(graph, k, **opts)
    found = set()
    with Solver(name="glucose4", bootstrap_with=enc.clauses) as s:
        while s.solve():
            model = s.get_model()
            proj = [l for l in model if 0 < abs(l) <= n * n]
            lab = enc.decode(model)
            found.add(tuple(lab[v] for v in range(n)))
            s.add_clause([-l for l in proj])
    return found


def all_graphs(n):
    pairs = list(itertools.combinations(range(n), 2))
    for mask in range(1 << len(pairs)):
        yield Graph.from_edges(n, [pairs[i] for i in range(len(pairs)) if mask >> i & 1])


def sample_graphs():
    gs = list(all_graphs(4))
    rng = random.Random(0)
    for n, m in [(5, 5), (5, 7), (6, 6), (6, 9)]:
        pairs = list(itertools.combinations(range(n), 2))
        gs.append(Graph.from_edges(n, rng.sample(pairs, m)))
    return gs


@pytest.mark.parametrize("opts,fix0", [
    ({"edges": "pairs"}, False),
    ({"edges": "window"}, False),
    ({"edges": "window", "sym": True}, True),
    ({"edges": "pairs", "sym": True}, True),
])
def test_solution_sets_match_brute_force(opts, fix0):
    for g in sample_graphs():
        for k in range(1, g.n // 2 + 1):
            assert sat_labelings(g, k, **opts) == brute(g, k, fix0), (g, k, opts)


def test_spec_example_n8_k2_window():
    """Section 4 of SPEC: u has label 1, v can take exactly {2,3,7,8}."""
    n = 8
    g = Graph.from_edges(n, [(0, 1)])
    for opts in ({"edges": "pairs"}, {"edges": "window"}):
        enc = encode_pairwise(g, 2, **opts)
        ok = set()
        with Solver(name="glucose4", bootstrap_with=enc.clauses) as s:
            for b in range(1, n + 1):
                if s.solve(assumptions=[0 * n + 1, 1 * n + b]):
                    ok.add(b)
        assert ok == {2, 3, 7, 8}, opts


def test_clause_counts():
    rng = random.Random(1)
    for n, m in [(8, 10), (10, 15), (9, 12)]:
        pairs = list(itertools.combinations(range(n), 2))
        g = Graph.from_edges(n, rng.sample(pairs, m))
        base = 2 * n + 2 * n * comb(n, 2)
        for k in range(1, n // 2):
            assert encode_pairwise(g, k).n_clauses == base + g.m * n * (n - 2 * k - 1)
            assert encode_pairwise(g, k, edges="window").n_clauses == base + g.m * n
            assert encode_pairwise(g, k, edges="window", sym=True).n_clauses == base + g.m * n + 1
        # k >= n // 2: no edge clauses at all
        assert encode_pairwise(g, n // 2, edges="window").n_clauses == base


def test_bad_option():
    with pytest.raises(ValueError):
        encode_pairwise(Graph.from_edges(4, [(0, 1)]), 1, edges="nope")
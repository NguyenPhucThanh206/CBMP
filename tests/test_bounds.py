import itertools
import random

import pytest

from src.bounds import (ball_bound, bound_report, brute_force_min_canonical, degree_bound, density_bound,
                        embeds_into_cycle_power, find_embedding, lower_bound, subgraph_bound)
from src.cyclic import brute_force_min, cyc_dist
from src.graph import (Graph, caterpillar, complete_graph, cycle_graph, hypercube, kary_tree, mesh2d,
                       mesh3d, path_graph, random_graph)
from src.solve import minimize


def test_all_bounds_below_optimum_on_every_graph_with_5_vertices():
    n = 5
    pairs = list(itertools.combinations(range(n), 2))
    for mask in range(1 << len(pairs)):
        g = Graph.from_edges(n, [p for i, p in enumerate(pairs) if mask >> i & 1])
        opt = brute_force_min(g)
        rep = bound_report(g)
        for name, value in rep.items():
            assert value <= opt, (name, g.edges, rep, opt)


@pytest.mark.parametrize("n", [6, 7, 8])
def test_bounds_below_optimum_random(n):
    rng = random.Random(n)
    for t in range(20):
        g = random_graph(n, rng.randint(n - 1, n * (n - 1) // 2), seed=1000 * n + t)
        opt = brute_force_min(g) if n <= 7 else brute_force_min_canonical(g)
        rep = bound_report(g)
        assert all(v <= opt for v in rep.values()), (g.edges, rep, opt)
        assert lower_bound(g) == rep["combined"]


def test_canonical_search_matches_plain_brute_force():
    rng = random.Random(3)
    for n in (4, 5, 6, 7):
        for t in range(10):
            g = random_graph(n, rng.randint(0, n * (n - 1) // 2), seed=50 * n + t)
            assert brute_force_min_canonical(g) == brute_force_min(g), (g.n, g.edges)


def test_bounds_on_known_graphs():
    assert lower_bound(path_graph(12)) == 1 and lower_bound(cycle_graph(12)) == 1
    for n in range(3, 12):
        assert lower_bound(complete_graph(n)) == n // 2          # tight for cliques
        assert density_bound(complete_graph(n)) == -(-(n - 1) // 2)
    assert degree_bound(Graph.from_edges(5, [(0, i) for i in range(1, 5)])) == 2
    assert lower_bound(Graph.from_edges(4, [])) == 0


def test_ball_bound_beats_degree_bound_on_meshes():
    # interior vertices of a mesh have degree 4 (degree bound 2) but 13 vertices within distance 2
    for a_, opt in ((4, 4), (5, 5), (6, 6)):  # optima found by SAT in the benchmark (results.csv)
        g = mesh2d(a_, a_)
        assert degree_bound(g) == 2 and 3 <= ball_bound(g) <= opt
    assert ball_bound(mesh2d(5, 5)) == 4
    assert ball_bound(hypercube(5)) == 5 and ball_bound(mesh3d(3, 3, 3)) == 5


def test_subgraph_bound_improves_on_degree_for_3x3_mesh():
    g = mesh2d(3, 3)
    assert degree_bound(g) == 2 and subgraph_bound(g) == 3 == brute_force_min_canonical(g)


def test_embedding_examples():
    assert embeds_into_cycle_power(path_graph(8), 8, 1)
    assert embeds_into_cycle_power(cycle_graph(8), 8, 1)
    assert not embeds_into_cycle_power(complete_graph(4), 8, 2)   # 4 positions pairwise within 2 do not exist on C8
    assert embeds_into_cycle_power(complete_graph(4), 8, 3)
    assert not embeds_into_cycle_power(complete_graph(5), 4, 2)   # more vertices than positions
    m = find_embedding(cycle_graph(6), 6, 1)
    assert m is not None and len(set(m.values())) == 6
    assert all(cyc_dist(m[u], m[v], 6) <= 1 for u, v in cycle_graph(6).edges)


def test_embedding_node_limit_reports_undecided():
    assert find_embedding(complete_graph(9), 9, 3, node_limit=5) is False


def test_embedding_matches_brute_force_on_spanning_graphs():
    rng = random.Random(8)
    for n in (4, 5, 6, 7):
        for t in range(8):
            g = random_graph(n, rng.randint(1, n * (n - 1) // 2), seed=77 * n + t)
            opt = brute_force_min(g)
            for k in range(0, n // 2 + 1):
                assert embeds_into_cycle_power(g, n, k) == (opt <= k), (g.edges, k)


def test_embedding_into_larger_cycle_matches_injective_brute_force():
    rng = random.Random(9)
    n = 7
    for s in (3, 4, 5):
        for t in range(6):
            g = random_graph(s, rng.randint(1, s * (s - 1) // 2), seed=31 * s + t)
            for k in (1, 2, 3):
                brute = any(all(cyc_dist(p[u], p[v], n) <= k for u, v in g.edges)
                            for p in itertools.permutations(range(n), s))
                assert embeds_into_cycle_power(g, n, k) == brute, (s, g.edges, k)


@pytest.mark.parametrize("name,graph", [
    ("path9", path_graph(9)), ("path10", path_graph(10)), ("cycle9", cycle_graph(9)), ("cycle10", cycle_graph(10)),
    ("mesh3x3", mesh2d(3, 3)), ("tree7", kary_tree(2, 3)), ("caterpillar9", caterpillar(3, 2)),
    ("cube3", hypercube(3)), ("random9", random_graph(9, 14, seed=4)), ("random10", random_graph(10, 16, seed=5)),
])
def test_canonical_search_matches_sat_minimum_for_n_9_10(name, graph):
    k_sat, _, _ = minimize(graph, "order")
    assert brute_force_min_canonical(graph) == k_sat
    assert lower_bound(graph) <= k_sat

import pytest

from src.cyclic import brute_force_min, cyc_dist, cyclic_bandwidth, is_labeling
from src.graph import (Graph, caterpillar, complete_graph, cycle_graph, hypercube, kary_tree,
                       mesh2d, mesh3d, path_graph, random_graph, read_graph, write_graph)


def test_cyclic_distance_wraps_around():
    # n = 8: labels 1 and 7 are two steps apart through the boundary, not six
    assert cyc_dist(1, 7, 8) == 2
    assert cyc_dist(1, 8, 8) == 1
    assert cyc_dist(1, 5, 8) == 4
    assert cyc_dist(3, 3, 8) == 0
    assert cyc_dist(1, 6, 8) == 3


def test_cyclic_distance_symmetric_and_bounded():
    for n in range(1, 13):
        for a in range(1, n + 1):
            for b in range(1, n + 1):
                assert cyc_dist(a, b, n) == cyc_dist(b, a, n) <= n // 2


def test_cyclic_bandwidth_of_labeling():
    g = path_graph(4)
    assert cyclic_bandwidth(g, {0: 1, 1: 2, 2: 3, 3: 4}) == 1
    assert cyclic_bandwidth(g, {0: 1, 1: 3, 2: 2, 3: 4}) == 2
    assert cyclic_bandwidth(Graph.from_edges(3, []), {0: 1, 1: 2, 2: 3}) == 0


def test_is_labeling():
    g = path_graph(3)
    assert is_labeling(g, {0: 3, 1: 1, 2: 2})
    assert not is_labeling(g, {0: 1, 1: 1, 2: 2})
    assert not is_labeling(g, {0: 1, 1: 2, 2: 4})
    assert not is_labeling(g, {0: 1, 1: 2})


@pytest.mark.parametrize("n", range(3, 9))
def test_known_cyclic_bandwidths(n):
    assert brute_force_min(path_graph(n)) == 1
    assert brute_force_min(cycle_graph(n)) == 1
    assert brute_force_min(complete_graph(n)) == n // 2
    star = Graph.from_edges(n, [(0, i) for i in range(1, n)])
    assert brute_force_min(star) == n // 2


def test_graph_normalisation():
    g = Graph.from_edges(4, [(1, 0), (0, 1), (2, 2), (3, 2)])
    assert g.edges == ((0, 1), (2, 3))
    with pytest.raises(ValueError):
        Graph.from_edges(3, [(0, 3)])


def test_generators_sizes():
    assert (hypercube(3).n, hypercube(3).m) == (8, 12)
    assert (mesh2d(3, 4).n, mesh2d(3, 4).m) == (12, 17)
    assert (mesh3d(2, 2, 3).n, mesh3d(2, 2, 3).m) == (12, 20)
    assert (kary_tree(2, 3).n, kary_tree(2, 3).m) == (7, 6)
    assert (caterpillar(4, 2).n, caterpillar(4, 2).m) == (12, 11)
    assert (complete_graph(5).m, cycle_graph(5).m, path_graph(5).m) == (10, 5, 4)
    assert random_graph(8, 10, seed=1) == random_graph(8, 10, seed=1)


def test_edge_list_round_trip(tmp_path):
    g = random_graph(9, 14, seed=3)
    p = tmp_path / "g.txt"
    write_graph(g, p)
    assert read_graph(p) == g


def test_matrix_market_reader(tmp_path):
    p = tmp_path / "g.mtx"
    p.write_text("%%MatrixMarket matrix coordinate pattern symmetric\n% c\n4 4 3\n2 1\n3 2\n4 4\n")
    g = read_graph(p)
    assert g.n == 4 and g.edges == ((0, 1), (1, 2))  # self loop dropped, 1-indexed input


def test_edge_list_header_mismatch(tmp_path):
    p = tmp_path / "bad.txt"
    p.write_text("3 2\n0 1\n")
    with pytest.raises(ValueError):
        read_graph(p)

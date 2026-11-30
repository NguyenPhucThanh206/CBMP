
from itertools import permutations


def cyc_dist(a, b, n):
    d = abs(a - b)
    return min(d, n - d)


def is_labeling(graph, labeling):
    n = graph.n
    if set(labeling) != set(range(n)):
        return False
    return sorted(labeling.values()) == list(range(1, n + 1))


def cyclic_bandwidth(graph, labeling):
    return max((cyc_dist(labeling[u], labeling[v], graph.n) for u, v in graph.edges), default=0)


def brute_force_min(graph):
    n = graph.n
    if n > 9:
        raise ValueError("brute force is limited to n <= 9")
    best = None
    for perm in permutations(range(1, n + 1)):
        cb = max((cyc_dist(perm[u], perm[v], n) for u, v in graph.edges), default=0)
        if best is None or cb < best:
            best = cb
            if best == (1 if graph.edges else 0):
                break
    return best

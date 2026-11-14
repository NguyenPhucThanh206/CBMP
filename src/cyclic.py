"""Cyclic distance, cyclic bandwidth and an exhaustive reference solver."""
from itertools import permutations


def cyc_dist(a, b, n):
    """d_n(a, b) = min(|a - b|, n - |a - b|)."""
    d = abs(a - b)
    return min(d, n - d)


def is_labeling(graph, labeling):
    """True if labeling maps every vertex to a distinct label in 1..n."""
    n = graph.n
    if set(labeling) != set(range(n)):
        return False
    return sorted(labeling.values()) == list(range(1, n + 1))


def cyclic_bandwidth(graph, labeling):
    """CB(f) = max over edges of d_n(f(u), f(v)); 0 for a graph without edges."""
    return max((cyc_dist(labeling[u], labeling[v], graph.n) for u, v in graph.edges), default=0)


def brute_force_min(graph):
    """Minimum cyclic bandwidth by trying all labelings (use only for n <= 9)."""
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

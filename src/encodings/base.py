from dataclasses import dataclass, field
from typing import Callable

SYMMETRY_MODES = ("none", "fix1", "fix1+reflect")


@dataclass
class Encoding:
    """CNF of the decision problem F_k together with a decoder for its models."""
    name: str
    n: int
    k: int
    clauses: list
    n_vars: int
    decode: Callable  # model (list of ints) -> {vertex: label in 1..n}
    info: dict = field(default_factory=dict)

    @property
    def n_clauses(self):
        return len(self.clauses)


def far_pairs(n, k):
    """Ordered label pairs (a, b), 1 <= a, b <= n, with d_n(a, b) > k."""
    from ..cyclic import cyc_dist
    return [(a, b) for a in range(1, n + 1) for b in range(1, n + 1) if cyc_dist(a, b, n) > k]


def check_symmetry(mode):
    """Raise ValueError unless `mode` is one of SYMMETRY_MODES."""
    if mode not in SYMMETRY_MODES:
        raise ValueError(f"unknown symmetry mode {mode!r}; expected one of {SYMMETRY_MODES}")


def symmetry_vertex(graph):
    """Vertex that symmetry='fix1' pins to label 1: maximum degree, ties to the smallest
    index. Any vertex would be valid (see the encode docstrings); the maximum-degree one
    is the cheapest to fix because it constrains the most edge clauses."""
    deg = graph.degrees()
    return max(range(graph.n), key=lambda v: (deg[v], -v))


def neighbours(graph, v):
    """Neighbours of v, in increasing order."""
    out = []
    for a, b in graph.edges:
        if a == v:
            out.append(b)
        elif b == v:
            out.append(a)
    return sorted(out)

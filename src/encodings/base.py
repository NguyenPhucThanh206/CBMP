from dataclasses import dataclass, field
from typing import Callable

SYMMETRY_MODES = ("none", "fix1", "fix1+reflect")


@dataclass
class Encoding:
    name: str
    n: int
    k: int
    clauses: list
    n_vars: int
    decode: Callable
    info: dict = field(default_factory=dict)

    @property
    def n_clauses(self):
        return len(self.clauses)


def far_pairs(n, k):
    from ..cyclic import cyc_dist
    return [(a, b) for a in range(1, n + 1) for b in range(1, n + 1) if cyc_dist(a, b, n) > k]


def check_symmetry(mode):
    if mode not in SYMMETRY_MODES:
        raise ValueError(f"unknown symmetry mode {mode!r}; expected one of {SYMMETRY_MODES}")


def symmetry_vertex(graph):
    deg = graph.degrees()
    return max(range(graph.n), key=lambda v: (deg[v], -v))


def neighbours(graph, v):
    out = []
    for a, b in graph.edges:
        if a == v:
            out.append(b)
        elif b == v:
            out.append(a)
    return sorted(out)

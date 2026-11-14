from dataclasses import dataclass, field
from typing import Callable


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

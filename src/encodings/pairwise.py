"""Pairwise (direct) encoding of F_k: x[v,i] <=> f(v) = i."""
from itertools import combinations

from pysat.card import CardEnc, EncType

from .base import Encoding, far_pairs

AMO_ENCODINGS = {
    "pairwise": None,
    "seqcounter": EncType.seqcounter,
    "bitwise": EncType.bitwise,
    "ladder": EncType.ladder,
}


def _amo(lits, kind, top):
    """AMO clauses over lits; returns (clauses, new top variable id)."""
    if kind == "pairwise" or len(lits) <= 1:
        return [[-a, -b] for a, b in combinations(lits, 2)], top
    cnf = CardEnc.atmost(lits=lits, bound=1, top_id=top, encoding=AMO_ENCODINGS[kind])
    return cnf.clauses, max(top, cnf.nv)


def encode_pairwise(graph, k, amo="pairwise"):
    n = graph.n
    x = lambda v, i: v * n + i  # v in 0..n-1, i in 1..n  ->  1..n*n
    top = n * n
    clauses = []

    # every vertex gets exactly one label
    for v in range(n):
        lits = [x(v, i) for i in range(1, n + 1)]
        clauses.append(lits[:])
        cls, top = _amo(lits, amo, top)
        clauses += cls
    # every label is used exactly once
    for i in range(1, n + 1):
        lits = [x(v, i) for v in range(n)]
        clauses.append(lits[:])
        cls, top = _amo(lits, amo, top)
        clauses += cls
    # edge {u,v}: forbid every label pair at cyclic distance > k
    far = far_pairs(n, k)
    for u, v in graph.edges:
        for a, b in far:
            clauses.append([-x(u, a), -x(v, b)])

    def decode(model):
        true = {l for l in model if l > 0}
        lab = {}
        for v in range(n):
            ls = [i for i in range(1, n + 1) if x(v, i) in true]
            if len(ls) != 1:
                raise ValueError(f"vertex {v} has {len(ls)} labels in the model")
            lab[v] = ls[0]
        return lab

    return Encoding("pairwise", n, k, clauses, top, decode, {"main_vars": n * n, "amo": amo})

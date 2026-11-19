"""Order encoding of F_k: y[v,i] <=> f(v) <= i, with y[v,0]=false and y[v,n]=true."""
from pysat.card import CardEnc, EncType

from ..cyclic import cyc_dist
from .base import Encoding, check_symmetry, neighbours, symmetry_vertex

CARD_ENCODINGS = {
    "seqcounter": EncType.seqcounter,
    "totalizer": EncType.totalizer,
    "sortnetwrk": EncType.sortnetwrk,
    "cardnetwrk": EncType.cardnetwrk,
    "kmtotalizer": EncType.kmtotalizer,
}


def _y(n, v, i):
    """Variable of y[v,i] (v in 0..n-1, i in 1..n-1), numbered 1..n*(n-1)."""
    return v * (n - 1) + i


def _lit(n, v, i, positive):
    """Literal for y[v,i] (or its negation); True/False for the boundary constants."""
    if i <= 0:
        return not positive      # y[v,0] is false
    if i >= n:
        return positive          # y[v,n] is true
    return _y(n, v, i) if positive else -_y(n, v, i)


def _clause(items):
    """Clause from literals that may hold the constants True/False; None if trivially true."""
    if any(it is True for it in items):
        return None
    return [it for it in items if it is not False]


def edge_pair_clauses(graph, dists):
    """The exact-label edge clauses of Section 5.1: for every edge {u,v} and every ordered
    label pair (a,b) with cyclic distance in `dists`, one clause saying "not both
    u at a and v at b". The CNF for F_k uses dists = {k+1, ..., n//2}; the incremental
    minimizer adds one distance per step. Threshold-window clauses (the other edge form)
    are not nested as k decreases, so they cannot be added incrementally."""
    n, out = graph.n, []
    for u, v in graph.edges:
        for a in range(1, n + 1):
            for b in range(1, n + 1):
                if cyc_dist(a, b, n) in dists:
                    clause = _clause([_lit(n, u, a, False), _lit(n, u, a - 1, True),
                                      _lit(n, v, b, False), _lit(n, v, b - 1, True)])
                    if clause is not None:
                        out.append(clause)
    return out


def encode_order(graph, k, edges="window", card="seqcounter", symmetry="none"):
    """CNF of F_k over y[v,i] <=> f(v) <= i.

    edges='window' uses the threshold window of Section 5.2, edges='pairs' the exact-label
    listing of Section 5.1 (one clause per forbidden label pair).

    symmetry="fix1" adds the unit clause y[v0,1] for the vertex v0 of maximum degree.
    Since f(v) >= 1 always, y[v0,1] is exactly f(v0) = 1. This is without loss of
    generality: rotating every label, f'(v) = (f(v) - 1 + c) mod n + 1, is a bijection of
    {1..n} and preserves all cyclic distances d_n(a,b) = min(|a-b|, n-|a-b|), so any
    feasible labeling can be rotated until v0 carries label 1.

    symmetry="fix1+reflect" also requires some neighbour u of v0 to satisfy f(u) <= k+1,
    that is the clause OR over neighbours of y[u,k+1]. The reflection
    r(a) = ((n + 1 - a) mod n) + 1 fixes label 1 and swaps the halves {2..k+1} and
    {n-k+1..n} of the window of label 1, where every neighbour of v0 must lie; so one of
    f and r∘f satisfies the clause whenever v0 has a neighbour. Without a neighbour the
    clause is omitted, since it could then only remove feasible labelings.
    """
    check_symmetry(symmetry)
    n = graph.n
    top = n * (n - 1)
    clauses = []

    def add(items):
        if any(it is True for it in items):
            return                   # clause satisfied by a constant
        clauses.append([it for it in items if it is not False])

    # monotonicity: y[v,i] -> y[v,i+1]
    for v in range(n):
        for i in range(1, n - 1):
            add([_lit(n, v, i, False), _lit(n, v, i + 1, True)])
    # permutation: exactly i vertices have label <= i
    for i in range(1, n):
        cnf = CardEnc.equals(lits=[_y(n, v, i) for v in range(n)], bound=i, top_id=top,
                             encoding=CARD_ENCODINGS[card])
        clauses += cnf.clauses
        top = max(top, cnf.nv)

    if k < n // 2:  # otherwise every pair of positions is within distance k
        if edges == "pairs":
            clauses += edge_pair_clauses(graph, range(k + 1, n // 2 + 1))
        else:
            for u, v in graph.edges:
                for a in range(1, n + 1):
                    eq_neg = [_lit(n, u, a, False), _lit(n, u, a - 1, True)]  # not EQ(u,a)
                    lo, hi = a - k, a + k
                    if lo >= 1 and hi <= n:           # window inside [1, n]
                        add(eq_neg + [_lit(n, v, lo - 1, False)])
                        add(eq_neg + [_lit(n, v, hi, True)])
                    elif lo < 1:                      # wraps below 1: f(v) <= hi or f(v) >= lo + n
                        add(eq_neg + [_lit(n, v, hi, True), _lit(n, v, lo + n - 1, False)])
                    else:                             # wraps above n: f(v) <= hi - n or f(v) >= lo
                        add(eq_neg + [_lit(n, v, hi - n, True), _lit(n, v, lo - 1, False)])

    if symmetry != "none" and n >= 2:
        v0 = symmetry_vertex(graph)
        add([_lit(n, v0, 1, True)])
        if symmetry == "fix1+reflect":
            nb = neighbours(graph, v0)
            if nb:
                add([_lit(n, u, k + 1, True) for u in nb])

    def decode(model):
        true = {l for l in model if l > 0}
        lab = {}
        for v in range(n):
            lab[v] = next((i for i in range(1, n) if _y(n, v, i) in true), n)
        return lab

    return Encoding("order", n, k, clauses, top, decode,
                    {"main_vars": n * (n - 1), "edges": edges, "card": card, "symmetry": symmetry})

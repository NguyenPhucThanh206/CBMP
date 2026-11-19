"""Pairwise (direct) encoding of F_k: x[v,i] <=> f(v) = i."""
from itertools import combinations

from pysat.card import CardEnc, EncType

from ..cyclic import cyc_dist
from .base import Encoding, check_symmetry, neighbours, symmetry_vertex

AMO_ENCODINGS = {
    "pairwise": None,
    "seqcounter": EncType.seqcounter,
    "bitwise": EncType.bitwise,
    "ladder": EncType.ladder,
}


def _x(n):
    """Variable of x[v,i] (v in 0..n-1, i in 1..n), numbered 1..n*n."""
    return lambda v, i: v * n + i


def _amo(lits, kind, top):
    """AMO clauses over lits; returns (clauses, new top variable id)."""
    if kind == "pairwise" or len(lits) <= 1:
        return [[-a, -b] for a, b in combinations(lits, 2)], top
    cnf = CardEnc.atmost(lits=lits, bound=1, top_id=top, encoding=AMO_ENCODINGS[kind])
    return cnf.clauses, max(top, cnf.nv)


def edge_pair_clauses(graph, dists):
    """[-x(u,a), -x(v,b)] for every edge {u,v} and every ordered label pair (a,b) whose
    cyclic distance belongs to `dists`. These are exactly the edge clauses of F_k: an edge
    must not join two labels farther than k apart on the cycle, so the CNF for F_k uses
    dists = {k+1, ..., n//2}. The incremental minimizer adds one distance at a time."""
    n, x, out = graph.n, _x(graph.n), []
    for u, v in graph.edges:
        for a in range(1, n + 1):
            for b in range(1, n + 1):
                if cyc_dist(a, b, n) in dists:
                    out.append([-x(u, a), -x(v, b)])
    return out


def encode_pairwise(graph, k, amo="pairwise", edges="pairs", symmetry="none", sym=False):
    """CNF of F_k over x[v,i] <=> f(v) = i.

    edges='pairs' lists one clause per forbidden label pair (Section 5.1), edges='window'
    uses the threshold window of Section 5.2 (one clause per label of u, stating that v
    must take a label within cyclic distance k of it).

    symmetry="fix1" adds the unit clause x[v0,1] for the vertex v0 of maximum degree.
    This is without loss of generality: a constant rotation of the labels,
    f'(v) = (f(v) - 1 + c) mod n + 1, is a bijection of {1..n} and preserves every cyclic
    distance d_n(a,b) = min(|a-b|, n-|a-b|), so any feasible labeling can be rotated until
    an arbitrary vertex — in particular v0 — carries label 1. Fixing one vertex is enough
    because the rotation orbit of every feasible labeling meets {f : f(v0) = 1}.

    symmetry="fix1+reflect" also requires some neighbour u of v0 to satisfy f(u) <= k+1.
    The reflection r(a) = ((n + 1 - a) mod n) + 1 fixes label 1 and is an isometry of the
    cycle; it swaps the two halves {2..k+1} and {n-k+1..n} of the window of label 1.
    Every neighbour of v0 lies in that window (d_n(f(u),1) <= k), so if f violates the
    clause then r∘f satisfies it, and vice versa: one of the two mirror images works.
    The clause is only added when v0 has a neighbour — otherwise nothing can break the
    reflection and the extra constraint would cut feasible labelings.

    sym=True is the older boolean switch and pins vertex 0 to label 1 (x[0,1]) instead of
    the maximum-degree vertex; it is kept so existing experiments stay reproducible.
    """
    if edges not in ("pairs", "window"):
        raise ValueError(f"edges must be 'pairs' or 'window', got {edges!r}")
    check_symmetry(symmetry)
    n = graph.n
    x = _x(n)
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

    # edge {u,v}: d_n(f(u), f(v)) <= k.  When k >= n // 2 every pair of labels is
    # within distance k, so there is nothing to add.
    if k < n // 2:
        if edges == "pairs":
            # forbid every label pair at cyclic distance > k
            clauses += edge_pair_clauses(graph, range(k + 1, n // 2 + 1))
        else:
            # labels within distance k of a (a excluded), 1-based, cyclic; 2k <= n-1 of them
            window = {a: [(a - 1 + d) % n + 1 for d in range(-k, k + 1) if d != 0]
                      for a in range(1, n + 1)}
            for u, v in graph.edges:
                for a in range(1, n + 1):
                    clauses.append([-x(u, a)] + [x(v, b) for b in window[a]])

    if symmetry != "none" and n > 0:
        v0 = symmetry_vertex(graph)
        clauses.append([x(v0, 1)])
        if symmetry == "fix1+reflect":
            lits = [x(u, i) for u in neighbours(graph, v0) for i in range(2, min(k + 1, n) + 1)]
            if lits:  # no neighbours, or k = 0 where no label above 1 is within reach
                clauses.append(lits)

    if sym and n > 0:
        clauses.append([x(0, 1)])

    def decode(model):
        true = {l for l in model if l > 0}
        lab = {}
        for v in range(n):
            ls = [i for i in range(1, n + 1) if x(v, i) in true]
            if len(ls) != 1:
                raise ValueError(f"vertex {v} has {len(ls)} labels in the model")
            lab[v] = ls[0]
        return lab

    return Encoding("pairwise", n, k, clauses, top, decode,
                    {"main_vars": n * n, "amo": amo, "edges": edges,
                     "symmetry": symmetry, "sym": sym})

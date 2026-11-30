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
    return v * (n - 1) + i


def _lit(n, v, i, positive):
    if i <= 0:
        return not positive     
    if i >= n:
        return positive         
    return _y(n, v, i) if positive else -_y(n, v, i)


def _clause(items):
    if any(it is True for it in items):
        return None
    return [it for it in items if it is not False]


def edge_pair_clauses(graph, dists):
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
    check_symmetry(symmetry)
    n = graph.n
    top = n * (n - 1)
    clauses = []

    def add(items):
        if any(it is True for it in items):
            return                 
        clauses.append([it for it in items if it is not False])

    for v in range(n):
        for i in range(1, n - 1):
            add([_lit(n, v, i, False), _lit(n, v, i + 1, True)])
    for i in range(1, n):
        cnf = CardEnc.equals(lits=[_y(n, v, i) for v in range(n)], bound=i, top_id=top,
                             encoding=CARD_ENCODINGS[card])
        clauses += cnf.clauses
        top = max(top, cnf.nv)

    if k < n // 2:  
        if edges == "pairs":
            clauses += edge_pair_clauses(graph, range(k + 1, n // 2 + 1))
        else:
            for u, v in graph.edges:
                for a in range(1, n + 1):
                    eq_neg = [_lit(n, u, a, False), _lit(n, u, a - 1, True)]  
                    lo, hi = a - k, a + k
                    if lo >= 1 and hi <= n:         
                        add(eq_neg + [_lit(n, v, lo - 1, False)])
                        add(eq_neg + [_lit(n, v, hi, True)])
                    elif lo < 1:                     
                        add(eq_neg + [_lit(n, v, hi, True), _lit(n, v, lo + n - 1, False)])
                    else:                          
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

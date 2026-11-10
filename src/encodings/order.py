"""Order encoding of F_k: y[v,i] <=> f(v) <= i, with y[v,0]=false and y[v,n]=true."""
from pysat.card import CardEnc, EncType

from .base import Encoding, far_pairs

CARD_ENCODINGS = {
    "seqcounter": EncType.seqcounter,
    "totalizer": EncType.totalizer,
    "sortnetwrk": EncType.sortnetwrk,
    "cardnetwrk": EncType.cardnetwrk,
    "kmtotalizer": EncType.kmtotalizer,
}


def encode_order(graph, k, edges="window", card="seqcounter"):
    """edges='window' uses the threshold window of Section 5.2, edges='pairs' the
    exact-label listing of Section 5.1 (one clause per forbidden label pair)."""
    n = graph.n
    y = lambda v, i: v * (n - 1) + i  # i in 1..n-1  ->  1..n*(n-1)
    top = n * (n - 1)
    clauses = []

    def lit(v, i, positive):
        """Literal for y[v,i] (or its negation); True/False for the boundary constants."""
        if i <= 0:
            return not positive      # y[v,0] is false
        if i >= n:
            return positive          # y[v,n] is true
        return y(v, i) if positive else -y(v, i)

    def add(items):
        if any(it is True for it in items):
            return                   # clause satisfied by a constant
        clauses.append([it for it in items if it is not False])

    # monotonicity: y[v,i] -> y[v,i+1]
    for v in range(n):
        for i in range(1, n - 1):
            add([lit(v, i, False), lit(v, i + 1, True)])
    # permutation: exactly i vertices have label <= i
    for i in range(1, n):
        cnf = CardEnc.equals(lits=[y(v, i) for v in range(n)], bound=i, top_id=top,
                             encoding=CARD_ENCODINGS[card])
        clauses += cnf.clauses
        top = max(top, cnf.nv)

    if k < n // 2:  # otherwise every pair of positions is within distance k
        for u, v in graph.edges:
            if edges == "pairs":
                for a, b in far_pairs(n, k):
                    add([lit(u, a, False), lit(u, a - 1, True), lit(v, b, False), lit(v, b - 1, True)])
            else:
                for a in range(1, n + 1):
                    eq_neg = [lit(u, a, False), lit(u, a - 1, True)]  # not EQ(u,a)
                    lo, hi = a - k, a + k
                    if lo >= 1 and hi <= n:           # window inside [1, n]
                        add(eq_neg + [lit(v, lo - 1, False)])
                        add(eq_neg + [lit(v, hi, True)])
                    elif lo < 1:                      # wraps below 1: f(v) <= hi or f(v) >= lo + n
                        add(eq_neg + [lit(v, hi, True), lit(v, lo + n - 1, False)])
                    else:                             # wraps above n: f(v) <= hi - n or f(v) >= lo
                        add(eq_neg + [lit(v, hi - n, True), lit(v, lo - 1, False)])

    def decode(model):
        true = {l for l in model if l > 0}
        lab = {}
        for v in range(n):
            lab[v] = next((i for i in range(1, n) if y(v, i) in true), n)
        return lab

    return Encoding("order", n, k, clauses, top, decode,
                    {"main_vars": n * (n - 1), "edges": edges, "card": card})

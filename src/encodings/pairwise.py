from itertools import combinations
from math import ceil, sqrt

from pysat.card import CardEnc, EncType

from ..cyclic import cyc_dist
from .base import Encoding, check_symmetry, neighbours, symmetry_vertex

AMO_ENCODINGS = {
    "pairwise": None,
    "seqcounter": EncType.seqcounter,
    "bitwise": EncType.bitwise,
    "ladder": EncType.ladder,
}
AMO_ENCODINGS.update({"binary": EncType.bitwise})


def _or_equiv(out, lits):
    return [[-lit, out] for lit in lits] + [[-out, *lits]]


def _amo(lits, kind, top):
    if kind in ("pairwise", "seqcounter", "bitwise", "binary", "ladder"):
        if kind == "pairwise" or len(lits) <= 1:
            return [[-a, -b] for a, b in combinations(lits, 2)], top
        enc = AMO_ENCODINGS[kind]
        cnf = CardEnc.atmost(lits=lits, bound=1, top_id=top, encoding=enc)
        return cnf.clauses, max(top, cnf.nv)
    if kind not in ("commander", "product"):
        raise ValueError(f"unknown AMO encoding {kind!r}")
    if len(lits) <= 1:
        return [], top

    size = max(2, ceil(sqrt(len(lits)))) if kind == "product" else max(2, ceil(sqrt(len(lits))))
    groups = [lits[i:i + size] for i in range(0, len(lits), size)]
    clauses = []
    if kind == "commander":
        commanders = []
        for group in groups:
            top += 1
            commander = top
            commanders.append(commander)
            clauses += _or_equiv(commander, group)
            clauses += [[-a, -b] for a, b in combinations(group, 2)]
        clauses += [[-a, -b] for a, b in combinations(commanders, 2)]
        return clauses, top

    nrows = len(groups)
    ncols = max(map(len, groups))
    rows, cols = [], []
    for group in groups:
        top += 1
        rows.append(top)
        clauses += _or_equiv(top, group)
    for col in range(ncols):
        col_lits = [group[col] for group in groups if col < len(group)]
        top += 1
        cols.append(top)
        clauses += _or_equiv(top, col_lits)
    clauses += [[-a, -b] for a, b in combinations(rows, 2)]
    clauses += [[-a, -b] for a, b in combinations(cols, 2)]
    return clauses, top


def _alo(lits, kind, top):
    if kind == "clause" or len(lits) <= 1:
        return [list(lits)], top
    if kind != "binary":
        raise ValueError(f"unknown ALO encoding {kind!r}")
    clauses = []
    level = list(lits)
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 == len(level):
                nxt.append(level[i])
                continue
            top += 1
            clauses += _or_equiv(top, level[i:i + 2])
            nxt.append(top)
        level = nxt
    clauses.append(level)
    return clauses, top


def _product_exactly_one(lits, top):
    if len(lits) <= 1:
        return ([list(lits)] if lits else []), top
    nrows = ceil(sqrt(len(lits)))
    ncols = ceil(len(lits) / nrows)
    rows, cols = [], []
    for _ in range(nrows):
        top += 1
        rows.append(top)
    for _ in range(ncols):
        top += 1
        cols.append(top)
    clauses = [rows[:], cols[:]]
    clauses += [[-a, -b] for a, b in combinations(rows, 2)]
    clauses += [[-a, -b] for a, b in combinations(cols, 2)]
    for index, lit in enumerate(lits):
        row, col = divmod(index, ncols)
        clauses += [[-lit, rows[row]], [-lit, cols[col]],
                    [-rows[row], -cols[col], lit]]
    for index in range(len(lits), nrows * ncols):
        row, col = divmod(index, ncols)
        clauses.append([-rows[row], -cols[col]])
    return clauses, top


def _x(n):
    return lambda v, i: v * n + i


def edge_pair_clauses(graph, dists):
    n, x, out = graph.n, _x(graph.n), []
    for u, v in graph.edges:
        for a in range(1, n + 1):
            for b in range(1, n + 1):
                if cyc_dist(a, b, n) in dists:
                    out.append([-x(u, a), -x(v, b)])
    return out


def encode_pairwise(graph, k, amo="pairwise", alo="clause", edges="pairs", symmetry="none", sym=False):
    if edges not in ("pairs", "window"):
        raise ValueError(f"edges must be 'pairs' or 'window', got {edges!r}")
    check_symmetry(symmetry)
    n = graph.n
    x = _x(n)
    top = n * n
    clauses = []

    for v in range(n):
        lits = [x(v, i) for i in range(1, n + 1)]
        if alo == "product":
            cls, top = _product_exactly_one(lits, top)
            clauses += cls
        else:
            cls, top = _alo(lits, alo, top)
            clauses += cls
            cls, top = _amo(lits, amo, top)
            clauses += cls
    for i in range(1, n + 1):
        lits = [x(v, i) for v in range(n)]
        if alo == "product":
            cls, top = _product_exactly_one(lits, top)
            clauses += cls
        else:
            cls, top = _alo(lits, alo, top)
            clauses += cls
            cls, top = _amo(lits, amo, top)
            clauses += cls

    if k < n // 2:
        if edges == "pairs":
            clauses += edge_pair_clauses(graph, range(k + 1, n // 2 + 1))
        else:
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
            if lits:  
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
                    {"main_vars": n * n, "amo": amo, "alo": alo, "edges": edges,
                     "symmetry": symmetry, "sym": sym})

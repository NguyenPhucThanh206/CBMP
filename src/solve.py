"""Solve the decision problem F_k and minimize the cyclic bandwidth by increasing k."""
import time
from dataclasses import dataclass, field
from typing import Optional

from pysat.solvers import Solver

from . import bounds
from .cyclic import cyclic_bandwidth, is_labeling
from .encodings import ENCODERS


@dataclass
class DecisionResult:
    encoding: str
    k: int
    status: str                      # "SAT" or "UNSAT"
    n_vars: int
    n_clauses: int
    t_encode: float
    t_solve: float
    labeling: Optional[dict] = None  # vertex -> label, present when SAT
    valid: Optional[bool] = None     # independent check of the labeling


def solve_decision(graph, k, encoding="order", solver="cadical195", **enc_options):
    t0 = time.perf_counter()
    enc = ENCODERS[encoding](graph, k, **enc_options)
    t1 = time.perf_counter()
    if any(len(c) == 0 for c in enc.clauses):
        sat, model = False, None
    else:
        with Solver(name=solver, bootstrap_with=enc.clauses) as s:
            sat = s.solve()
            model = s.get_model() if sat else None
    t2 = time.perf_counter()
    res = DecisionResult(encoding, k, "SAT" if sat else "UNSAT", enc.n_vars, enc.n_clauses, t1 - t0, t2 - t1)
    if sat:
        res.labeling = enc.decode(model)
        res.valid = is_labeling(graph, res.labeling) and cyclic_bandwidth(graph, res.labeling) <= k
    return res


def lower_bound(graph):
    """Best available lower bound on the cyclic bandwidth (see src/bounds.py)."""
    return bounds.lower_bound(graph)


def minimize(graph, encoding="order", solver="cadical195", **enc_options):
    """Smallest k with F_k satisfiable. Returns (k_opt, labeling, [DecisionResult...])."""
    history = []
    k = lower_bound(graph)
    kmax = graph.n // 2
    while True:
        res = solve_decision(graph, k, encoding, solver, **enc_options)
        history.append(res)
        if res.status == "SAT":
            return k, res.labeling, history
        k += 1
        if k > kmax:  # cannot happen: F_{n//2} is always satisfiable
            raise RuntimeError("no labeling found up to k = n // 2")

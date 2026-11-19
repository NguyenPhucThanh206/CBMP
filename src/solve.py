"""Solve the decision problem F_k and minimize the cyclic bandwidth by increasing k."""
import time
from dataclasses import dataclass, field
from typing import Optional

from pysat.solvers import Solver

from . import bounds
from .cyclic import cyclic_bandwidth, is_labeling
from .encodings import EDGE_CLAUSES, ENCODERS

STAT_KEYS = ("conflicts", "decisions", "propagations", "restarts")


def _accum_stats(s):
    """Solver counters accumulated over all solve() calls made so far."""
    raw = s.accum_stats()
    return {key: int(raw.get(key, 0)) for key in STAT_KEYS}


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
    stats: Optional[dict] = None     # solver counters, only with use_timer=True


def solve_decision(graph, k, encoding="order", solver="cadical195", use_timer=False, **enc_options):
    """Decide F_k; `use_timer` also collects conflicts/decisions/propagations/restarts."""
    t0 = time.perf_counter()
    enc = ENCODERS[encoding](graph, k, **enc_options)
    t1 = time.perf_counter()
    if any(len(c) == 0 for c in enc.clauses):
        sat, model, stats = False, None, None
    else:
        with Solver(name=solver, bootstrap_with=enc.clauses, use_timer=use_timer) as s:
            sat = s.solve()
            model = s.get_model() if sat else None
            stats = _accum_stats(s) if use_timer else None
    t2 = time.perf_counter()
    res = DecisionResult(encoding, k, "SAT" if sat else "UNSAT", enc.n_vars, enc.n_clauses,
                         t1 - t0, t2 - t1, stats=stats)
    if sat:
        res.labeling = enc.decode(model)
        res.valid = is_labeling(graph, res.labeling) and cyclic_bandwidth(graph, res.labeling) <= k
    return res


def lower_bound(graph):
    """Best available lower bound on the cyclic bandwidth (see src/bounds.py)."""
    return bounds.lower_bound(graph)


def minimize(graph, encoding="order", solver="cadical195", use_timer=False, **enc_options):
    """Smallest k with F_k satisfiable, bottom-up from the lower bound. Each k gets a
    fresh solver. Returns (k_opt, labeling, [DecisionResult...])."""
    history = []
    k = lower_bound(graph)
    kmax = graph.n // 2
    while True:
        res = solve_decision(graph, k, encoding, solver, use_timer=use_timer, **enc_options)
        history.append(res)
        if res.status == "SAT":
            return k, res.labeling, history
        k += 1
        if k > kmax:  # cannot happen: F_{n//2} is always satisfiable
            raise RuntimeError("no labeling found up to k = n // 2")


@dataclass
class IncrementalResult:
    encoding: str
    symmetry: str
    k: int
    labeling: dict
    n_vars: int
    n_clauses: int
    t_encode: float                  # building the base CNF plus the clauses added per step
    t_solve: float                   # cumulative time inside solver.solve()
    steps: list = field(default_factory=list)  # [{"k", "status", "t_solve", "n_clauses"}]
    valid: Optional[bool] = None
    stats: dict = field(default_factory=dict)

    @property
    def t_total(self):
        return self.t_encode + self.t_solve


def minimize_incremental(graph, encoding="order", solver="cadical195", symmetry="none", **enc_options):
    """Smallest k with F_k satisfiable, top-down with a single incremental solver.

    F_{n//2} is always satisfiable (every pair of positions is then within cyclic distance
    n//2), so the descent starts there. Before testing k-1 the clauses that forbid every
    label pair with d_n = k are added; those are precisely the F_{k-1} edge clauses that
    F_k did not imply yet, so the solver never rebuilds its permutation part and keeps
    the clauses it learned. The first UNSAT stops the loop: the answer is the last k that
    was SAT.

    The added edge clauses are the exact-label ("pairs") form of Section 5.1; the
    threshold-window clauses of Section 5.2 are not nested as k decreases. Both forms
    describe the same feasible labelings, so k* is unchanged, but the incremental run is
    only directly comparable with an order-pairs baseline.

    Encoding time (base CNF plus the clauses added per step) and solving time are
    reported separately.
    """
    t0 = time.perf_counter()
    kmax = graph.n // 2
    base = ENCODERS[encoding](graph, kmax, symmetry=symmetry, **enc_options)
    t_encode = time.perf_counter() - t0
    n_clauses = base.n_clauses
    steps = []
    best_k, best_lab = None, None
    with Solver(name=solver, bootstrap_with=base.clauses, use_timer=True) as s:
        k = kmax
        while True:
            t = time.perf_counter()
            sat = s.solve()
            steps.append({"k": k, "status": "SAT" if sat else "UNSAT",
                          "t_solve": round(time.perf_counter() - t, 6), "n_clauses": n_clauses})
            if not sat:
                break
            best_k, best_lab = k, base.decode(s.get_model())
            if k == 0:
                break
            t = time.perf_counter()
            new = EDGE_CLAUSES[encoding](graph, [k])
            for clause in new:
                s.add_clause(clause)
            t_encode += time.perf_counter() - t
            n_clauses += len(new)
            k -= 1
        stats = _accum_stats(s)
    if best_k is None:  # F_{n//2} is satisfiable, so this cannot happen
        raise RuntimeError("F_{n//2} came out UNSAT")
    res = IncrementalResult(encoding, symmetry, best_k, best_lab, base.n_vars, n_clauses,
                            t_encode, sum(step["t_solve"] for step in steps), steps, stats=stats)
    res.valid = is_labeling(graph, best_lab) and cyclic_bandwidth(graph, best_lab) <= best_k
    return res

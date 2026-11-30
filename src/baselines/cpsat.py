import time

from ortools.sat.python import cp_model

from ..cyclic import cyc_dist, cyclic_bandwidth, is_labeling
from .base import BaselineResult


class _Sink(cp_model.CpSolverSolutionCallback):

    def __init__(self, lab):
        super().__init__()
        self._lab = lab
        self.k = None
        self.labels = None
        self.t = None

    def on_solution_callback(self):
        self.k = int(round(self.ObjectiveValue()))
        self.labels = [self.Value(v) for v in self._lab]
        self.t = self.WallTime()


def solve_cpsat(graph, limit=30.0, seed=0, workers=1):
    n = graph.n
    t0 = time.perf_counter()
    if not graph.edges:
        return BaselineResult("cpsat", 0, "OPTIMAL", time.perf_counter() - t0,
                              time.perf_counter() - t0, {v: v + 1 for v in range(n)}, True)

    model = cp_model.CpModel()
    lab = [model.NewIntVar(1, n, f"lab_{v}") for v in range(n)]
    model.AddAllDifferent(lab)
    table = [(a, b, cyc_dist(a, b, n)) for a in range(1, n + 1) for b in range(1, n + 1)]
    dists = []
    for u, v in graph.edges:
        d = model.NewIntVar(0, n // 2, f"d_{u}_{v}")
        model.AddAllowedAssignments([lab[u], lab[v], d], table)
        dists.append(d)
    cb = model.NewIntVar(0, n // 2, "cb")
    model.AddMaxEquality(cb, dists)
    model.Minimize(cb)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(limit)
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = int(seed)
    sink = _Sink(lab)
    status = solver.Solve(model, sink)
    t_total = time.perf_counter() - t0
    name = solver.StatusName(status)

    res = BaselineResult("cpsat", status="TIMEOUT" if name in ("UNKNOWN", "FEASIBLE") else name,
                         t_total=t_total)
    if sink.labels is not None:
        res.k = sink.k
        res.labeling = {v: sink.labels[v] for v in range(n)}
        res.t_best = sink.t
    if res.status == "TIMEOUT" and res.labeling is not None:
        res.status = "FEASIBLE" if name == "FEASIBLE" else "TIMEOUT"
    if name == "INFEASIBLE":
        res.status, res.k = "INFEASIBLE", None
    if res.labeling is not None:
        res.valid = is_labeling(graph, res.labeling) and cyclic_bandwidth(graph, res.labeling) == res.k
    res.extra = {"objective": solver.ObjectiveValue() if sink.labels is not None else None,
                 "branches": solver.NumBranches(), "conflicts": solver.NumConflicts(),
                 "wall_time": solver.WallTime()}
    return res

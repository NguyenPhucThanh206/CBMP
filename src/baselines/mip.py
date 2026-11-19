"""Mixed-integer model of the cyclic bandwidth, solved with PuLP + CBC.

  x[v,i] binary, sum_i x[v,i] = 1 for every vertex, sum_v x[v,i] = 1 for every label
  k integer in [lb, n//2], minimized
  for every edge {u,v} and every label pair (a,b) with d_n(a,b) > lb:
      k >= d_n(a,b) - M * (2 - x[u,a] - x[v,b]),   M = n

When both x are 1 the constraint forces k >= d_n(a,b); otherwise the right side is
d_n(a,b) - 2M <= 0, which k >= lb already satisfies. So a feasible (x, k) is exactly a
labeling with CB <= k and the optimum equals the cyclic bandwidth. No extra binary per
edge and label pair is needed, which keeps the model to n^2 + 1 variables.

CBC is the open-source MIP solver bundled with PuLP (no CPLEX/Gurobi). It has no
incremental k search and the big-M rows are a weak relaxation, so it is far slower than
CP-SAT on the same size; graphs above MAX_N are therefore recorded as SKIPPED instead of
being run to the time limit (the limit is written to results/compare/meta.json).
"""
import time

import pulp

from ..cyclic import cyc_dist, cyclic_bandwidth, is_labeling
from ..solve import lower_bound
from .base import BaselineResult

MAX_N = 14  # size guard for CBC, see the module docstring


def solve_mip(graph, limit=30.0, seed=0):
    n = graph.n
    if n > MAX_N:
        r = BaselineResult("mip", status="SKIPPED", t_total=0.0)
        r.extra = {"reason": f"n={n} > MAX_N={MAX_N}"}
        return r

    t0 = time.perf_counter()
    lb = lower_bound(graph)
    M = n
    prob = pulp.LpProblem(f"cb_{n}", pulp.LpMinimize)
    x = {(v, i): pulp.LpVariable(f"x_{v}_{i}", cat="Binary") for v in range(n) for i in range(1, n + 1)}
    k = pulp.LpVariable("k", lowBound=lb, upBound=n // 2, cat="Integer")
    prob += k
    for v in range(n):
        prob += pulp.lpSum(x[v, i] for i in range(1, n + 1)) == 1
    for i in range(1, n + 1):
        prob += pulp.lpSum(x[v, i] for v in range(n)) == 1
    n_rows = 0
    for u, v in graph.edges:
        for a in range(1, n + 1):
            for b in range(1, n + 1):
                d = cyc_dist(a, b, n)
                if d <= lb:          # implied by k >= lb
                    continue
                prob += k - d + M * (2 - x[u, a] - x[v, b]) >= 0
                n_rows += 1
    t_build = time.perf_counter() - t0

    solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=float(limit), threads=1, warmStart=False)
    prob.solve(solver)
    t_total = time.perf_counter() - t0
    status = pulp.LpStatus[prob.status]

    res = BaselineResult("mip", status="TIMEOUT", t_total=t_total)
    vals = [pulp.value(x[v, i]) for v in range(n) for i in range(1, n + 1)]
    if all(v is not None for v in vals) and pulp.value(k) is not None:
        lab = {}
        for v in range(n):
            chosen = [i for i in range(1, n + 1) if (pulp.value(x[v, i]) or 0) > 0.5]
            if len(chosen) != 1:
                lab = None
                break
            lab[v] = chosen[0]
        if lab is not None and is_labeling(graph, lab):
            res.k = int(round(pulp.value(k)))
            res.labeling = lab
            res.t_best = t_total
            res.valid = cyclic_bandwidth(graph, lab) == res.k
            res.status = "OPTIMAL" if status == "Optimal" else "FEASIBLE"
    res.extra = {"status_pulp": status, "rows": n_rows, "t_build": round(t_build, 6),
                 "variables": len(x) + 1}
    return res

"""CP and MIP models of the cyclic bandwidth problem (CBMP), for comparison with SAT.

  solve_cpsat(graph, ...)          OR-Tools CP-SAT, integer model, minimises k directly
  solve_gurobi(graph, form="bigm") Gurobi MIP, one optimisation with big-M edge constraints
  solve_gurobi(graph, form="window")  Gurobi MIP feasibility for k = lb, lb+1, ... (like the SAT loop)

Every function returns the same dict:
  status  OPTIMAL | FEASIBLE | TIMEOUT | LICENSE_LIMIT | ERROR
  k       cyclic bandwidth of the best labeling found (None if none)
  bound   proven lower bound on the optimum
  labeling {vertex: label in 1..n} or None
  t       wall time in seconds,  n_vars, n_cons: model size
Positions are 0..n-1 inside the models; labels are position + 1 in the result, as in src/encodings.
"""
import math
import os
import time

from .solve import lower_bound


def _result(status, k=None, bound=None, labeling=None, t=0.0, n_vars=None, n_cons=None):
    return {"status": status, "k": k, "bound": bound, "labeling": labeling,
            "t": t, "n_vars": n_vars, "n_cons": n_cons}


def _trivial(graph):
    """Graph without edges: any labeling has bandwidth 0."""
    return _result("OPTIMAL", 0, 0, {v: v + 1 for v in range(graph.n)}, 0.0, 0, 0)


# --------------------------------------------------------------------------- CP-SAT
def solve_cpsat(graph, limit=600.0, workers=1, sym=True, seed=0):
    """f[v] in 0..n-1, AllDifferent, and for every edge
         a = |f[u]-f[v]|,  c = min(a, n-a),  c <= k        (c is the cyclic distance)
       minimise k.  sym=True fixes f[0] = 0 (rotation symmetry, as in the SAT encodings)."""
    from ortools.sat.python import cp_model

    n, edges = graph.n, graph.edges
    if not edges:
        return _trivial(graph)
    t0 = time.perf_counter()
    ub = n // 2
    lb = min(lower_bound(graph), ub)
    m = cp_model.CpModel()
    f = [m.NewIntVar(0, n - 1, f"f{v}") for v in range(n)]
    m.AddAllDifferent(f)
    k = m.NewIntVar(lb, ub, "k")
    for i, (u, v) in enumerate(edges):
        d = m.NewIntVar(-(n - 1), n - 1, f"d{i}")
        m.Add(d == f[u] - f[v])
        a = m.NewIntVar(1, n - 1, f"a{i}")          # |d| >= 1 because labels differ
        m.AddAbsEquality(a, d)
        b = m.NewIntVar(1, n - 1, f"b{i}")
        m.Add(b == n - a)
        c = m.NewIntVar(1, ub, f"c{i}")
        m.AddMinEquality(c, [a, b])                  # cyclic distance
        m.Add(c <= k)
    if sym:
        m.Add(f[0] == 0)
    m.Minimize(k)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(limit)
    solver.parameters.random_seed = int(seed)
    try:
        solver.parameters.num_workers = int(workers)
    except AttributeError:                           # older OR-Tools
        solver.parameters.num_search_workers = int(workers)
    st = solver.Solve(m)
    t = time.perf_counter() - t0
    size = (len(m.Proto().variables), len(m.Proto().constraints))
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        lab = {v: solver.Value(f[v]) + 1 for v in range(n)}
        bound = int(math.ceil(solver.BestObjectiveBound() - 1e-9))
        status = "OPTIMAL" if st == cp_model.OPTIMAL else "FEASIBLE"
        return _result(status, int(round(solver.ObjectiveValue())), bound, lab, t, *size)
    if st == cp_model.UNKNOWN:
        bound = int(math.ceil(solver.BestObjectiveBound() - 1e-9))
        return _result("TIMEOUT", None, bound, None, t, *size)
    return _result("ERROR", None, None, None, t, *size)  # INFEASIBLE / MODEL_INVALID cannot happen


# --------------------------------------------------------------------------- Gurobi
def _grb(license_file):
    if license_file:
        os.environ["GRB_LICENSE_FILE"] = os.path.abspath(license_file)
    import gurobipy as gp
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    return gp, env


def _assignment(gp, GRB, model, n):
    x = model.addVars(n, n, vtype=GRB.BINARY, name="x")          # x[v,i]: vertex v at position i
    for v in range(n):
        model.addConstr(gp.quicksum(x[v, i] for i in range(n)) == 1)
    for i in range(n):
        model.addConstr(gp.quicksum(x[v, i] for v in range(n)) == 1)
    return x


def _labeling_from(x, n):
    lab = {}
    for v in range(n):
        lab[v] = next(i for i in range(n) if x[v, i].X > 0.5) + 1
    return lab


def solve_gurobi(graph, form="bigm", limit=600.0, threads=1, sym=True, seed=0, license_file=None):
    n, edges = graph.n, graph.edges
    if not edges:
        return _trivial(graph)
    t0 = time.perf_counter()
    try:
        gp, env = _grb(license_file)
        from gurobipy import GRB
        try:
            if form == "bigm":
                res = _gurobi_bigm(gp, GRB, env, graph, limit, threads, sym, seed)
            elif form == "window":
                res = _gurobi_window(gp, GRB, env, graph, limit, threads, sym, seed)
            else:
                raise ValueError(f"unknown form {form!r}")
        finally:
            env.dispose()
    except Exception as e:                                           # licence, size limit, ...
        code = getattr(e, "errno", None)
        status = "LICENSE_LIMIT" if code in (10001, 10002, 10003, 10009, 10010) else "ERROR"
        r = _result(status)
        r["error"] = f"{type(e).__name__}: {e}"
        r["t"] = time.perf_counter() - t0
        return r
    res["t"] = time.perf_counter() - t0
    return res


def _gurobi_bigm(gp, GRB, env, graph, limit, threads, sym, seed):
    """x[v,i] binary, k integer; f_v = sum_i i*x[v,i], d = f_u - f_v in [-(n-1), n-1].
    Cyclic distance <= k  <=>  -k <= d <= k  or  d >= n-k  or  d <= -(n-k), chosen by s0/s1/s2.
    M = 2n is enough for every big-M constraint (checked in tests)."""
    n, edges = graph.n, graph.edges
    ub = n // 2
    lb = min(lower_bound(graph), ub)
    M = 2 * n
    mod = gp.Model(env=env)
    mod.Params.Threads = threads
    mod.Params.TimeLimit = float(limit)
    mod.Params.Seed = int(seed)
    x = _assignment(gp, GRB, mod, n)
    f = [gp.quicksum(i * x[v, i] for i in range(n)) for v in range(n)]
    k = mod.addVar(lb=lb, ub=ub, vtype=GRB.INTEGER, name="k")
    for e, (u, v) in enumerate(edges):
        s0, s1, s2 = (mod.addVar(vtype=GRB.BINARY, name=f"s{j}_{e}") for j in range(3))
        mod.addConstr(s0 + s1 + s2 == 1)
        d = f[u] - f[v]
        mod.addConstr(d <= k + M * (1 - s0))
        mod.addConstr(d >= -k - M * (1 - s0))
        mod.addConstr(d >= n - k - M * (1 - s1))
        mod.addConstr(d <= -(n - k) + M * (1 - s2))
    if sym:
        mod.addConstr(x[0, 0] == 1)
    mod.setObjective(k, GRB.MINIMIZE)
    mod.optimize()
    size = (mod.NumVars, mod.NumConstrs)
    if mod.SolCount > 0:
        status = "OPTIMAL" if mod.Status == GRB.OPTIMAL else "FEASIBLE"
        bound = int(math.ceil(mod.ObjBound - 1e-6)) if status != "OPTIMAL" else int(round(k.X))
        return _result(status, int(round(k.X)), bound, _labeling_from(x, n), 0.0, *size)
    bound = int(math.ceil(mod.ObjBound - 1e-6)) if mod.Status == GRB.TIME_LIMIT else None
    return _result("TIMEOUT" if mod.Status == GRB.TIME_LIMIT else "ERROR", None, bound, None, 0.0, *size)


def _gurobi_window(gp, GRB, env, graph, limit, threads, sym, seed):
    """Decision loop, like the SAT benchmark: for k = lb, lb+1, ... solve the feasibility MIP
         x[u,a] <= sum_{b in W_k(a)} x[v,b]   for every edge and position a,
       W_k(a) = the 2k positions within cyclic distance k of a (a excluded).
       `limit` applies to each k separately."""
    n, edges = graph.n, graph.edges
    k = min(lower_bound(graph), n // 2)
    total_vars = total_cons = 0
    while k <= n // 2:
        mod = gp.Model(env=env)
        mod.Params.Threads = threads
        mod.Params.TimeLimit = float(limit)
        mod.Params.Seed = int(seed)
        x = _assignment(gp, GRB, mod, n)
        if k < n // 2:
            win = {a: [(a + d) % n for d in range(-k, k + 1) if d != 0] for a in range(n)}
            for u, v in edges:
                for a in range(n):
                    mod.addConstr(x[u, a] <= gp.quicksum(x[v, b] for b in win[a]))
        if sym:
            mod.addConstr(x[0, 0] == 1)
        mod.setObjective(0, GRB.MINIMIZE)
        mod.optimize()
        total_vars, total_cons = mod.NumVars, mod.NumConstrs
        if mod.SolCount > 0:
            return _result("OPTIMAL", k, k, _labeling_from(x, n), 0.0, total_vars, total_cons)
        if mod.Status == GRB.INFEASIBLE:
            k += 1
            continue
        return _result("TIMEOUT", None, k, None, 0.0, total_vars, total_cons)    # k not decided
    return _result("ERROR", None, None, None, 0.0, total_vars, total_cons)

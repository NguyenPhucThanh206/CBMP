"""Initial CBMP benchmark: minimize the cyclic bandwidth of small graphs from several
families with every encoding, one row per decision problem F_k.

  python src/benchmark.py --out results            # run (resumes if results.csv exists)
  python src/benchmark.py --out results --quick    # tiny smoke test

Each decision problem runs in its own forked process so a hard instance can be killed
at the time limit. Rows are appended to the CSV as soon as they finish.
"""
import argparse
import csv
import json
import multiprocessing as mp
import os
import platform
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.graph import (caterpillar, complete_graph, cycle_graph, hypercube, kary_tree, mesh2d,  # noqa: E402
                       mesh3d, path_graph, random_graph)
from src.solve import lower_bound, solve_decision  # noqa: E402

FIELDS = ["graph", "family", "n", "m", "max_deg", "method", "solver", "k", "status",
          "n_vars", "n_clauses", "t_encode", "t_solve", "t_total", "cb", "valid", "labeling"]

METHODS = {  # name -> (encoder, options)
    "pairwise": ("pairwise", {}),
    "order": ("order", {}),                      # threshold-window edge clauses
    "order_pairs": ("order", {"edges": "pairs"}),  # one clause per forbidden label pair
}


def instances(quick=False):
    """(name, family, graph) in increasing size inside each family."""
    out = [("path_10", "path", path_graph(10)), ("cycle_12", "cycle", cycle_graph(12)),
           ("complete_8", "complete", complete_graph(8)),
           ("mesh2d_3x3", "mesh2d", mesh2d(3, 3)), ("hypercube_3", "hypercube", hypercube(3)),
           ("kary_2_3", "kary_tree", kary_tree(2, 3)), ("caterpillar_4_2", "caterpillar", caterpillar(4, 2)),
           ("random_10_18", "random", random_graph(10, 18, seed=1))]
    if quick:
        return out
    out += [("path_20", "path", path_graph(20)), ("cycle_24", "cycle", cycle_graph(24)),
            ("complete_12", "complete", complete_graph(12)),
            ("mesh2d_3x4", "mesh2d", mesh2d(3, 4)), ("mesh2d_4x4", "mesh2d", mesh2d(4, 4)),
            ("mesh2d_5x5", "mesh2d", mesh2d(5, 5)), ("mesh2d_6x6", "mesh2d", mesh2d(6, 6)),
            ("mesh3d_2x2x3", "mesh3d", mesh3d(2, 2, 3)), ("mesh3d_3x3x3", "mesh3d", mesh3d(3, 3, 3)),
            ("hypercube_4", "hypercube", hypercube(4)), ("hypercube_5", "hypercube", hypercube(5)),
            ("kary_2_4", "kary_tree", kary_tree(2, 4)), ("kary_3_3", "kary_tree", kary_tree(3, 3)),
            ("caterpillar_6_2", "caterpillar", caterpillar(6, 2)),
            ("random_16_40", "random", random_graph(16, 40, seed=2)),
            ("random_24_60", "random", random_graph(24, 60, seed=3))]
    return out


def _worker(q, graph, k, encoding, opts, solver):
    try:
        r = solve_decision(graph, k, encoding, solver, **opts)
        q.put(("ok", r))
    except Exception as e:  # reported as an error row
        q.put(("error", f"{type(e).__name__}: {e}"))


def run_job(graph, k, method, solver, limit):
    encoding, opts = METHODS[method]
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    p = ctx.Process(target=_worker, args=(q, graph, k, encoding, opts, solver))
    t0 = time.perf_counter()
    p.start()
    p.join(limit)
    if p.is_alive():
        p.kill()
        p.join()
        return {"status": "TIMEOUT", "t_total": time.perf_counter() - t0}
    try:
        kind, payload = q.get(timeout=5)
    except Exception:
        return {"status": "ERROR", "t_total": time.perf_counter() - t0, "labeling": "worker died"}
    if kind == "error":
        return {"status": "ERROR", "t_total": time.perf_counter() - t0, "labeling": payload}
    r = payload
    row = {"status": r.status, "n_vars": r.n_vars, "n_clauses": r.n_clauses,
           "t_encode": round(r.t_encode, 6), "t_solve": round(r.t_solve, 6),
           "t_total": round(r.t_encode + r.t_solve, 6)}
    if r.status == "SAT":
        from src.cyclic import cyclic_bandwidth
        row["cb"] = cyclic_bandwidth(graph, r.labeling)
        row["valid"] = r.valid
        row["labeling"] = " ".join(f"{v}:{r.labeling[v]}" for v in sorted(r.labeling))
    return row


def load_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results")
    ap.add_argument("--limit", type=float, default=60.0, help="seconds per decision problem")
    ap.add_argument("--solvers", nargs="+", default=["cadical195", "glucose4"])
    ap.add_argument("--methods", nargs="+", default=list(METHODS), choices=list(METHODS))
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "results.csv")
    rows = load_rows(path)
    done = {(r["graph"], r["method"], r["solver"], int(r["k"])): r for r in rows}
    new_file = not os.path.exists(path)
    with open(os.path.join(args.out, "meta.json"), "a") as f:
        import pysat
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": sys.argv[1:],
                            "python": platform.python_version(), "platform": platform.platform(),
                            "cpus": os.cpu_count(), "python-sat": pysat.__version__,
                            "limit": args.limit}) + "\n")

    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new_file:
            w.writeheader()
        for name, family, g in instances(args.quick):
            for method in args.methods:
                for solver in args.solvers:
                    k = lower_bound(g)
                    while k <= g.n // 2:
                        key = (name, method, solver, k)
                        if key in done:
                            row = done[key]
                        else:
                            row = {"graph": name, "family": family, "n": g.n, "m": g.m,
                                   "max_deg": g.max_degree(), "method": method, "solver": solver, "k": k}
                            row.update(run_job(g, k, method, solver, args.limit))
                            w.writerow({f: row.get(f, "") for f in FIELDS})
                            fh.flush()
                            print(f"{name:16s} {method:12s} {solver:10s} k={k} {row['status']} "
                                  f"{float(row.get('t_total') or 0):.3f}s", flush=True)
                        if row["status"] != "UNSAT":
                            break
                        k += 1


if __name__ == "__main__":
    main()

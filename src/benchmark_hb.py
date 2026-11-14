import argparse
import csv
import json
import multiprocessing as mp
import os
import platform
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.benchmark as B  # noqa: E402
from src.graph import read_graph  # noqa: E402
from src.solve import lower_bound  # noqa: E402

# name -> (encoder, options); added at run time so benchmark.py stays untouched
B.METHODS.update({
    "pairwise_window": ("pairwise", {"edges": "window"}),
    "pairwise_window_sym": ("pairwise", {"edges": "window", "sym": True}),
    "pairwise_window_seq": ("pairwise", {"edges": "window", "amo": "seqcounter"}),   # AMO ablation
    "pairwise_window_ladder": ("pairwise", {"edges": "window", "amo": "ladder"}),
})
DEFAULT_METHODS = ["pairwise_window", "pairwise_window_sym", "order"]


def run_job(graph, k, method, solver, limit):
    """Same as B.run_job but portable: 'fork' on Linux/macOS, 'spawn' on Windows."""
    encoding, opts = B.METHODS[method]
    ctx = mp.get_context("fork" if "fork" in mp.get_all_start_methods() else "spawn")
    q = ctx.Queue()
    p = ctx.Process(target=B._worker, args=(q, graph, k, encoding, opts, solver))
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


def hb_instances(matrix_dir, max_n):
    """All .mtx files below matrix_dir (they may sit inside folders named like the matrix)."""
    found = {}
    for dp, _, files in os.walk(matrix_dir):
        for f in files:
            if f.lower().endswith(".mtx"):
                name = os.path.splitext(f)[0].lower().replace("__", "_")
                found.setdefault(name, os.path.join(dp, f))
    out = []
    for name, path in found.items():
        g = read_graph(path)
        if g.n <= max_n:
            out.append((name, "harwell_boeing", g))
    return sorted(out, key=lambda t: (t[2].n, t[0]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["hb", "synthetic"], default="hb")
    ap.add_argument("--matrix-dir", default="matrix")
    ap.add_argument("--max-n", type=int, default=60, help="only HB graphs with at most this many vertices")
    ap.add_argument("--out", default="results_hb")
    ap.add_argument("--limit", type=float, default=600.0, help="seconds per decision problem")
    ap.add_argument("--solvers", nargs="+", default=["cadical195"])
    ap.add_argument("--methods", nargs="+", default=DEFAULT_METHODS, choices=list(B.METHODS))
    args = ap.parse_args(argv)

    insts = hb_instances(args.matrix_dir, args.max_n) if args.set == "hb" else B.instances(False)
    if not insts:
        sys.exit(f"no instances found (looked for .mtx under {args.matrix_dir!r})")
    print(f"{len(insts)} graphs: " + ", ".join(f"{n}(n={g.n})" for n, _, g in insts), flush=True)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "results.csv")
    rows = B.load_rows(path)
    done = {(r["graph"], r["method"], r["solver"], int(r["k"])): r for r in rows}
    new_file = not os.path.exists(path)
    import pysat
    with open(os.path.join(args.out, "meta.json"), "a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": sys.argv[1:],
                            "python": platform.python_version(), "platform": platform.platform(),
                            "cpus": os.cpu_count(), "python-sat": pysat.__version__,
                            "limit": args.limit, "set": args.set}) + "\n")

    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, B.FIELDS)
        if new_file:
            w.writeheader()
        for name, family, g in insts:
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
                            w.writerow({fld: row.get(fld, "") for fld in B.FIELDS})
                            fh.flush()
                            print(f"{name:14s} {method:22s} {solver:10s} k={k} {row['status']} "
                                  f"{float(row.get('t_total') or 0):.2f}s", flush=True)
                        if row["status"] != "UNSAT":
                            break
                        k += 1


if __name__ == "__main__":
    main()
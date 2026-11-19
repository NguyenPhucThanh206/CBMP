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

from src.cyclic import cyclic_bandwidth  # noqa: E402
from src.instances import instances  # noqa: E402  (registry; re-exported for other modules)
from src.solve import lower_bound, solve_decision  # noqa: E402

# peak_mb/conflicts/decisions were appended after the first results.csv was written; that
# file keeps its old header and readers fill the missing cells with "".
FIELDS = ["graph", "family", "n", "m", "max_deg", "method", "solver", "k", "status",
          "n_vars", "n_clauses", "t_encode", "t_solve", "t_total", "cb", "valid", "labeling",
          "peak_mb", "conflicts", "decisions"]

METHODS = {  # name -> (encoder, options)
    "pairwise": ("pairwise", {}),
    "order": ("order", {}),                      # threshold-window edge clauses
    "order_pairs": ("order", {"edges": "pairs"}),  # one clause per forbidden label pair
}


def peak_mb():
    """Peak resident set size of this process in MiB (ru_maxrss is in KiB on Linux)."""
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)
    except Exception:
        return ""


def _worker(q, graph, k, encoding, opts, solver):
    try:
        r = solve_decision(graph, k, encoding, solver, use_timer=True, **opts)
        q.put(("ok", r, peak_mb()))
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
        kind, payload, *rest = q.get(timeout=5)
    except Exception:
        return {"status": "ERROR", "t_total": time.perf_counter() - t0, "labeling": "worker died"}
    if kind == "error":
        return {"status": "ERROR", "t_total": time.perf_counter() - t0, "labeling": payload}
    r = payload
    stats = r.stats or {}
    row = {"status": r.status, "n_vars": r.n_vars, "n_clauses": r.n_clauses,
           "t_encode": round(r.t_encode, 6), "t_solve": round(r.t_solve, 6),
           "t_total": round(r.t_encode + r.t_solve, 6),
           "peak_mb": rest[0] if rest else "",
           "conflicts": stats.get("conflicts", ""),
           "decisions": stats.get("decisions", "")}
    if r.status == "SAT":
        row["cb"] = cyclic_bandwidth(graph, r.labeling)
        row["valid"] = r.valid
        row["labeling"] = " ".join(f"{v}:{r.labeling[v]}" for v in sorted(r.labeling))
    return row


def load_rows(path):
    """Rows of an existing CSV; columns missing from an older header read as ""."""
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def csv_header(path, fields=FIELDS):
    """Header of an existing file (older files lack the newest columns), else `fields`."""
    if os.path.exists(path):
        with open(path, newline="") as f:
            first = next(csv.reader(f), None)
            if first:
                return first
    return list(fields)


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
    header = csv_header(path)
    with open(os.path.join(args.out, "meta.json"), "a") as f:
        import pysat
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": sys.argv[1:],
                            "python": platform.python_version(), "platform": platform.platform(),
                            "cpus": os.cpu_count(), "python-sat": pysat.__version__,
                            "limit": args.limit}) + "\n")

    with open(path, "a", newline="") as fh:
        w = csv.writer(fh)
        if not rows:
            w.writerow(header)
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
                            w.writerow([row.get(f, "") for f in header])
                            fh.flush()
                            print(f"{name:16s} {method:12s} {solver:10s} k={k} {row['status']} "
                                  f"{float(row.get('t_total') or 0):.3f}s", flush=True)
                        if row["status"] != "UNSAT":
                            break
                        k += 1


if __name__ == "__main__":
    main()

"""Compare the bottom-up iterative minimizer with the top-down incremental one.

  python src/measure_incremental.py --out results --reps 3 --limit 60
  python src/measure_incremental.py --out results --quick      # tiny smoke test

Every run is one (graph, method, symmetry, mode, rep) cell in its own forked process,
killed at --limit seconds so a hard instance cannot stall the measurement. Rows are
appended to results/incremental.csv as they finish, so the run resumes after an
interruption. results/incremental_summary.csv holds the per-cell medians, the IQR and the
speedup against the iterative baseline; results/incremental_meta.json records the commit,
the CPU and the solver versions.

Incremental rows always use the exact-label ("pairs") edge clauses, because the
threshold-window clauses of Section 5.2 are not nested as k decreases. Only the pairwise
and order_pairs baselines are therefore directly comparable with them; order_window is
measured as an iterative reference point.
"""
import argparse
import csv
import json
import multiprocessing as mp
import os
import platform
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cyclic import cyclic_bandwidth, is_labeling  # noqa: E402
from src.graph import hypercube, mesh2d, mesh3d, random_graph  # noqa: E402
from src.solve import STAT_KEYS, minimize, minimize_incremental  # noqa: E402

FIELDS = ["graph", "n", "m", "method", "encoding", "edges", "symmetry", "mode", "rep",
          "k", "status", "n_vars", "n_clauses", "t_encode", "t_solve", "t_total",
          "cb", "valid", "conflicts", "decisions", "propagations", "restarts", "note"]

SUMMARY_FIELDS = ["graph", "method", "symmetry", "mode", "runs", "sat_runs", "k", "k_match",
                  "median_t", "iqr_t", "min_t", "max_t", "median_conflicts", "median_decisions",
                  "speedup"]

CONFIGS = [  # label, encoder, encoder options, modes that are fair for this encoder
    ("pairwise", "pairwise", {}, ("iterative", "incremental")),
    ("order_pairs", "order", {"edges": "pairs"}, ("iterative", "incremental")),
    ("order_window", "order", {}, ("iterative",)),
]
SYMMETRIES = ("none", "fix1", "fix1+reflect")
SOLVER = "cadical195"


def instances(quick=False):
    if quick:
        return [("mesh2d_3x3", mesh2d(3, 3))]
    return [("mesh2d_5x5", mesh2d(5, 5)), ("mesh2d_6x6", mesh2d(6, 6)),
            ("mesh3d_3x3x3", mesh3d(3, 3, 3)), ("hypercube_5", hypercube(5)),
            ("random_24_60", random_graph(24, 60, seed=3))]


def _run(graph, encoding, opts, symmetry, mode):
    if mode == "incremental":
        r = minimize_incremental(graph, encoding, SOLVER, symmetry, **opts)
        return {"k": r.k, "status": "SAT", "n_vars": r.n_vars, "n_clauses": r.n_clauses,
                "t_encode": r.t_encode, "t_solve": r.t_solve, "t_total": r.t_total,
                "cb": cyclic_bandwidth(graph, r.labeling),
                "valid": bool(r.valid) and is_labeling(graph, r.labeling), **r.stats}
    k, lab, hist = minimize(graph, encoding, SOLVER, use_timer=True, symmetry=symmetry, **opts)
    stats = {key: sum(h.stats.get(key, 0) for h in hist if h.stats) for key in STAT_KEYS}
    return {"k": k, "status": "SAT", "n_vars": hist[-1].n_vars, "n_clauses": hist[-1].n_clauses,
            "t_encode": sum(h.t_encode for h in hist), "t_solve": sum(h.t_solve for h in hist),
            "t_total": sum(h.t_encode + h.t_solve for h in hist),
            "cb": cyclic_bandwidth(graph, lab),
            "valid": bool(hist[-1].valid) and is_labeling(graph, lab), **stats}


def _worker(q, graph, encoding, opts, symmetry, mode):
    try:
        q.put(("ok", _run(graph, encoding, opts, symmetry, mode)))
    except Exception as e:  # reported as an ERROR row
        q.put(("error", f"{type(e).__name__}: {e}"))


def run_cell(graph, encoding, opts, symmetry, mode, limit):
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    p = ctx.Process(target=_worker, args=(q, graph, encoding, opts, symmetry, mode))
    t0 = time.perf_counter()
    p.start()
    p.join(limit)
    if p.is_alive():
        p.kill()
        p.join()
        return {"status": "TIMEOUT", "t_total": round(time.perf_counter() - t0, 6)}
    try:
        kind, payload = q.get(timeout=5)
    except Exception:
        return {"status": "ERROR", "t_total": round(time.perf_counter() - t0, 6),
                "note": "worker died without a result"}
    if kind == "error":
        return {"status": "ERROR", "t_total": round(time.perf_counter() - t0, 6), "note": payload}
    return payload


def load_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _quantile(values, q):
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def _round(value, digits=4):
    return "" if value == "" else round(value, digits)


def _cpu():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _pysat_version():
    import pysat
    return pysat.__version__


def summarize(rows, out_path):
    cells = {}
    for r in rows:
        cells.setdefault((r["graph"], r["method"], r["symmetry"], r["mode"]), []).append(r)

    def agg(key):
        rs = cells.get(key)
        if not rs:
            return None
        good = [r for r in rs if r["status"] == "SAT"]
        times = [_num(r["t_total"]) for r in good]
        return {"runs": len(rs), "sat_runs": len(good),
                "k": _int(good[0]["k"]) if good else "",
                "median": _quantile(times, 0.5) if times else "",
                "iqr": (_quantile(times, 0.75) - _quantile(times, 0.25)) if times else "",
                "min": min(times) if times else "", "max": max(times) if times else "",
                "conflicts": (_quantile([_int(r["conflicts"]) for r in good], 0.5)
                              if good else ""),
                "decisions": (_quantile([_int(r["decisions"]) for r in good], 0.5)
                              if good else "")}

    out = []
    for key in sorted(cells):
        graph, method, symmetry, mode = key
        a = agg(key)
        base = agg((graph, method, symmetry, "iterative"))
        rec = {"graph": graph, "method": method, "symmetry": symmetry, "mode": mode,
               "runs": a["runs"], "sat_runs": a["sat_runs"], "k": a["k"], "k_match": "",
               "median_t": _round(a["median"]), "iqr_t": _round(a["iqr"]),
               "min_t": _round(a["min"]), "max_t": _round(a["max"]),
               "median_conflicts": a["conflicts"], "median_decisions": a["decisions"],
               "speedup": ""}
        if mode == "incremental" and base is not None:
            rec["k_match"] = "yes" if a["k"] != "" and base["k"] == a["k"] else "no"
            if a["median"] and base["median"]:
                rec["speedup"] = round(base["median"] / a["median"], 2)
        out.append(rec)

    with open(out_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, SUMMARY_FIELDS)
        w.writeheader()
        for rec in out:
            w.writerow(rec)

    index = {(r["graph"], r["method"], r["symmetry"], r["mode"]): r for r in out}
    print("\n== median wall clock per configuration (seconds) ==")
    print(f"{'graph':14s} {'method':12s} {'symmetry':12s} {'iter':>9s} {'incr':>9s} "
          f"{'speedup':>8s}  {'k':>3s} match")
    for rec in out:
        if rec["mode"] != "incremental":
            continue
        base = index.get((rec["graph"], rec["method"], rec["symmetry"], "iterative"))
        it = "" if base is None else base["median_t"]
        sp = f"{rec['speedup']:.2f}x" if rec["speedup"] != "" else "n/a"
        print(f"{rec['graph']:14s} {rec['method']:12s} {rec['symmetry']:12s} {it!s:>9s} "
              f"{rec['median_t']!s:>9s} {sp:>8s}  {rec['k']!s:>3s} {rec['k_match']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--limit", type=float, default=60.0, help="seconds per run")
    ap.add_argument("--methods", nargs="+", default=[c[0] for c in CONFIGS],
                    choices=[c[0] for c in CONFIGS])
    ap.add_argument("--symmetries", nargs="+", default=list(SYMMETRIES), choices=list(SYMMETRIES))
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "incremental.csv")
    rows = load_rows(path)
    done = {(r["graph"], r["method"], r["symmetry"], r["mode"], _int(r["rep"]))
            for r in rows if r["status"] != "TIMEOUT"}
    new_file = not os.path.exists(path)

    meta = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": sys.argv[1:],
            "commit": _commit(), "python": platform.python_version(),
            "platform": platform.platform(), "cpu": _cpu(), "cpus": os.cpu_count(),
            "python-sat": _pysat_version(), "solver": SOLVER, "limit": args.limit,
            "reps": args.reps}
    with open(os.path.join(args.out, "incremental_meta.json"), "w") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
        f.write("\n")

    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new_file:
            w.writeheader()
        for name, g in instances(args.quick):
            for label, encoding, opts, modes in CONFIGS:
                if label not in args.methods:
                    continue
                for symmetry in args.symmetries:
                    for mode in modes:
                        for rep in range(1, args.reps + 1):
                            if (name, label, symmetry, mode, rep) in done:
                                continue
                            row = {"graph": name, "n": g.n, "m": g.m, "method": label,
                                   "encoding": encoding, "edges": opts.get("edges", ""),
                                   "symmetry": symmetry, "mode": mode, "rep": rep}
                            row.update(run_cell(g, encoding, opts, symmetry, mode, args.limit))
                            w.writerow({f: row.get(f, "") for f in FIELDS})
                            fh.flush()
                            print(f"{name:14s} {label:12s} {symmetry:12s} {mode:11s} rep{rep} "
                                  f"{row['status']:7s} k={row.get('k', '')} "
                                  f"{_num(row.get('t_total')):8.3f}s", flush=True)
                            rows.append({f: str(row.get(f, "")) for f in FIELDS})

    summarize(rows, os.path.join(args.out, "incremental_summary.csv"))


if __name__ == "__main__":
    main()

"""Benchmark of CP-SAT and Gurobi on the same graphs as the SAT benchmarks.

  python src/benchmark_cp.py --set synthetic --methods cpsat gurobi_bigm gurobi_window --limit 60 --out results_cp_syn
  python src/benchmark_cp.py --set hb --max-n 60 --methods cpsat gurobi_bigm --limit 600 --out results_cp_hb \
      --grb-license gurobi.lic

Runs in-process (each solver enforces its own time limit), one row per (graph, method),
resumes if results.csv exists. Needs: pip install ortools gurobipy
"""
import argparse
import csv
import json
import os
import platform
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.benchmark as B                      # noqa: E402
from src.benchmark_hb import hb_instances      # noqa: E402
from src.cp_models import solve_cpsat, solve_gurobi  # noqa: E402
from src.cyclic import cyclic_bandwidth, is_labeling  # noqa: E402

FIELDS = ["graph", "family", "n", "m", "max_deg", "method", "k", "bound", "status", "t_total",
          "cb", "valid", "n_vars", "n_cons", "workers", "limit", "error", "labeling"]


def run(method, graph, limit, workers, license_file):
    if method == "cpsat":
        return solve_cpsat(graph, limit=limit, workers=workers)
    if method == "cpsat_nosym":
        return solve_cpsat(graph, limit=limit, workers=workers, sym=False)
    if method == "gurobi_bigm":
        return solve_gurobi(graph, "bigm", limit=limit, threads=workers, license_file=license_file)
    if method == "gurobi_window":
        return solve_gurobi(graph, "window", limit=limit, threads=workers, license_file=license_file)
    raise ValueError(method)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["hb", "synthetic"], default="synthetic")
    ap.add_argument("--matrix-dir", default="matrix")
    ap.add_argument("--max-n", type=int, default=60)
    ap.add_argument("--out", default="results_cp")
    ap.add_argument("--limit", type=float, default=600.0)
    ap.add_argument("--workers", type=int, default=1, help="threads for CP-SAT / Gurobi (1 = fair vs SAT)")
    ap.add_argument("--methods", nargs="+", default=["cpsat", "gurobi_bigm"],
                    choices=["cpsat", "cpsat_nosym", "gurobi_bigm", "gurobi_window"])
    ap.add_argument("--grb-license", default=None, help="path to gurobi.lic (or set GRB_LICENSE_FILE)")
    args = ap.parse_args(argv)

    insts = hb_instances(args.matrix_dir, args.max_n) if args.set == "hb" else B.instances(False)
    if not insts:
        sys.exit("no instances found")
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "results.csv")
    done = {(r["graph"], r["method"]) for r in B.load_rows(path)}
    new_file = not os.path.exists(path)
    with open(os.path.join(args.out, "meta.json"), "a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": sys.argv[1:],
                            "python": platform.python_version(), "platform": platform.platform(),
                            "cpus": os.cpu_count(), "limit": args.limit, "workers": args.workers}) + "\n")

    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new_file:
            w.writeheader()
        for name, family, g in insts:
            for method in args.methods:
                if (name, method) in done:
                    continue
                r = run(method, g, args.limit, args.workers, args.grb_license)
                row = {"graph": name, "family": family, "n": g.n, "m": g.m, "max_deg": g.max_degree(),
                       "method": method, "k": r["k"], "bound": r["bound"], "status": r["status"],
                       "t_total": round(r["t"], 3), "n_vars": r["n_vars"], "n_cons": r["n_cons"],
                       "workers": args.workers, "limit": args.limit, "error": r.get("error", "")}
                if r["labeling"] is not None:
                    lab = r["labeling"]
                    row["cb"] = cyclic_bandwidth(g, lab)
                    row["valid"] = is_labeling(g, lab) and row["cb"] <= r["k"]
                    row["labeling"] = " ".join(f"{v}:{lab[v]}" for v in sorted(lab))
                w.writerow({fld: row.get(fld, "") for fld in FIELDS})
                fh.flush()
                print(f"{name:16s} {method:14s} {r['status']:13s} k={r['k']} bound={r['bound']} "
                      f"{r['t']:.2f}s {r.get('error', '')}", flush=True)


if __name__ == "__main__":
    main()

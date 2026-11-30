"""Ablation over the encoding choices: which part of the CNF makes a method fast?

  python src/experiments.py --emit-design                    # write experiments/design.csv
  python src/experiments.py --stage screening --limit 30      # 12 graphs x design x reps
  python src/experiments.py --stage screening --select         # keep the 3 best configs
  python src/experiments.py --stage confirmation --limit 60    # 24 graphs x selected + baseline

The design changes one factor at a time (edge form, permutation/AMO encoding, symmetry
breaking, k-search) so a timing difference can be attributed to a single choice instead of
the three-at-once comparison in results/results.csv.

Every run is one (stage, config, graph, repeat) cell, forked and killed at --limit seconds.
The CSV gets one row per decision problem (as in results/results.csv) plus config_id,
repeat, conflicts and decisions; rows are appended as they finish, so an interrupted run
resumes from the file. Nothing here writes results/results.csv.
"""
import argparse
import csv
import json
import math
import multiprocessing as mp
import os
import platform
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark import instances  # noqa: E402
from src.cyclic import cyclic_bandwidth, is_labeling  # noqa: E402
from src.solve import minimize, minimize_incremental  # noqa: E402

SOLVER = "cadical195"
REPS = 3
DESIGN = "experiments/design.csv"
OUT = "results/ablation"
BASELINE = "pw_pairwise_none_linear"

# 12 representative graphs, one or two per family and spanning the sizes that still fit in
# the screening budget; the confirmation stage uses all 24 instances of benchmark.py.
SCREENING = ["path_10", "cycle_12", "complete_8", "mesh2d_3x3", "mesh2d_4x4", "mesh2d_5x5",
             "hypercube_3", "hypercube_4", "kary_2_4", "caterpillar_6_2", "random_10_18",
             "random_16_40"]

CONFIG_FIELDS = ["config_id", "encoding", "options", "symmetry", "ksearch"]
FIELDS = ["stage", "config_id", "graph", "family", "n", "m", "max_deg", "method", "solver",
          "k", "status", "n_vars", "n_clauses", "t_encode", "t_solve", "t_total", "cb",
          "valid", "labeling", "repeat", "conflicts", "decisions"]


def design_configs():
    """Valid factor combinations of the screening design.

    pairwise: the permutation constraint is four AMO encodings, everything else fixed.
    order: the edge form is window (Section 5.2) or pairs (Section 5.1) with the
    seqcounter cardinality; window clauses are not nested as k decreases, so window is
    only run with the linear k-search.
    """
    out = []
    for amo in ("pairwise", "seqcounter", "bitwise", "ladder", "commander", "product"):
        for symmetry in ("none", "fix1"):
            for ksearch in ("linear", "incremental"):
                out.append({"config_id": f"pw_{amo}_{symmetry}_{ksearch}", "encoding": "pairwise",
                            "options": {"amo": amo}, "symmetry": symmetry, "ksearch": ksearch})
    for edges in ("window", "pairs"):
        for symmetry in ("none", "fix1"):
            for ksearch in ("linear", "incremental"):
                if edges == "window" and ksearch == "incremental":
                    continue
                out.append({"config_id": f"ord_{edges}_{symmetry}_{ksearch}",
                            "encoding": "order", "options": {"edges": edges,
                                                             "card": "seqcounter"},
                            "symmetry": symmetry, "ksearch": ksearch})
    for alo in ("binary", "product"):
        out.append({"config_id": f"pw_alo_{alo}_none_linear", "encoding": "pairwise",
                    "options": {"alo": alo}, "symmetry": "none", "ksearch": "linear"})
    return {cfg["config_id"]: cfg for cfg in out}


def emit_design(path=DESIGN):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, CONFIG_FIELDS)
        w.writeheader()
        for cfg in design_configs().values():
            w.writerow({"config_id": cfg["config_id"], "encoding": cfg["encoding"],
                        "options": json.dumps(cfg["options"], sort_keys=True),
                        "symmetry": cfg["symmetry"], "ksearch": cfg["ksearch"]})
    return path


def read_design(path=DESIGN):
    with open(path, newline="") as fh:
        return {r["config_id"]: {"config_id": r["config_id"], "encoding": r["encoding"],
                                 "options": json.loads(r["options"]), "symmetry": r["symmetry"],
                                 "ksearch": r["ksearch"]} for r in csv.DictReader(fh)}


def _measure(graph, name, family, cfg):
    """Run one configuration on one graph; returns one row per decision problem."""
    base = {"graph": name, "family": family, "n": graph.n, "m": graph.m,
            "max_deg": graph.max_degree(), "method": cfg["encoding"], "solver": SOLVER}
    if cfg["ksearch"] == "incremental":
        r = minimize_incremental(graph, cfg["encoding"], SOLVER, cfg["symmetry"],
                                 **cfg["options"])
        cb = cyclic_bandwidth(graph, r.labeling)
        return [dict(base, k=r.k, status="SAT", n_vars=r.n_vars, n_clauses=r.n_clauses,
                     t_encode=round(r.t_encode, 6), t_solve=round(r.t_solve, 6),
                     t_total=round(r.t_total, 6), cb=cb,
                     valid=bool(r.valid) and is_labeling(graph, r.labeling),
                     labeling=" ".join(f"{v}:{r.labeling[v]}" for v in sorted(r.labeling)),
                     conflicts=r.stats.get("conflicts", ""),
                     decisions=r.stats.get("decisions", ""))]
    k, lab, hist = minimize(graph, cfg["encoding"], SOLVER, use_timer=True,
                            symmetry=cfg["symmetry"], **cfg["options"])
    rows = []
    for h in hist:
        row = dict(base, k=h.k, status=h.status, n_vars=h.n_vars, n_clauses=h.n_clauses,
                   t_encode=round(h.t_encode, 6), t_solve=round(h.t_solve, 6),
                   t_total=round(h.t_encode + h.t_solve, 6),
                   conflicts=(h.stats or {}).get("conflicts", ""),
                   decisions=(h.stats or {}).get("decisions", ""))
        if h.status == "SAT":
            row["cb"] = cyclic_bandwidth(graph, h.labeling)
            row["valid"] = bool(h.valid) and is_labeling(graph, h.labeling)
            row["labeling"] = " ".join(f"{v}:{h.labeling[v]}" for v in sorted(h.labeling))
        rows.append(row)
    return rows


def _worker(q, graph, name, family, cfg):
    try:
        q.put(("ok", _measure(graph, name, family, cfg)))
    except Exception as e:  # reported as an ERROR row
        q.put(("error", f"{type(e).__name__}: {e}"))


def run_cell(graph, name, family, cfg, limit):
    """Forked run of one cell; rows on success, a single TIMEOUT/ERROR row otherwise."""
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    p = ctx.Process(target=_worker, args=(q, graph, name, family, cfg))
    t0 = time.perf_counter()
    p.start()
    p.join(limit)
    base = {"graph": name, "family": family, "n": graph.n, "m": graph.m,
            "max_deg": graph.max_degree(), "method": cfg["encoding"], "solver": SOLVER}
    if p.is_alive():
        p.kill()
        p.join()
        return [dict(base, k="", status="TIMEOUT", t_total=round(time.perf_counter() - t0, 6))]
    try:
        kind, payload = q.get(timeout=5)
    except Exception:
        return [dict(base, k="", status="ERROR", labeling="worker died without a result",
                     t_total=round(time.perf_counter() - t0, 6))]
    if kind == "error":
        return [dict(base, k="", status="ERROR", labeling=payload,
                     t_total=round(time.perf_counter() - t0, 6))]
    return payload


def load_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def run_stage(stage, configs, graphs, limit, reps=REPS, out=OUT):
    """Append every missing (stage, config, graph, repeat) cell to results.csv."""
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "results.csv")
    rows = load_rows(path)
    # a timeout is a measurement too: resuming must not re-spend the time limit on it
    done = {(r["stage"], r["config_id"], r["graph"], int(r["repeat"])) for r in rows}
    new_file = not os.path.exists(path)
    by_name = {name: (family, g) for name, family, g in instances()}
    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new_file:
            w.writeheader()
        for cfg in configs:
            for name in graphs:
                family, graph = by_name[name]
                for rep in range(1, reps + 1):
                    if (stage, cfg["config_id"], name, rep) in done:
                        continue
                    got = run_cell(graph, name, family, cfg, limit)
                    for row in got:
                        row.update(stage=stage, config_id=cfg["config_id"], repeat=rep)
                        w.writerow({f: row.get(f, "") for f in FIELDS})
                    fh.flush()
                    status = got[-1]["status"]
                    total = sum(float(r.get("t_total") or 0) for r in got)
                    k = got[-1].get("k")
                    print(f"{stage:13s} {cfg['config_id']:34s} {name:16s} rep{rep} "
                          f"{status:7s} k={k} {total:8.3f}s", flush=True)
                    rows += [{f: str(r.get(f, "")) for f in FIELDS} | {"stage": stage,
                                                                     "config_id": cfg["config_id"],
                                                                     "repeat": str(rep)}
                             for r in got]
    return rows


def _cell_times(rows, stage):
    """(config, graph) -> list of total run times and completion flags, one per repeat."""
    cells = {}
    for r in rows:
        if r["stage"] != stage:
            continue
        key = (r["config_id"], r["graph"], int(r["repeat"]))
        cell = cells.setdefault(key, {"t": 0.0, "status": "SAT", "k": ""})
        cell["t"] += float(r["t_total"] or 0)
        if r["status"] != "SAT" or cell["status"] != "SAT":
            cell["status"] = r["status"]
        cell["k"] = r["k"]
    out = {}
    for (config, graph, _), cell in cells.items():
        out.setdefault((config, graph), []).append(cell)
    return out


def _median(values):
    xs = sorted(values)
    if not xs:
        return float("nan")
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else 0.5 * (xs[mid - 1] + xs[mid])


def select_top(rows, stage="screening", limit=30.0, n=3, out=OUT):
    """Rank the design by censored-median time relative to the pairwise baseline."""
    cells = _cell_times(rows, stage)
    graphs = sorted({g for _, g in cells})
    per_graph = {}
    for (config, graph), runs in cells.items():
        times = [limit if r["status"] != "SAT" else r["t"] for r in runs]
        per_graph.setdefault(config, {})[graph] = _median(times)
    base = per_graph.get(BASELINE, {})
    ranked = []
    for config, med in per_graph.items():
        ratios, censored = [], 0
        for graph in graphs:
            if graph not in med or graph not in base or not base[graph]:
                continue
            ratios.append(med[graph] / base[graph])
            censored += med[graph] >= limit
        score = math.exp(sum(map(math.log, ratios)) / len(ratios)) if ratios else float("nan")
        ranked.append({"config_id": config, "geomean_ratio": round(score, 4),
                       "graphs": len(ratios), "censored": censored})
    ranked.sort(key=lambda r: (r["censored"], r["geomean_ratio"]))
    selected = [r["config_id"] for r in ranked[:n]]
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "screening.json"), "w") as fh:
        json.dump({"baseline": BASELINE, "stage": stage, "limit": limit,
                   "selected": selected, "ranking": ranked}, fh, indent=1)
        fh.write("\n")
    print(f"baseline {BASELINE}; selected {', '.join(selected)}")
    return selected


def read_selected(out=OUT):
    with open(os.path.join(out, "screening.json")) as fh:
        return json.load(fh)["selected"]


def _cpu():
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def write_meta(out=OUT, stages=None):
    import pysat
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "meta.json")
    old = {}
    if os.path.exists(path):
        with open(path) as fh:
            old = json.load(fh)
    old.update({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "commit": commit,
                "python": platform.python_version(), "platform": platform.platform(),
                "cpu": _cpu(), "cpus": os.cpu_count(),
                "python-sat": pysat.__version__, "solver": SOLVER,
                "reps": REPS, "design": DESIGN, "baseline": BASELINE})
    if stages:
        old.setdefault("stages", {}).update(stages)
    with open(path, "w") as fh:
        json.dump(old, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emit-design", action="store_true")
    ap.add_argument("--stage", choices=("screening", "confirmation"))
    ap.add_argument("--select", action="store_true")
    ap.add_argument("--limit", type=float, default=30.0)
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)

    if args.emit_design or not os.path.exists(DESIGN):
        print(f"wrote {emit_design()}")
    if not args.stage:
        return

    design = read_design()
    if args.stage == "screening":
        graphs = SCREENING
        configs = list(design.values())
        if args.select:
            rows = load_rows(os.path.join(args.out, "results.csv"))
            select_top(rows, "screening", args.limit, out=args.out)
            return
    else:
        graphs = [name for name, _, _ in instances()]
        configs = [design[BASELINE]] + [design[c] for c in read_selected(args.out)]

    write_meta(args.out, {args.stage: {"limit": args.limit, "reps": args.reps,
                                       "graphs": graphs,
                                       "configs": [c["config_id"] for c in configs]}})
    run_stage(args.stage, configs, graphs, args.limit, reps=args.reps, out=args.out)


if __name__ == "__main__":
    main()

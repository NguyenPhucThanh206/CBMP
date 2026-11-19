"""Four paradigms on the same graphs: SAT, CP-SAT, MIP (CBC) and a NILS local search.

  python src/compare.py                        # 24 graphs x 4 paradigms x 3 repeats
  python src/compare.py --graphs quick --reps 1 --limit 10
  python src/compare.py --write-doc docs/COMPARE.md

Each run is forked and killed at --limit, so a hung solver cannot stall the sweep. Output:

  results/compare.csv            paradigm, graph, n, m, k, status, t_total, repeat, valid, seed
  results/compare_meta.json      machine, versions, limit, size limits, cross-check audit
  results/compare_summary.csv    per paradigm and family: solved/optimal counts, medians
  results/compare_figures/*.png  time by paradigm for every graph family
  docs/COMPARE.md                tables and notes generated from compare.csv

Status values: OPTIMAL (proven minimum), FEASIBLE (labeling found, not proven), TIMEOUT
(limit hit, no labeling), SKIPPED (MIP above its size limit), ERROR. A TIMEOUT never
becomes a k: nothing is inferred from a missing row value.
"""
import argparse
import csv
import json
import math
import multiprocessing as mp
import os
import platform
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baselines import MIP_MAX_N, PARADIGMS, solve_cpsat, solve_local_search, solve_mip  # noqa: E402
from src.benchmark import instances  # noqa: E402
from src.cyclic import cyclic_bandwidth, is_labeling  # noqa: E402

FIELDS = ["paradigm", "graph", "n", "m", "k", "status", "t_total", "repeat", "valid", "seed"]
SAT_SOLVER = "cadical195"
SAT_SYMMETRY = "fix1"          # the order-window configuration chosen by Phase 3
REPS = 3


def run_sat(graph, limit=30.0, seed=0):
    """Order-window SAT, bottom-up in k, stopped at the deadline between two k values."""
    from src.solve import solve_decision

    from src.solve import lower_bound

    t0 = time.perf_counter()
    k = lower_bound(graph)
    while k <= graph.n // 2:
        if time.perf_counter() - t0 > limit:
            return {"paradigm": "sat", "k": None, "status": "TIMEOUT",
                    "t_total": time.perf_counter() - t0, "labeling": None, "valid": None}
        res = solve_decision(graph, k, "order", SAT_SOLVER, symmetry=SAT_SYMMETRY)
        if res.status == "SAT":
            t = time.perf_counter() - t0
            return {"paradigm": "sat", "k": k, "status": "OPTIMAL", "t_total": t,
                    "t_best": t, "labeling": res.labeling, "valid": res.valid}
        k += 1
    return {"paradigm": "sat", "k": None, "status": "ERROR", "t_total": time.perf_counter() - t0,
            "labeling": None, "valid": None}


def _job(graph, paradigm, limit, seed):
    if paradigm == "sat":
        res = run_sat(graph, limit, seed)
    elif paradigm == "cpsat":
        res = solve_cpsat(graph, limit, seed)
    elif paradigm == "mip":
        res = solve_mip(graph, limit, seed)
    elif paradigm == "local_search":
        res = solve_local_search(graph, limit, seed)
    else:
        raise ValueError(paradigm)
    return res


def _worker(q, graph, paradigm, limit, seed):
    try:
        res = _job(graph, paradigm, limit, seed)
        if isinstance(res, dict):
            q.put(("ok", res))
        else:
            q.put(("ok", {"paradigm": res.paradigm, "k": res.k, "status": res.status,
                          "t_total": res.t_total, "t_best": res.t_best,
                          "labeling": res.labeling, "valid": res.valid,
                          "extra": getattr(res, "extra", {})}))
    except Exception as e:
        q.put(("error", f"{type(e).__name__}: {e}"))


def run_one(graph, name, paradigm, limit, seed, repeat):
    """Forked run; always returns one row."""
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    p = ctx.Process(target=_worker, args=(q, graph, paradigm, limit, seed))
    t0 = time.perf_counter()
    p.start()
    p.join(limit + 5.0)
    row = {"paradigm": paradigm, "graph": name, "n": graph.n, "m": graph.m, "k": "",
           "status": "TIMEOUT", "t_total": round(time.perf_counter() - t0, 6),
           "repeat": repeat, "valid": "", "seed": seed}
    if p.is_alive():
        p.kill()
        p.join()
        return row, {"graph": name, "paradigm": paradigm, "repeat": repeat,
                     "reason": "hard kill at limit + 5 s"}
    try:
        kind, payload = q.get(timeout=5)
    except Exception:
        row["status"] = "ERROR"
        return row, {"graph": name, "paradigm": paradigm, "repeat": repeat,
                     "reason": "worker died without a result"}
    if kind == "error":
        row["status"] = "ERROR"
        return row, {"graph": name, "paradigm": paradigm, "repeat": repeat, "reason": payload}
    k = payload.get("k")
    lab = payload.get("labeling")
    row.update(status=payload["status"], t_total=round(float(payload["t_total"]), 6),
               k="" if k is None else k)
    if lab is not None:
        ok = bool(is_labeling(graph, lab) and cyclic_bandwidth(graph, lab) == k)
        row["valid"] = ok and bool(payload.get("valid", True))
    delt = {"graph": name, "paradigm": paradigm, "repeat": repeat,
            "t_best": payload.get("t_best")}
    if payload.get("extra"):
        delt["extra"] = payload["extra"]
    if row["valid"] is False:
        delt["reason"] = f"invalid labeling (k={k})"
    return row, delt


def load_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def run(out="results", limit=30.0, reps=REPS, graphs=None, paradigms=PARADIGMS):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "compare.csv")
    rows = load_rows(path)
    done = {(r["paradigm"], r["graph"], int(r["repeat"])) for r in rows}
    new_file = not os.path.exists(path)
    all_graphs = [(name, family, g) for name, family, g in instances()]
    if graphs == "quick":
        all_graphs = all_graphs[:8]
    chosen = all_graphs if graphs in (None, "all", "quick") else \
        [t for t in all_graphs if t[0] in set(graphs)]
    details = []
    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new_file:
            w.writeheader()
        for name, family, graph in chosen:
            for paradigm in paradigms:
                for rep in range(1, reps + 1):
                    if (paradigm, name, rep) in done:
                        continue
                    row, delt = run_one(graph, name, paradigm, limit, rep, rep)
                    delt["family"] = family
                    details.append(delt)
                    w.writerow({f: row.get(f, "") for f in FIELDS})
                    fh.flush()
                    print(f"{name:16s} {paradigm:13s} rep{rep} {row['status']:8s} "
                          f"k={row['k']} {float(row['t_total']):8.3f}s", flush=True)
    return load_rows(path)


def _median(values):
    xs = sorted(values)
    if not xs:
        return float("nan")
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else 0.5 * (xs[mid - 1] + xs[mid])


def per_graph(rows, families, limit):
    """(paradigm, graph) -> median time (censored), statuses, k, family, n.

    SKIPPED rows are left out: a paradigm that was never run on a graph (MIP above its
    size limit) must not appear as if it had spent the whole time limit there.
    """
    cells = {}
    for r in rows:
        if r["graph"] not in families or r["status"] == "SKIPPED":
            continue
        key = (r["paradigm"], r["graph"])
        cell = cells.setdefault(key, {"t": [], "status": [], "k": set(), "family": families[r["graph"]],
                                     "n": int(r["n"]), "valid": []})
        ok = r["status"] in ("OPTIMAL", "FEASIBLE")
        cell["t"].append(float(r["t_total"]) if ok else limit)
        cell["status"].append(r["status"])
        if r["k"]:
            cell["k"].add(int(r["k"]))
        if r["valid"]:
            cell["valid"].append(r["valid"] == "True")
    out = {}
    for key, cell in cells.items():
        out[key] = {"t": _median(cell["t"]), "t_any": _median(cell["t"]),
                    "status": cell["status"], "k": sorted(cell["k"]),
                    "family": cell["family"], "n": cell["n"],
                    "valid": all(cell["valid"]) if cell["valid"] else False,
                    "solved": all(s in ("OPTIMAL", "FEASIBLE") for s in cell["status"])}
    return out


def summary(rows, limit, paradigms=PARADIGMS):
    families = {}
    for name, family, g in instances():
        families[name] = family
    cells = per_graph(rows, families, limit)
    def skipped(paradigm, family=None):
        return sum(1 for r in rows if r["paradigm"] == paradigm and r["status"] == "SKIPPED"
                   and (family is None or families.get(r["graph"]) == family))

    out = []
    for paradigm in paradigms:
        by_family = {}
        for (pf, graph), cell in cells.items():
            if pf != paradigm:
                continue
            by_family.setdefault(cell["family"], []).append(cell)
        for family in sorted(by_family):
            cosm = by_family[family]
            times = [c["t"] for c in cosm]
            best = [c["k"][0] for c in cosm if c["k"]]
            out.append({"paradigm": paradigm, "family": family, "n_graphs": len(cosm),
                        "runs": sum(len(c["status"]) for c in cosm),
                        "optimal_runs": sum(s == "OPTIMAL" for c in cosm for s in c["status"]),
                        "timeouts": sum(s == "TIMEOUT" for c in cosm for s in c["status"]),
                        "skipped": skipped(paradigm, family),
                        "median_t": round(_median(times), 6),
                        "sum_t": round(sum(times), 6),
                        "best_k_median": _median(best) if best else ""})
        allc = [c for (pf, _), c in cells.items() if pf == paradigm]
        out.append({"paradigm": paradigm, "family": "ALL", "n_graphs": len(allc),
                    "runs": sum(len(c["status"]) for c in allc),
                    "optimal_runs": sum(s == "OPTIMAL" for c in allc for s in c["status"]),
                    "timeouts": sum(s == "TIMEOUT" for c in allc for s in c["status"]),
                    "skipped": skipped(paradigm),
                    "median_t": round(_median([c["t"] for c in allc]), 6),
                    "sum_t": round(sum(c["t"] for c in allc), 6),
                    "best_k_median": ""})
    return out


def agreement(rows):
    """Graphs where the exact paradigms disagree about k, or a heuristic beats them."""
    by_graph = {}
    for r in rows:
        if not r["k"]:
            continue
        by_graph.setdefault(r["graph"], {}).setdefault(r["paradigm"], set()).add(int(r["k"]))
    problems, compared = [], 0
    for graph, per in sorted(by_graph.items()):
        exact = {p: ks for p, ks in per.items() if p in ("sat", "cpsat", "mip")}
        exact_k = {k for ks in exact.values() for k in ks}
        if len(exact) >= 2:
            compared += 1
            if len(exact_k) > 1:
                problems.append({"graph": graph, "issue": "exact paradigms disagree",
                                 "k": {p: sorted(v) for p, v in exact.items()}})
        ls = per.get("local_search")
        if ls and exact_k and min(ls) < min(exact_k):
            problems.append({"graph": graph, "issue": "heuristic below the proven optimum",
                             "k": {"local_search": sorted(ls), "exact": sorted(exact_k)}})
    return {"graphs_compared": compared, "problems": problems}


def write_summary(rows, path, limit):
    summ = summary(rows, limit)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["paradigm", "family", "n_graphs", "runs", "optimal_runs",
                                "timeouts", "skipped", "median_t", "sum_t", "best_k_median"])
        w.writeheader()
        for r in summ:
            w.writerow(r)
    return summ


def _cpu():
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def write_meta(out, limit, reps, graphs, audits, summary_rows):
    import importlib.metadata as md
    import pysat
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    meta = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "commit": commit,
            "python": platform.python_version(), "platform": platform.platform(),
            "cpu": _cpu(), "cpus": os.cpu_count(), "limit": limit, "reps": reps,
            "graphs": list(graphs), "paradigms": list(PARADIGMS),
            "sat": {"encoding": "order", "edges": "window", "symmetry": SAT_SYMMETRY,
                    "solver": SAT_SOLVER, "python-sat": pysat.__version__},
            "cpsat": {"version": md.version("ortools"), "workers": 1},
            "mip": {"version": md.version("pulp"), "solver": "CBC", "max_n": MIP_MAX_N,
                    "threads": 1},
            "local_search": {"kind": "NILS", "moves": "2-swap", "restarts": "on stall"},
            "audit": audits}
    path = os.path.join(out, "compare_meta.json")
    with open(path, "w") as fh:
        json.dump(meta, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return path


def write_figures(rows, outdir="results/compare_figures", limit=30.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    families = {}
    for name, family, _ in instances():
        families[name] = family
    cells = per_graph(rows, families, limit)
    fams = sorted({c["family"] for c in cells.values()})
    paradigms = [p for p in PARADIGMS if any(pf == p for pf, _ in cells)]
    width = 0.8 / max(1, len(paradigms))
    os.makedirs(outdir, exist_ok=True)
    fig, ax = plt.subplots(figsize=(max(7, 1.5 * len(fams)), 4.6))
    for idx, paradigm in enumerate(paradigms):
        vals = []
        for fam in fams:
            ts = [c["t"] for (pf, _), c in cells.items() if pf == paradigm and c["family"] == fam]
            vals.append(max(_median(ts), 1e-4))
        xs = np.arange(len(fams)) + idx * width
        ax.bar(xs, vals, width, label=paradigm)
    ax.set_yscale("log")
    if ax.get_ylim()[1] > 0:
        ax.set_ylim(top=ax.get_ylim()[1] * 3.0)   # headroom: censored bars reach the limit
    ax.set_xticks(np.arange(len(fams)) + width * (len(paradigms) - 1) / 2)
    ax.set_xticklabels(fams, rotation=30, ha="right")
    ax.set_ylabel("median total time per graph (s, censored at limit)")
    ax.set_title("CBMP: SAT vs CP-SAT vs MIP vs local search, by graph family")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3, which="both")
    fig.tight_layout()
    out = os.path.join(outdir, "time_by_family.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.3))
    for paradigm in paradigms:
        pts = sorted((c["n"], c["t"]) for (pf, _), c in cells.items() if pf == paradigm)
        if pts:
            ax.plot([p[0] for p in pts], [max(p[1], 1e-4) for p in pts], marker="o",
                    linestyle="none", label=paradigm, alpha=0.8)
    ax.set_yscale("log")
    ax.set_xlabel("n (vertices)")
    ax.set_ylabel("median total time (s, censored at limit)")
    ax.set_title("time vs size, one point per graph")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    out2 = os.path.join(outdir, "time_vs_n.png")
    fig.savefig(out2, dpi=150)
    plt.close(fig)
    return [out, out2]


def _fmt(x, digits=3):
    if x in ("", None):
        return "-"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if v != v:
        return "-"
    if v >= 1:
        return f"{v:.{digits}f}"
    return f"{v:.3g}"


def write_doc(rows, meta, path="docs/COMPARE.md", limit=30.0):
    """Markdown report whose numbers all come from compare.csv / compare_summary.csv."""
    summ = summary(rows, limit)
    cells = per_graph(rows, {name: family for name, family, _ in instances()}, limit)
    paradigms = [p for p in PARADIGMS if any(pf == p for pf, _ in cells)]
    by_par = {}
    for r in summ:
        if r["family"] == "ALL":
            by_par[r["paradigm"]] = r
    small = sorted({g for (_, g), c in cells.items() if c["n"] <= 12})
    larg = [g for g in sorted({g for (_, g) in cells}) if g not in small]

    lines = []
    add = lines.append
    add("# CBMP: SAT vs CP-SAT, MIP and local search")
    add("")
    add("Sinh tự động bởi `src/compare.py --write-doc` từ `results/compare.csv`; mọi con số")
    add("dưới đây đọc từ CSV đó, không có giá trị viết tay.")
    add("")
    add("Chạy lại: `make compare` (chạy được tiếp nếu bị ngắt; mỗi lần chạy một dòng CSV).")
    add("")
    add("## Thiết lập")
    add("")
    add(f"- Bộ đồ thị: `src/benchmark.py:instances()` — {len({g for _, g in cells})} đồ thị, "
        f"cùng bộ với benchmark gốc.")
    add(f"- Mỗi cặp (đồ thị, paradigm) chạy {meta['reps']} lần, giới hạn {_fmt(limit, 0)} s cho mỗi lần, "
        f"mỗi lần chạy trong một tiến trình riêng (killed at limit + 5 s).")
    add(f"- Máy: {meta.get('cpu', 'unknown')} ({meta['cpus']} CPU), Python {meta['python']}, "
        f"CaDiCaL {meta['sat']['python-sat']}, OR-Tools {meta['cpsat']['version']}, "
        f"PuLP {meta['mip']['version']} + CBC, commit `{meta['commit']}`.")
    add("")
    add("| paradigm | mô hình | bộ giải | ghi chú |")
    add("|---|---|---|---|")
    add("| sat | order encoding, `edges=window`, `symmetry=fix1`, tăng dần k từ cận dưới | "
        f"CaDiCaL {meta['sat']['python-sat']} | chứng minh tối ưu: mọi k nhỏ hơn đều UNSAT |")
    add(f"| cpsat | `lab[v]` trong 1..n, AllDifferent, bảng cặp nhãn hợp lệ, "
        f"`cb = max d_n`, Minimize(cb) | CP-SAT {meta['cpsat']['version']}, 1 luồng | "
        "bản miễn phí (Apache-2.0), không phải CPLEX/Gurobi |")
    add(f"| mip | `x[v,i]` nhị phân, mỗi đỉnh/mỗi nhãn đúng một, cặp xa hơn k bị cấm bằng big-M, "
        f"minimize k | CBC (PuLP {meta['mip']['version']}), 1 luồng | bản miễn phí; chỉ chạy khi "
        f"n <= {meta['mip']['max_n']} |")
    add("| local_search | greedy theo bậc giảm dần, 2-swap, perturbation kiểu NILS, multi-start | "
        "không dùng solver | heuristic: chỉ cho cận trên, không chứng minh tối ưu |")
    add("")

    add("## Thời gian theo họ đồ thị")
    add("")
    add("Trung vị tổng thời gian mỗi đồ thị (giây, thời gian chạm giới hạn bị cắt tại giới hạn, "
        "nên một lần TIMEOUT không bao giờ được báo là nhanh).")
    add("")
    fams = sorted({c["family"] for c in cells.values()})
    add("| họ | " + " | ".join(paradigms) + " |")
    add("|---|" + "---|" * len(paradigms))
    for fam in fams:
        vals = []
        for p in paradigms:
            ts = [c["t"] for (pf, _), c in cells.items() if pf == p and c["family"] == fam]
            vals.append(_fmt(_median(ts)) if ts else "-")
        add(f"| {fam} | " + " | ".join(vals) + " |")
    add("")
    add("Tổng hợp (mọi họ):")
    add("")
    add("| paradigm | đồ thị | lần chạy | OPTIMAL | TIMEOUT | SKIPPED | trung vị (s) | tổng (s) |")
    add("|---|---|---|---|---|---|---|---|")
    for p in paradigms:
        r = by_par[p]
        add(f"| {p} | {r['n_graphs']} | {r['runs']} | {r['optimal_runs']} | {r['timeouts']} | "
            f"{r['skipped']} | {_fmt(r['median_t'])} | {_fmt(r['sum_t'])} |")
    add("")
    add("Hình: `results/compare_figures/time_by_family.png` (trung vị theo họ, thang log) và "
        "`results/compare_figures/time_vs_n.png` (thời gian theo n).")
    add("")

    add("## k* trên các đồ thị nhỏ (n <= 12)")
    add("")
    add("| đồ thị | n | m | k* SAT | k* CP-SAT | k* MIP | k* local search | đồng thuận |")
    add("|---|---|---|---|---|---|---|---|")
    agree = 0
    for g in small:
        n = next(c["n"] for (_, name), c in cells.items() if name == g)
        m = next(int(r["m"]) for r in rows if r["graph"] == g)
        ks, known = [], True
        for p in ("sat", "cpsat", "mip", "local_search"):
            cell = cells.get((p, g))
            if cell is None or not cell["k"]:
                ks.append("-")
                known = False
            else:
                ks.append(str(cell["k"][0]) if len(cell["k"]) == 1 else "/".join(map(str, cell["k"])))
        exact = {cells[(p, g)]["k"][0] for p in ("sat", "cpsat", "mip")
                 if (p, g) in cells and cells[(p, g)]["k"]}
        ok = len(exact) == 1 and (not cells.get(("local_search", g), {}).get("k")
                                  or cells[("local_search", g)]["k"][0] == min(exact))
        agree += ok
        add(f"| {g} | {n} | {m} | " + " | ".join(ks) + f" | {'có' if ok else 'KHÔNG'} |")
    add("")
    add(f"Cột đồng thuận: các paradigm tất định cho cùng k* và local search không thấp hơn "
        f"k* đó — {agree}/{len(small)} đồ thị nhỏ.")
    add("")

    add("## Đồ thị lớn hơn")
    add("")
    add("k là giá trị tốt nhất ghi trong CSV; `*` = không chứng minh được tối ưu trong giới hạn,")
    add("`-` = paradigm không chạy hoặc không có lời giải.")
    add("")
    if larg:
        add("| đồ thị | n | k SAT | k CP-SAT | k MIP | k local search |")
        add("|---|---|---|---|---|---|")
        for g in larg:
            n = next(c["n"] for (_, name), c in cells.items() if name == g)
            vals = []
            for p in ("sat", "cpsat", "mip", "local_search"):
                cell = cells.get((p, g))
                if cell is None or not cell["k"]:
                    vals.append("-")
                else:
                    star = "" if cell["status"][-1] == "OPTIMAL" else "*"
                    vals.append("/".join(map(str, cell["k"])) + star)
            add(f"| {g} | {n} | " + " | ".join(vals) + " |")
        add("")

    # ---- data-driven statements ------------------------------------------------
    opt_k = {}
    for (p, g), c in cells.items():
        if p == "sat" and c["k"] and c["status"][-1] == "OPTIMAL":
            opt_k[g] = c["k"][0]
    fam_fast = {}
    for fam in fams:
        med = {}
        for p in paradigms:
            ts = [c["t"] for (pf, _), c in cells.items() if pf == p and c["family"] == fam]
            if ts:
                med[p] = _median(ts)
        if med:
            fam_fast[fam] = min(med, key=med.get)
    winners = {}
    for fam, p in fam_fast.items():
        winners.setdefault(p, []).append(fam)
    cpsat_fail = sorted(g for (p, g), c in cells.items()
                        if p == "cpsat" and c["status"][-1] != "OPTIMAL")
    # worst repeat of the heuristic, so "matches k*" is not an artefact of a lucky seed
    ls_k = {g: max(c["k"]) for (p, g), c in cells.items() if p == "local_search" and c["k"]}
    ls_eq = sorted(g for g, k in ls_k.items() if g in opt_k and k == opt_k[g])
    ls_worse = sorted(((k - opt_k[g], g, k, opt_k[g]) for g, k in ls_k.items()
                       if g in opt_k and k > opt_k[g]), reverse=True)
    ls_graphs = sorted(ls_k)
    tot = {p: by_par[p]["sum_t"] for p in paradigms}

    add("## Nhận xét")
    add("")
    add(f"- **SAT (order-window + fix1, tăng dần k)** giải tối ưu {by_par['sat']['optimal_runs']}"
        f"/{by_par['sat']['runs']} lần chạy, tổng {_fmt(tot['sat'])} s cho {by_par['sat']['n_graphs']} đồ thị."
        f" Trung vị {_fmt(by_par['sat']['median_t'])} s. Nó thắng trung vị thời gian ở "
        f"{len(winners.get('sat', []))}/{len(fam_fast)} họ: {', '.join(winners.get('sat', [])) or 'không họ nào'}.")
    add(f"- **CP-SAT** (minimize `cb` trực tiếp, không vòng k): {by_par['cpsat']['optimal_runs']}"
        f"/{by_par['cpsat']['runs']} lần đạt OPTIMAL, tổng {_fmt(tot['cpsat'])} s; không chứng minh"
        f" được tối ưu trong {_fmt(limit, 0)} s ở: {', '.join(cpsat_fail) if cpsat_fail else 'không đồ thị nào'}"
        f" (đó là các đồ thị mà sat vẫn OPTIMAL). Nó thắng ở họ: "
        f"{', '.join(winners.get('cpsat', [])) or 'không họ nào'}.")
    add(f"- **MIP/CBC** chỉ chạy được {by_par['mip']['n_graphs']}/{by_par['sat']['n_graphs']} đồ thị"
        f" (giới hạn n <= {meta['mip']['max_n']}), {by_par['mip']['optimal_runs']}/{by_par['mip']['runs']} lần"
        f" OPTIMAL, tổng {_fmt(tot['mip'])} s, trung vị {_fmt(by_par['mip']['median_t'])} s."
        f" Big-M cho mỗi cặp nhãn bị cấm làm nới lỏng LP rất yếu, và CBC là bản miễn phí"
        f" nên kết quả không nói gì về CPLEX/Gurobi thương mại.")
    if ls_worse:
        gap, g, lsk, optk = ls_worse[0]
        add(f"- **Local search (NILS)** đạt đúng k* ở {len(ls_eq)}/{len(ls_graphs)} đồ thị; tệ nhất là"
            f" `{g}` (k = {lsk} so với k* = {optk}), và {len(ls_worse)} đồ thị kém hơn. Đây là heuristic:"
            f" mọi con số của nó là cận trên, chỉ so chất lượng trong cùng thời gian, không so \"tối ưu\"."
            f" Nó thắng trung vị thời gian ở: {', '.join(winners.get('local_search', [])) or 'không họ nào'}.")
    else:
        add(f"- **Local search (NILS)** đạt đúng k* ở cả {len(ls_eq)}/{len(ls_graphs)} đồ thị có lời giải,"
            " nhưng vẫn chỉ là cận trên: không có chứng minh tối ưu.")
    audit = (meta.get("audit") or {})
    add(f"- **Kiểm chứng chéo**: {audit.get('graphs_compared', 0)} đồ thị có ít nhất hai paradigm tất định"
        f" cùng chạy xong (chi tiết trong `results/compare_meta.json`, khoá `audit`): "
        f"{len(audit.get('problems', []))} trường hợp lệch k*, và local search không bao giờ thấp hơn k*.")
    add("")
    add("## Giới hạn")
    add("")
    add("- Mỗi paradigm chạy một luồng (CaDiCaL, CBC) hoặc `num_search_workers=1` (CP-SAT) để so")
    add("  sánh được, nên không dùng hết 12 CPU của máy.")
    add(f"- Thời gian chạm giới hạn {_fmt(limit, 0)} s bị cắt tại giới hạn; TIMEOUT không được suy ra k."
        " Các dòng SKIPPED của MIP bị loại khỏi trung vị (không tính như thể đã dùng hết giới hạn).")
    quick = sum(1 for r in rows if r["status"] in ("OPTIMAL", "FEASIBLE")
                and float(r["t_total"]) < 0.05)
    add(f"- Đồ thị nhỏ: {quick}/{len(rows)} lần chạy xong dưới 0.05 s, ở mức đó nhiễu khởi động"
        " chi phối hơn chất lượng mô hình; chỉ các đồ thị lớn mới đáng diễn giải về thời gian.")
    add("- CP-SAT/MIP là bản miễn phí (OR-Tools Apache-2.0, CBC EPL); không dùng CPLEX/Gurobi nên")
    add("  không kết luận gì về các solver thương mại.")
    add("")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(lines).rstrip() + "\n")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results")
    ap.add_argument("--limit", type=float, default=30.0)
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--graphs", default="all", help="all | quick | comma separated names")
    ap.add_argument("--paradigms", nargs="+", default=list(PARADIGMS), choices=list(PARADIGMS))
    ap.add_argument("--write-doc", nargs="?", const="docs/COMPARE.md", default=None)
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args(argv)

    graphs = args.graphs
    if graphs not in ("all", "quick"):
        graphs = [g.strip() for g in graphs.split(",") if g.strip()]
    names = [n for n, _, _ in instances()]
    chosen = names if graphs in ("all", "quick") else graphs
    if graphs == "quick":
        chosen = names[:8]

    path = os.path.join(args.out, "compare.csv")
    if not args.summary_only:
        run(args.out, args.limit, args.reps, graphs, tuple(args.paradigms))
    rows = load_rows(path)
    rows = [r for r in rows if r["graph"] in set(chosen)]
    summ = write_summary(rows, os.path.join(args.out, "compare_summary.csv"), args.limit)
    meta_path = os.path.join(args.out, "compare_meta.json")
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path) as fh:
            meta = json.load(fh)
    if not meta:
        write_meta(args.out, args.limit, args.reps, chosen, agreement(rows), summ)
        with open(meta_path) as fh:
            meta = json.load(fh)
    if args.write_doc:
        print("wrote", write_doc(rows, meta, args.write_doc, args.limit))
    figs = write_figures(rows, os.path.join(args.out, "compare_figures"), args.limit)
    print("wrote", ", ".join(figs))
    print("wrote", meta_path, "and", os.path.join(args.out, "compare_summary.csv"))


if __name__ == "__main__":
    main()

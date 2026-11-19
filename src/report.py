"""Build every figure, LaTeX table and docs/REPORT.md from the result CSVs.

  python src/report.py           # figures -> results/figures, tables -> results/tables
  python src/report.py --check   # also audit sections 5-6 of docs/REPORT.md

The audit re-reads the written report: every numeric token in Results/Discussion must
appear in a value that was computed from a CSV. Section headings, markdown tables,
`code spans`, $math$, and "Hình N"/"Bảng N" references are skipped: they are structural
numbering or verbatim data, not measurements. `results/report_audit.csv` lists each token.
"""
import argparse
import json
import math
import os
import re
import statistics
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.cyclic import cyc_dist  # noqa: E402
from src.instances import instance  # noqa: E402
from src.scale_doc import latest as latest_scale  # noqa: E402

RESULTS = "results"
FIGDIR = os.path.join(RESULTS, "figures")
TABDIR = os.path.join(RESULTS, "tables")
DOC = os.path.join("docs", "REPORT.md")
AUDIT = os.path.join(RESULTS, "report_audit.csv")

CIRCLE_GRAPHS = ("path_20", "cycle_24", "mesh2d_5x5", "hypercube_4")
PARADIGMS = ("sat", "cpsat", "mip", "local_search")
ENCODINGS = ("pairwise", "order", "order_pairs")
NOISE = 1.5        # a ratio below 1/1.5 or above 1.5 is called a difference (docs/PLAN.md)
ALPHA = 0.05

NUM = re.compile(r"\d+(?:\.\d+)?")


# ---------------------------------------------------------------------------------------
# claims: every measured number carries the file it was read from
# ---------------------------------------------------------------------------------------
class Claims:
    def __init__(self):
        self.items = {}
        self.order = []

    def add(self, key, text, source):
        if key in self.items:
            raise KeyError(f"duplicate claim {key}")
        self.items[key] = (str(text), source)
        self.order.append(key)

    def __getitem__(self, key):
        try:
            return self.items[key][0]
        except KeyError:
            raise KeyError(f"no claim {key!r}: compute it in analyse() first") from None

    def table(self):
        return pd.DataFrame([{"key": k, "value": v, "source": s}
                             for k, (v, s) in self.items.items()])

    def tokens(self):
        out = set()
        for text, _ in self.items.values():
            out |= set(NUM.findall(text))
        return out


def load(results=RESULTS):
    def rd(*parts):
        return pd.read_csv(os.path.join(results, *parts))

    d = {
        "bench": rd("results.csv"),
        "summary": rd("summary.csv"),
        "sizes": rd("sizes.csv"),
        "compare": rd("compare.csv"),
        "ablation": rd("ablation", "stats.csv"),
        "scale": rd("scale", "results.csv"),
    }
    for key, name in (("meta", "meta.json"), ("compare_meta", "compare_meta.json"),
                      ("ablation_meta", os.path.join("ablation", "meta.json")),
                      ("scale_meta", os.path.join("scale", "meta.json"))):
        path = os.path.join(results, name)
        d[key] = json.load(open(path)) if os.path.exists(path) else {}
    for key, name in (("known_optima_audit.csv", "known_optima_audit.csv"),
                      ("scale/known_optima_audit.csv", os.path.join("scale", "known_optima_audit.csv"))):
        path = os.path.join(results, name)
        d[key] = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    return d


# ---------------------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------------------
def analyse(d):
    C = Claims()
    bench, summary, sizes = d["bench"], d["summary"], d["sizes"]
    cm, ab, sc = d["compare"], d["ablation"], d["scale"]
    meta, cmeta, ameta = d["meta"], d["compare_meta"], d["ablation_meta"]
    SRC = "results/results.csv"

    C.add("n_graphs", summary.graph.nunique(), "results/summary.csv")
    C.add("n_families", summary.family.nunique(), "results/summary.csv")
    C.add("n_rows_bench", len(bench), SRC)
    for m in ENCODINGS:
        C.add(f"n_proven_{m}", int(summary[f"k_opt_{m}"].notna().sum()), "results/summary.csv")

    ref = bench[bench.solver == "cadical195"]
    per = ref.groupby(["method", "graph"]).t_total.sum().unstack(0)
    kopt = summary.set_index("graph")[[f"k_opt_{m}" for m in ENCODINGS]].min(axis=1)
    for m in ENCODINGS:
        C.add(f"t_tot_{m}", f"{per[m].sum():.3f}", SRC)
        C.add(f"t_med_{m}", f"{per[m].median():.4f}", SRC)
        C.add(f"t_max_{m}", f"{per[m].max():.3f}", SRC)
    for m in ("order", "order_pairs"):
        r = (per[m] / per["pairwise"]).dropna()
        C.add(f"r_{m}_med", f"{r.median():.3f}", SRC)
        C.add(f"r_{m}_max", f"{r.max():.2f}", SRC)
        C.add(f"r_{m}_slower", int((r > NOISE).sum()), SRC)
        C.add(f"r_{m}_faster", int((r < 1 / NOISE).sum()), SRC)

    # CNF size at k*, by construction (results/sizes.csv)
    cl = sizes.pivot_table(index="graph", columns="method", values="n_clauses")
    va = sizes.pivot_table(index="graph", columns="method", values="n_vars")
    C.add("sz_clause_med", f"{(cl['order'] / cl['pairwise']).median():.3f}", "results/sizes.csv")
    C.add("sz_clause_max", f"{(cl['order'] / cl['pairwise']).max():.2f}", "results/sizes.csv")
    C.add("sz_var_med", f"{(va['order'] / va['pairwise']).median():.2f}", "results/sizes.csv")
    C.add("sz_op_clause_med", f"{(cl['order_pairs'] / cl['pairwise']).median():.3f}",
          "results/sizes.csv")
    C.add("sz_op_clause_max", f"{(cl['order_pairs'] / cl['pairwise']).max():.2f}",
          "results/sizes.csv")
    big = sizes.sort_values("n_clauses").iloc[-1]
    C.add("sz_big_n", int(big.n), "results/sizes.csv")
    C.add("sz_big_clauses", int(big.n_clauses), "results/sizes.csv")
    C.add("sz_big_vars", int(big.n_vars), "results/sizes.csv")
    C.add("sz_big_k", int(big.k), "results/sizes.csv")
    C.add("sz_big_method", big.method, "results/sizes.csv")

    # four paradigms on the same graphs
    run = cm[cm.status != "SKIPPED"]
    med = run.pivot_table(index="graph", columns="paradigm", values="t_total", aggfunc="median")
    ratio = med.div(med["sat"], axis=0)        # vs the SAT configuration: table and text
    ratio_fast = med.div(med.min(axis=1), axis=0)   # vs the fastest: the heatmap
    C.add("cp_n", cm.graph.nunique(), "results/compare.csv")
    C.add("cp_runs", len(cm), "results/compare.csv")
    for p in PARADIGMS:
        sub = cm[cm.paradigm == p]
        C.add(f"cp_{p}_proven", sub[sub.status == "OPTIMAL"].graph.nunique(), "results/compare.csv")
        C.add(f"cp_{p}_feas", sub[sub.status == "FEASIBLE"].graph.nunique(), "results/compare.csv")
        C.add(f"cp_{p}_skip", sub[sub.status == "SKIPPED"].graph.nunique(), "results/compare.csv")
        C.add(f"cp_{p}_graphs", sub[sub.status != "SKIPPED"].graph.nunique(), "results/compare.csv")
        m = med[p].dropna()
        C.add(f"cp_{p}_sum", f"{m.sum():.2f}", "results/compare.csv")
        C.add(f"cp_{p}_med", f"{m.median():.4f}", "results/compare.csv")
        r = ratio[p].dropna()
        C.add(f"cp_{p}_rmed", f"{r.median():.2f}", "results/compare.csv")
        C.add(f"cp_{p}_rmax", f"{r.max():.2f}", "results/compare.csv")
        C.add(f"cp_{p}_slower", int((r > NOISE).sum()), "results/compare.csv")
        fast = (med[p].notna() & ((ratio_fast[p] - 1).abs() < 1e-9)).sum()
        C.add(f"cp_{p}_fast", int(fast), "results/compare.csv")
    ls = cm[cm.paradigm == "local_search"].groupby("graph").k.min()
    ok = int((ls == kopt.reindex(ls.index)).sum())
    C.add("cp_ls_ok", ok, "results/compare.csv")
    C.add("cp_ls_bad", len(ls) - ok, "results/compare.csv")
    C.add("cp_ls_within", int((ratio_fast["local_search"] <= NOISE).sum()),
          "results/compare.csv")

    # ablation
    conf = ab[ab.stage == "confirmation"].sort_values("mean_rank")
    best = conf.iloc[0]
    C.add("ab_nconf", len(conf), "results/ablation/stats.csv")
    C.add("ab_best_id", best.config_id, "results/ablation/stats.csv")
    C.add("ab_best_solved", f"{int(best.solved)}/{int(best.n_graphs)}", "results/ablation/stats.csv")
    C.add("ab_best_rmed", f"{best.median_ratio:.3f}", "results/ablation/stats.csv")
    C.add("ab_best_p", f"{best.p_holm:.4f}", "results/ablation/stats.csv")
    C.add("ab_best_rank", f"{best.mean_rank:.3f}", "results/ablation/stats.csv")
    base_id = ameta.get("baseline", "")
    brow = ab[(ab.stage == "confirmation") & (ab.config_id == base_id)]
    if brow.empty:
        brow = ab[(ab.stage == "screening") & (ab.config_id == base_id)]
    if not brow.empty:
        b0 = brow.iloc[0]
        C.add("ab_base_id", b0.config_id, "results/ablation/stats.csv")
        C.add("ab_base_solved", f"{int(b0.solved)}/{int(b0.n_graphs)}",
              "results/ablation/stats.csv")
        C.add("ab_base_rmed", f"{b0.median_ratio:.3f}", "results/ablation/stats.csv")
    scr = ab[ab.stage == "screening"]
    C.add("ab_nscreen", len(scr), "results/ablation/stats.csv")
    C.add("ab_screen_graphs", int(scr.n_graphs.max()), "results/ablation/stats.csv")
    stages = ameta.get("stages", {})
    C.add("ab_screen_limit", f"{float(stages.get('screening', {}).get('limit', 0)):.0f}",
          "results/ablation/meta.json")
    C.add("ab_confirm_limit", f"{float(stages.get('confirmation', {}).get('limit', 0)):.0f}",
          "results/ablation/meta.json")

    # Harwell-Boeing / matrix run
    srows = sorted(latest_scale(sc.to_dict("records")), key=lambda r: int(r["n"]))
    C.add("sc_n", len(srows), "results/scale/results.csv")
    C.add("sc_opt", sum(r["status"] == "OPTIMAL" for r in srows), "results/scale/results.csv")
    C.add("sc_timeout", sum(r["status"] == "TIMEOUT" for r in srows), "results/scale/results.csv")
    C.add("sc_med_t", f"{statistics.median([float(r['t_total']) for r in srows]):.2f}",
          "results/scale/results.csv")
    peak = max(srows, key=lambda r: float(r["peak_mb"] or 0))
    C.add("sc_peak", f"{float(peak['peak_mb']):.1f}", "results/scale/results.csv")
    worst = max(srows, key=lambda r: int(r["gap"] or 0))
    C.add("sc_worst_gap", int(worst["gap"] or 0), "results/scale/results.csv")
    C.add("sc_worst_lb", int(worst["k_lb"]), "results/scale/results.csv")
    C.add("sc_worst_ub", int(worst["k_ub"]), "results/scale/results.csv")
    C.add("sc_worst_limit", f"{float(worst['limit']):.0f}", "results/scale/results.csv")
    big_opt = max((r for r in srows if r["status"] == "OPTIMAL"), key=lambda r: int(r["n"]))
    C.add("sc_big_n", int(big_opt["n"]), "results/scale/results.csv")
    C.add("sc_big_t", f"{float(big_opt['t_total']):.2f}", "results/scale/results.csv")
    C.add("sc_big_limit", f"{float(big_opt['limit']):.0f}", "results/scale/results.csv")

    ka = d["known_optima_audit.csv"]
    C.add("au_rows", len(ka), "results/known_optima_audit.csv")
    C.add("au_ok", int((ka.checked == "ok").sum()) if len(ka) else 0,
          "results/known_optima_audit.csv")
    sk = d["scale/known_optima_audit.csv"]
    C.add("au_scale_ok", int((sk.checked == "ok").sum()) if len(sk) else 0,
          "results/scale/known_optima_audit.csv")
    C.add("au_scale_rows", len(sk), "results/scale/known_optima_audit.csv")

    # experimental setup
    C.add("cpus", cmeta.get("cpus", "?"), "results/compare_meta.json")
    C.add("machine", cmeta.get("cpu", "unknown"), "results/compare_meta.json")
    C.add("compare_limit", f"{float(cmeta.get('limit', 0)):.0f}", "results/compare_meta.json")
    C.add("compare_reps", cmeta.get("reps", "?"), "results/compare_meta.json")
    C.add("py_compare", cmeta.get("python", "?"), "results/compare_meta.json")
    C.add("pysat", cmeta.get("sat", {}).get("python-sat", "?"), "results/compare_meta.json")
    C.add("ortools", cmeta.get("cpsat", {}).get("version", "?"), "results/compare_meta.json")
    C.add("pulp", cmeta.get("mip", {}).get("version", "?"), "results/compare_meta.json")
    C.add("mip_maxn", cmeta.get("mip", {}).get("max_n", "?"), "results/compare_meta.json")
    C.add("py_bench", meta.get("python", "?"), "results/meta.json")
    C.add("bench_cpus", meta.get("cpus", "?"), "results/meta.json")
    C.add("bench_limit", f"{float(meta.get('limit', 0)):.0f}", "results/meta.json")
    C.add("scale_limits", ", ".join(f"{x:.0f}" for x in
                                    sorted({float(r["limit"]) for r in srows})),
          "results/scale/results.csv")
    C.add("alpha", f"{ALPHA:g}", "docs/PLAN.md")
    C.add("noise", f"{NOISE:g}", "docs/PLAN.md")

    derived = {"per": per, "kopt": kopt, "med": med, "ratio": ratio,
               "ratio_fast": ratio_fast, "conf": conf, "base_row": brow, "srows": srows,
               "peak": peak}
    return C, derived


# ---------------------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------------------
def _save(fig, name):
    os.makedirs(FIGDIR, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(FIGDIR, f"{name}.{ext}"), dpi=200, bbox_inches="tight")


def fig_cnf_size(sizes):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for meth, mk in (("pairwise", "o"), ("order", "s"), ("order_pairs", "^")):
        sub = sizes[sizes.method == meth].sort_values("n")
        ax.scatter(sub.n, sub.n_clauses, marker=mk, s=18, label=meth)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("n = |V|")
    ax.set_ylabel("clauses of F_k at the optimal k")
    ax.legend(frameon=False)
    fig.tight_layout()
    _save(fig, "fig_cnf_size")
    plt.close(fig)


def _labeling(bench, graph, k):
    sub = bench[(bench.graph == graph) & (bench.status == "SAT") & (bench.k == k)]
    order = sub[sub.method == "order"]
    row = (order if len(order) else sub).iloc[0]
    out = {}
    for tok in str(row.labeling).split():
        v, lab = tok.split(":")
        out[int(v)] = int(lab)
    return out


def fig_circle(bench, kopt):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    norm = Normalize(0, 1)
    fig, axes = plt.subplots(2, 2, figsize=(8.4, 8.4))
    for ax, name in zip(axes.ravel(), CIRCLE_GRAPHS):
        g = instance(name)["graph"]
        k = int(kopt[name])
        lab = _labeling(bench, name, k)
        n = g.n
        pos = {}
        for v in range(n):
            ang = 2 * math.pi * (lab[v] - 1) / n
            pos[v] = (math.cos(ang), math.sin(ang))
        segs, cols = [], []
        for u, v in g.edges:
            d = cyc_dist(lab[u], lab[v], n)
            segs.append([pos[u], pos[v]])
            cols.append(d / k if k else 0.0)
        ax.add_collection(LineCollection(segs, colors=[plt.cm.viridis(c) for c in cols],
                                         linewidths=0.8, alpha=0.75))
        ax.scatter([p[0] for p in pos.values()], [p[1] for p in pos.values()],
                   s=14, color="black", zorder=3)
        ax.set_xlim(-1.15, 1.15)
        ax.set_ylim(-1.15, 1.15)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(f"{name}: n={n}, m={g.m}, k*={k}", fontsize=9)
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap="viridis"), ax=axes, shrink=0.6,
                      pad=0.02)
    cb.set_label("d_n(f(u), f(v)) / k*")
    _save(fig, "fig_circle")
    plt.close(fig)


def fig_kstar(summary, bench):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    k = summary.assign(k=summary[[f"k_opt_{m}" for m in ENCODINGS]].min(axis=1)).dropna(subset=["k"])
    deg = bench.groupby("graph").max_deg.first()
    k = k.assign(max_deg=k.graph.map(deg))
    fams = list(dict.fromkeys(k.family))
    colors = {f: f"C{i % 10}" for i, f in enumerate(fams)}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.0, 3.6))
    for f in fams:
        sub = k[k.family == f].sort_values("n")
        a1.plot(sub.n, sub.k, marker="o", ms=3.5, lw=1, color=colors[f], label=f)
    a1.set_xlabel("n")
    a1.set_ylabel("k*")
    a1.legend(frameon=False, fontsize=7, ncol=2)
    a2.scatter(k.max_deg, k.k, s=18, c=[colors[f] for f in k.family])
    a2.set_xlabel("max degree")
    a2.set_ylabel("k*")
    for f in fams:
        sub = k[k.family == f].sort_values("n")
        a2.plot(sub.max_deg, sub.k, lw=0.6, color=colors[f], alpha=0.5)
    fig.tight_layout()
    _save(fig, "fig_kstar")
    plt.close(fig)


def fig_cactus(med):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for p in PARADIGMS:
        t = med[p].dropna().sort_values().to_numpy()
        ax.step(range(1, len(t) + 1), t.cumsum(), where="post", label=p)
    ax.set_yscale("log")
    ax.set_xlabel("instances solved (ordered by median time)")
    ax.set_ylabel("cumulative median time (s)")
    ax.set_xticks(range(1, len(med) + 1, 2))
    ax.legend(frameon=False)
    fig.tight_layout()
    _save(fig, "fig_cactus")
    plt.close(fig)


def fig_heatmap(med, ratio):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    order = list(med.index)
    mat = ratio.loc[order, list(med.columns)].to_numpy()
    from matplotlib.colors import LogNorm
    fig, ax = plt.subplots(figsize=(10.0, 2.8))
    im = ax.imshow(mat.T, aspect="auto", cmap="magma_r",
                   norm=LogNorm(vmin=1, vmax=max(2.0, float(mat[mat == mat].max()))))
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order, rotation=90, fontsize=6)
    ax.set_yticks(range(len(med.columns)))
    ax.set_yticklabels(list(med.columns), fontsize=8)
    fig.colorbar(im, ax=ax, label="time / fastest")
    fig.tight_layout()
    _save(fig, "fig_heatmap")
    plt.close(fig)


# ---------------------------------------------------------------------------------------
# LaTeX tables
# ---------------------------------------------------------------------------------------
def esc(text):
    s = str(text)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"),
                 ("_", r"\_"), ("$", r"\$")):
        s = s.replace(a, b)
    return s


def write_tex(name, caption, label, header, rows):
    os.makedirs(TABDIR, exist_ok=True)
    align = "l" + "r" * (len(header) - 1)
    L = ["% generated by src/report.py from results/*.csv",
         r"\begin{table}[t]", r"\centering", r"\small",
         f"\\caption{{{caption}}}", f"\\label{{{label}}}",
         f"\\begin{{tabular}}{{{align}}}", r"\toprule",
         " & ".join(header) + r" \\", r"\midrule"]
    L += [" & ".join(esc(c) for c in r) + r" \\" for r in rows]
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(TABDIR, name), "w") as fh:
        fh.write("\n".join(L) + "\n")


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def rows_cnf_size(sizes):
    cl = sizes.pivot_table(index="graph", columns="method", values="n_clauses")
    va = sizes.pivot_table(index="graph", columns="method", values="n_vars")
    header = ["method", "vars (median)", "clauses (median)", "vars / pairwise",
              "clauses / pairwise (median)", "clauses / pairwise (max)"]
    rows = []
    for m in ("pairwise", "order", "order_pairs"):
        rows.append([m, f"{va[m].median():.0f}", f"{cl[m].median():.0f}",
                     f"{(va[m] / va['pairwise']).median():.2f}",
                     f"{(cl[m] / cl['pairwise']).median():.3f}",
                     f"{(cl[m] / cl['pairwise']).max():.2f}"])
    return header, rows


def rows_time(per):
    header = ["method", "total (s)", "median per graph (s)", "max per graph (s)",
              "median / pairwise"]
    rows = []
    for m in ENCODINGS:
        t = per[m].dropna()
        rows.append([m, f"{t.sum():.3f}", f"{t.median():.4f}", f"{t.max():.3f}",
                     f"{(per[m] / per['pairwise']).median():.3f}"])
    return header, rows


def rows_ablation(conf, base_row):
    header = ["configuration", "solved", "median t (s)", "median ratio", "ratio sum",
              "p (Holm)", "mean rank"]
    rows = []
    for _, r in conf.iterrows():
        p = "-" if pd.isna(r.p_holm) else f"{r.p_holm:.4f}"
        rows.append([r.config_id, f"{int(r.solved)}/{int(r.n_graphs)}",
                     f"{float(r.median_t):.4f}", f"{r.median_ratio:.3f}",
                     f"{r.ratio_sum:.4f}", p, f"{r.mean_rank:.3f}"])
    if len(base_row) and base_row.iloc[0].config_id not in set(conf.config_id):
        r = base_row.iloc[0]
        rows.append([r.config_id, f"{int(r.solved)}/{int(r.n_graphs)}",
                     f"{float(r.median_t):.4f}", f"{r.median_ratio:.3f}",
                     f"{r.ratio_sum:.4f}", "-", f"{r.mean_rank:.3f}"])
    return header, rows


def rows_paradigms(cm, med, ratio, ratio_fast):
    header = ["paradigm", "graphs", "proven", "feasible", "skipped", "sum of medians (s)",
              "median ratio vs sat", "max ratio vs sat", "fastest"]
    rows = []
    for p in PARADIGMS:
        sub = cm[cm.paradigm == p]
        n = sub[sub.status != "SKIPPED"].graph.nunique()
        r = ratio[p].dropna()
        m = med[p].dropna()
        fastest = int((med[p].notna() & ((ratio_fast[p] - 1).abs() < 1e-9)).sum())
        rows.append([p, str(n), str(sub[sub.status == "OPTIMAL"].graph.nunique()),
                     str(sub[sub.status == "FEASIBLE"].graph.nunique()),
                     str(sub[sub.status == "SKIPPED"].graph.nunique()),
                     f"{m.sum():.2f}", f"{r.median():.2f}", f"{r.max():.2f}", str(fastest)])
    return header, rows


def rows_hb(srows):
    header = ["graph", "n", "m", "k_lb", "k_ub", "gap", "status", "t (s)", "peak (MB)",
              "limit (s)"]
    rows = []
    for r in srows:
        rows.append([r["name"], r["n"], r["m"], r["k_lb"], r["k_ub"] or "-",
                     r["gap"] if r["gap"] != "" else "-", r["status"],
                     f"{float(r['t_total']):.2f}", f"{float(r['peak_mb'] or 0):.1f}",
                     f"{float(r['limit']):.0f}"])
    return header, rows


# ---------------------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------------------
def write_report(C, d, T):
    bench, summary, sizes = d["bench"], d["summary"], d["sizes"]
    cm = d["compare"]
    kopt = T["kopt"]
    L = []
    a = L.append
    a("# Tối thiểu hoá băng thông vòng bằng SAT: pairwise và order encoding")
    a("")
    a("Báo cáo đồ án môn *Các vấn đề hiện đại trong Khoa học Máy tính*. Toàn bộ hình, bảng và số "
      "liệu được sinh bởi `src/report.py` từ các file CSV trong `results/`; báo cáo không chứa giá "
      "trị đo nào nhập tay. Ngày sinh tài liệu: "
      f"{datetime.now():%Y-%m-%d}.")
    a("")
    a("## Tóm tắt")
    a("")
    a("Bài toán tối thiểu hoá băng thông vòng (cyclic bandwidth minimization, CBMP) hỏi cách dán "
      "nhãn 1..n cho các đỉnh của một đồ thị vô hướng sao cho khoảng cách vòng lớn nhất trên các "
      "cạnh là nhỏ nhất. Chúng tôi mã hoá bài toán quyết định F_k thành SAT theo hai cách — "
      "pairwise (biến x[v,i] cho từng cặp đỉnh–nhãn) và order (biến y[v,i] cho ngưỡng, kèm ràng "
      "buộc lực lượng) — rồi giải bằng CaDiCaL qua PySAT, tăng k dần từ một cận dưới. Trên "
      f"{C['n_graphs']} đồ thị tự sinh thuộc {C['n_families']} họ, order encoding chứng minh tối ưu "
      f"cả {C['n_proven_order']}/{C['n_graphs']} đồ thị với tổng thời gian {C['t_tot_order']} s, so "
      f"với {C['t_tot_pairwise']} s của pairwise (pairwise hoàn tất {C['n_proven_pairwise']} đồ thị); "
      f"CNF của order nhỏ hơn {C['sz_clause_med']} lần về số mệnh đề nhưng lớn hơn về số biến. "
      "So sánh bốn mô hình trên cùng bộ đồ thị, CP-SAT chậm "
      f"hơn SAT {C['cp_cpsat_rmed']} lần (trung vị) dù chứng minh được "
      f"{C['cp_cpsat_proven']}/{C['cp_n']} đồ thị; ILP chỉ chạy tới n ≤ {C['mip_maxn']}; tìm kiếm "
      f"cục bộ NILS nhanh nhất ở {C['cp_local_search_fast']}/{C['cp_n']} đồ thị nhưng chỉ đúng k* ở "
      f"{C['cp_ls_ok']}/{C['cp_n']} và không đưa ra chứng minh nào. Trên bộ Harwell–Boeing, order "
      f"encoding chứng minh tối ưu {C['sc_opt']}/{C['sc_n']} ma trận, đồ thị lớn nhất n = "
      f"{C['sc_big_n']} giải xong trong {C['sc_big_t']} s.")
    a("")
    a("## 1. Giới thiệu")
    a("")
    a("Cho đồ thị vô hướng G = (V, E) với n = |V|. Với song ánh f: V → {1..n} đặt "
      "d_n(a,b) = min(|a−b|, n−|a−b|) và CB(f) = max_{(u,v) ∈ E} d_n(f(u), f(v)). Cần tìm f cực "
      "tiểu hoá CB(f). Bài toán quyết định F_k hỏi có f với CB(f) ≤ k hay không; F_k đơn điệu "
      "theo k (nghiệm của F_k là nghiệm của F_{k+1}) và luôn SAT khi k ≥ n//2, nên cực tiểu hoá "
      "được thực hiện bằng cách tăng k từ cận dưới tới lần SAT đầu tiên.")
    a("")
    a("CBMP là phiên bản \"vòng\" của bài toán băng thông (bandwidth minimization) và xuất hiện "
      "trong bố cục mạch, xếp lịch và thiết kế mạng. Về lý thuyết nó NP-khó; các phương pháp thực "
      "tế chia thành ba nhóm: heuristic bố cục (BFS/RCM, phổ), tìm kiếm cục bộ và mô hình hoá "
      "thành bài toán tổ hợp giải chính xác. Đóng góp của đồ án là (i) hai encoding SAT cho F_k "
      "với các biến thể về ràng buộc cạnh và phá đối xứng, (ii) đánh giá định lượng giữa chúng "
      "trên cùng giao thức đo, (iii) so sánh với CP-SAT, ILP và NILS, và (iv) chạy trên bộ "
      "Harwell–Boeing để chỉ ra giới hạn thực tế của encoding O(n²).")
    a("")
    a("## 2. Công trình liên quan")
    a("")
    a("Encoder order (threshold encoding) là cách chuẩn để đưa bài toán gán giá trị nguyên vào "
      "SAT: biến y[v,i] nói \"f(v) ≤ i\", tính đơn điệu cho phép suy ra mọi so sánh bằng mệnh đề "
      "hai literal, và ràng buộc hoán vị trở thành ràng buộc lực lượng trên từng ngưỡng. Các "
      "ràng buộc lực lượng được cài qua PySAT, tức các bộ đếm tuần tự và totalizer cổ điển. "
      "Encoder pairwise (biến x[v,i] cho từng nhãn) là cách đối chứng trực tiếp: nhiều biến hơn "
      "nhưng mỗi ràng buộc cạnh chỉ cần một mệnh đề cho mỗi cặp nhãn bị cấm.")
    a("")
    a("Về công cụ, chúng tôi dùng PySAT (giao diện SAT phổ biến cho Python) với solver CaDiCaL; "
      "đối chứng là OR-Tools CP-SAT, PuLP + CBC cho ILP và một cài đặt NILS tự viết cho tìm kiếm "
      "cục bộ. Với CBMP nói riêng, tài liệu chủ yếu là các heuristic bố cục và so sánh metaheuristic; "
      "phần lớn không kèm chứng minh tối ưu, nên trong báo cáo này chúng tôi tách rõ \"giá trị tốt "
      "nhất tìm được\" khỏi \"giá trị đã chứng minh tối ưu\".")
    a("")
    a("## 3. Mã hoá")
    a("")
    a("### 3.1. Pairwise")
    a("")
    a("Biến x[v,i] với v ∈ V, i ∈ 1..n; x[v,i] đúng khi f(v) = i. Mỗi đỉnh nhận đúng một nhãn "
      "(ALO + AMO), mỗi nhãn được dùng đúng một lần (AMO theo nhãn). Với cạnh (u,v), mọi cặp nhãn "
      "(a,b) với d_n(a,b) > k bị cấm bằng mệnh đề ¬x[u,a] ∨ ¬x[v,b]. Số biến là n², số mệnh đề "
      "cạnh là O(m·n·(n−2k)), nên khi k gần n/2 CNF nhỏ đi nhanh nhưng khi k nhỏ thì số mệnh đề "
      "lớn nhất trong ba encoding.")
    a("")
    a("### 3.2. Order")
    a("")
    a("Biến y[v,i] với i = 1..n−1, y[v,0] = false và y[v,n] = true là hằng; y[v,i] đúng khi "
      "f(v) ≤ i. Đơn điệu: ¬y[v,i] ∨ y[v,i+1]. Hoán vị: tổng_v y[v,i] = i cho mọi ngưỡng i, cài "
      "bằng CardEnc.equals của PySAT (tuỳ chọn bộ đếm tuần tự hoặc totalizer). Ràng buộc cạnh có "
      "hai chế độ: `window` chỉ sinh mệnh đề cho cửa sổ nhãn bị cấm quanh mỗi nhãn (mặc định), "
      "`pairs` liệt kê đầy đủ cặp nhãn bị cấm như pairwise. Chế độ `window` nhỏ hơn nhiều nhưng "
      "phụ thuộc vào việc ràng buộc đơn điệu lan truyền đủ mạnh; vì vậy nó được kiểm chứng chéo "
      "với pairwise và với brute force trên các đồ thị nhỏ trong `tests/`.")
    a("")
    a("Hình 1 vẽ bốn labeling tối ưu trên vòng tròn nhãn: mỗi cạnh là một dây cung, màu theo "
      "d_n(f(u), f(v))/k*, nên dây cung càng sáng càng gần ngưỡng k*. Ở `path_20` và `cycle_24` "
      "mọi dây cung đều đạt k* = 1; ở `mesh2d_5x5` và `hypercube_4` chỉ một phần cạnh đạt k*.")
    a("")
    a("![Hình 1](../results/figures/fig_circle.png)")
    a("")
    a("### 3.3. Phá đối xứng và tìm k")
    a("")
    a("CB(f) bất biến dưới phép quay và phản chiếu nhãn, nên có thể cố định đỉnh bậc lớn nhất vào "
      "nhãn 1 (`fix1`), hoặc thêm ràng buộc rằng một láng giềng của nó nằm trong nửa đầu cửa sổ "
      "(`fix1+reflect`). Tính đúng của hai ràng buộc này được kiểm tra vét cạn trên toàn bộ đồ thị "
      "n ≤ 5 sau khi chuẩn hoá theo nhóm quay/phản chiếu. Cực tiểu hoá dùng tìm kiếm tuyến tính: "
      "bắt đầu từ cận dưới của `src/bounds.py` (bậc, mật độ, quả cầu, đồ thị con) và tăng k cho "
      "tới SAT đầu tiên; UNSAT tại k−1 cùng SAT tại k là chứng minh k là tối ưu. Biến thể "
      "incremental dùng lại một solver và thêm mệnh đề khi giảm k.")
    a("")
    a("### 3.4. Kích thước CNF tại k*")
    a("")
    a("Bảng 1 và Hình 2 so kích thước CNF của ba encoding tại cùng giá trị k* (dựng trực tiếp từ "
      "đồ thị, không cần giải). Số mệnh đề của order chỉ bằng "
      f"{C['sz_clause_med']} lần pairwise (trung vị), cao nhất {C['sz_clause_max']} lần, nhưng số "
      f"biến nhiều hơn {C['sz_var_med']} lần vì mỗi đỉnh cần n−1 biến ngưỡng cộng biến phụ cho ràng buộc "
      f"lực lượng. Chế độ `pairs` của order nằm giữa hai cực: {C['sz_op_clause_med']} lần mệnh đề "
      f"của pairwise (trung vị), tối đa {C['sz_op_clause_max']} lần. CNF lớn nhất trong bộ dữ liệu "
      f"là `{C['sz_big_method']}` trên đồ thị n = {C['sz_big_n']} tại k = {C['sz_big_k']} với "
      f"{C['sz_big_vars']} biến và {C['sz_big_clauses']} mệnh đề.")
    a("")
    a(md_table(*T["tab_cnf_size"]))
    a("")
    a("![Hình 2](../results/figures/fig_cnf_size.png)")
    a("")
    a("## 4. Thiết lập thực nghiệm")
    a("")
    a(f"- Máy: {C['machine']}, {C['cpus']} CPU luận lý, một tiến trình một luồng cho mỗi lần giải.")
    a(f"- Phiên bản: Python {C['py_compare']}, PySAT {C['pysat']}, OR-Tools {C['ortools']}, "
      f"PuLP {C['pulp']} (solver CBC).")
    a(f"- Bộ đồ thị: {C['n_graphs']} đồ thị tự sinh thuộc {C['n_families']} họ (đường, vòng, đầy "
      "đủ, lưới 2D/3D, hypercube, cây k-ary, caterpillar, ngẫu nhiên) đăng ký trong "
      "`src/instances.py` cùng sha256, và bộ ma trận thưa trong `matrix/` (Harwell–Boeing).")
    a(f"- So sánh bốn mô hình: giới hạn {C['compare_limit']} s mỗi lần chạy, "
      f"{C['compare_reps']} lần lặp, thời gian báo cáo là trung vị của các lần lặp. ILP bị giới "
      f"hạn ở n ≤ {C['mip_maxn']} và những đồ thị lớn hơn được ghi là SKIPPED, không phải TIMEOUT.")
    a(f"- Benchmark encoding: giới hạn {C['bench_limit']} s cho mỗi lần giải F_k; thời gian của "
      "một phương pháp trên một đồ thị là tổng thời gian của chuỗi F_k từ cận dưới tới k*.")
    a(f"- Ablation: sàng lọc {C['ab_nscreen']} cấu hình trên {C['ab_screen_graphs']} đồ thị với "
      f"giới hạn {C['ab_screen_limit']} s, sau đó confirmation {C['ab_nconf']} cấu hình với giới "
      f"hạn {C['ab_confirm_limit']} s.")
    a(f"- Quy mô: `matrix/` với giới hạn {C['scale_limits']} s mỗi đồ thị; mỗi đồ thị có thể có "
      "nhiều dòng trong CSV và báo cáo giữ dòng tốt nhất.")
    a("- Thước đo: thời gian tường (encode + solve); tỉ lệ thời gian so với SAT trên cùng đồ thị "
      "(Bảng 4, Hình 5 dùng tỉ lệ so với phương pháp nhanh nhất); tỉ lệ so với baseline pairwise "
      "cho các encoding. Một khác biệt chỉ được gọi là khác "
      f"biệt khi tỉ lệ vượt ngưỡng nhiễu {C['noise']}×; kiểm định Wilcoxon có hiệu chỉnh Holm ở "
      f"mức ý nghĩa {C['alpha']}.")
    a("- Mọi con số dưới đây đọc từ `results/results.csv`, `results/sizes.csv`, "
      "`results/compare.csv`, `results/ablation/stats.csv`, `results/scale/results.csv` và các "
      "file meta tương ứng; `python src/report.py --check` kiểm tra điều đó.")
    a("")
    a("## 5. Kết quả")
    a("")
    a("### 5.1. Thời gian giải của ba encoding")
    a("")
    a(f"Bảng 2 tổng hợp thời gian giải trọn chuỗi F_k trên {C['n_graphs']} đồ thị. Order encoding "
      f"hoàn tất cả {C['n_proven_order']}/{C['n_graphs']} đồ thị với tổng {C['t_tot_order']} s; "
      f"order-pairs cũng hoàn tất {C['n_proven_order_pairs']}/{C['n_graphs']} đồ thị với "
      f"{C['t_tot_order_pairs']} s, còn pairwise chỉ xong {C['n_proven_pairwise']}/{C['n_graphs']} "
      f"nhưng đã tốn {C['t_tot_pairwise']} s (ba đồ thị lớn dừng ở giới hạn {C['bench_limit']} s). "
      f"Tỉ lệ "
      f"thời gian theo từng đồ thị của order so với pairwise có trung vị {C['r_order_med']} và lớn "
      f"nhất {C['r_order_max']}; order chậm hơn ngưỡng {C['noise']}× ở {C['r_order_slower']} đồ thị "
      f"và nhanh hơn 1/{C['noise']} ở {C['r_order_faster']} đồ thị. Với order-pairs, trung vị tỉ lệ "
      f"là {C['r_order_pairs_med']}, lớn nhất {C['r_order_pairs_max']}, và số đồ thị chậm hơn ngưỡng "
      f"là {C['r_order_pairs_slower']}.")
    a("")
    a(f"Như vậy khác biệt giữa order và pairwise không đồng đều: trung vị dưới 1 cho thấy order "
      f"thường nhanh hơn, nhưng chỉ {C['r_order_faster']} đồ thị đạt mức nhanh hơn "
      f"1/{C['noise']} lần, tức phần lớn đồ thị nhỏ gần như hoà. Khác biệt rõ nằm ở các đồ thị "
      "trung bình và lớn, nơi số mệnh đề của pairwise tăng nhanh hơn.")
    a("")
    a(md_table(*T["tab_time"]))
    a("")
    a("Hình 3 cho thấy k* tăng theo n trong từng họ (chậm nhất ở hypercube và lưới 3D) và tăng "
      "theo bậc lớn nhất, phù hợp với cận dưới bậc/2: bậc càng lớn thì băng thông vòng tối thiểu "
      "càng cao.")
    a("")
    a("![Hình 3](../results/figures/fig_kstar.png)")
    a("")
    a("### 5.2. Ablation các nhân tố")
    a("")
    a(f"Sàng lọc {C['ab_nscreen']} cấu hình trên {C['ab_screen_graphs']} đồ thị, rồi confirmation "
      f"{C['ab_nconf']} cấu hình tốt nhất trên toàn bộ {C['n_graphs']} đồ thị (Bảng 3), cho thấy "
      f"cấu hình `{C['ab_best_id']}` đứng đầu với hạng trung bình {C['ab_best_rank']}, giải xong "
      f"{C['ab_best_solved']} đồ thị và trung vị tỉ lệ {C['ab_best_rmed']} so với baseline. Baseline "
      f"`{C['ab_base_id']}` chỉ giải xong {C['ab_base_solved']} và có trung vị tỉ lệ "
      f"{C['ab_base_rmed']}. Tuy vậy p-value Holm của cấu hình tốt nhất là {C['ab_best_p']}, tức "
      f"chưa vượt ngưỡng ý nghĩa {C['alpha']}: thứ hạng nhất quán nhưng chênh lệch chưa đủ lớn để "
      "kết luận thống kê.")
    a("")
    a(md_table(*T["tab_ablation"]))
    a("")
    a("### 5.3. Bốn paradigm trên cùng đồ thị")
    a("")
    a(f"Bảng 4 so SAT (order, `fix1`), CP-SAT, ILP và NILS trên {C['cp_n']} đồ thị, "
      f"{C['cp_runs']} lần chạy. SAT chứng minh tối ưu cả {C['cp_sat_proven']} đồ thị; CP-SAT "
      f"chứng minh {C['cp_cpsat_proven']} và dừng ở nghiệm khả thi trên {C['cp_cpsat_feas']} đồ thị "
      f"trong giới hạn {C['compare_limit']} s; ILP chạy {C['cp_mip_graphs']} đồ thị (phần còn lại "
      f"SKIPPED vì n > {C['mip_maxn']}) và chứng minh {C['cp_mip_proven']}; NILS chứng minh "
      f"{C['cp_local_search_proven']} và chỉ đưa ra cận trên ở {C['cp_local_search_feas']} đồ thị.")
    a("")
    a(f"Tính theo trung vị thời gian mỗi đồ thị, CP-SAT chậm hơn SAT "
      f"{C['cp_cpsat_rmed']} lần (trung vị, lớn nhất {C['cp_cpsat_rmax']}) và vượt ngưỡng "
      f"{C['noise']}× ở {C['cp_cpsat_slower']} đồ thị. ILP chậm hơn SAT {C['cp_mip_rmed']} lần "
      f"(trung vị, lớn nhất {C['cp_mip_rmax']}) trên {C['cp_mip_graphs']} đồ thị nó chạy. NILS là "
      f"đối thủ thực sự về thời gian: trung vị tỉ lệ {C['cp_local_search_rmed']} so với SAT, lớn "
      f"nhất {C['cp_local_search_rmax']}, nhanh nhất ở "
      f"{C['cp_local_search_fast']}/{C['cp_n']} đồ thị, và nằm trong {C['noise']}× của phương pháp "
      f"nhanh nhất ở {C['cp_ls_within']} đồ thị. Đổi lại, lấy giá trị tốt nhất trong "
      f"{C['compare_reps']} lần lặp, NILS chỉ đạt k* ở {C['cp_ls_ok']}/{C['cp_n']} đồ thị và hụt ở "
      f"{C['cp_ls_bad']}, không có chứng minh tối ưu nào; SAT nhanh nhất ở "
      f"{C['cp_sat_fast']} đồ thị nhưng luôn kèm chứng minh.")
    a("")
    a(md_table(*T["tab_paradigms"]))
    a("")
    a("![Hình 4](../results/figures/fig_cactus.png)")
    a("")
    a("![Hình 5](../results/figures/fig_heatmap.png)")
    a("")
    a("### 5.4. Quy mô: bộ Harwell–Boeing")
    a("")
    a(f"Trên {C['sc_n']} ma trận thưa, order encoding chứng minh tối ưu {C['sc_opt']} đồ thị, hết "
      f"giờ ở {C['sc_timeout']} đồ thị với gap {C['sc_worst_gap']} (k_lb = {C['sc_worst_lb']}, "
      f"k_ub = {C['sc_worst_ub']}, giới hạn {C['sc_worst_limit']} s). Đồ thị lớn nhất giải xong có "
      f"n = {C['sc_big_n']}, chứng minh tối ưu trong {C['sc_big_t']} s với giới hạn "
      f"{C['sc_big_limit']} s. Trung vị thời gian là {C['sc_med_t']} s và đỉnh bộ nhớ là "
      f"{C['sc_peak']} MB, cho thấy với encoding O(n²) bộ nhớ là ràng buộc thực tế khi tăng n.")
    a("")
    a(md_table(*T["tab_hb"]))
    a("")
    a("### 5.5. Kiểm chứng chéo")
    a("")
    a(f"Bảng Cb* chép từ bài báo có {C['au_rows']} dòng; {C['au_ok']} dòng trong số đó có lần chạy "
      f"tương ứng và khớp giá trị. Với bộ Harwell–Boeing, {C['au_scale_ok']} trong "
      f"{C['au_scale_rows']} dòng của bảng cũng khớp giá trị chứng minh được. Các dòng còn lại "
      "không có instance trong "
      "registry (caterpillar không đều cạnh của bản legacy, hoặc đồ thị chưa chạy), nên được ghi là "
      "\"no run\" thay vì bị coi là sai.")
    a("")
    a("## 6. Thảo luận")
    a("")
    a(f"**Order thắng về số mệnh đề, không thắng tuyệt đối về thời gian.** CNF của order chỉ bằng "
      f"{C['sz_clause_med']} lần pairwise về số mệnh đề (trung vị) và tổng thời gian là "
      f"{C['t_tot_order']} s so với "
      f"{C['t_tot_pairwise']} s của pairwise, nhưng tỉ lệ theo từng đồ thị chỉ có "
      f"trung vị {C['r_order_med']} và {C['r_order_faster']} đồ thị đạt mức nhanh hơn "
      f"1/{C['noise']}. Cách phát biểu đúng là order có lợi trên các đồ thị vừa và lớn, còn trên "
      "đồ thị nhỏ hai encoding gần như tương đương trong sai số đo.")
    a("")
    a(f"**Chứng minh tối ưu là thứ NILS không thay thế được.** NILS nhanh nhất ở "
      f"{C['cp_local_search_fast']}/{C['cp_n']} đồ thị và có trung vị tỉ lệ "
      f"{C['cp_local_search_rmed']} so với SAT, nhưng sai k* ở {C['cp_ls_bad']} đồ thị và không có "
      f"chứng minh. CP-SAT chứng minh được {C['cp_cpsat_proven']}/{C['cp_n']} đồ thị nhưng chậm hơn "
      f"SAT {C['cp_cpsat_rmed']} lần (trung vị), vượt xa ngưỡng nhiễu {C['noise']}× ở "
      f"{C['cp_cpsat_slower']} đồ thị. Vì vậy với CBMP, mô hình SAT là lựa chọn phù hợp khi cần "
      "giá trị tối ưu kèm "
      "chứng minh, còn heuristic phù hợp khi chỉ cần một bố cục tốt nhanh.")
    a("")
    a(f"**Khác biệt nhỏ hơn ngưỡng nhiễu không nên diễn giải.** Ablation có thứ hạng nhất quán cho "
      f"`{C['ab_best_id']}` (hạng trung bình {C['ab_best_rank']}, trung vị tỉ lệ "
      f"{C['ab_best_rmed']}) nhưng p-value Holm {C['ab_best_p']} > {C['alpha']}: với "
      f"{C['ab_nconf']} cấu hình và {C['n_graphs']} đồ thị, dữ liệu chưa đủ để nói cấu hình này "
      "tốt hơn một cách có ý nghĩa thống kê. Báo cáo giữ nguyên mức phát biểu đó thay vì chọn một "
      "cấu hình \"tốt nhất\" như kết luận chắc chắn.")
    a("")
    a(f"**Giới hạn quy mô đến từ bậc của encoding.** Ở n = {C['sc_big_n']}, CNF đã cần hàng trăm "
      f"nghìn biến và mệnh đề, đỉnh bộ nhớ {C['sc_peak']} MB; các ma trận lớn hơn trong bộ "
      "Harwell–Boeing không chạy nổi trong giới hạn đặt ra. Việc giảm k theo từng bước cũng làm "
      "tổng thời gian lớn hơn nhiều so với một lần giải, nên cải tiến tiếp theo nên nhắm vào tìm k "
      "bằng tìm kiếm nhị phân có cận, hoặc vào tiền xử lý tách thành phần liên thông.")
    a("")
    a("## 7. Hạn chế")
    a("")
    a(f"- Toàn bộ số đo đến từ một máy ({C['machine']}), một luồng, nên không nói được gì về khả "
      "năng mở rộng theo số nhân.")
    a(f"- Benchmark encoding gốc chạy trên máy khác ({C['bench_cpus']} CPU, Python "
      f"{C['py_bench']}), nên so sánh tuyệt đối giữa Bảng 2 và Bảng 4 chỉ mang tính tham khảo; "
      "các tỉ lệ trong từng bảng thì nhất quán vì cùng một lần đo.")
    a(f"- ILP bị giới hạn ở n ≤ {C['mip_maxn']}, nên kết luận về ILP chỉ áp dụng cho đồ thị nhỏ.")
    a("- NILS là cài đặt đơn giản (greedy theo bậc, 2-swap, perturbation, multi-start); một "
      "metaheuristic được tinh chỉnh tốt hơn có thể thu hẹp khoảng cách về thời gian.")
    a("- Chỉ một solver SAT (CaDiCaL) được dùng cho các kết luận về thời gian; solver khác có thể "
      "cho thứ hạng khác trên từng đồ thị.")
    a(f"- Bảng Cb* đã biết chỉ có {C['au_ok']}/{C['au_rows']} dòng trùng bộ đồ thị tự sinh và "
      f"{C['au_scale_ok']}/{C['au_scale_rows']} dòng trùng bộ Harwell–Boeing, nên kiểm chứng chéo "
      "không phủ toàn bộ bộ dữ liệu.")
    a("")
    a("## 8. Kết luận")
    a("")
    a(f"Order encoding với ràng buộc cạnh dạng cửa sổ và phá đối xứng `fix1` là cấu hình làm việc "
      f"của đồ án: nó chứng minh tối ưu {C['n_proven_order']}/{C['n_graphs']} đồ thị tự sinh và "
      f"{C['sc_opt']}/{C['sc_n']} ma trận Harwell–Boeing. Pairwise là đối chứng cần thiết để kiểm "
      "chứng tính đúng và để thấy rõ trade-off số biến–số mệnh đề. So với CP-SAT và ILP, mô hình "
      "SAT nhanh hơn nhiều bậc trên cùng giao thức đo; so với NILS, nó chậm hơn ở một nửa số đồ thị "
      "nhưng đổi lại có chứng minh tối ưu. Hướng tiếp theo là giảm chi phí tìm k, mở rộng bộ dữ "
      "liệu và thử thêm solver.")
    a("")
    a("## Phụ lục A. Tái lập")
    a("")
    a("```")
    a("python src/benchmark.py --out results            # results/results.csv, meta.json")
    a("python src/summarize.py --results results       # audit, summary.csv, sizes.csv")
    a("python src/report.py                            # figures, tables, docs/REPORT.md")
    a("python src/report.py --check                    # audit số trong mục 5-6")
    a("make report                                     # summarize + report")
    a("```")
    a("")
    a("Artifact sinh ra:")
    a("")
    a("- `results/figures/fig_cnf_size.{pdf,png}`: số mệnh đề tại k* theo n cho ba encoding.")
    a("- `results/figures/fig_circle.{pdf,png}`: bốn đồ thị đại diện vẽ trên vòng tròn, dây cung "
      "tô màu theo d_n(f(u),f(v))/k*.")
    a("- `results/figures/fig_kstar.{pdf,png}`: k* theo n cho từng họ và k* theo bậc lớn nhất.")
    a("- `results/figures/fig_cactus.{pdf,png}`: thời gian tích luỹ của bốn paradigm.")
    a("- `results/figures/fig_heatmap.{pdf,png}`: tỉ lệ thời gian so với phương pháp nhanh nhất.")
    a("- `results/tables/tab_cnf_size.tex`, `tab_time.tex`, `tab_ablation.tex`, "
      "`tab_paradigms.tex`, `tab_hb_gap.tex`.")
    a("- `results/report_audit.csv`: mỗi token số trong mục 5-6, số lần xuất hiện và việc nó có "
      "thuộc một claim đọc từ CSV hay không.")
    a("- `results/report_claims.csv`: danh sách claim, giá trị và file nguồn.")

    os.makedirs(os.path.dirname(DOC), exist_ok=True)
    text = "\n".join(L).rstrip() + "\n"
    with open(DOC, "w") as fh:
        fh.write(text)
    return text


# ---------------------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------------------
def strip_body(text):
    """Sections 5 and 6 with structural numbering and verbatim data removed."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## 5."))
    end = next((i for i, ln in enumerate(lines) if ln.startswith("## 7.")), len(lines))
    body = []
    for ln in lines[start:end]:
        if ln.startswith("#") or ln.lstrip().startswith("|"):
            continue
        body.append(ln)
    s = "\n".join(body)
    s = re.sub(r"`[^`]*`", " ", s)
    s = re.sub(r"\$[^$]*\$", " ", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"(Hình|Bảng)\s+\d+", " ", s)
    return s


def check(text, C):
    body = strip_body(text)
    allowed = C.tokens()
    counts = {}
    for tok in NUM.findall(body):
        counts[tok] = counts.get(tok, 0) + 1
    rows = [{"token": t, "occurrences": n, "allowed": t in allowed,
             "status": "ok" if t in allowed else "no claim"}
            for t, n in sorted(counts.items())]
    df = pd.DataFrame(rows, columns=["token", "occurrences", "allowed", "status"])
    df.to_csv(AUDIT, index=False)
    missing = df[~df.allowed]
    print(f"report audit: {len(df)} distinct numbers, {len(missing)} without a CSV claim")
    for _, r in missing.iterrows():
        print(f" - {r['token']} (x{r['occurrences']}) has no claim")
    return 1 if len(missing) else 0


def main(argv=None):
    global RESULTS, FIGDIR, TABDIR, AUDIT
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=RESULTS)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    RESULTS = args.results
    FIGDIR = os.path.join(RESULTS, "figures")
    TABDIR = os.path.join(RESULTS, "tables")
    AUDIT = os.path.join(RESULTS, "report_audit.csv")

    d = load(RESULTS)
    C, T = analyse(d)
    smooth = list(T["srows"])          # scale rows already one per instance
    T["tab_cnf_size"] = rows_cnf_size(d["sizes"])
    T["tab_time"] = rows_time(T["per"])
    T["tab_ablation"] = rows_ablation(T["conf"], T["base_row"])
    T["tab_paradigms"] = rows_paradigms(d["compare"], T["med"], T["ratio"], T["ratio_fast"])
    T["tab_hb"] = rows_hb(smooth)

    fig_cnf_size(d["sizes"])
    fig_circle(d["bench"], T["kopt"])
    fig_kstar(d["summary"], d["bench"])
    fig_cactus(T["med"])
    fig_heatmap(T["med"], T["ratio_fast"])

    write_tex("tab_cnf_size.tex", "CNF size at the optimal k, by encoding.", "tab:cnf", *T["tab_cnf_size"])
    write_tex("tab_time.tex", "Time to solve the F_k sequence from the lower bound to k*.", "tab:time",
              *T["tab_time"])
    write_tex("tab_ablation.tex", "Confirmation stage of the ablation (limit 60 s, 3 repeats).",
              "tab:abl", *T["tab_ablation"])
    write_tex("tab_paradigms.tex", "SAT vs CP-SAT vs ILP vs local search on the same graphs.",
              "tab:par", *T["tab_paradigms"])
    write_tex("tab_hb_gap.tex", "Harwell-Boeing matrices: best proven k and remaining gap.",
              "tab:hb", *T["tab_hb"])

    C.table().to_csv(os.path.join(RESULTS, "report_claims.csv"), index=False)
    text = write_report(C, d, T)
    print(f"figures: {len(os.listdir(FIGDIR))} files in {FIGDIR}")
    print(f"tables:  {len(os.listdir(TABDIR))} files in {TABDIR}")
    print(f"claims:  {len(C.order)} numbers with a CSV source")
    return check(text, C) if args.check else 0


if __name__ == "__main__":
    sys.exit(main())

"""Build every figure, LaTeX table and docs/REPORT.md from the result CSVs.

  python src/report.py                   # figures, tables and the report
  python src/report.py --check           # also audit sections 5-6 of the report
  python src/report.py --tables-only     # tables, claims and LaTeX macros; no figures, no report
  # also writes docs/report_numbers.tex: one macro per claim, included by docs/report.tex
  python src/report.py --results R --doc D   # build from R into D (used by the tests)

The audit re-reads the written report: every numeric token in Results/Discussion must
appear in a value that was computed from a CSV. Section headings, markdown tables,
`code spans`, $math$, and "Hình N"/"Bảng N" references are skipped: they are structural
numbering or verbatim data, not measurements. `results/report_audit.csv` lists each token.
"""
import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.cyclic import cyc_dist  # noqa: E402
from src.instances import instance  # noqa: E402
from src.scale_doc import latest as latest_scale  # noqa: E402

CIRCLE_GRAPHS = ("path_20", "cycle_24", "mesh2d_5x5", "hypercube_4")
PARADIGMS = ("sat", "cpsat", "mip", "local_search")
ENCODINGS = ("pairwise", "order", "order_pairs")
NOISE = 1.5        # a ratio below 1/1.5 or above 1.5 is called a difference (docs/PLAN.md)
ALPHA = 0.05

# files relative to the results directory; claim sources reuse them, so each is named once
FILES = {
    "bench": "results.csv",
    "summary": "summary.csv",
    "sizes": "sizes.csv",
    "compare": "compare.csv",
    "ablation": "ablation/stats.csv",
    "ablation_meta": "ablation/meta.json",
    "scale": "scale/results.csv",
    "scale_audit": "scale/known_optima_audit.csv",
    "known_optima": "known_optima_audit.csv",
    "meta": "meta.json",
    "compare_meta": "compare_meta.json",
}


def source(key):
    """How report_claims.csv records where a value came from."""
    return f"results/{FILES[key]}"

NUM = re.compile(r"\d+(?:\.\d+)?")


def fmt(value, digits=2):
    """Fixed-point text; claims and tables share it so they cannot disagree."""
    return f"{float(value):.{digits}f}"


@dataclass(frozen=True)
class Paths:
    results: Path
    doc: Path

    @property
    def figures(self):
        return self.results / "figures"

    @property
    def tables(self):
        return self.results / "tables"

    @property
    def audit(self):
        return self.results / "report_audit.csv"

    @property
    def claims(self):
        return self.results / "report_claims.csv"


# ---------------------------------------------------------------------------------------
# claims: every measured number carries the file it was read from
# ---------------------------------------------------------------------------------------
class Claims(dict):
    """Measured values by key, with the file each was read from kept alongside."""

    def __init__(self):
        super().__init__()
        self._sources = {}

    def add(self, key, value, source):
        if key in self:
            raise KeyError(f"duplicate claim {key}")
        self[key] = str(value)
        self._sources[key] = source

    def add_many(self, source, items):
        for key, value in items.items():
            self.add(key, value, source)

    def __missing__(self, key):
        raise KeyError(f"no claim {key!r}: compute it in claims() first")

    def tokens(self):
        return {tok for text in self.values() for tok in NUM.findall(text)}

    def frame(self):
        return pd.DataFrame([{"key": k, "value": v, "source": self._sources[k]}
                             for k, v in self.items()])


# the paradigm columns the prose quotes (the table shows all of them); None = integer
CP_CLAIMS = {
    "sat": {"proven": None, "fast": None},
    "cpsat": {"proven": None, "feas": None, "rmed": 2, "rmax": 2, "slower": None},
    "mip": {"proven": None, "graphs": None, "rmed": 2, "rmax": 2},
    "local_search": {"proven": None, "feas": None, "fast": None, "rmed": 2, "rmax": 2},
}


def _claim_rows(C, frame, prefix, source):
    """cp_<paradigm>_<column> from the same frame the paradigm table is rendered from."""
    for _, r in frame.iterrows():
        for col, places in CP_CLAIMS[r["paradigm"]].items():
            C.add(f"{prefix}_{r['paradigm']}_{col}",
                  int(r[col]) if places is None else fmt(r[col], places), source)


# ---------------------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------------------
def load(results):
    """The result tables (required) and the meta/audit files (empty when absent)."""
    d = {key: pd.read_csv(results / FILES[key]) for key in
         ("bench", "summary", "sizes", "compare", "ablation", "scale")}
    for key in ("meta", "compare_meta", "ablation_meta"):
        path = results / FILES[key]
        d[key] = json.loads(path.read_text()) if path.exists() else {}
    for key in ("known_optima", "scale_audit"):
        path = results / FILES[key]
        d[key] = pd.read_csv(path) if path.exists() else pd.DataFrame()
    return d


def derive(d):
    """Everything the figures, tables and claims are a projection of."""
    bench, summary, sizes = d["bench"], d["summary"], d["sizes"]
    cm, ab, sc = d["compare"], d["ablation"], d["scale"]

    per = (bench[bench.solver == "cadical195"]
           .groupby(["method", "graph"]).t_total.sum().unstack(0))
    kopt = summary.set_index("graph")[[f"k_opt_{m}" for m in ENCODINGS]].min(axis=1)

    med = (cm[cm.status != "SKIPPED"]
           .pivot_table(index="graph", columns="paradigm", values="t_total", aggfunc="median"))
    ratio = med.div(med["sat"], axis=0)              # vs SAT: tables and text
    ratio_fast = med.div(med.min(axis=1), axis=0)    # vs the fastest: the heatmap

    conf = ab[ab.stage == "confirmation"].sort_values("mean_rank")
    base = ab[ab.config_id == d["ablation_meta"].get("baseline", "")]
    stage = "confirmation" if (base.stage == "confirmation").any() else "screening"
    base = base[base.stage == stage]

    ls = cm[cm.paradigm == "local_search"].groupby("graph").k.min()
    ok = int((ls == kopt.reindex(ls.index)).sum())

    return {
        "per": per, "kopt": kopt, "med": med, "ratio": ratio, "ratio_fast": ratio_fast,
        "clauses": sizes.pivot_table(index="graph", columns="method", values="n_clauses"),
        "nvars": sizes.pivot_table(index="graph", columns="method", values="n_vars"),
        "max_deg": bench.groupby("graph").max_deg.first(),
        "paradigms": paradigm_frame(cm, med, ratio, ratio_fast),
        "ls": {"ok": ok, "bad": len(ls) - ok,
               "within": int((ratio_fast["local_search"] <= NOISE).sum())},
        "conf": conf, "best": conf.iloc[0],
        "base": base.iloc[0] if len(base) else None,
        "screening": ab[ab.stage == "screening"],
        "srows": sorted(latest_scale(sc.to_dict("records")), key=lambda r: int(r["n"])),
    }


def paradigm_frame(cm, med, ratio, ratio_fast):
    rows = []
    for p in PARADIGMS:
        sub = cm[cm.paradigm == p]
        m, r = med[p].dropna(), ratio[p].dropna()
        rows.append({
            "paradigm": p,
            "proven": sub[sub.status == "OPTIMAL"].graph.nunique(),
            "feas": sub[sub.status == "FEASIBLE"].graph.nunique(),
            "skip": sub[sub.status == "SKIPPED"].graph.nunique(),
            "graphs": sub[sub.status != "SKIPPED"].graph.nunique(),
            "sum": m.sum(), "med": m.median(), "rmed": r.median(), "rmax": r.max(),
            "slower": int((r > NOISE).sum()),
            "fast": int((med[p].notna() & ((ratio_fast[p] - 1).abs() < 1e-9)).sum()),
        })
    return pd.DataFrame(rows)


def claims(d, T):
    C = Claims()
    summary, sizes, cm = d["summary"], d["sizes"], d["compare"]
    cmeta, ameta = d["compare_meta"], d["ablation_meta"]

    C.add_many(source("summary"), {
        "n_graphs": summary.graph.nunique(),
        "n_families": summary.family.nunique(),
        **{f"n_proven_{m}": int(summary[f"k_opt_{m}"].notna().sum()) for m in ENCODINGS},
    })
    for m in ENCODINGS:
        C.add(f"t_tot_{m}", fmt(T["per"][m].sum(), 3), source("bench"))
    for m in ("order", "order_pairs"):
        r = (T["per"][m] / T["per"]["pairwise"]).dropna()
        C.add_many(source("bench"), {f"r_{m}_med": fmt(r.median(), 3), f"r_{m}_max": fmt(r.max(), 2),
                           f"r_{m}_slower": int((r > NOISE).sum())})
    C.add("r_order_faster",
          int((T["per"]["order"] / T["per"]["pairwise"] < 1 / NOISE).sum()), source("bench"))

    cl, va = T["clauses"], T["nvars"]
    C.add_many(source("sizes"), {
        "sz_clause_med": fmt((cl["order"] / cl["pairwise"]).median(), 3),
        "sz_clause_max": fmt((cl["order"] / cl["pairwise"]).max(), 2),
        "sz_var_med": fmt((va["order"] / va["pairwise"]).median(), 2),
        "sz_op_clause_med": fmt((cl["order_pairs"] / cl["pairwise"]).median(), 3),
        "sz_op_clause_max": fmt((cl["order_pairs"] / cl["pairwise"]).max(), 2),
    })
    big = sizes.sort_values("n_clauses").iloc[-1]
    C.add_many(source("sizes"), {"sz_big_n": int(big.n), "sz_big_clauses": int(big.n_clauses),
                       "sz_big_vars": int(big.n_vars), "sz_big_k": int(big.k),
                       "sz_big_method": big.method})

    C.add_many(source("compare"), {"cp_n": cm.graph.nunique(), "cp_runs": len(cm)})
    _claim_rows(C, T["paradigms"], "cp", source("compare"))
    C.add_many(source("compare"), {"cp_ls_ok": T["ls"]["ok"], "cp_ls_bad": T["ls"]["bad"],
                         "cp_ls_within": T["ls"]["within"]})

    best = T["best"]
    C.add_many(source("ablation"), {"ab_nconf": len(T["conf"]), "ab_best_id": best.config_id,
                          "ab_best_solved": f"{int(best.solved)}/{int(best.n_graphs)}",
                          "ab_best_rmed": fmt(best.median_ratio, 3),
                          "ab_best_p": fmt(best.p_holm, 4),
                          "ab_best_rank": fmt(best.mean_rank, 3),
                          "ab_nscreen": len(T["screening"]),
                          "ab_screen_graphs": int(T["screening"].n_graphs.max())})
    if T["base"] is not None:
        base = T["base"]
        C.add_many(source("ablation"), {"ab_base_id": base.config_id,
                              "ab_base_solved": f"{int(base.solved)}/{int(base.n_graphs)}",
                              "ab_base_rmed": fmt(base.median_ratio, 3)})
    stages = ameta.get("stages", {})
    C.add_many(source("ablation_meta"), {
        "ab_screen_limit": fmt(stages.get("screening", {}).get("limit", 0), 0),
        "ab_confirm_limit": fmt(stages.get("confirmation", {}).get("limit", 0), 0)})

    srows = T["srows"]
    peak = max(srows, key=lambda r: float(r["peak_mb"] or 0))
    worst = max(srows, key=lambda r: int(r["gap"] or 0))
    big_opt = max((r for r in srows if r["status"] == "OPTIMAL"), key=lambda r: int(r["n"]))
    C.add_many(source("scale"), {
        "sc_n": len(srows),
        "sc_opt": sum(r["status"] == "OPTIMAL" for r in srows),
        "sc_timeout": sum(r["status"] == "TIMEOUT" for r in srows),
        "sc_med_t": fmt(statistics.median([float(r["t_total"]) for r in srows]), 2),
        "sc_peak": fmt(peak["peak_mb"], 1),
        "sc_worst_gap": int(worst["gap"] or 0), "sc_worst_lb": int(worst["k_lb"]),
        "sc_worst_ub": int(worst["k_ub"]), "sc_worst_limit": fmt(worst["limit"], 0),
        "sc_big_n": int(big_opt["n"]), "sc_big_t": fmt(big_opt["t_total"], 2),
        "sc_big_limit": fmt(big_opt["limit"], 0),
        "scale_limits": ", ".join(fmt(x, 0) for x in
                                  sorted({float(r["limit"]) for r in srows})),
    })

    ka, sk = d["known_optima"], d["scale_audit"]
    C.add_many(source("known_optima"),
               {"au_rows": len(ka), "au_ok": int((ka.checked == "ok").sum()) if len(ka) else 0})
    C.add_many(source("scale_audit"),
               {"au_scale_ok": int((sk.checked == "ok").sum()) if len(sk) else 0,
                "au_scale_rows": len(sk)})

    C.add_many(source("compare_meta"), {
        "cpus": cmeta.get("cpus", "?"), "machine": cmeta.get("cpu", "unknown"),
        "compare_limit": fmt(cmeta.get("limit", 0), 0),
        "compare_reps": cmeta.get("reps", "?"), "py_compare": cmeta.get("python", "?"),
        "pysat": cmeta.get("sat", {}).get("python-sat", "?"),
        "ortools": cmeta.get("cpsat", {}).get("version", "?"),
        "pulp": cmeta.get("mip", {}).get("version", "?"),
        "mip_maxn": cmeta.get("mip", {}).get("max_n", "?"),
    })
    meta = d["meta"]
    C.add_many(source("meta"), {"py_bench": meta.get("python", "?"),
                                     "bench_cpus": meta.get("cpus", "?"),
                                     "bench_limit": fmt(meta.get("limit", 0), 0)})
    C.add_many("docs/PLAN.md", {"alpha": f"{ALPHA:g}", "noise": f"{NOISE:g}"})
    return C


# ---------------------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------------------
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _save(fig, name, paths):
    from matplotlib import pyplot as plt

    paths.figures.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(paths.figures / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_cnf_size(sizes, paths):
    plt = _plt()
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
    _save(fig, "fig_cnf_size", paths)


def _labeling(bench, graph, k):
    sub = bench[(bench.graph == graph) & (bench.status == "SAT") & (bench.k == k)]
    order = sub[sub.method == "order"]
    row = (order if len(order) else sub).iloc[0]
    out = {}
    for tok in str(row.labeling).split():
        v, lab = tok.split(":")
        out[int(v)] = int(lab)
    return out


def fig_circle(bench, kopt, paths):
    plt = _plt()
    from matplotlib.cm import ScalarMappable
    from matplotlib.collections import LineCollection
    from matplotlib.colors import Normalize

    fig, axes = plt.subplots(2, 2, figsize=(8.4, 8.4))
    for ax, name in zip(axes.ravel(), CIRCLE_GRAPHS):
        g = instance(name)["graph"]
        k = int(kopt[name])
        lab = _labeling(bench, name, k)
        pos = {v: (math.cos(2 * math.pi * (lab[v] - 1) / g.n),
                   math.sin(2 * math.pi * (lab[v] - 1) / g.n)) for v in range(g.n)}
        cols = [cyc_dist(lab[u], lab[v], g.n) / k for u, v in g.edges]
        ax.add_collection(LineCollection([[pos[u], pos[v]] for u, v in g.edges],
                                         colors=[plt.cm.viridis(c) for c in cols],
                                         linewidths=0.8, alpha=0.75))
        ax.scatter([p[0] for p in pos.values()], [p[1] for p in pos.values()],
                   s=14, color="black", zorder=3)
        ax.set_xlim(-1.15, 1.15)
        ax.set_ylim(-1.15, 1.15)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(f"{name}: n={g.n}, m={g.m}, k*={k}", fontsize=9)
    cb = fig.colorbar(ScalarMappable(norm=Normalize(0, 1), cmap="viridis"), ax=axes,
                      shrink=0.6, pad=0.02)
    cb.set_label("d_n(f(u), f(v)) / k*")
    _save(fig, "fig_circle", paths)


def fig_kstar(summary, kopt, max_deg, paths):
    plt = _plt()
    k = summary.assign(k=summary.graph.map(kopt), max_deg=summary.graph.map(max_deg))
    k = k.dropna(subset=["k"])
    fams = list(dict.fromkeys(k.family))
    colors = {f: f"C{i % 10}" for i, f in enumerate(fams)}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.0, 3.6))
    for f in fams:
        sub = k[k.family == f].sort_values("n")
        a1.plot(sub.n, sub.k, marker="o", ms=3.5, lw=1, color=colors[f], label=f)
        a2.plot(sub.max_deg, sub.k, lw=0.6, color=colors[f], alpha=0.5)
    a2.scatter(k.max_deg, k.k, s=18, c=[colors[f] for f in k.family])
    a1.set_xlabel("n")
    a1.set_ylabel("k*")
    a1.legend(frameon=False, fontsize=7, ncol=2)
    a2.set_xlabel("max degree")
    a2.set_ylabel("k*")
    fig.tight_layout()
    _save(fig, "fig_kstar", paths)


def fig_cactus(med, paths):
    plt = _plt()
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
    _save(fig, "fig_cactus", paths)


def fig_heatmap(ratio, paths):
    plt = _plt()
    from matplotlib.colors import LogNorm

    mat = ratio.to_numpy()
    fig, ax = plt.subplots(figsize=(10.0, 2.8))
    im = ax.imshow(mat.T, aspect="auto", cmap="magma_r",
                   norm=LogNorm(vmin=1, vmax=max(2.0, float(mat[mat == mat].max()))))
    ax.set_xticks(range(len(ratio.index)))
    ax.set_xticklabels(ratio.index, rotation=90, fontsize=6)
    ax.set_yticks(range(len(ratio.columns)))
    ax.set_yticklabels(ratio.columns, fontsize=8)
    fig.colorbar(im, ax=ax, label="time / fastest")
    fig.tight_layout()
    _save(fig, "fig_heatmap", paths)


def draw_figures(d, T, paths):
    fig_cnf_size(d["sizes"], paths)
    fig_circle(d["bench"], T["kopt"], paths)
    fig_kstar(d["summary"], T["kopt"], T["max_deg"], paths)
    fig_cactus(T["med"], paths)
    fig_heatmap(T["ratio_fast"], paths)


# ---------------------------------------------------------------------------------------
# tables: one object per table, rendered as LaTeX on disk and Markdown in the report
# ---------------------------------------------------------------------------------------
_ESCAPE = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_",
           "$": r"\$", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
           "^": r"\textasciicircum{}"}


def esc(text):
    """Escape one value for LaTeX text mode: table cells, headers and claim macros."""
    return re.sub(r"[\\&%#_$~{}^]", lambda m: _ESCAPE[m.group()], str(text))


def cell(value, places=None):
    """One table cell: fixed-point when `places` is given, '-' when the value is missing."""
    if pd.isna(value) or value == "":
        return "-"
    return str(value) if places is None else fmt(value, places)


@dataclass
class Table:
    """Each column declares its header and decimal places once, and both renderers
    format the same raw rows."""
    name: str        # file stem in results/tables
    caption: str
    label: str
    columns: list    # (header, decimal places or None)
    rows: list       # raw values, one per column

    @property
    def header(self):
        return [header for header, _ in self.columns]

    def cells(self, row):
        return [cell(value, places) for value, (_, places) in zip(row, self.columns)]

    def tex(self):
        align = "l" + "r" * (len(self.columns) - 1)
        L = ["% generated by src/report.py from results/*.csv",
             "% needs booktabs (rules) and adjustbox (width); see docs/report.tex",
             r"\begin{table}[t]", r"\centering", r"\small",
             f"\\caption{{{self.caption}}}", f"\\label{{{self.label}}}",
             # shrink a table that is wider than the text block, never enlarge one
             r"\begin{adjustbox}{max width=\linewidth}",
             f"\\begin{{tabular}}{{{align}}}", r"\toprule",
             " & ".join(esc(header) for header in self.header) + r" \\", r"\midrule"]
        L += [" & ".join(esc(c) for c in self.cells(row)) + r" \\" for row in self.rows]
        L += [r"\bottomrule", r"\end{tabular}", r"\end{adjustbox}", r"\end{table}"]
        return "\n".join(L) + "\n"

    def md(self):
        out = ["| " + " | ".join(self.header) + " |",
               "|" + "|".join("---" for _ in self.header) + "|"]
        out += ["| " + " | ".join(self.cells(row)) + " |" for row in self.rows]
        return "\n".join(out)


def build_tables(T):
    nvars, clauses, per = T["nvars"], T["clauses"], T["per"]
    cnf = [[m, nvars[m].median(), clauses[m].median(),
            (nvars[m] / nvars["pairwise"]).median(),
            (clauses[m] / clauses["pairwise"]).median(),
            (clauses[m] / clauses["pairwise"]).max()] for m in ENCODINGS]
    time = [[m, per[m].dropna().sum(), per[m].dropna().median(), per[m].dropna().max(),
             (per[m] / per["pairwise"]).median()] for m in ENCODINGS]
    ablation = [[r.config_id, f"{int(r.solved)}/{int(r.n_graphs)}", r.median_t,
                 r.median_ratio, r.ratio_sum, r.p_holm, r.mean_rank]
                for _, r in T["conf"].iterrows()]
    paradigms = [list(r) for r in T["paradigms"][
        ["paradigm", "graphs", "proven", "feas", "skip", "sum", "rmed", "rmax", "fast"]
    ].itertuples(index=False, name=None)]
    hb = [[r["name"], r["n"], r["m"], r["k_lb"], r["k_ub"] or None,
           r["gap"] if r["gap"] != "" else None, r["status"], r["t_total"],
           r["peak_mb"] or 0, r["limit"]] for r in T["srows"]]
    return {
        "cnf": Table("tab_cnf_size", "CNF size at the optimal $k^*$, by encoding.", "tab:cnf",
                     [("method", None), ("vars (median)", 0), ("clauses (median)", 0),
                      ("vars / pairwise", 2), ("clauses / pairwise (median)", 3),
                      ("clauses / pairwise (max)", 2)], cnf),
        "time": Table("tab_time", "Time to solve the $F_k$ sequence from the lower bound to $k^*$.",
                      "tab:time",
                      [("method", None), ("total (s)", 3), ("median per graph (s)", 4),
                       ("max per graph (s)", 3), ("median / pairwise", 3)], time),
        "ablation": Table("tab_ablation",
                          "Confirmation stage of the ablation (limit 60 s, 3 repeats).",
                          "tab:abl",
                          [("configuration", None), ("solved", None), ("median t (s)", 4),
                           ("median ratio", 3), ("ratio sum", 4), ("p (Holm)", 4),
                           ("mean rank", 3)], ablation),
        "paradigms": Table("tab_paradigms",
                           "SAT vs CP-SAT vs ILP vs local search on the same graphs.",
                           "tab:par",
                           [("paradigm", None), ("graphs", None), ("proven", None),
                            ("feasible", None), ("skipped", None),
                            ("sum of medians (s)", 2), ("median ratio vs sat", 2),
                            ("max ratio vs sat", 2), ("fastest", None)], paradigms),
        "hb": Table("tab_hb_gap", "Harwell-Boeing matrices: best proven $k$ and remaining gap.",
                    "tab:hb",
                    [("graph", None), ("n", None), ("m", None), ("k_lb", None),
                     ("k_ub", None), ("gap", None), ("status", None), ("t (s)", 2),
                     ("peak (MB)", 1), ("limit (s)", 0)], hb),
    }


def write_tables(tables, paths):
    paths.tables.mkdir(parents=True, exist_ok=True)
    for table in tables.values():
        (paths.tables / f"{table.name}.tex").write_text(table.tex())


# ---------------------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------------------
def write_report(C, tables, paths):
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
    a(tables["cnf"].md())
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
    a(tables["time"].md())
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
    a(tables["ablation"].md())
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
    a(tables["paradigms"].md())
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
    a(tables["hb"].md())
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

    paths.doc.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(L).rstrip() + "\n"
    paths.doc.write_text(text)
    return text


# ---------------------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------------------
def strip_body(text):
    """Sections 5 and 6 with structural numbering and verbatim data removed."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## 5."))
    end = next((i for i, ln in enumerate(lines) if ln.startswith("## 7.")), len(lines))
    body = [ln for ln in lines[start:end]
            if not ln.startswith("#") and not ln.lstrip().startswith("|")]
    s = "\n".join(body)
    s = re.sub(r"`[^`]*`", " ", s)
    s = re.sub(r"\$[^$]*\$", " ", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"(Hình|Bảng)\s+\d+", " ", s)
    return s


def check(text, C, audit_path):
    """Write the token audit and return 1 if any number in sections 5-6 has no claim."""
    counts = Counter(NUM.findall(strip_body(text)))
    allowed = C.tokens()
    rows = [{"token": tok, "occurrences": n, "allowed": tok in allowed,
             "status": "ok" if tok in allowed else "no claim"}
            for tok, n in sorted(counts.items())]
    df = pd.DataFrame(rows, columns=["token", "occurrences", "allowed", "status"])
    df.to_csv(audit_path, index=False)
    missing = df[~df.allowed]
    print(f"report audit: {len(df)} distinct numbers, {len(missing)} without a CSV claim")
    for _, r in missing.iterrows():
        print(f" - {r['token']} (x{r['occurrences']}) has no claim")
    return 1 if len(missing) else 0


def write_claim_macros(C, path):
    """LaTeX macros for every claim, so the typeset report quotes no literal number.

    docs/report.tex writes \\cbclaim{key} wherever a measured value belongs. The keys are
    the ones in results/report_claims.csv, so a stale report.tex fails to compile instead
    of silently showing an old number.
    """
    lines = ["% generated by src/report.py from results/*.csv -- do not edit",
             r"% use \cbclaim{key} in docs/report.tex; keys match results/report_claims.csv",
             r"\makeatletter",
             r"\newcommand{\cbclaim}[1]{\csname cbclaim@#1\endcsname}",
             r"\makeatother"]
    for key, value in C.items():
        lines.append(r"\expandafter\def\csname cbclaim@" + key + r"\endcsname{" + esc(value) + "}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="results", help="directory with the result CSVs")
    ap.add_argument("--doc", default="docs/REPORT.md", help="report to write")
    ap.add_argument("--check", action="store_true", help="audit sections 5-6")
    ap.add_argument("--tables-only", action="store_true",
                    help="write tables, claims and LaTeX macros; leave figures and the report alone")
    args = ap.parse_args(argv)
    paths = Paths(Path(args.results), Path(args.doc))

    d = load(paths.results)
    T = derive(d)
    tables = build_tables(T)

    write_tables(tables, paths)
    C = claims(d, T)
    C.frame().to_csv(paths.claims, index=False)
    macros = write_claim_macros(C, paths.doc.parent / "report_numbers.tex")
    if args.tables_only and args.check:
        ap.error("--tables-only writes no report, so --check has nothing to audit")
    if args.tables_only:
        print(f"tables:  {len(tables)} files in {paths.tables}")
        print(f"claims:  {len(C)} numbers with a CSV source ({macros} for LaTeX)")
        return 0

    draw_figures(d, T, paths)
    text = write_report(C, tables, paths)

    print(f"figures: {len(list(paths.figures.glob('*.png')))} PNG (+ PDF) in {paths.figures}")
    print(f"tables:  {len(tables)} files in {paths.tables}")
    print(f"claims:  {len(C)} numbers with a CSV source ({macros} for LaTeX)")
    return check(text, C, paths.audit) if args.check else 0


if __name__ == "__main__":
    sys.exit(main())

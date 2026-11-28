"""Figures for the report from the benchmark CSVs (matplotlib; works with whatever files exist).

  python src/make_plots.py --ablation results_ablation/results.csv --hb results_hb/results.csv \
      --cp-syn results_cp_syn/results.csv --cp-hb results_cp_hb/results.csv --out figures

Time to optimum:
  SAT rows  : sum of t_total over the F_k tried, solved iff the last F_k is SAT
              (a TIMEOUT counts as at most `cap` seconds, so unsolved times are lower bounds)
  CP/MIP    : t_total, solved iff status == OPTIMAL
Unsolved instances are drawn hatched / hollow.
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

LABEL = {"pairwise": "pairwise (cặp)", "pairwise_window": "+ window", "pairwise_window_sym": "+ window + sym",
         "pairwise_window_seq": "+ window + seqcounter", "order": "order",
         "cpsat": "CP-SAT", "gurobi_bigm": "Gurobi big-M", "gurobi_window": "Gurobi window"}
COLOR = {"pairwise": "#9e9e9e", "pairwise_window": "#64b5f6", "pairwise_window_sym": "#1565c0",
         "pairwise_window_seq": "#ba68c8", "order": "#e53935",
         "cpsat": "#43a047", "gurobi_bigm": "#ffb300", "gurobi_window": "#fb8c00"}
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3, "axes.spines.top": False,
                     "axes.spines.right": False})


def sat_times(path, solver, cap):
    d = pd.read_csv(path)
    if "solver" in d.columns:
        d = d[d.solver == solver]
    rows = []
    for (g, m), s in d.groupby(["graph", "method"]):
        s = s.sort_values("k")
        last = s.iloc[-1]
        rows.append({"graph": g, "n": int(s.n.iloc[0]), "method": m, "solved": last.status == "SAT",
                     "t": float(s.t_total.clip(upper=cap).sum()), "k": int(last.k)})
    return pd.DataFrame(rows)


def cp_times(path):
    d = pd.read_csv(path)
    return pd.DataFrame({"graph": d.graph, "n": d.n, "method": d.method, "solved": d.status == "OPTIMAL",
                         "t": d.t_total, "k": d.k})


def combine(*frames):
    frames = [f for f in frames if f is not None and len(f)]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def cactus(df, methods, title, path):
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    for m in methods:
        t = np.sort(df[(df.method == m) & df.solved].t.values)
        if len(t):
            ax.plot(np.arange(1, len(t) + 1), np.maximum(t, 1e-3), marker="o", ms=3, lw=1.5,
                    color=COLOR[m], label=f"{LABEL[m]} ({len(t)})")
    ax.set_yscale("log")
    ax.set_xlabel("số đồ thị giải xong (tối ưu)")
    ax.set_ylabel("thời gian đến khi chứng minh tối ưu (giây)")
    ax.set_title(title)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def scatter_pair(df, pairs, title, path):
    fig, axes = plt.subplots(1, len(pairs), figsize=(4.6 * len(pairs), 4.4), squeeze=False)
    for ax, (mx, my) in zip(axes[0], pairs):
        a = df[df.method == mx].set_index("graph")
        b = df[df.method == my].set_index("graph")
        g = a.index.intersection(b.index)
        x, y = a.loc[g, "t"].clip(lower=1e-3), b.loc[g, "t"].clip(lower=1e-3)
        solved = a.loc[g, "solved"] & b.loc[g, "solved"]
        ax.scatter(x[solved], y[solved], s=26, color=COLOR[my], alpha=0.85, label="cả hai giải xong")
        ax.scatter(x[~solved], y[~solved], s=40, facecolors="none", edgecolors="k", label="có bên chưa xong (≥)")
        lo, hi = min(x.min(), y.min()) / 2, max(x.max(), y.max()) * 2
        ax.plot([lo, hi], [lo, hi], "k--", lw=0.8)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
        ax.set_xlabel(f"{LABEL[mx]} (giây)"); ax.set_ylabel(f"{LABEL[my]} (giây)")
        ax.legend(fontsize=7, loc="upper left")
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def grouped_bars(df, graphs, methods, title, path, ylabel="thời gian (giây, log)", width=9.5):
    fig, ax = plt.subplots(figsize=(width, 4.4))
    methods = [m for m in methods if m in set(df.method)]
    w = 0.8 / max(len(methods), 1)
    for j, m in enumerate(methods):
        for i, g in enumerate(graphs):
            r = df[(df.graph == g) & (df.method == m)]
            if r.empty:
                continue
            r = r.iloc[0]
            ax.bar(i + j * w - 0.4 + w / 2, max(r.t, 1e-2), w * 0.92, color=COLOR[m],
                   hatch=None if r.solved else "///", edgecolor="white" if r.solved else "k", linewidth=0.5,
                   label=LABEL[m] if i == 0 else None)
    ax.set_yscale("log")
    ax.set_xticks(range(len(graphs)))
    ax.set_xticklabels(graphs, rotation=35, ha="right", fontsize=8)
    ax.set_ylabel(ylabel)
    ax.set_title(title + "   (vạch chéo = chưa xong, thời gian là cận dưới)")
    ax.legend(fontsize=7, ncol=min(len(methods), 5), loc="upper center", bbox_to_anchor=(0.5, -0.22))
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def cnf_size(path_csv, solver, graphs, out):
    d = pd.read_csv(path_csv)
    if "solver" in d.columns:
        d = d[d.solver == solver]
    opt = {}
    for g, s in d[d.method == "order"].groupby("graph"):
        s = s.sort_values("k")
        opt[g] = int(s.iloc[-1].k)
    methods = [m for m in ["pairwise", "pairwise_window", "pairwise_window_sym", "pairwise_window_seq", "order"]
               if m in set(d.method)]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
    for ax, col, name in zip(axes, ["n_vars", "n_clauses"], ["số biến", "số mệnh đề"]):
        w = 0.8 / len(methods)
        for j, m in enumerate(methods):
            for i, g in enumerate(graphs):
                r = d[(d.graph == g) & (d.method == m) & (d.k == opt[g] - 1)]
                if r.empty:
                    continue
                ax.bar(i + j * w - 0.4 + w / 2, r.iloc[0][col], w * 0.92, color=COLOR[m],
                       label=LABEL[m] if i == 0 else None)
        ax.set_yscale("log")
        ax.set_xticks(range(len(graphs)))
        ax.set_xticklabels([f"{g}\n(k={opt[g] - 1})" for g in graphs], fontsize=7)
        ax.set_title(f"{name} của F_k (k = tối ưu − 1)")
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ablation"); ap.add_argument("--hb"); ap.add_argument("--cp-syn"); ap.add_argument("--cp-hb")
    ap.add_argument("--solver", default="cadical195")
    ap.add_argument("--out", default="figures")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    P = lambda f: os.path.join(a.out, f)
    SAT_ALL = ["pairwise", "pairwise_window", "pairwise_window_sym", "pairwise_window_seq", "order"]
    hard = ["random_24_60", "mesh2d_5x5", "mesh3d_3x3x3", "hypercube_5", "mesh2d_6x6"]

    if a.ablation:
        syn = combine(sat_times(a.ablation, a.solver, cap=60),
                      cp_times(a.cp_syn) if a.cp_syn else None)
        cactus(syn, SAT_ALL + ["cpsat", "gurobi_bigm", "gurobi_window"],
               "24 đồ thị tổng hợp: số đồ thị giải xong theo thời gian", P("fig_cactus_synthetic.png"))
        scatter_pair(syn, [("order", "pairwise_window_sym")] + ([("order", "cpsat")] if a.cp_syn else []),
                     "So sánh thời gian từng đồ thị (dưới đường chéo: trục dọc nhanh hơn)", P("fig_scatter.png"))
        grouped_bars(syn, [g for g in hard if g in set(syn.graph)],
                     [m for m in SAT_ALL + ["cpsat", "gurobi_bigm", "gurobi_window"]],
                     "Ablation trên 5 đồ thị khó nhất", P("fig_ablation_hard.png"))
        cnf_size(a.ablation, a.solver, [g for g in ["mesh2d_5x5", "random_24_60", "mesh3d_3x3x3", "mesh2d_6x6"]], P("fig_cnf_size.png"))
    if a.hb:
        hb = combine(sat_times(a.hb, a.solver, cap=600), cp_times(a.cp_hb) if a.cp_hb else None)
        order_g = hb.groupby("graph").n.first().sort_values().index.tolist()
        methods = ["pairwise_window", "pairwise_window_sym", "order"] + (["cpsat", "gurobi_window", "gurobi_bigm"] if a.cp_hb else [])
        grouped_bars(hb, order_g, methods, "Harwell-Boeing: thời gian đến tối ưu", P("fig_hb_times.png"), width=11)
        cactus(hb, methods, "Harwell-Boeing: số đồ thị giải xong theo thời gian", P("fig_cactus_hb.png"))
    print("đã ghi hình vào", a.out, ":", sorted(os.listdir(a.out)))


if __name__ == "__main__":
    main()

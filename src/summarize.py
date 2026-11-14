"""Audit results.csv and write summary tables and a CNF-size figure.

  python src/summarize.py --results results
"""
import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

KNOWN = {"path": lambda n: 1, "cycle": lambda n: 1, "complete": lambda n: n // 2}


def audit(df):
    problems = []
    if df.duplicated(["graph", "method", "solver", "k"]).any():
        problems.append("duplicate (graph, method, solver, k) rows")
    if (df.status == "ERROR").any():
        problems.append(f"{(df.status == 'ERROR').sum()} ERROR rows")
    sat = df[df.status == "SAT"]
    if not sat.valid.astype(str).eq("True").all():
        problems.append("SAT row with valid != True")
    if (sat.cb > sat.k).any():
        problems.append("SAT row whose labeling exceeds k")
    for (g, meth, sol), grp in df.groupby(["graph", "method", "solver"]):
        s = grp[grp.status == "SAT"]
        if len(s) and (grp[grp.status != "SAT"].k > s.k.min()).any():
            problems.append(f"{g}/{meth}/{sol}: rows after the first SAT")
    opt = optima(df)
    for g, grp in opt.groupby("graph"):
        vals = set(grp.k_opt.dropna().astype(int))
        if len(vals) > 1:
            problems.append(f"{g}: methods disagree on the optimum {sorted(vals)}")
        fam = grp.family.iloc[0]
        if fam in KNOWN and vals and vals != {KNOWN[fam](int(grp.n.iloc[0]))}:
            problems.append(f"{g}: optimum {sorted(vals)} differs from the known value")
    return problems


def optima(df):
    rows = []
    for (g, meth, sol), grp in df.groupby(["graph", "method", "solver"]):
        s = grp[grp.status == "SAT"]
        last = grp.sort_values("k").iloc[-1]
        rows.append({"graph": g, "family": grp.family.iloc[0], "n": int(grp.n.iloc[0]), "m": int(grp.m.iloc[0]),
                     "method": meth, "solver": sol,
                     "k_opt": int(s.k.min()) if len(s) else None,
                     "finished": bool(len(s)), "last_status": last.status,
                     "t_total": float(grp.t_total.sum()),
                     "n_vars": int(last.n_vars) if last.n_vars == last.n_vars else None,
                     "n_clauses": int(last.n_clauses) if last.n_clauses == last.n_clauses else None})
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    args = ap.parse_args(argv)
    df = pd.read_csv(os.path.join(args.results, "results.csv"))
    problems = audit(df)
    opt = optima(df)

    ref = opt[opt.solver == "cadical195"]
    wide = ref.pivot_table(index=["graph", "family", "n", "m"], columns="method",
                           values=["k_opt", "n_clauses", "n_vars", "t_total"], aggfunc="first")
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index().sort_values(["family", "n"])
    wide.to_csv(os.path.join(args.results, "summary.csv"), index=False)

    # CNF sizes of every method at the agreed optimum k, built directly (no solving needed)
    from src.benchmark import METHODS, instances
    from src.encodings import ENCODERS
    graphs = {name: g for name, _, g in instances()}
    k_opt = ref[ref.finished].groupby("graph").k_opt.min()
    size_rows = []
    for name, k in k_opt.items():
        for meth, (encoding, opts) in METHODS.items():
            enc = ENCODERS[encoding](graphs[name], int(k), **opts)
            size_rows.append({"graph": name, "family": ref[ref.graph == name].family.iloc[0], "n": graphs[name].n,
                              "m": graphs[name].m, "k": int(k), "method": meth,
                              "n_vars": enc.n_vars, "n_clauses": enc.n_clauses})
    sizes = pd.DataFrame(size_rows)
    sizes.to_csv(os.path.join(args.results, "sizes.csv"), index=False)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for meth, mk in (("pairwise", "o"), ("order", "s"), ("order_pairs", "^")):
        sub = sizes[sizes.method == meth].sort_values("n")
        ax.scatter(sub.n, sub.n_clauses, marker=mk, s=18, label=meth)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("n = |V|"); ax.set_ylabel("clauses of F_k at the optimal k")
    ax.legend(frameon=False); fig.tight_layout()
    os.makedirs(os.path.join(args.results, "figures"), exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(args.results, "figures", f"fig_cnf_size.{ext}"), dpi=200)

    n_unf = int((~opt.finished).sum())
    print(f"rows: {len(df)}  jobs (graph,method,solver): {len(opt)}  unfinished: {n_unf}")
    print("audit:", "OK" if not problems else "")
    for p in problems:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

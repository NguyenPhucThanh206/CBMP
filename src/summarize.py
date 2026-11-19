"""Audit results.csv and write summary tables and a CNF-size figure.

  python src/summarize.py --results results
"""
import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.instances import KNOWN, read_known_optima  # noqa: E402  (KNOWN = default table path)

# closed forms for the generated families; the transcribed paper values live in
# benchmarks/known_optima.csv and are checked in known_optima_report()
FORMULA = {"path": lambda n: 1, "cycle": lambda n: 1, "complete": lambda n: n // 2}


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
        if fam in FORMULA and vals and vals != {FORMULA[fam](int(grp.n.iloc[0]))}:
            problems.append(f"{g}: optimum {sorted(vals)} differs from the known value")
    return problems


def known_optima_report(opt, path=KNOWN):
    """Check every transcribed paper value (benchmarks/known_optima.csv) against the runs.

    Graphs of the table that were not run are skipped, not failed; size mismatches and
    disagreeing optima are reported."""
    known = read_known_optima(path)
    checked, rows, problems = 0, [], []
    for name, ref in sorted(known.items()):
        sub = opt[opt.graph == name]
        if sub.empty:
            rows.append({"graph": name, "n": ref["n"], "cb_known": ref["cb_opt"],
                         "cb_found": "", "source": ref["source"], "checked": "no run"})
            continue
        vals = sorted(set(sub.k_opt.dropna().astype(int)))
        found = vals[0] if len(vals) == 1 else (vals or "")
        n_found, m_found = int(sub.n.iloc[0]), int(sub.m.iloc[0])
        checked += 1
        if n_found != int(ref["n"]) or m_found != int(ref["m"]):
            problems.append(f"{name}: n,m = {n_found},{m_found} but the table says "
                            f"{ref['n']},{ref['m']} ({ref['source']})")
        if vals and int(ref["cb_opt"]) not in vals:
            problems.append(f"{name}: found k* = {vals}, table says {ref['cb_opt']} "
                            f"({ref['source']})")
        rows.append({"graph": name, "n": n_found, "cb_known": ref["cb_opt"],
                     "cb_found": found, "source": ref["source"],
                     "checked": "ok" if vals and int(ref["cb_opt"]) in vals else
                                ("upper bound" if vals and min(vals) > int(ref["cb_opt"])
                                 else "not proven")})
    return checked, pd.DataFrame(rows), problems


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
    for col in ("peak_mb", "conflicts", "decisions"):   # older CSVs predate these columns
        if col not in df.columns:
            df[col] = pd.NA
    problems = audit(df)
    opt = optima(df)
    checked, known_rows, known_problems = known_optima_report(opt)
    problems += known_problems
    known_rows.to_csv(os.path.join(args.results, "known_optima_audit.csv"), index=False)

    # the Harwell-Boeing run lives in results/scale/; only proven rows can contradict the
    # table, a TIMEOUT upper bound above Cb* proves nothing
    scale_path = os.path.join(args.results, "scale", "results.csv")
    scale_checked = 0
    if os.path.exists(scale_path):
        srows = pd.read_csv(scale_path)
        srows = srows[srows.status == "OPTIMAL"]
        if len(srows):
            sopt = pd.DataFrame({"graph": srows.name, "n": srows.n, "m": srows.m,
                                 "k_opt": srows.k_ub.astype(int)})
            scale_checked, sreport, sproblems = known_optima_report(sopt)
            problems += sproblems
            out = os.path.join(args.results, "scale", "known_optima_audit.csv")
            sreport.to_csv(out, index=False)
            print(f"scale (proven rows only): {scale_checked} table rows matched a run")
            for _, r in sreport[sreport.checked != "no run"].iterrows():
                print(f"  {r['graph']:14s} n={r['n']:>4} k* found={str(r['cb_found']):>5}"
                      f" table={r['cb_known']:>3} ({r['source']}) {r['checked']}")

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
    print(f"known optima: {checked} of {len(known_rows)} table rows matched a run")
    if scale_checked:
        print(f"scale runs added {scale_checked} more checks (see above)")
    if checked:
        for _, r in known_rows[known_rows.checked != "no run"].iterrows():
            print(f"  {r['graph']:14s} n={r['n']:>4} k* found={str(r['cb_found']):>5}"
                  f" table={r['cb_known']:>3} ({r['source']}) {r['checked']}")
    print("audit:", "OK" if not problems else "")
    for p in problems:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

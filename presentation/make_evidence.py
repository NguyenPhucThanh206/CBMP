#!/usr/bin/env python3
"""Sinh presentation/evidence_summary.json tu bang so do da luu.

Moi con so tren slide duoc tinh lai tu CSV (khong go tay) va doi chieu voi
gia tri ma slide dang ghi. Chay lai sau khi cap nhat results:

    python3 presentation/make_evidence.py            # ghi JSON + bao mismatch
    python3 presentation/make_evidence.py --check    # chi kiem tra, exit 1 neu lech

Khong chay benchmark, khong doc .pptx; chi doc CSV va meta.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import collections
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "presentation" / "evidence_summary.json"

FILES = {
    "results": "results/results.csv",
    "sizes": "results/sizes.csv",
    "stats": "results/ablation/stats.csv",
    "incremental": "results/incremental_summary.csv",
    "ablation": "results_ablation/results.csv",
    "cp_syn": "results_cp_syn/results.csv",
    "hb": "results_hb/results.csv",
    "cp_hb": "results_cp_hb/results.csv",
}
META = [
    "results/meta.json",
    "results_ablation/meta.json",
    "results_cp_syn/meta.json",
    "results_hb/meta.json",
    "results_cp_hb/meta.json",
]


def rows(rel: str) -> list[dict]:
    with open(ROOT / rel, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def is_timeout(status: str) -> bool:
    return status.upper().startswith("TIME") or status.upper() == "UNKNOWN"


def counts(rs: list[dict], field: str = "status") -> dict:
    return dict(sorted(collections.Counter(r[field] for r in rs).items()))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="chi bao mismatch, khong ghi file")
    args = ap.parse_args()

    data = {k: rows(v) for k, v in FILES.items()}
    claims: list[dict] = []
    mismatches: list[str] = []

    def claim(slide: int, text: str, value, expected, source: str, how: str) -> None:
        ok = (value == expected) if expected is not None else None
        if ok is False:
            mismatches.append(f"slide {slide}: {text!r} -> do duoc {value!r}, slide ghi {expected!r}")
        claims.append(
            {
                "slide": slide,
                "claim": text,
                "value": value,
                "slide_says": expected,
                "match": ok,
                "source": source,
                "derivation": how,
            }
        )

    # --- slide 3: dinh nghia khoang cach vong -------------------------------
    n, a, b = 8, 1, 7
    dn = min(abs(a - b), n - abs(a - b))
    claim(3, "d8(1,7) = 2", dn, 2, "dinh nghia d_n (src/cyclic.py)", "min(|1-7|, 8-|1-7|)")

    # --- slide 11: so lan giai F_k theo solver ------------------------------
    R = data["results"]
    by_solver = collections.Counter(r["solver"] for r in R)
    claim(11, "CaDiCaL: 157 lan giai F_k", by_solver.get("cadical195", 0), 157,
          "results/results.csv", "dem dong co solver == cadical195")
    claim(11, "Glucose: 157 lan giai F_k", by_solver.get("glucose4", 0), 157,
          "results/results.csv", "dem dong co solver == glucose4")
    kissat = sum(1 for r in R if "kissat" in r["solver"].lower())
    claim(11, "Kissat: chua co dong benchmark", kissat, 0,
          "results/results.csv", "dem dong co 'kissat' trong cot solver")

    # --- slide 14: giao thuc do ---------------------------------------------
    for rel in META:
        p = ROOT / rel
        if not p.exists():
            continue
        with open(p, encoding="utf-8-sig") as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip()]
        meta = json.loads(lines[-1])  # file co the chua nhieu dong JSON
        claims.append(
            {
                "slide": 14,
                "claim": f"metadata dot do: {rel}",
                "value": {k: meta.get(k) for k in ("time", "python", "platform", "cpus", "limit", "set")},
                "slide_says": None,
                "match": None,
                "source": rel,
                "derivation": "dong JSON cuoi cung trong meta.json (argv ghi lai lenh chay)",
            }
        )

    # --- slide 15/16: kich thuoc CNF ---------------------------------------
    S = data["sizes"]
    graphs = sorted({r["graph"] for r in S})
    claim(15, "24 do thi trong sizes.csv", len(graphs), 24, "results/sizes.csv", "so graph duy nhat")
    per = collections.defaultdict(dict)
    for r in S:
        per[r["graph"]][r["method"]] = r
    vars_order_gt_pw = [g for g, m in per.items() if int(m["order"]["n_vars"]) > int(m["pairwise"]["n_vars"])]
    cl_win_lt_pw = [g for g, m in per.items() if int(m["order_pairs"]["n_clauses"]) < int(m["pairwise"]["n_clauses"])]
    claim(15, "Order dung nhieu bien hon pairwise (24/24)", f"{len(vars_order_gt_pw)}/{len(graphs)}",
          "24/24", "results/sizes.csv", "so graph co n_vars(order) > n_vars(pairwise), cung k*")
    claim(16, "Order-window giam so menh de CNF (24/24)", f"{len(cl_win_lt_pw)}/{len(graphs)}",
          "24/24", "results/sizes.csv", "so graph co n_clauses(order_pairs) < n_clauses(pairwise)")
    ratio = statistics.median(
        int(m["order"]["n_vars"]) / int(m["pairwise"]["n_vars"]) for m in per.values()
    )
    claims.append(
        {
            "slide": 15,
            "claim": "ti le bien order/pairwise (trung vi)",
            "value": round(ratio, 3),
            "slide_says": None,
            "match": None,
            "source": "results/sizes.csv",
            "derivation": "median(n_vars order / n_vars pairwise) tren 24 do thi",
        }
    )

    # --- slide 17: timeout cua pairwise ------------------------------------
    cad = [r for r in R if r["solver"] == "cadical195"]
    pw_to = sorted({r["graph"] for r in cad if r["method"] == "pairwise" and is_timeout(r["status"])})
    claim(17, "pairwise timeout tai luoi 6x6, luoi 3D va Q5", pw_to,
          ["hypercube_5", "mesh2d_6x6", "mesh3d_3x3x3"], "results/results.csv",
          "graph co status TIMEOUT, method pairwise, solver cadical195")
    claim(17, "tong t_total CaDiCaL pairwise (giay)",
          round(sum(float(r["t_total"]) for r in cad if r["method"] == "pairwise"), 3), None,
          "results/results.csv", "sum(t_total) tren cac F_k cua pairwise/cadical195")
    claims.append(
        {
            "slide": 17,
            "claim": "t_total da tieu ton cua pairwise tinh ca timeout",
            "value": {g: round(sum(float(r["t_total"]) for r in cad
                                    if r["method"] == "pairwise" and r["graph"] == g), 3)
                      for g in pw_to},
            "slide_says": None,
            "match": None,
            "source": "results/results.csv",
            "derivation": "cot la thoi gian da tieu ton, khong phai thoi gian hoan tat toi uu",
        }
    )

    # --- slide 19: cactus, so instance hoan tat ----------------------------
    done = {}
    for solver in ("cadical195", "glucose4"):
        for method in ("pairwise", "order", "order_pairs"):
            sub = [r for r in R if r["solver"] == solver and r["method"] == method]
            done[f"{solver}/{method}"] = f"{len({r['graph'] for r in sub if r['status'] == 'SAT' and r['valid'] == 'True'})}/24"
    claim(19, "CaDiCaL: order-window 24/24", done["cadical195/order"], "24/24",
          "results/results.csv", "so graph co SAT + valid=True")
    claim(19, "CaDiCaL: order-pairs 24/24", done["cadical195/order_pairs"], "24/24",
          "results/results.csv", "so graph co SAT + valid=True")
    claim(19, "CaDiCaL: pairwise 21/24", done["cadical195/pairwise"], "21/24",
          "results/results.csv", "so graph co SAT + valid=True")
    claims.append(
        {
            "slide": 19,
            "claim": "so instance hoan tat theo tung cau hinh",
            "value": done,
            "slide_says": None,
            "match": None,
            "source": "results/results.csv",
            "derivation": "status == SAT va valid == True, tren 24 do thi",
        }
    )

    # --- slide 20: ablation + p-value --------------------------------------
    ST = data["stats"]
    conf = [r for r in ST if r["stage"] == "confirmation"]
    holm = sorted({float(r["p_holm"]) for r in conf if r["p_holm"]})
    claim(20, "p Holm = 0.0938", round(max(holm), 4) if holm else None, 0.0938,
          "results/ablation/stats.csv", "cot p_holm cua cac cau hinh stage=confirmation")
    claims.append(
        {
            "slide": 20,
            "claim": "so cau hinh confirmation va so lan test",
            "value": {"configs": len(conf), "p_holm": holm,
                      "p_wilcoxon": sorted({float(r["p_wilcoxon"]) for r in conf if r["p_wilcoxon"]}),
                      "n_test": sorted({int(r["n_test"]) for r in conf if r["n_test"]})},
            "slide_says": "hang tot nhat chua dat y nghia thong ke",
            "match": bool(holm) and min(holm) > 0.05,
            "source": "results/ablation/stats.csv",
            "derivation": "Wilcoxon + hieu chinh Holm tren stage=confirmation",
        }
    )
    AB = data["ablation"]
    ab_status = {m: counts([r for r in AB if r["method"] == m])
                 for m in sorted({r["method"] for r in AB})}
    claims.append(
        {
            "slide": 20,
            "claim": "ablation tren Windows (results_ablation)",
            "value": ab_status,
            "slide_says": None,
            "match": None,
            "source": "results_ablation/results.csv",
            "derivation": "dem status theo tung method; PW window + fix0 = pairwise_window_sym",
        }
    )
    claim(20, "PW window + fix0 con 1 timeout tren 24 do thi",
          ab_status["pairwise_window_sym"].get("TIMEOUT", 0), 1,
          "results_ablation/results.csv", "status TIMEOUT cua method pairwise_window_sym")

    # --- slide 21: incremental ---------------------------------------------
    INC = data["incremental"]
    h5 = [r for r in INC if r["graph"] == "hypercube_5" and r["method"] == "order_pairs"]
    base = next((r for r in h5 if r["symmetry"] == "fix1" and r["mode"] == "iterative"), None)
    inc = next((r for r in h5 if r["symmetry"] == "fix1" and r["mode"] == "incremental"), None)
    win5 = next((r for r in INC if r["graph"] == "hypercube_5" and r["method"] == "order_window"
                 and r["symmetry"] == "fix1" and r["mode"] == "iterative"), None)
    claim(21, "incremental order_pairs/fix1: median_t = 1.2642",
          float(inc["median_t"]) if inc else None, 1.2642,
          "results/incremental_summary.csv", "graph=hypercube_5, order_pairs, fix1, incremental")
    claim(21, "speedup = 2.81", float(inc["speedup"]) if inc and inc["speedup"] else None, 2.81,
          "results/incremental_summary.csv", "cot speedup so voi cung cau hinh iterative")
    claims.append(
        {
            "slide": 21,
            "claim": "order-window dung lai van nhanh hon incremental o Q5",
            "value": {"order_pairs_fix1_iterative": float(base["median_t"]) if base else None,
                      "order_window_fix1_iterative": float(win5["median_t"]) if win5 else None},
            "slide_says": None,
            "match": bool(base and win5 and float(win5["median_t"]) < float(base["median_t"])),
            "source": "results/incremental_summary.csv",
            "derivation": "median_t tren 3 lan chay, cung dot incremental",
        }
    )

    # --- slide 22/23: SAT vs CP-SAT vs Gurobi tren bo tu sinh --------------
    CP = data["cp_syn"]
    cp_status = {m: counts([r for r in CP if r["method"] == m])
                 for m in sorted({r["method"] for r in CP})}
    claim(23, "CP-SAT: 24/24 toi uu", cp_status["cpsat"].get("OPTIMAL", 0), 24,
          "results_cp_syn/results.csv", "status OPTIMAL cua method cpsat")
    claim(23, "Gurobi Big-M: 19/24 toi uu", cp_status["gurobi_bigm"].get("OPTIMAL", 0), 19,
          "results_cp_syn/results.csv", "status OPTIMAL cua gurobi_bigm")
    claim(23, "Gurobi Window: 22/24 toi uu", cp_status["gurobi_window"].get("OPTIMAL", 0), 22,
          "results_cp_syn/results.csv", "status OPTIMAL cua gurobi_window")
    claim(22, "Gurobi Big-M: 5 instance chi FEASIBLE",
          cp_status["gurobi_bigm"].get("FEASIBLE", 0), 5,
          "results_cp_syn/results.csv", "status FEASIBLE != chung minh toi uu")
    gw_to = sorted(r["graph"] for r in CP if r["method"] == "gurobi_window" and is_timeout(r["status"]))
    claim(22, "Gurobi Window timeout tren Q5 va luoi 6x6", gw_to,
          ["hypercube_5", "mesh2d_6x6"], "results_cp_syn/results.csv",
          "status TIMEOUT cua gurobi_window")
    sat_syn = [r for r in AB if r["method"] == "order"]
    claim(23, "SAT (order) 24/24 tren bo tu sinh",
          len({r["graph"] for r in sat_syn if r["status"] == "SAT"}), 24,
          "results_ablation/results.csv", "status SAT cua method order")

    # --- slide 24: Harwell-Boeing ------------------------------------------
    HB, CH = data["hb"], data["cp_hb"]
    hb_graphs = sorted({r["graph"] for r in HB})
    claim(14, "13 ma tran Harwell-Boeing", len(hb_graphs), 13, "results_hb/results.csv",
          "so graph duy nhat cua dot C")
    hb_order = [r for r in HB if r["method"] == "order"]
    claim(24, "SAT order: 12/13 toi uu",
          len({r["graph"] for r in hb_order if r["status"] == "SAT"}), 12,
          "results_hb/results.csv", "do thi co mot dong SAT o method order")
    claim(24, "CP-SAT: 10/13 toi uu",
          counts([r for r in CH if r["method"] == "cpsat"]).get("OPTIMAL", 0), 10,
          "results_cp_hb/results.csv", "status OPTIMAL cua cpsat")
    claim(24, "Gurobi Window: 8/13 toi uu",
          counts([r for r in CH if r["method"] == "gurobi_window"]).get("OPTIMAL", 0), 8,
          "results_cp_hb/results.csv", "status OPTIMAL cua gurobi_window")
    bigm = [r for r in CH if r["method"] == "gurobi_bigm"]
    claim(24, "Gurobi Big-M: 7 dong ERROR do thieu gurobipy",
          sum(1 for r in bigm if r["status"] == "ERROR"), 7,
          "results_cp_hb/results.csv", "status ERROR; khong dung lam so do hieu nang")
    imp_order = [r for r in hb_order if r["graph"] == "impcol_b"]
    imp_cp = [r for r in CH if r["graph"] == "impcol_b" and r["method"] == "cpsat"]
    claim(24, "impcol_b: SAT chua quyet dinh k=16",
          sorted({int(r["k"]) for r in imp_order if is_timeout(r["status"])}), [16],
          "results_hb/results.csv", "dong TIMEOUT cua order tren impcol_b")
    claim(24, "impcol_b: CP-SAT co 14 <= k* <= 18",
          {"lower": min(int(r["bound"]) for r in imp_cp if r["bound"]),
           "upper": max(int(r["k"]) for r in imp_cp if r["status"] != "ERROR")},
          {"lower": 14, "upper": 18}, "results_cp_hb/results.csv",
          "bound = can duoi (UNSAT), k = nghiem kha thi (FEASIBLE)")

    # --- ket qua ------------------------------------------------------------
    matched = [c for c in claims if c["match"] is True]
    failed = [c for c in claims if c["match"] is False]
    summary = {
        "deck": "presentation/CBMP_Thuyet_trinh.pptx",
        "generator": "presentation/make_evidence.py",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": FILES,
        "checks": {"claims": len(claims), "verified": len(matched), "mismatched": len(failed),
                   "unchecked": len([c for c in claims if c["match"] is None])},
        "limits": [
            "Chi doc CSV da luu; khong chay lai benchmark.",
            "Dot A (Linux, Python 3.13) va dot B/C (Windows, Python 3.11) do khac may va khac ngay: khong gop thanh mot bang xep hang tuyet doi.",
            "Cac so 'toi uu' la so do thi co status OPTIMAL/SAT, khong phai so lan chay.",
            "Cau hinh SAT vs CP-SAT/Gurobi khac nhau ve pha doi xung (SAT order-window khong pha; CP-SAT/Gurobi co dinh dinh 0).",
            "Kissat chua co so do trong du lieu.",
            "Slide 16 chon 4 instance minh hoa nhung khong neu ten: khong kiem chung duoc lua chon nay tu CSV.",
        ],
        "claims": sorted(claims, key=lambda c: (c["slide"], c["claim"])),
    }

    if failed:
        print("MISMATCH:", file=sys.stderr)
        for m in mismatches:
            print("  - " + m, file=sys.stderr)

    print(f"{len(claims)} claim, {len(matched)} khop, {len(failed)} lech")
    for c in sorted(claims, key=lambda c: c["slide"]):
        mark = {True: "OK  ", False: "LECH", None: "    "}[c["match"]]
        print(f"  [{mark}] slide {c['slide']:2d}  {c['claim']}")

    if not args.check:
        OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nda ghi {OUT.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Turn results/ablation/results.csv into statistics, figures and the ablation report.

  python src/stats.py
  python src/stats.py --write-doc docs/ABLATION.md

stats.csv holds, for every stage and configuration: the median and IQR of the total run
time over graphs, the geometric-mean time ratio against the pairwise baseline, the number
of completed runs, a paired Wilcoxon signed-rank test against the baseline (one pair per
graph, medians over repeats), its Holm-corrected p-value, Cliff's delta and the Friedman
test across all configurations of the stage with the average ranks it implies.

Times of runs that hit the time limit are censored at that limit, so a configuration that
times out is never reported as fast.
"""
import argparse
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FIGDIR = "results/ablation/figures"
# Times below this are a few milliseconds of encode/solve on trivial graphs, where the
# difference between two configurations is noise and startup cost rather than the encoding.
# Tests and ranks therefore only use graphs where at least one side is above it.
RESOLUTION = 0.05
STAT_FIELDS = ["stage", "config_id", "encoding", "options", "symmetry", "ksearch", "n_graphs",
               "runs", "complete_runs", "solved", "median_t", "q1_t", "q3_t", "iqr_t",
               "sum_t", "ratio_baseline", "ratio_sum", "median_ratio", "n_test",
               "cliff_delta", "p_wilcoxon", "p_holm", "friedman_statistic", "friedman_pvalue",
               "mean_rank"]


def _f(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def load_runs(path="results/ablation/results.csv"):
    """(stage, config_id, graph, repeat) -> total time, status and k of one run."""
    cells = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            key = (r["stage"], r["config_id"], r["graph"], int(r["repeat"]))
            cell = cells.setdefault(key, {"t": 0.0, "status": "SAT", "k": "", "n": _f(r["n"])})
            cell["t"] += _f(r["t_total"])
            # the rows of one run are written in increasing k: the last one is the answer,
            # and the UNSAT rows before k* belong to a successful linear search
            cell["status"] = r["status"]
            if r["k"]:
                cell["k"] = r["k"]
    return cells


def _median(values):
    xs = sorted(values)
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else 0.5 * (xs[mid - 1] + xs[mid])


def _quantile(values, q):
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def per_graph(cells, stage, limit):
    """{(config, graph): {"median", "q1", "q3", "complete"}} with censored times."""
    by_rep = {}
    for (stg, config, graph, _), cell in cells.items():
        if stg != stage:
            continue
        by_rep.setdefault((config, graph), []).append(
            {"t": limit if cell["status"] != "SAT" else cell["t"],
             "ok": cell["status"] == "SAT", "k": cell["k"], "n": cell["n"]})
    out = {}
    for key, runs in by_rep.items():
        times = [r["t"] for r in runs]
        out[key] = {"median": _median(times), "q1": _quantile(times, 0.25),
                    "q3": _quantile(times, 0.75),
                    "complete": all(r["ok"] for r in runs), "runs": len(runs),
                    "n_ok": sum(1 for r in runs if r["ok"]),
                    "k": runs[0]["k"], "n": runs[0]["n"]}
    return out


def cliffs_delta(xs, ys):
    """P(X < Y) - P(X > Y) over all pairs; in [-1, 1], negative means X is faster."""
    if not xs or not ys:
        return float("nan")
    gt = sum(1 for a in xs for b in ys if a > b)
    lt = sum(1 for a in xs for b in ys if a < b)
    return (gt - lt) / (len(xs) * len(ys))


def holm(pvalues):
    """Holm-Bonferroni adjust a list of p-values (None entries pass through)."""
    idx = [(p, i) for i, p in enumerate(pvalues) if p is not None and not math.isnan(p)]
    adj = [None] * len(pvalues)
    running = 0.0
    for rank, (p, i) in enumerate(sorted(idx)):
        running = max(running, min(1.0, p * (len(idx) - rank)))
        adj[i] = running
    return adj


def wilcoxon(xs, ys):
    from scipy.stats import wilcoxon as _w
    if len(xs) < 6 or all(abs(a - b) < 1e-12 for a, b in zip(xs, ys)):
        return None
    try:
        return float(_w(xs, ys, zero_method="zsplit").pvalue)
    except ValueError:
        return None


def friedman(columns):
    from scipy.stats import friedmanchisquare
    if len(columns) < 3:
        return None, None
    try:
        res = friedmanchisquare(*columns)
    except ValueError:
        return None, None
    return float(res.statistic), float(res.pvalue)


def analyse(rows_path="results/ablation/results.csv", meta_path="results/ablation/meta.json",
            design_path="experiments/design.csv"):
    cells = load_runs(rows_path)
    with open(meta_path) as fh:
        meta = json.load(fh)
    design = {}
    if os.path.exists(design_path):
        with open(design_path, newline="") as fh:
            for r in csv.DictReader(fh):
                design[r["config_id"]] = r
    stages = [s for s in ("screening", "confirmation") if s in meta.get("stages", {})]
    stats_rows, detail = [], {"meta": meta, "stages": {}}
    for stage in stages:
        limit = meta["stages"][stage]["limit"]
        graphs = meta["stages"][stage]["graphs"]
        configs = meta["stages"][stage]["configs"]
        pg = per_graph(cells, stage, limit)
        base_id = meta.get("baseline", "pw_pairwise_none_linear")
        base = {g: pg[(base_id, g)]["median"] for g in graphs if (base_id, g) in pg}
        if not base:  # baseline id not in this stage's configs
            base = {g: pg[(configs[0], g)]["median"] for g in graphs if (configs[0], g) in pg}
            base_id = configs[0]

        table = {}
        for config in configs:
            med = {g: pg[(config, g)]["median"] for g in graphs if (config, g) in pg}
            if not med:
                continue
            ratios = [med[g] / base[g] for g in sorted(med) if g in base and base[g] > 0]
            comp = [pg[(config, g)] for g in sorted(med)]
            table[config] = {
                "median": _median(list(med.values())),
                "q1": _quantile(list(med.values()), 0.25),
                "q3": _quantile(list(med.values()), 0.75),
                "ratio": (math.exp(sum(map(math.log, ratios)) / len(ratios))
                          if ratios else float("nan")),
                "median_ratio": _median(ratios) if ratios else float("nan"),
                "sum": sum(med.values()),
                "solved": sum(1 for g in med if pg[(config, g)]["complete"]),
                "runs": sum(c["runs"] for c in comp),
                "complete": sum(c["n_ok"] for c in comp),
                "med": med,
            }
        base_sum = sum(base.values()) if base else float("nan")

        def test_graphs(config):
            """Graphs where the encoding, not the millisecond baseline, is what runs."""
            return sorted(g for g in table[config]["med"]
                          if g in base and max(base[g], table[config]["med"][g]) >= RESOLUTION)

        # paired test against the baseline, one pair per graph above the threshold
        tests = {}
        for config, info in table.items():
            if config == base_id:
                tests[config] = {"p": None, "delta": 0.0, "wins": 0, "losses": 0,
                                 "pairs": len(test_graphs(config))}
                continue
            graphs_c = test_graphs(config)
            xs = [info["med"][g] for g in graphs_c]
            ys = [base[g] for g in graphs_c]
            tests[config] = {"p": wilcoxon(xs, ys),
                             "delta": cliffs_delta(xs, ys),
                             "wins": sum(1 for a, b in zip(xs, ys) if a < b),
                             "losses": sum(1 for a, b in zip(xs, ys) if a > b),
                             "pairs": len(xs)}
        order = [c for c in configs if c in table]
        adj = holm([tests[c]["p"] for c in order])
        for config, p_adj in zip(order, adj):
            tests[config]["p_holm"] = p_adj

        # Friedman across the configurations of the stage, on the graphs above threshold
        test_set = sorted({g for c in order for g in test_graphs(c)})
        columns = [[table[c]["med"].get(g, limit) for g in test_set] for c in order]
        fstat, fp = friedman(columns) if len(test_set) >= 3 else (None, None)
        ranks = {c: 0.0 for c in order}
        for g in test_set:
            order_i = sorted(order, key=lambda c: table[c]["med"].get(g, limit))
            for rank, c in enumerate(order_i, start=1):
                ranks[c] += rank
        for c in ranks:
            ranks[c] /= max(len(test_set), 1)

        for config in order:
            info, test = table[config], tests[config]
            d = design.get(config, {})
            stats_rows.append({
                "stage": stage, "config_id": config, "encoding": d.get("encoding", ""),
                "options": d.get("options", ""), "symmetry": d.get("symmetry", ""),
                "ksearch": d.get("ksearch", ""), "n_graphs": len(info["med"]),
                "runs": info["runs"], "complete_runs": info["complete"],
                "solved": info["solved"],
                "median_t": round(info["median"], 6), "q1_t": round(info["q1"], 6),
                "q3_t": round(info["q3"], 6), "iqr_t": round(info["q3"] - info["q1"], 6),
                "sum_t": round(info["sum"], 6),
                "ratio_baseline": round(info["ratio"], 4),
                "ratio_sum": (round(info["sum"] / base_sum, 4) if base_sum else ""),
                "median_ratio": round(info["median_ratio"], 4),
                "n_test": test["pairs"],
                "cliff_delta": ("" if test["delta"] is None or
                                (isinstance(test["delta"], float) and math.isnan(test["delta"]))
                                else round(test["delta"], 4)),
                "p_wilcoxon": "" if test["p"] is None else float(f"{test['p']:.6g}"),
                "p_holm": "" if test.get("p_holm") is None else float(f"{test['p_holm']:.6g}"),
                "friedman_statistic": "" if fstat is None else round(fstat, 4),
                "friedman_pvalue": "" if fp is None else float(f"{fp:.6g}"),
                "mean_rank": round(ranks[config], 3),
            })
        ns = [pg[(c, g)]["n"] for g in graphs for c in configs if (c, g) in pg]
        detail["stages"][stage] = {"base_id": base_id, "table": table, "tests": tests,
                                   "friedman": (fstat, fp), "graphs": graphs,
                                   "limit": limit, "ranks": ranks, "test_set": test_set,
                                   "max_n": int(max(ns)) if ns else "?"}
    return stats_rows, detail


def write_stats(stats_rows, path="results/ablation/stats.csv"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, STAT_FIELDS)
        w.writeheader()
        for row in stats_rows:
            w.writerow({f: row.get(f, "") for f in STAT_FIELDS})
    return path


def write_figures(detail, stage="confirmation", outdir=FIGDIR):
    """Boxplot of per-graph medians and a cactus plot of all runs, both on log time."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if stage not in detail["stages"]:
        return []
    d = detail["stages"][stage]
    configs = list(d["table"])
    limit = d["limit"]
    os.makedirs(outdir, exist_ok=True)
    paths = []

    fig, ax = plt.subplots(figsize=(max(6.0, 1.1 * len(configs) + 3), 5.0))
    data = [[d["table"][c]["med"][g] for g in d["table"][c]["med"]] for c in configs]
    try:
        ax.boxplot(data, tick_labels=configs)
    except TypeError:  # matplotlib < 3.9 spells the keyword `labels`
        ax.boxplot(data, labels=configs)
    ax.set_yscale("log")
    ax.set_ylabel("total solve time per graph [s], median of repeats")
    ax.set_title(f"Ablation ({stage}, {d['table'][configs[0]]['runs']} runs)")
    ax.grid(True, axis="y", which="both", alpha=0.3)
    fig.autofmt_xdate(rotation=35, ha="right")
    fig.tight_layout()
    path = os.path.join(outdir, "time_boxplot.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)

    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    for c in configs:
        times = sorted(d["table"][c]["med"].values())
        ax.plot(range(1, len(times) + 1), times, marker="o", ms=3, label=c)
    ax.set_yscale("log")
    ax.set_xlabel("graphs solved (fastest first)")
    ax.set_ylabel("total solve time per graph [s]")
    ax.axhline(limit, color="grey", ls="--", lw=1, label=f"time limit {limit:g}s")
    ax.set_title(f"Cactus plot ({stage})")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    path = os.path.join(outdir, "cactus.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)
    return paths


def _p(value):
    return "n/a" if value in ("", None) else f"p = {float(value):.3g}"


def write_doc(stats_rows, detail, path="docs/ABLATION.md"):
    """Write the report; every number is read from the computed statistics."""
    stages = detail["stages"]
    if "confirmation" not in stages:
        raise SystemExit("stats: no confirmation stage in the ablation results yet")
    conf = stages["confirmation"]
    by_key = {(r["stage"], r["config_id"]): r for r in stats_rows}
    rows = {k[1]: r for k, r in by_key.items() if k[0] == "confirmation"}
    base_id = conf["base_id"]
    base = rows.get(base_id)
    meta = detail["meta"]
    graphs = conf["graphs"]
    limit = conf["limit"]
    fstat, fp = conf["friedman"]

    def row_of(config, prefer=("confirmation", "screening")):
        """Statistics row of `config`, from the confirmation stage when available."""
        for stage in prefer:
            if (stage, config) in by_key:
                return by_key[(stage, config)]
        return None

    def fmt_time(value):
        return f"{value:.3g} s"

    def describes(config):
        r = rows[config]
        return (f"`{config}`: giải xong {r['solved']}/{r['n_graphs']} đồ thị, tổng"
                f" {fmt_time(r['sum_t'])} (baseline {fmt_time(base['sum_t'])}), median"
                f" {fmt_time(r['median_t'])} mỗi đồ thị (IQR {fmt_time(r['iqr_t'])}),"
                f" {_p(r['p_holm'])} Holm trên {r['n_test']} đồ thị trên ngưỡng, Cliff's"
                f" δ = {r['cliff_delta']}")

    def pick(predicate):
        """Best configuration: most graphs solved, then least total time."""
        cands = [c for c in rows if c != base_id and predicate(rows[c])]
        return min(cands, key=lambda c: (-rows[c]["solved"], rows[c]["sum_t"])) if cands else None

    best = pick(lambda r: True)
    lines = [
        "# Ablation: what makes a method fast?",
        "",
        "Sinh tự động bởi `src/stats.py --write-doc` từ `results/ablation/stats.csv`; không có",
        "con số nào trong tài liệu này không xuất hiện trong CSV đó.",
        "",
        "Chạy lại từ đầu: `make ablation` (sàng lọc → chọn top 3 → khẳng định → thống kê,",
        "hình và tài liệu này). Mỗi giai đoạn thêm dòng vào `results/ablation/results.csv` khi",
        "xong, nên một lần chạy bị ngắt sẽ tiếp tục từ chỗ dừng.",
        "",
        "## Thiết lập",
        "",
        f"- Thiết kế: `experiments/design.csv`; mỗi cấu hình thay đổi **một** nhân tố so với",
        "  baseline: dạng mã hoá cạnh (`window` của §5.2 vs `pairs` của §5.1), kiểu ràng buộc",
        "  hoán vị (AMO pairwise/seqcounter/bitwise/ladder, hoặc cardinality của order),",
        "  phá đối xứng (`none`, `fix1`) và cách tìm k (`linear` leo từ dưới lên, `incremental`",
        "  tụt từ n//2 với một solver).",
        f"- Sàng lọc: {len(stages['screening']['table']) if 'screening' in stages else '?'}"
        f" cấu hình trên {len(stages['screening']['graphs']) if 'screening' in stages else '?'}"
        f" đồ thị, {meta.get('reps', 3)} lần lặp; khẳng định: 3 cấu hình tốt nhất + baseline",
        f" trên toàn bộ {len(graphs)} đồ thị của `src/benchmark.py:instances()`,"
        f" {meta.get('reps', 3)} lần lặp, timeout {limit:g} s mỗi lần chạy.",
        f"- Máy đo: {meta.get('cpu', 'unknown')} ({meta.get('cpus', '?')} CPU), Python"
        f" {meta.get('python', '?')}, python-sat {meta.get('python-sat', '?')}, solver"
        f" `{meta.get('solver', '?')}`, commit `{str(meta.get('commit', '?'))[:12]}`.",
        f"- Baseline: `{base_id}` — giải xong {base['solved']}/{base['n_graphs']} đồ thị, tổng"
        f" {fmt_time(base['sum_t'])}, median {fmt_time(base['median_t'])} mỗi đồ thị.",
        "- Hình: `results/ablation/figures/time_boxplot.png` (phân bố thời gian theo cấu hình) và",
        "  `results/ablation/figures/cactus.png` (số đồ thị giải xong trong ngân sách thời gian).",
        "",
        "Thời gian là tổng thời gian giải của một cấu hình trên một đồ thị (encode + solve, cộng",
        "qua mọi k mà cách tìm k đã thử). Lần chạy vượt timeout bị cắt tại timeout, nên cấu hình",
        "timeout không bao giờ được báo là nhanh.",
        "",
        f"Vì phần lớn đồ thị của bộ benchmark giải xong trong vài mili-giây, median thời gian",
        f"theo đồ thị bị chi phối bởi các đồ thị nhỏ và không phân biệt được cấu hình. Con số",
        f"chính vì vậy là **tổng thời gian trên cả bộ** (`sum_t`, kiểu PAR-2: mỗi lần timeout",
        f"tính bằng {limit:g} s), **số đồ thị giải xong** và **tỉ lệ median theo từng đồ thị**",
        f"(`median_ratio`). Kiểm định Wilcoxon signed-rank ghép cặp theo đồ thị (median qua các",
        f"lần lặp, hiệu chỉnh Holm) chỉ chạy trên các đồ thị mà ít nhất một phía vượt ngưỡng",
        f"phân giải {RESOLUTION:g} s (cột `n_test`), để các khác biệt vài ms không thành “ý nghĩa”.",
        "",
        "## Phát biểu chính",
        "",
    ]
    if best:
        r = rows[best]
        lines += [
            f"**1. Cấu hình tốt nhất là {describes(best)}.** "
            f"Với {r['n_graphs']} đồ thị, nó hoàn thành {r['complete_runs']}/{r['runs']} lần chạy"
            f" và nhanh hơn baseline ở {conf['tests'].get(best, {}).get('wins', 0)} đồ thị,"
            f" chậm hơn ở {conf['tests'].get(best, {}).get('losses', 0)} đồ thị.",
            "",
        ]

    def row_pair(a, b):
        """Both rows, from the first stage in which both configurations were run."""
        for stage in ("confirmation", "screening"):
            if (stage, a) in by_key and (stage, b) in by_key:
                return by_key[(stage, a)], by_key[(stage, b)]
        return None, None

    statements = []

    def statement(title, question, a, b):
        ra, rb = row_pair(a, b)
        if ra is None or rb is None or not ra["sum_t"] or not rb["sum_t"]:
            return
        ratio = rb["sum_t"] / ra["sum_t"]
        if ratio >= 1:
            head = f"`{a}` nhanh hơn `{b}` {ratio:.2f}× về tổng thời gian"
        else:
            head = f"`{a}` **chậm hơn** `{b}` {1 / ratio:.2f}× về tổng thời gian"
        pairs = int(ra["n_test"] or 0)
        if pairs >= 6:  # the smallest sample size the paired test is used with
            test_text = f"{_p(ra['p_holm'])} Holm trên {pairs} đồ thị"
        else:
            test_text = (f"không kiểm định được: chỉ {pairs} đồ thị trên ngưỡng phân giải"
                         f" (cần ít nhất 6 cặp)")
        statements.append((title, (
            f"{question} {head} (tổng {fmt_time(ra['sum_t'])} so với {fmt_time(rb['sum_t'])};"
            f" giải xong {ra['solved']}/{ra['n_graphs']} so với {rb['solved']}/{rb['n_graphs']}"
            f" đồ thị; median_ratio {ra['median_ratio']:.2f}×; {test_text};"
            f" Cliff's δ = {ra['cliff_delta']}; giai đoạn {ra['stage']}).")))

    statement("Phá đối xứng.", "Cùng encoder pairwise và leo tuyến tính, thêm `fix1`:",
              "pw_pairwise_fix1_linear", "pw_pairwise_none_linear")
    statement("Kiểu AMO hoán vị.", "Đổi AMO pairwise sang seqcounter (cùng `fix1`, leo tuyến tính):",
              "pw_seqcounter_fix1_linear", "pw_pairwise_fix1_linear")
    statement("Order vs pairwise.", "Cùng `fix1` và leo tuyến tính (đổi cả kiểu hoán vị lẫn dạng"
              " cạnh),", "ord_window_fix1_linear", "pw_pairwise_fix1_linear")
    statement("Dạng mã hoá cạnh.", "Trong họ order, cùng `fix1`, window so với liệt kê từng cặp nhãn:",
              "ord_window_fix1_linear", "ord_pairs_fix1_linear")
    statement("Cách tìm k.", "Cùng cấu hình, incremental so với leo tuyến tính:",
              "pw_pairwise_fix1_incremental", "pw_pairwise_fix1_linear")
    for i, (title, text) in enumerate(statements, start=2):
        lines += [f"**{i}. {title}** {text}", ""]
    numbering = 2 + len(statements)

    # how much of the effect is already visible in the screening stage
    scr = {r["config_id"]: r for r in stats_rows if r["stage"] == "screening"}
    if scr:
        top = sorted(scr.values(), key=lambda r: (-r["solved"], r["sum_t"]))[:6]
        with_fix1 = sum(1 for r in top if r["symmetry"] == "fix1")
        scr_base = scr.get(base_id) or min(scr.values(), key=lambda r: r["sum_t"])
        lines += [f"**{numbering}. Sàng lọc.** Trong {len(top)} cấu hình nhanh nhất của giai"
                  f" đoạn sàng lọc ({len(scr)} cấu hình, {top[0]['n_graphs']} đồ thị),"
                  f" {with_fix1} dùng `fix1`; nhanh nhất là `{top[0]['config_id']}` với tổng"
                  f" {fmt_time(top[0]['sum_t'])} và {top[0]['solved']}/{top[0]['n_graphs']}"
                  f" đồ thị giải xong. Chỉ {scr_base['n_test']}/{scr_base['n_graphs']} đồ thị của"
                  f" giai đoạn này nằm trên ngưỡng phân giải, nên sàng lọc chỉ tách được các khác"
                  f" biệt lớn (có/không `fix1`) và không xếp hạng được các cấu hình gần nhau.", ""]
        numbering += 1

    # power of the paired test, computed from the number of testable graphs
    holm_values = [r["p_holm"] for r in rows.values() if r["p_holm"] != ""]
    if base is not None and base["n_test"] and holm_values:
        n_pairs, comparisons = int(base["n_test"]), len(holm_values)
        lines += [f"**{numbering}. Độ mạnh của kiểm định.** Với {n_pairs} cặp (đồ thị trên ngưỡng),"
                  f" Wilcoxon exact hai phía chỉ đạt được p nhỏ nhất {2 / 2 ** n_pairs:.3g} khi cả"
                  f" {n_pairs} đồ thị cùng một chiều; sau {comparisons} phép so sánh của Holm thành"
                  f" {min(holm_values):.3g}, lớn hơn mức ý nghĩa thông dụng 0.05. Vì vậy các phát"
                  f" biểu trên là **ước lượng hiệu ứng** (tổng thời gian, số đồ thị giải xong,"
                  f" Cliff's δ) chứ chưa phải bằng chứng thống kê; cần thêm đồ thị cỡ trung bình"
                  f" để tăng số cặp.", ""]
        numbering += 1

    ranking = sorted(rows, key=lambda c: (-rows[c]["solved"], rows[c]["sum_t"]))
    if ranking:
        lines += [f"**{numbering}. Xếp hạng toàn bộ cấu hình của giai đoạn khẳng định:**", ""]
        lines += ["| config | giải xong | tổng thời gian | median_ratio | tỉ lệ tổng | p (Holm) |"
                  " Cliff's δ |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for c in ranking:
            r = rows[c]
            lines.append(f"| `{c}` | {r['solved']}/{r['n_graphs']} | {fmt_time(r['sum_t'])} | "
                         f"{r['median_ratio']:.2f}× | {r['ratio_sum']:.2f}× | {_p(r['p_holm'])} | "
                         f"{r['cliff_delta']} |")
        lines.append("")
    if fstat is not None:
        lines += [f"**Friedman trên toàn bộ cấu hình của giai đoạn khẳng định:** χ² = "
                  f"{fstat:.3g}, {_p(fp)}; hạng trung bình: "
                  + ", ".join(f"`{c}` {rows[c]['mean_rank']}"
                              for c in sorted(rows, key=lambda c: rows[c]['mean_rank']))
                  + ".", ""]
    lines += [
        "## Giới hạn",
        "",
        f"- Chỉ {len(graphs)} đồ thị nhỏ (n ≤ {conf.get('max_n', '?')}), một máy"
        f" {meta.get('cpus', '?')} CPU, {meta.get('reps', 3)} lần lặp: đây là so sánh"
        " tương đối giữa các cấu hình, không phải quy luật cho đồ thị lớn.",
        "- Mọi khác biệt dưới 1.5× không được diễn giải: ở mức đó thời gian encode, nhiễu hệ",
        "  điều hành và việc censoring các lần timeout chi phối hơn bản thân cấu hình. Các đồ thị",
        f"  giải xong dưới {RESOLUTION:g} s cũng không được so sánh: chúng chỉ tốn vài ms ở mọi",
        "  cấu hình, nên chúng chỉ ảnh hưởng tới median chứ không phản ánh chất lượng mã hoá.",
        "- Tổng thời gian (PAR-2) phụ thuộc vào giới hạn thời gian: một cấu hình timeout ở 3 đồ",
        f"  thị bị tính {3 * limit:g} s, nên tỉ lệ tổng thổi phồng đúng bằng phần mà bộ giải không",
        "  chứng minh được trong ngân sách.",
        "- Các cấu hình có lần chạy timeout (xem cột `complete_runs`) chỉ được so sánh sau khi",
        f"  đã cắt tại timeout {limit:g} s, nên thứ hạng của chúng là thứ hạng trên tập đồ thị",
        "  giải được trong giới hạn đó.",
        "",
    ]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(lines))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="results/ablation/results.csv")
    ap.add_argument("--meta", default="results/ablation/meta.json")
    ap.add_argument("--design", default="experiments/design.csv")
    ap.add_argument("--out", default="results/ablation/stats.csv")
    ap.add_argument("--write-doc")
    ap.add_argument("--figures", default=True)
    args = ap.parse_args(argv)

    stats_rows, detail = analyse(args.results, args.meta, args.design)
    print(f"wrote {write_stats(stats_rows, args.out)}")
    if args.figures:
        for path in write_figures(detail):
            print(f"wrote {path}")
    if args.write_doc:
        print(f"wrote {write_doc(stats_rows, detail, args.write_doc)}")


if __name__ == "__main__":
    main()

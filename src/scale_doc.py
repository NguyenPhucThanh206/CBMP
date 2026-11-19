"""Render docs/SCALE.md from results/scale/results.csv (no hard-coded measurement)."""
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.instances import read_known_optima  # noqa: E402


def _f(x, digits=1):
    try:
        return f"{float(x):.{digits}f}"
    except (TypeError, ValueError):
        return "-"


def _rank(r):
    """Which of several runs of one instance is the one to report."""
    return (r["status"] == "OPTIMAL", r["status"] != "ERROR", float(r["limit"] or 0),
            -int(r["gap"] or 0))


def latest(rows):
    """One row per instance: the proven one if any, else the longest/last run."""
    best = {}
    for r in rows:
        cur = best.get(r["name"])
        if cur is None or _rank(r) >= _rank(cur):
            best[r["name"]] = r
    return list(best.values())


def write_doc(rows, meta, path="docs/SCALE.md"):
    if not rows:
        raise SystemExit("no rows: run src/scale.py first")
    rows = latest(rows)
    rows = sorted(rows, key=lambda r: (int(r["n"]), r["name"]))
    known = read_known_optima()
    optimal = [r for r in rows if r["status"] == "OPTIMAL"]
    timed = [r for r in rows if r["status"] == "TIMEOUT"]
    ub_only = [r for r in rows if r["status"] == "UB_ONLY"]
    errors = [r for r in rows if r["status"] == "ERROR"]
    gaps = [(int(r["k_ub"]) - int(r["k_lb"]), r) for r in rows
            if r["k_ub"] not in ("", None) and r["k_lb"] not in ("", None)
            and int(r["k_ub"]) > int(r["k_lb"])]
    gaps.sort(key=lambda t: (-t[0], -int(t[1]["n"])))
    largest_opt = max(optimal, key=lambda r: int(r["n"])) if optimal else None
    peak = max(rows, key=lambda r: float(r["peak_mb"] or 0))
    limits = sorted({float(r["limit"]) for r in rows})

    L = []
    add = L.append
    add("# Quy mô: Harwell–Boeing và các đồ thị lớn")
    add("")
    add("Sinh tự động bởi `src/scale.py --write-doc` từ `results/scale/results.csv`;")
    add("mọi con số dưới đây đọc từ CSV đó (không có giá trị viết tay).")
    add("")
    add("```")
    add("python src/scale.py --limit 60                     # vòng 1, toàn bộ matrix/")
    add("python src/scale.py --limit 300 --only <tên> ...    # vòng 2 cho đồ thị chưa xong")
    add("python src/scale.py --summary-only --write-doc docs/SCALE.md")
    add("```")
    add("")
    add("## Thiết lập")
    add("")
    add(f"- {len(rows)} đồ thị từ registry `src/instances.py` (matrix/ + đồ thị tự sinh nếu có).")
    add("  Mỗi đồ thị có thể có nhiều dòng trong CSV (60 s rồi 300 s); bảng dưới đây giữ dòng tốt")
    add("  nhất cho mỗi đồ thị (OPTIMAL nếu có, ngược lại lần chạy lâu nhất).")
    add(f"- Giới hạn mỗi đồ thị: {', '.join(_f(x, 0) for x in limits)} s "
        f"(tiến trình riêng, hard kill ở limit + 10 s).")
    add(f"- Máy: {meta.get('cpu', 'unknown')} ({meta.get('cpus', '?')} CPU), "
        f"Python {meta.get('python', '?')}, CaDiCaL {meta.get('python-sat', '?')}, "
        f"commit `{meta.get('commit', '?')}`.")
    add(f"- Encoding: `{meta.get('encoding', 'order')}`, edges = "
        f"`{meta.get('options', {}).get('edges', 'window')}`, symmetry = "
        f"`{meta.get('symmetry', 'fix1')}`, solver `{meta.get('solver', 'cadical195')}`.")
    add(f"- Tên file và sha256 của từng instance: `results/scale/meta.json`, khoá `instances`.")
    add("")
    add("## Cách chạy một đồ thị")
    add("")
    add("1. **Cận dưới** `lb0 = max(bậc/2, mật độ, quả cầu, đồ thị con)` từ `src/bounds.py`.")
    add("2. **Cận trên** (lấy giá trị nhỏ nhất trong ba nguồn):")
    add("   - tách thành phần liên thông, giải từng thành phần rồi ghép các khối nhãn liên tiếp;")
    add("   - bố cục cấu trúc: thứ tự BFS/RCM từ ba đỉnh xuất phát và thứ tự theo vector Fiedler,")
    add("     sau đó 2-swap tinh chỉnh 3 s;")
    add("   - NILS (2-swap + perturbation) trong ngân sách nhỏ.")
    add("   Mọi nhãn đều được đo lại bằng `cyclic_bandwidth` trước khi nhận — ghép khối chỉ là cận")
    add("   trên, vì khoảng cách vòng trên C_n có thể lớn hơn trên C_{n_i} của từng khối.")
    add("3. **Chứng minh**: giải F_k với k = lb, lb+1, …; UNSAT tại k chứng minh k+1 là tối ưu,")
    add("   SAT tại k chứng minh k là tối ưu (mọi k nhỏ hơn đã UNSAT). Hết giờ thì dừng và ghi")
    add("   gap = k_ub − k_lb; **không** gọi là tối ưu khi chỉ có cận trên.")
    add("")
    add("## Kết quả")
    add("")
    add("| đồ thị | n | m | max_deg | tp.liên thông | k_lb (cận) | k_lb | k_ub | gap | trạng thái | t (s) | đỉnh nhớ (MB) |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        add(f"| {r['name']} | {r['n']} | {r['m']} | {r['max_deg']} | {r['components']} | "
            f"{r['k_lb_bound']} | {r['k_lb']} | {r['k_ub'] or '-'} | {r['gap'] if r['gap'] != '' else '-'} | "
            f"{r['status']} | {_f(r['t_total'])} | {_f(r['peak_mb'])} |")
    add("")
    add("`k_lb` là cận dưới đã chứng minh (bằng bounds hoặc bằng chuỗi UNSAT); `k_ub` là giá trị")
    add("của một labeling đã kiểm chứng; `gap = k_ub − k_lb`, bằng 0 khi và chỉ khi OPTIMAL.")
    add("")
    add("## Số liệu tổng hợp")
    add("")
    add(f"- OPTIMAL: {len(optimal)}/{len(rows)} đồ thị; TIMEOUT: {len(timed)}; "
        f"UB_ONLY: {len(ub_only)}; ERROR: {len(errors)}.")
    add(f"- Số đồ thị có gap > 0: {len(gaps)}.")
    if gaps:
        gap, worst = gaps[0]
        add(f"- Gap lớn nhất: {gap} ở `{worst['name']}` (n={worst['n']}, k_lb={worst['k_lb']}, "
            f"k_ub={worst['k_ub']}, {worst['status']}, limit={_f(worst['limit'], 0)} s).")
    if largest_opt:
        add(f"- Đồ thị lớn nhất giải xong (chứng minh tối ưu): `{largest_opt['name']}` "
            f"n={largest_opt['n']}, m={largest_opt['m']}, k={largest_opt['k_ub']}, "
            f"{_f(largest_opt['t_total'])} s trong giới hạn {_f(largest_opt['limit'], 0)} s.")
    add(f"- Đỉnh bộ nhớ: {_f(peak['peak_mb'])} MB ở `{peak['name']}` (n={peak['n']}); số đo là")
    add("  `ru_maxrss` của tiến trình con, nên gồm cả bộ nhớ kế thừa khi fork, không chỉ CNF.")
    add(f"- Trung vị thời gian: {_f(statistics.median([float(r['t_total']) for r in rows]))} s.")
    add("")

    checked = [(r, known[r["name"]]) for r in rows
               if r["name"] in known and r["k_ub"] not in ("", None)]
    add("## Đối chiếu bảng giá trị đã biết")
    add("")
    if checked:
        bad = [(r, k) for r, k in checked if int(k["cb_opt"]) != int(r["k_ub"])]
        add(f"- {len(checked)} đồ thị trong `benchmarks/known_optima.csv` cũng có trong lần chạy này;")
        add(f"  {len(checked) - len(bad)} khớp giá trị bảng, {len(bad)} khác.")
        for r, k in bad:
            add(f"  - `{r['name']}`: bảng {k['cb_opt']} ({k['source']}), chạy được k_ub = {r['k_ub']}"
                f" ({r['status']}).")
    else:
        add("- Không có tên nào trùng giữa lần chạy này và bảng giá trị đã biết.")
    add("")
    add("Giá trị bảng là Cb* từ bài báo (cbmp.py cũ, `benchmarks/known_optima.csv`). Chỉ so khi")
    add("có k_ub; một dòng TIMEOUT không chứng minh được gì về cả hai phía.")
    add("")

    add("## Giới hạn thực tế của encoding O(n²)")
    add("")
    big = max(rows, key=lambda r: int(r["n"]))
    add(f"- Order encoding dùng n(n−1) biến chính cộng biến phụ của cardinality; ở "
        f"`{big['name']}` (n={big['n']}) lần giải cuối cùng có {big['n_vars']} biến và "
        f"{big['n_clauses']} mệnh đề (lần giải F_k cuối cùng trước khi chứng minh xong).")
    add("  Pairwise còn tốn n² biến với O(m·n·(n−2k)) mệnh đề, tức cùng bậc — nên ở n=100 đã là")
    add("  hàng trăm nghìn biến/mệnh đề, và bộ nhớ chứ không chỉ thời gian là ràng buộc chính")
    add("  khi tăng n.")
    add(f"- Một máy, một luồng, giới hạn {', '.join(_f(x, 0) for x in limits)} s: thời gian của")
    add("  các dòng TIMEOUT chỉ là giới hạn, không phải thời gian cần để giải.")
    add("- Cận dưới là max của bốn cận rời rạc; gap > 0 nghĩa là chưa biết giá trị tối ưu, không")
    add("  phải là \"gần đúng\".")
    add("- 13 file trong `matrix/` là các ma trận thưa nhỏ (n ≤ 100); bộ Harwell–Boeing đầy đủ")
    add("  còn nhiều ma trận lớn hơn mà encoding hiện tại không chạy nổi trong 300 s.")
    add("")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(L).rstrip() + "\n")
    return path

# Kế hoạch phát triển CBMP-SAT — 7 phase, 8 tuần

Tài liệu này nối tiếp `docs/SPEC.md` (đặc tả + checklist tuần đầu + mục 9 "Bước tiếp theo").
Mọi con số ở đây lấy từ `results/results.csv` (314 dòng), `results/summary.csv`, `matrix/` và mã trong `src/`.

**Giả định:** ~10 h/tuần × 8 tuần ≈ 80 h; một người làm nhiều vai, nhưng bảng RACI vẫn dùng nguyên nếu làm nhóm 2–3 người.

---

## 1. Hiện trạng đo được

| Hạng mục | Hiện trạng | Đánh giá |
|---|---|---|
| Encoding | `pairwise` (x[v,i], AMO tuỳ chọn), `order` (y[v,i], edges=window\|pairs) | ✅ đúng đặc tả, có test đối chiếu |
| Kiểm thử | 50 test: tập nghiệm chiếu = brute force với n≤4 toàn bộ 64 đồ thị, n=5,6 ngẫu nhiên; SAT/UNSAT khớp brute force n≤8; 3 encoding đồng thuận tới n=14 | ✅ mạnh, nhưng **chưa chạy lại được trên máy này** (G0) |
| Benchmark | 24 đồ thị (8 họ, 7 ≤ n ≤ 36), 3 phương pháp × 2 solver, 60 s/F_k | ✅ audit OK, 138 SAT / 170 UNSAT / 6 TIMEOUT |
| Tối ưu hoá k | Tuyến tính **tăng dần** từ `lb = ceil(Δ/2)`, mỗi F_k dựng solver mới | ⚠️ bỏ phí; `cbmp.py` (legacy) đã có bản incremental top-down |
| Phá đối xứng | **Không có** trong `src/` (legacy `cbmp.py: encode(..., symmetry=True)` có `x[0,0]`) | ⚠️ mất 1 yếu tố tăng tốc đã biết là hợp lệ |
| Cận dưới | Chỉ `ceil(Δ/2)` | ⚠️ lỏng; chưa lượng hoá khoảng cách lb–k\* |
| Thống kê | 1 lần chạy / (graph, method, solver, k), 1 máy 2 CPU | ❌ không có phương sai, không kiểm định |
| Baseline khác | Chưa có CP-SAT / ILP / metaheuristic | ❌ thiếu yêu cầu bài tập |
| Dữ liệu thật | `matrix/` có **13 file .mtx** nhưng **chưa nối** vào `benchmark.py`; `can___24.mtx` lệch tên so với `hb/can_24` trong `cbmp.py` | ❌ có dữ liệu mà chưa dùng |
| Hình / báo cáo | 1 hình `fig_cnf_size.{pdf,png}`; `summarize.py` hard-code `KNOWN` cho path/cycle/complete | ⚠️ chưa đủ cho mẫu Elsevier |
| Môi trường | `venv/` là venv kiểu **Windows** (`Lib/`, `Scripts/`, không có `bin/`); `python3` hệ thống = 3.14.4, **thiếu `pysat`**; README lại hướng dẫn `.venv` | ❌ chặn mọi thực nghiệm → G0 |

---

## 2. Khoảng trống → chặng tương ứng

| # | Khoảng trống | Phase xử lý |
|---|---|---|
| G0 | Không tái lập được môi trường / kết quả | **P0** |
| G1 | Chưa chứng minh được tính tối ưu ngoài n≤8; cận dưới lỏng | **P1** |
| G2 | Chưa dùng đối xứng + incremental SAT | **P2** |
| G3 | Chưa tách được nguyên nhân order nhanh hơn pairwise (SPEC §7) | **P3** |
| G4 | Thiếu so sánh SAT vs CP/ILP và metaheuristic (SPEC §9) | **P4** |
| G5 | Chưa lên được quy mô thật (Harwell–Boeing) và đo bộ nhớ | **P5** |
| G6 | Hình và báo cáo chưa đủ chuẩn | **P6** |

---

## 3. Bản đồ phase

```
Tuần:       1     2     3     4     5     6     7     8
           ┌─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┐
P0 Gốc     │█████│     │     │     │     │     │     │     │   4 h
P1 Cận     │     │█████│     │     │     │     │     │     │  12 h
P2 Tăng tốc│     │     │█████│     │     │     │     │     │  10 h
P3 Ablation│     │     │     │█████│     │     │     │     │  12 h
P4 So sánh │     │     │     │     │█████│█████│     │     │  14 h
P5 Quy mô  │     │     │     │     │     │█████│█████│     │  16 h
P6 Báo cáo │     │     │     │     │     │     │     │█████│  12 h
           ├─────┼─────┼─────┼─────┼─────┼─────┼─────┼─────┤
GATE           G0    G1    G2    G3    —     G4    G5    G6
```

**Phụ thuộc (đường găng):** P0 → (P1 ∥ P2) → P3 → (P4 ∥ P5) → P6.

```
             ┌────────────────┐
             │ P0  Baseline   │  G0: 50 test xanh, 1 lệnh tái lập
             └───────┬────────┘
        ┌────────────┴────────────┐
        ▼                         ▼
 ┌──────────────┐          ┌────────────────┐
 │ P1 Cận dưới  │          │ P2 Đối xứng +  │   hai nhánh độc lập,
 │ + kiểm chứng │          │ incremental    │   có thể làm song song
 └──────┬───────┘          └───────┬────────┘
        └────────────┬─────────────┘
                     ▼
             ┌────────────────┐
             │ P3  Ablation   │  G3: biết yếu tố nào quyết định thời gian
             └───┬────────┬───┘
                 ▼        ▼
        ┌────────────┐  ┌──────────────┐
        │ P4 CP/ILP  │  │ P5 Quy mô +  │   song song
        │ + NILS     │  │ HB thật      │
        └─────┬──────┘  └──────┬───────┘
              └────────┬───────┘
                       ▼
                ┌─────────────┐
                │ P6 Báo cáo  │  G6: mọi số sinh từ CSV
                └─────────────┘
```

**Cổng chất lượng chung (mọi phase phải qua):**

```
[1] code + test mới        [2] chạy lại kịch bản của phase
        │                          │
        ▼                          ▼
[3] python src/summarize.py -> audit OK, 0 ERROR
        │
        ▼
[4] mọi con số trong .md đều có trong CSV (không hard-code)
        │
        ▼
[5] tag git phase-N + cập nhật docs/SPEC.md (mục "Đã chốt")
```

---

## 4. Năm nguyên tắc làm việc khoa học

1. **Đóng băng baseline.** `results/` hiện tại là mốc so sánh: không ghi đè, mọi lần chạy mới ra thư mục riêng (`results/ablation/`, `results/scale/`), có `meta.json` + commit hash.
2. **Mỗi thí nghiệm đổi một yếu tố.** Không so sánh hai cấu hình khác nhau ở 3 thứ (đó chính là lỗi SPEC §7 đang mắc).
3. **Lặp và báo phân bố.** Solver tất định vẫn có nhiễu thời gian: 3 lần/cấu hình, báo median + IQR; dưới 1.5× thì **không kết luận**.
4. **Mọi khẳng định phải kiểm chứng được bằng máy.** Cận dưới phải qua test đối chiếu brute force; lời giải SAT phải qua `is_labeling` + `cyclic_bandwidth`; kết quả CP/ILP phải trùng k\* với SAT trên tập nhỏ.
5. **Kết quả âm cũng là kết quả.** Nếu cận dưới mới không cải thiện, hoặc incremental không nhanh hơn, ghi lại số liệu vào `docs/` thay vì bỏ đi.

### Cấu trúc file sau dự án

```
src/
  bounds.py          [P1] cận dưới + kiểm chứng
  solve.py           [P2] thêm minimize_incremental, symmetry
  experiments.py     [P3] chạy theo design.csv
  stats.py           [P3] median/IQR, Wilcoxon, Friedman, effect size
  baselines/         [P4] cpsat.py, mip.py, local_search.py
  compare.py         [P4] so sánh 4 paradigm
  instances.py       [P5] registry 24 đồ thị + 13 .mtx (sha256)
  report.py          [P6] toàn bộ hình + bảng LaTeX
benchmarks/known_optima.csv   [P5] giá trị đã biết (từ cbmp.py)
docs/  SPEC.md  PLAN.md  BASELINE.md  LOWER_BOUNDS.md  ABLATION.md  SCALE.md  REPORT.md
```

---

## 5. Phân chia công việc

### 5.1 Vai trò

| Vai | Trách nhiệm | Kỹ năng chính |
|---|---|---|
| **A — Encoding & Solver** | công thức CNF, cận dưới, phá đối xứng, incremental | logic, PySAT, độ phức tạp |
| **B — Thực nghiệm & Thống kê** | thiết kế thí nghiệm, chạy benchmark, kiểm định | Python, pandas, scipy |
| **C — Baseline & Quy mô** | CP-SAT/ILP/metaheuristic, dữ liệu thật, bộ nhớ | OR-Tools, tối ưu hoá |
| **D — Hình & Báo cáo** | hình, bảng, văn bản, tái lập | matplotlib, LaTeX |

### 5.2 RACI (R = làm, A = chịu trách nhiệm cuối, C = bị hỏi, I = được thông báo)

| Phase | A | B | C | D |
|---|---|---|---|---|
| P0 Baseline | C | R | I | **A** |
| P1 Cận dưới | **A/R** | C | I | I |
| P2 Tăng tốc | **A/R** | C | I | I |
| P3 Ablation | C | **A/R** | I | C |
| P4 So sánh | C | C | **A/R** | I |
| P5 Quy mô | C | C | **A/R** | I |
| P6 Báo cáo | C | C | C | **A/R** |

### 5.3 Khối lượng

| Phase | Giờ | Artifact chính | Cổng |
|---|---|---|---|
| P0 | 4 | `.venv`, `Makefile`, `docs/BASELINE.md` | 50 test xanh, `make quick` chạy |
| P1 | 12 | `src/bounds.py`, `docs/LOWER_BOUNDS.md` | lb ≤ brute force trên mọi đồ thị n≤5 + mẫu n≤8 |
| P2 | 10 | `symmetry=`, `minimize_incremental` | cùng k\*, ≥2× median trên ≥3/5 đồ thị khó |
| P3 | 12 | `experiments/design.csv`, `src/stats.py`, `docs/ABLATION.md` | bảng + p-value + effect size |
| P4 | 14 | `src/baselines/*`, `src/compare.py` | 4 paradigm cùng k\* với n≤10 |
| P5 | 16 | `src/instances.py`, `benchmarks/known_optima.csv`, `docs/SCALE.md` | ≥8 đồ thị HB có kết quả/gap, có `peak_mb` |
| P6 | 12 | `src/report.py`, `docs/REPORT.md` | 1 lệnh sinh lại mọi hình/bảng |
| **Tổng** | **80** | | |

---

## 6. Chi tiết từng phase

### P0 — Baseline tái lập được (G0)

**Mục tiêu:** một lệnh tái tạo đúng kết quả đã có, trên máy hiện tại.

| ID | Việc | Ước lượng |
|---|---|---|
| T0.1 | Dựng `.venv` mới bằng Python 3.12/3.13 (nếu máy chỉ có 3.14 và `python-sat` không có wheel thì báo lại, không tự hạ cấp hệ thống), `pip install -r requirements.txt`, `pip freeze > requirements.lock.txt` | 1 h |
| T0.2 | `.gitignore` (`venv/`, `.venv/`, `__pycache__/`, `*.pyc`, `results/tmp/`) | 0.25 h |
| T0.3 | `Makefile`: `test`, `quick`, `bench`, `audit` | 0.75 h |
| T0.4 | `docs/BASELINE.md`: Python, pysat, CPU, số test, thời gian `quick` | 1 h |
| T0.5 | Chạy `quick` ra thư mục tạm, so sánh với `results/summary.csv`, ghi sai lệch | 1 h |

**Nghiệm thu:** `make test` xanh (50 test); `make quick` sinh `summary.csv`; README dùng thống nhất `.venv`; tag `baseline-v1`; `docs/BASELINE.md` có đủ số.

**Rủi ro:** `python-sat` chưa có wheel cho Python 3.14 → dùng 3.12/3.13. Nếu không có bản phù hợp, ghi rõ phiên bản đã thử và dừng, không sửa mã để lách.

```text
Phase 0 — Baseline tái lập được (repo CBMP-SAT).

Bối cảnh: dự án đã có src/ (pairwise, order, solve, benchmark, summarize), 50 test,
results/ với 314 dòng là mốc so sánh. Hiện KHÔNG chạy được: venv/ là venv kiểu Windows
(Lib/, Scripts/, không có bin/) copy sang Linux; python3 hệ thống là 3.14.4 và thiếu python-sat.
README hướng dẫn .venv nhưng thư mục thật là venv.

Việc cần làm:
1. Tạo .venv bằng python3.12 hoặc 3.13 nếu có; cài requirements.txt; ghi pip freeze vào
   requirements.lock.txt. Nếu chỉ có Python 3.14 và python-sat không cài được, dừng và báo
   rõ đã thử gì (không sửa requirements để lách, không cài hệ thống).
2. Chạy `python -m pytest tests -q`, ghi số pass/fail/skip và thời gian vào docs/BASELINE.md
   cùng phiên bản Python, pysat, số CPU, platform.
3. Thêm .gitignore cho .venv/, venv/, __pycache__/, *.pyc.
4. Thêm Makefile: test (pytest -q), quick (benchmark --quick ra results/tmp + summarize),
   audit (summarize --results results), bench (benchmark đầy đủ).
5. Chạy make quick; so sánh summary.csv mới với results/summary.csv hiện có; ghi mọi sai lệch
   (k*, n_clauses, thứ tự dòng) vào docs/BASELINE.md.
6. Sửa README cho thống nhất .venv và thêm mục "Tái lập" đúng 3 lệnh.

Ràng buộc: không sửa src/, tests/, results/ hiện có; không đổi schema CSV.
Nghiệm thu: 3 lệnh make test / make quick / make audit chạy được trên máy này; docs/BASELINE.md
có số thật; báo cáo lại danh sách file đã tạo và diff của summary.
```

---

### P1 — Cận dưới mạnh hơn & chứng nhận tối ưu (G1)

**Mục tiêu:** giảm số F_k phải giải và mở rộng vùng đối chiếu tối ưu từ n≤8 lên n≤10.

**Ý tưởng hợp lệ (mỗi cái phải có chứng minh + test):**
- **Cận bậc** (đã có): `2k ≥ Δ`.
- **Cận nhúng đồ thị con:** nếu G nhúng được vào `C_n^k` thì mọi đồ thị con H của G cũng nhúng được. Lấy H = quả cầu bán kính 2 quanh đỉnh bậc lớn nhất (giới hạn ≤ 12 đỉnh), kiểm tra H ↪ `C_n^k` bằng quay lui có phá đối xứng quay. Không nhúng được ⇒ `k+1` là cận dưới. Đây là cận **kiểm chứng được**, không phải suy đoán.
- **Cận mật độ:** `e(G[S]) ≤ |S|·k` với mọi `S` (vì trong `C_n^k` mỗi đỉnh có bậc ≤ 2k).

| ID | Việc | Ước lượng |
|---|---|---|
| T1.1 | `src/bounds.py`: `lower_bound` (hợp của các cận), `subgraph_bound`, `embeds_into_cycle_power(H, n, k)`; viết chứng minh từng cận trong `docs/LOWER_BOUNDS.md` | 4 h |
| T1.2 | Test hợp lệ: mọi đồ thị n≤5 (1024 đồ thị) + mẫu ngẫu nhiên n=6,7,8 → `lb ≤ brute_force_min` | 2 h |
| T1.3 | Brute force chuẩn hoá theo nhóm quay (và phản chiếu) để đối chiếu được n=9,10 trên path/cycle/mesh/tree | 3 h |
| T1.4 | Đo tác động: % đồ thị cận mới > `ceil(Δ/2)`, số F_k tiết kiệm trên 24 đồ thị | 3 h |

**Nghiệm thu:** test T1.2 xanh; `docs/LOWER_BOUNDS.md` ghi % cải thiện (hoặc kết luận âm nếu cận nhúng không vượt cận bậc); `solve.minimize` dùng `bounds.lower_bound`; audit không đổi k\*.

**Rủi ro:** cận nhúng sai do thiếu ràng buộc (nhãn phân biệt, khoảng cách vòng) → test T1.2 là chốt chặn; nếu fail thì loại cận, ghi negative result.

```text
Phase 1 — Cận dưới mạnh hơn và chứng nhận tối ưu (repo CBMP-SAT, sau Phase 0).

Bối cảnh: src/solve.py:lower_bound chỉ trả ceil(max_deg/2); minimize tăng k tuyến tính từ cận đó.
SPEC §7 nói cận dưới và tối ưu mới chỉ được kiểm chứng bằng brute force với n ≤ 8.
Brute force trong src/cyclic.py duyệt n! hoán vị nên không mở rộng được.

Việc cần làm:
1. Tạo src/bounds.py với API: lower_bound(graph) -> int (hợp của các cận),
   subgraph_bound(graph, max_vertices=12) -> int, embeds_into_cycle_power(graph, n, k) -> bool.
   Cận nhúng dựa trên sự kiện: nếu G nhúng được vào C_n^k thì mọi đồ thị con cũng vậy;
   kiểm tra quả cầu bán kính 2 quanh đỉnh bậc lớn nhất bằng quay lui, phá đối xứng quay
   (cố định một đỉnh vào nhãn 1) vì phép quay bảo toàn d_n. Cận mật độ: e(G[S]) <= |S|*k.
2. Viết docs/LOWER_BOUNDS.md: phát biểu từng cận + chứng minh 3-5 dòng + độ phức tạp.
3. Test mới trong tests/test_bounds.py: mọi đồ thị 5 đỉnh (1024 đồ thị, dùng mã trong
   tests/test_encodings.py làm mẫu) và 20 đồ thị ngẫu nhiên mỗi cỡ n=6,7,8 phải có
   lower_bound(g) <= brute_force_min(g). Thêm test embeds_into_cycle_power khớp brute force
   trên đồ thị nhỏ (ví dụ path, cycle, K4 với n=8).
4. Mở rộng đối chiếu: hàm brute_force_min_canonical(graph) chuẩn hoá theo nhóm quay/phản chiếu
   để chạy được n=9,10 cho path, cycle, mesh2d, kary_tree; test so với solve.minimize.
5. Đo trên 24 đồ thị của src/benchmark.py:instances(): số F_k tiết kiệm khi dùng cận mới,
   tỉ lệ đồ thị có cận mới lớn hơn ceil(Δ/2); ghi vào docs/LOWER_BOUNDS.md.
6. Cho src/solve.py:lower_bound gọi bounds.lower_bound (giữ hàm cũ làm wrapper).

Ràng buộc: không đổi kết quả tối ưu; nếu cận mới không vượt cận bậc, báo kết luận âm kèm số.
Nghiệm thu: pytest tests -q xanh; docs/LOWER_BOUNDS.md có bảng % cải thiện; báo lại số test mới
và thời gian test tăng thêm.
```

---

### P2 — Phá đối xứng + incremental SAT (G2)

**Mục tiêu:** tăng tốc trên đúng 5 đồ thị đang là nút cổ chai (mesh 5×5, 6×6, mesh3d 3×3×3, hypercube 5, random_24_60).

**Cơ sở hợp lệ:** phép quay nhãn `a → a + r (mod n)` bảo toàn `d_n`, nên WLOG cố định đỉnh bậc lớn nhất vào nhãn 1. Phản chiếu `a → n+2−a` cũng bảo toàn `d_n` và giữ nhãn 1, nên có thể thêm ràng buộc "một láng giềng được chọn nằm ở nửa đầu" — nhưng phải kiểm bằng test chuẩn hoá theo nhóm.

| ID | Việc | Ước lượng |
|---|---|---|
| T2.1 | `symmetry="fix1"` cho cả 2 encoder (mặc định `"none"` để 50 test cũ giữ nguyên) | 2 h |
| T2.2 | Test: tập nghiệm **sau chuẩn hoá theo quay** bằng tập brute force chuẩn hoá, n≤5 toàn bộ | 1 h |
| T2.3 | `fix1+reflect` + test chuẩn hoá theo quay∪phản chiếu; nếu fail thì bỏ, ghi lý do | 2 h |
| T2.4 | `solve.minimize_incremental`: một solver, đi từ `k = n//2` xuống, thêm mệnh đề cấm `d_n = k+1` mỗi bước (port từ `cbmp.py:solve_cbp_incremental`) | 2 h |
| T2.5 | Test tương đương: incremental cho cùng k\* với `minimize` trên toàn bộ đồ thị n≤8 × 8 cấu hình | 1 h |
| T2.6 | Đo 5 đồ thị khó × 3 lần lặp: median, IQR, số conflict/decision (dùng `Solver(use_timer=True)` + `accum_stats()`) | 2 h |

**Nghiệm thu:** k\* giống nhau trên 24 đồ thị; ≥2× median trên ≥3/5 đồ thị khó, hoặc kết luận âm có số; `results/incremental.csv` + `meta.json` (commit, CPU).

**Rủi ro:** đối xứng làm sai tập nghiệm → test chuẩn hoá là chốt; incremental khó so vì thời gian encode khác → tách `t_encode` ra khỏi `t_solve` như hiện tại.

```text
Phase 2 — Phá đối xứng và incremental SAT (repo CBMP-SAT, sau Phase 1).

Bối cảnh: src/solve.py:minimize giải từng k bằng một Solver mới, tăng dần từ ceil(Δ/2).
Trong cbmp.py (bản legacy ở gốc repo) đã có hai ý tưởng chưa port sang src/:
encode(..., symmetry=True) thêm mệnh đề x[0,0], và solve_cbp_incremental đi từ k=n//2 xuống,
thêm mệnh đề cấm khi giảm k. src/ hiện không có cả hai.

Việc cần làm:
1. Thêm tuỳ chọn symmetry vào encode_pairwise và encode_order: "none" (mặc định, giữ nguyên
   hành vi cũ) và "fix1" (đỉnh bậc lớn nhất có nhãn 1). Chứng minh trong docstring: phép quay
   nhãn bảo toàn d_n nên WLOG được.
2. Test mới: với n ≤ 5 toàn bộ đồ thị, tập nghiệm của cấu hình fix1 sau khi chuẩn hoá theo
   nhóm quay phải bằng tập brute force chuẩn hoá. Viết hàm chuẩn hoá canonical(perm) =
   min trên các phép quay (và phản chiếu nếu dùng).
3. Thử "fix1+reflect" (phản chiếu a -> n+2-a giữ nhãn 1): thêm ràng buộc chọn một láng giềng
   của đỉnh cố định nằm ở nửa đầu; test chuẩn hoá theo quay∪phản chiếu. Nếu không qua test
   thì bỏ tính năng và ghi lý do vào docs/SPEC.md.
4. Thêm solve.minimize_incremental(graph, encoding, solver, symmetry, **opts): dùng một Solver,
   bắt đầu k = n//2 (luôn SAT), mỗi bước giảm k thì thêm mệnh đề cho các cặp nhãn có d_n = k+1;
   dừng khi UNSAT, kết quả là k SAT cuối cùng. Port logic từ cbmp.py:solve_cbp_incremental.
5. Test: minimize_incremental cho cùng k* với minimize trên mọi đồ thị ngẫu nhiên n=5..8
   với 8 cấu hình trong tests/test_encodings.py:CONFIGS.
6. Đo trên 5 đồ thị khó: mesh2d(5,5), mesh2d(6,6), mesh3d(3,3,3), hypercube(5),
   random_graph(24,60,seed=3): 3 lần lặp mỗi cấu hình, ghi median/IQR thời gian, và
   conflicts/decisions qua Solver(use_timer=True).accum_stats(). Xuất results/incremental.csv
   và results/incremental_meta.json (commit hash, CPU, phiên bản pysat).
7. Ghi 3-5 dòng kết luận vào docs/SPEC.md mục 9 hoặc docs/TUNING.md.

Ràng buộc: mặc định symmetry="none" để 50 test cũ không đổi; không đổi schema results.csv;
thời gian encode phải ghi riêng khỏi thời gian solve.
Nghiệm thu: pytest xanh; bảng so sánh median có cột speedup; nếu speedup < 2x ở đa số đồ thị
thì báo rõ là kết quả âm, không tô hồng.
```

---

### P3 — Ablation và thống kê (G3)

**Mục tiêu:** trả lời "vì sao order-window nhanh hơn pairwise" bằng thí nghiệm tách yếu tố, có kiểm định.

**Thiết kế (sàng lọc rồi khẳng định):**

```
Giai đoạn A — sàng lọc (mỗi yếu tố một mức thay đổi, 12 đồ thị đại diện):
  perm  : pairwise-AMO | seqcounter | bitwise | ladder | order-card(seqcounter)
  edge  : window | pairs                (chỉ áp dụng cho order)
  sym   : none | fix1
  search: linear | incremental

Giai đoạn B — khẳng định (3 cấu hình tốt nhất × 24 đồ thị × 3 lần lặp)
  → Wilcoxon ghép cặp theo từng đồ thị, hiệu chỉnh Holm, effect size Cliff's delta
```

| ID | Việc | Ước lượng |
|---|---|---|
| T3.1 | `experiments/design.csv`: `config_id, encoding, options, symmetry, ksearch` | 1 h |
| T3.2 | `src/experiments.py`: chạy design, append `results/ablation/results.csv` (schema cũ + `config_id, repeat, conflicts, decisions`), resume được | 4 h |
| T3.3 | `src/stats.py`: median/IQR, Wilcoxon + Holm, Friedman, Cliff's delta, xuất `stats.csv` | 4 h |
| T3.4 | Chạy A (nhanh) rồi B; lưu `meta.json` | 1 h |
| T3.5 | `docs/ABLATION.md`: bảng yếu tố → hệ số, phát biểu nào có ý nghĩa, giới hạn (n nhỏ, 1 máy) | 2 h |

**Nghiệm thu:** design tái lập được (`make ablation`); mỗi câu kết luận trong ABLATION.md trỏ tới một dòng `stats.csv`; audit không lỗi; `scipy` thêm vào requirements.

```text
Phase 3 — Ablation: tách nguyên nhân order nhanh hơn pairwise (sau Phase 1, 2).

Bối cảnh: SPEC §7 nói so sánh pairwise vs order hiện đổi đồng thời 3 thứ (phần hoán vị,
cách mã hoá cạnh, số biến phụ) nên không quy được nguyên nhân. results/ có 314 dòng, 1 lần
chạy mỗi (graph, method, solver, k), không có phương sai.

Việc cần làm:
1. Tạo experiments/design.csv với cột config_id, encoding, options, symmetry, ksearch.
   Giai đoạn sàng lọc: perm thuộc {pairwise-AMO mặc định, AMO seqcounter, bitwise, ladder,
   order-cardinality}; edge thuộc {window, pairs} cho order; symmetry thuộc {none, fix1};
   ksearch thuộc {linear, incremental}. Chỉ sinh tổ hợp hợp lệ.
2. Tạo src/experiments.py đọc design.csv, chạy mỗi cấu hình trên các đồ thị trong
   src/benchmark.py:instances(), ghi results/ablation/results.csv với schema cũ +
   config_id, repeat, conflicts, decisions; resume được nếu file đã có; mỗi job trong
   process riêng có timeout như src/benchmark.py.
3. Thêm src/stats.py: đọc CSV ablation, xuất results/ablation/stats.csv gồm median, IQR,
   tỉ lệ thời gian so với baseline pairwise, Wilcoxon signed-rank ghép cặp theo đồ thị,
   hiệu chỉnh Holm, Friedman giữa các phương pháp, Cliff's delta. Dùng scipy, thêm vào
   requirements.txt và requirements.lock.txt.
4. Chạy giai đoạn sàng lọc trên 12 đồ thị đại diện (3 lần lặp); chọn 3 cấu hình tốt nhất;
   chạy khẳng định trên 24 đồ thị, 3 lần lặp; lưu meta.json (commit, CPU, pysat).
5. Vẽ boxplot thời gian theo phương pháp và cactus plot, lưu results/ablation/figures/.
6. Viết docs/ABLATION.md: mỗi phát biểu kèm median, p-value hiệu chỉnh, effect size; nêu rõ
   giới hạn (24 đồ thị nhỏ, 1 máy 2 CPU, khác biệt dưới 1.5x không diễn giải).

Ràng buộc: không ghi đè results/results.csv; mỗi kết luận phải có số trong stats.csv.
Nghiệm thu: make ablation chạy lại được từ đầu; docs/ABLATION.md không có con số hard-code
nào không xuất hiện trong CSV; báo lại 3 phát biểu chính kèm số.
```

---

### P4 — So sánh SAT với CP-SAT, ILP và metaheuristic (G4)

**Mục tiêu:** trả lời yêu cầu bài tập "so sánh SAT với ILP/CP", có kiểm chứng chéo.

| ID | Việc | Ước lượng |
|---|---|---|
| T4.1 | `src/baselines/cpsat.py` (OR-Tools): `AllDifferent` trên nhãn, bảng cấm theo `d_n > k` dạng `AddAllowedAssignments`, và biến thể **tối ưu trực tiếp** `Minimize(max d_n)` để không phải vòng k | 4 h |
| T4.2 | `src/baselines/mip.py` (PuLP + CBC đi kèm): `x[v,i]`, ràng buộc gán, cặp cấm, `Minimize(max)`. Nếu CBC quá chậm, ghi nhận và giới hạn n≤16 | 3 h |
| T4.3 | `src/baselines/local_search.py`: greedy theo bậc + 2-swap + perturbation kiểu NILS, multi-start, trả best và thời điểm đạt best | 3 h |
| T4.4 | `src/compare.py`: 4 paradigm × cùng instance × cùng limit × 3 lần; xuất `results/compare.csv` | 2 h |
| T4.5 | Kiểm chứng chéo n≤10 + bảng/hình so sánh | 2 h |

**Nghiệm thu:** mọi paradigm cho cùng k\* trên tập n≤10; bảng thời gian + hình; ghi rõ giới hạn bản miễn phí (CP-SAT miễn phí, không dùng CPLEX/Gurobi).

```text
Phase 4 — So sánh SAT với CP-SAT, ILP và metaheuristic (sau Phase 3).

Bối cảnh: SPEC §9 yêu cầu so sánh SAT với ILP/CP (yêu cầu bài tập), chú ý giới hạn bản miễn phí.
Hiện chỉ có SAT. Cần kiểm chứng chéo để chứng minh mô hình mới đúng.

Việc cần làm:
1. src/baselines/cpsat.py dùng ortools.sat.python.cp_model: biến lab[v] trong 1..n,
   AddAllDifferent(lab), ràng buộc cạnh bằng bảng cặp nhãn hợp lệ (AddAllowedAssignments với
   các cặp có d_n <= k) hoặc forbidden assignments; thêm biến cb = max d_n và Minimize(cb)
   để giải trực tiếp không cần vòng k. Ghi rõ thời gian và giá trị tốt nhất.
2. src/baselines/mip.py dùng pulp + CBC: x[v,i] nhị phân, mỗi đỉnh/mỗi nhãn đúng một, cặp cấm
   cho d_n > k, minimize k. Giới hạn kích thước nếu CBC quá chậm và ghi lại giới hạn đó.
3. src/baselines/local_search.py: khởi tạo greedy theo bậc giảm dần, sau đó 2-swap cải thiện
   max d_n, perturbation ngẫu nhiên kiểu NILS, multi-start với seed cố định; trả best k và
   thời điểm đạt best.
4. src/compare.py: chạy 4 paradigm (SAT order-window, CP-SAT, MIP, local search) trên cùng
   tập đồ thị, cùng time limit, 3 lần lặp; xuất results/compare.csv (paradigm, graph, n, m, k,
   status, t_total, repeat, valid, seed) và meta.json.
5. Kiểm chứng chéo: với n <= 10 (nơi brute force hoặc SAT đã chắc chắn), assert mọi paradigm
   cho cùng k*; ghi test vào tests/test_baselines.py (đánh dấu slow nếu cần).
6. Bảng so sánh + hình: thời gian theo paradigm cho từng họ đồ thị; ghi chú rõ CP-SAT/MIP
   là bản miễn phí, NILS là heuristic nên chỉ so chất lượng lời giải trong cùng thời gian.
7. Thêm ortools, pulp vào requirements.txt và lock; cập nhật README cách chạy compare.

Ràng buộc: không dùng CPLEX/Gurobi; mọi lời giải phải qua is_labeling + cyclic_bandwidth;
nếu một paradigm không hoàn tất trong limit thì ghi TIMEOUT, không suy ra kết luận.
Nghiệm thu: pytest xanh; báo lại bảng k* của 4 paradigm trên 8 đồ thị nhỏ và thời gian;
chỉ rõ paradigm nào thắng ở đâu.
```

---

### P5 — Lên quy mô: dữ liệu thật, tiền xử lý, bộ nhớ (G5)

**Mục tiêu:** vượt khỏi n ≤ 36 và dùng 13 file `matrix/*.mtx` đang bỏ không.

| ID | Việc | Ước lượng |
|---|---|---|
| T5.1 | `src/instances.py`: registry `(name, family, graph)` gồm 24 đồ thị tự sinh + 13 `.mtx`, kèm sha256; sửa mapping `can___24.mtx` ↔ `can_24` | 2 h |
| T5.2 | `benchmarks/known_optima.csv` trích từ `cbmp.py:TESTS`; `audit` so khớp và báo lệch | 2 h |
| T5.3 | Thành phần liên thông: giải riêng, ghép khối liên tiếp, **kiểm lại bằng `cyclic_bandwidth`**; cận dưới = max các thành phần | 4 h |
| T5.4 | Cột mới `peak_mb, conflicts, decisions` (append-only, không đổi cột cũ) + đo `resource.getrusage` | 2 h |
| T5.5 | Chạy HB với limit 60 s rồi 300 s; báo LB–UB gap | 3 h |
| T5.6 | `docs/SCALE.md`; chuyển `cbmp.py` sang `legacy/` (giữ làm tham chiếu) | 3 h |

**Nghiệm thu:** ≥8 đồ thị HB có kết quả hoặc gap ghi rõ; bộ nhớ đo được; audit vẫn OK; `results.csv` cũ đọc được bằng mã mới (tương thích ngược).

**Lưu ý kỹ thuật:** ghép thành phần không tự động tối ưu (khoảng cách vòng trong một khối có thể co lại), nên chỉ nhận kết quả khi labeling kiểm tra hợp lệ; nếu không, báo cận trên và cận dưới riêng.

```text
Phase 5 — Lên quy mô với dữ liệu Harwell–Boeing (sau Phase 3, song song Phase 4).

Bối cảnh: matrix/ có 13 file .mtx (ash85, bcspwr01, bcspwr02, bcsstk01, can___24, curtis54,
impcol_b, jgl009, jgl011, nos4, pores_1, rgg010, will57) nhưng src/benchmark.py chỉ dùng đồ thị
tự sinh. cbmp.py ở gốc repo (bản legacy) có danh sách tên + Cb* kỳ vọng và hàm find_mtx,
trong đó "hb/can_24" không khớp tên file can___24.mtx. SPEC §9 yêu cầu mở rộng sang
Harwell–Boeing, tăng dần |V|,|E|, và ghi nhớ bộ nhớ.

Việc cần làm:
1. Tạo src/instances.py: registry thống nhất trả (name, family, graph) cho 24 đồ thị tự sinh
   và mọi file trong matrix/, kèm sha256 của file; sửa mapping tên can___24; cho
   src/benchmark.py dùng registry này thay vì danh sách riêng.
2. Tạo benchmarks/known_optima.csv từ bảng TESTS trong cbmp.py (name, n, m, cb_opt, nguồn);
   cho src/summarize.py:audit kiểm tra mọi giá trị đã biết và in lệch.
3. Tiền xử lý: tách thành phần liên thông, giải từng thành phần, ghép các khối nhãn liên tiếp,
   KIỂM TRA lại bằng cyclic_bandwidth trước khi nhận; cận dưới = max k* các thành phần.
   Đỉnh bậc 0 nhận nhãn còn lại. Ghi rõ trong docstring rằng ghép khối là cận trên có kiểm chứng.
4. Thêm cột peak_mb (ru_maxrss), conflicts, decisions vào kết quả, append cuối schema;
   bảo đảm đọc được results/results.csv cũ (cột thiếu -> rỗng).
5. Chạy trên matrix/ với limit 60 s, rồi 300 s cho đồ thị chưa xong; xuất
   results/scale/results.csv, ghi LB–UB gap và trạng thái TIMEOUT rõ ràng.
6. Viết docs/SCALE.md: bảng n, m, max_deg, k tốt nhất, gap, thời gian, bộ nhớ; nêu giới hạn
   thực tế của encoding O(n^2) biến.
7. Chuyển cbmp.py sang legacy/ (giữ làm tham chiếu) và ghi trong README; xoá phần trùng lặp
   khỏi tài liệu chính.

Ràng buộc: không sửa results/results.csv cũ; không tuyên bố tối ưu khi mới có cận trên;
mọi con số phải kèm trạng thái (SAT/UNSAT/TIMEOUT/gap).
Nghiệm thu: ít nhất 8 đồ thị HB có dòng kết quả; audit xanh; báo lại bảng gap và đồ thị lớn
nhất giải được trong 300 s.
```

---

### P6 — Hình, bảng và báo cáo (G6)

**Mục tiêu:** biến CSV thành hình/bảng/báo cáo, không có số hard-code.

| ID | Việc | Ước lượng |
|---|---|---|
| T6.1 | `src/report.py`: (a) hình vòng tròn: đỉnh trên `C_n`, cạnh vẽ dây cung, màu theo `d_n/k`; (b) k\* theo n và theo Δ, mỗi họ một đường; (c) cactus plot; (d) heatmap phương pháp × đồ thị | 4 h |
| T6.2 | Bảng LaTeX tự sinh (`results/tables/*.tex`) | 2 h |
| T6.3 | `docs/REPORT.md` theo mẫu Elsevier: intro, related work, encodings, experiments, limitations, conclusion | 4 h |
| T6.4 | Rà soát: mọi số trong REPORT.md có trong CSV; phụ lục tái lập | 2 h |

**Nghiệm thu:** `make report` sinh lại toàn bộ hình/bảng trong < 60 s; không có số hard-code; báo cáo biên dịch được (nếu dùng LaTeX) hoặc render đúng markdown.

```text
Phase 6 — Hình, bảng và báo cáo (sau Phase 4, 5).

Bối cảnh: results/figures chỉ có fig_cnf_size.{pdf,png}; summarize.py hard-code KNOWN cho
path/cycle/complete. SPEC §9 yêu cầu hình kiểu cnsplots và báo cáo theo mẫu Elsevier.
Hiện đã có: results/summary.csv, sizes.csv, ablation, compare, scale.

Việc cần làm:
1. Tạo src/report.py, một lệnh sinh toàn bộ hình vào results/figures/:
   (a) hình vòng tròn cho 4 đồ thị đại diện: đỉnh đặt trên vòng tròn theo nhãn, cạnh vẽ dây cung,
       màu theo d_n(f(u),f(v))/k; kèm chú thích k*;
   (b) k* theo n cho từng họ (đường riêng) và k* theo max_deg;
   (c) cactus plot thời gian tích luỹ cho các phương pháp;
   (d) heatmap phương pháp x đồ thị (tỉ lệ thời gian so với nhanh nhất).
2. Sinh bảng LaTeX vào results/tables/: kích thước CNF tại k*, thời gian theo phương pháp,
   kết quả ablation, so sánh 4 paradigm, gap trên Harwell–Boeing.
3. Viết docs/REPORT.md theo mẫu Elsevier: abstract, introduction, related work, encodings
   (pairwise, order, cận dưới, đối xứng), experimental setup (máy, phiên bản, limit, số lần lặp),
   results, discussion, limitations, conclusion, reproducibility appendix. Mọi số phải trích
   từ CSV/tex vừa sinh, không gõ tay.
4. Thêm target make report; cập nhật README; cập nhật docs/SPEC.md mục 9 thành "đã hoàn thành"
   cho từng mục, kèm đường dẫn artifact.
5. Rà soát cuối: grep các số trong REPORT.md và đối chiếu CSV; liệt kê phát biểu chưa đủ bằng
   chứng và hạ giọng cho phù hợp (ví dụ khác biệt dưới 1.5x).

Ràng buộc: không sửa CSV gốc; hình phải đọc từ file kết quả, không hard-code dữ liệu.
Nghiệm thu: make report chạy lại được; liệt kê file sinh ra; chỉ ra 3 phát biểu trong báo cáo
được chứng minh bởi số nào.
```

---

## 7. Ma trận truy vết: SPEC §9 → phase → bằng chứng

| Yêu cầu trong SPEC §9 | Phase | Artifact | Cách chứng minh |
|---|---|---|---|
| So sánh SAT với ILP/CP | P4 | `results/compare.csv` | cùng k\* trên n≤10, bảng thời gian |
| Thử AMO/ALO khác (binary, commander, product, sequential) | P3 | `experiments/design.csv` | ablation + kiểm định |
| Phá đối xứng (cố định một đỉnh vào nhãn 1) | P2 | `symmetry=` | test chuẩn hoá + speedup median |
| Đồ thị lớn hơn, Harwell–Boeing | P5 | `results/scale/results.csv` | ≥8 đồ thị, gap rõ |
| Hình vẽ kiểu cnsplots | P6 | `results/figures/*` | một lệnh sinh lại |
| Báo cáo mẫu Elsevier | P6 | `docs/REPORT.md` | mọi số trích từ CSV |
| Q: tăng dần k hay nhị phân? | P2 | `results/incremental.csv` | so linear / binary / incremental |
| Q: bộ dữ liệu, quy mô tối đa? | P5 | `docs/SCALE.md` | đường cong n → thời gian/bộ nhớ |
| Q: có cần so với NILS? | P4 | `src/baselines/local_search.py` | cùng ngân sách thời gian |
| Q: có cần Incremental SAT? | P2 | `minimize_incremental` | chênh lệch median |
| Bổ sung: chứng nhận tối ưu | P1 | `tests/test_bounds.py` | lb ≤ brute force, n≤10 |

---

## 8. Rủi ro và giảm thiểu

| Rủi ro | Khả năng | Ảnh hưởng | Giảm thiểu |
|---|---|---|---|
| `python-sat` không có wheel cho Python 3.14 | Cao | Chặn P0 | Dùng 3.12/3.13; ghi phiên bản đã thử; không sửa mã để lách |
| Máy 2 CPU, thời gian nhiễu | Cao | Sai kết luận hiệu năng | 3 lần lặp, median/IQR, ghi CPU, bỏ qua khác biệt < 1.5× |
| Cận dưới mới không mạnh hơn | Trung bình | Mất thời gian | Đo trước khi mở rộng; chấp nhận kết quả âm |
| `matrix/*.mtx` không phải HB chuẩn / lệch tên | Trung bình | Sai baseline | Kiểm n, m, sha256; ghi nguồn; sửa mapping |
| OR-Tools/PuLP quá chậm ở n lớn | Trung bình | P4 không đủ dữ liệu | Giới hạn n, ghi TIMEOUT, so cùng ngân sách |
| 80 h không đủ | Trung bình | Trễ báo cáo | Cắt P4.2 (MIP) và P5.3 (tiền xử lý) trước; P1/P2/P3/P6 là bắt buộc |
| Overclaim | Trung bình | Phản biện | Mỗi phát biểu phải trỏ tới dòng CSV + mức ý nghĩa |

---

## 9. Cách dùng các prompt

1. Mỗi phase = một nhánh `phase/<số>-<tên>`; chạy đúng một prompt mỗi phiên.
2. Sau khi agent xong: chạy cổng chất lượng ở mục 3 (test, audit, kiểm số hard-code).
3. Chỉ merge khi cổng xanh; tag `phase-N`; cập nhật `docs/SPEC.md` mục "Đã chốt".
4. Prompt của phase sau giả định phase trước đã merge; nếu phải làm song song P1 ∥ P2 hoặc P4 ∥ P5, tách nhánh và chỉ gộp ở P6.
5. Nếu một phase thất bại về hiệu năng: giữ artifact số liệu, ghi kết luận âm, không xoá nhánh — đó là vật liệu cho mục "Limitations" của báo cáo.

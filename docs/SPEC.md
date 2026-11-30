# Đặc tả SAT cho CBMP: pairwise encoding và order encoding

Trạng thái: toàn bộ checklist tuần đầu đã chốt và có mã + kiểm thử đối chiếu (mục 8).
Mọi con số trong tài liệu này được sinh từ mã trong repo (`tests/`, `results/`).

## 1. Quy ước

- Đồ thị vô hướng G=(V,E), n=|V|, m=|E|. Trong mã đỉnh đánh số 0..n-1; **nhãn** đánh số 1..n.
- Cách gán nhãn f: V -> {1..n} là song ánh; nhãn i ứng với vị trí i trên chu trình C_n (n kề 1).
- Khoảng cách vòng: `d_n(a,b) = min(|a-b|, n-|a-b|)` (`src/cyclic.py: cyc_dist`).
  Ví dụ n=8: d(1,7)=2 dù |1-7|=6, nên không thể thay d_n bằng |a-b|.
- CB(f) = max d_n(f(u),f(v)) trên cạnh. Bài toán quyết định F_k: tồn tại f với CB(f) <= k.
  Tối ưu: thử k = lb, lb+1, ... đến k đầu tiên SAT (`src/solve.py: minimize`).
- Cận: với k >= floor(n/2) mọi cặp vị trí đều cách nhau không quá k, F_k luôn SAT. Cận dưới
  lb = ceil(Δ/2) với Δ là bậc lớn nhất: Δ láng giềng của một đỉnh chiếm Δ vị trí phân biệt trong
  cửa sổ 2k vị trí quanh nó (không tính chính nó), nên 2k >= Δ. Kiểm thử lb <= brute-force.

## 2. Pairwise encoding (Người A) — `src/encodings/pairwise.py`

- Biến: `x[v,i]` đúng khi f(v)=i. Có n² biến, đánh số `v*n + i`.
- Mỗi đỉnh đúng một nhãn: ALO `x[v,1] ∨ … ∨ x[v,n]` và AMO `¬x[v,i] ∨ ¬x[v,j]` với i<j.
- Mỗi nhãn đúng một đỉnh: ALO `∨_v x[v,i]` và AMO `¬x[u,i] ∨ ¬x[v,i]` với u<v.
- Cạnh {u,v}: với mọi cặp nhãn có d_n(a,b) > k thêm `¬x[u,a] ∨ ¬x[v,b]`.
- Kích thước (k < floor(n/2)): n² biến, không có biến phụ;
  `2n + 2n·C(n,2) + m·n·(n-2k-1)` mệnh đề. Với mỗi a có đúng n-(2k+1) nhãn b ở xa hơn k.
  Với k >= floor(n/2) số mệnh đề cạnh bằng 0. Công thức được kiểm thử khớp chính xác.
- Tuỳ chọn `amo=seqcounter|bitwise|ladder` thay AMO pairwise bằng bộ mã hoá của PySAT.

## 3. Order encoding (Người B) — `src/encodings/order.py`

- Biến ngưỡng: `y[v,i]` đúng khi f(v) <= i, với i=1..n-1; hằng biên y[v,0]=0, y[v,n]=1.
  Có n(n-1) biến chính, đánh số `v*(n-1) + i`.
- Đơn điệu: `¬y[v,i] ∨ y[v,i+1]`. Nếu f(v)=3 thì dãy ngưỡng là 0,0,1,1,…,1.
- Hoán vị: `Σ_v y[v,i] = i` với i=1..n-1, mã hoá bằng `CardEnc.equals` của PySAT
  (`card=seqcounter` mặc định; kiểm thử thêm totalizer, sortnetwrk). Ngưỡng 1 có đúng một đỉnh nhãn <=1;
  mỗi bước i-1 -> i tổng tăng đúng 1 nên đúng một đỉnh nhận nhãn i, tức song ánh.
- EQ(v,a) = `y[v,a] ∧ ¬y[v,a-1]` (v có nhãn đúng a).
- Ràng buộc cạnh, vì d_n đối xứng nên chỉ cần viết một chiều (theo nhãn a của u):
  - **Dạng liệt kê** (`edges="pairs"`, mục 5.1 tài liệu thiết kế): với mọi d_n(a,b)>k thêm
    `¬y[u,a] ∨ y[u,a-1] ∨ ¬y[v,b] ∨ y[v,b-1]`.
  - **Dạng cửa sổ** (`edges="window"`, mặc định, mục 5.2): với mỗi nhãn a của u, đặt lo=a-k, hi=a+k.
    | trường hợp | điều kiện trên f(v) | mệnh đề (¬EQ(u,a) ∨ …) |
    |---|---|---|
    | 1 <= lo và hi <= n | lo <= f(v) <= hi | `¬y[v,lo-1]` và `y[v,hi]` |
    | lo < 1 (tràn dưới) | f(v) <= hi hoặc f(v) >= lo+n | `y[v,hi] ∨ ¬y[v,lo+n-1]` |
    | hi > n (tràn trên) | f(v) <= hi-n hoặc f(v) >= lo | `y[v,hi-n] ∨ ¬y[v,lo-1]` |

    Hằng biên được rút gọn (y[v,0]=0, y[v,n]=1). Hai trường hợp tràn không xảy ra đồng thời
    khi k < floor(n/2).
- Kích thước (k < floor(n/2)): cạnh dạng cửa sổ cần đúng `2n-2k-2` mệnh đề mỗi cạnh,
  dạng liệt kê cần `n(n-2k-1)` mỗi cạnh (bằng pairwise). Phần hoán vị gồm `n(n-2)` mệnh đề đơn điệu
  cộng các mệnh đề cardinality. Biến phụ của cardinality chiếm phần lớn số biến.

## 4. Ví dụ n=8, k=2 (đối chiếu hai encoding)

Một cạnh {u,v}, cố định nhãn của u rồi liệt kê nhãn khả dĩ của v bằng SAT (cả ba cấu hình
pairwise, order-window, order-pairs cho cùng kết quả; mỗi kết quả bằng cửa sổ trừ chính nhãn a vì nhãn phải khác nhau):

| nhãn của u | cửa sổ W_k(a) | nhãn khả dĩ của v (đã kiểm chứng) | điều kiện trên v |
|---|---|---|---|
| 1 | {7,8,1,2,3} | {2,3,7,8} | f(v) <= 3 hoặc f(v) >= 7 |
| 4 | {2,3,4,5,6} | {2,3,5,6} | 2 <= f(v) <= 6 |
| 8 | {6,7,8,1,2} | {1,2,6,7} | f(v) <= 2 hoặc f(v) >= 6 |

Cặp nhãn 1 và 7 hợp lệ (d=2), cặp 1 và 6 bị cấm (d=3). Mệnh đề `¬y[u,1] ∨ y[v,3] ∨ ¬y[v,6]`
có mặt trong CNF của order-window (`y[u,0]` là hằng 0 nên rút gọn còn ba literal); nó giữ nhãn
1,2,3,7,8 và loại 4,5,6. Các kiểm tra này nằm ở `tests/test_encodings.py` (nhóm `test_spec_*`).

## 5. Định dạng dữ liệu và benchmark khởi đầu

- File đồ thị: `n m` rồi m dòng `u v` (đỉnh từ 0), hoặc Matrix Market `.mtx` (đỉnh từ 1; dùng cho
  Harwell–Boeing). Bộ đọc bỏ vòng lặp và cạnh trùng.
- Mỗi bài toán quyết định F_k là một dòng CSV (`results/results.csv`), các cột:
  `graph, family, n, m, max_deg, method, solver, k, status, n_vars, n_clauses, t_encode, t_solve, t_total, cb, valid, labeling`.
  `status` ∈ {SAT, UNSAT, TIMEOUT, ERROR}; `cb`, `valid`, `labeling` chỉ có khi SAT; `valid` là kết quả
  kiểm tra độc lập (song ánh và CB <= k).
- Bộ benchmark: 24 đồ thị nhỏ, gồm 21 đồ thị thuộc 8 họ (path, cycle, complete, mesh 2D, mesh 3D, hypercube,
  k-ary tree, caterpillar) và 3 đồ thị ngẫu nhiên, n từ 7 đến 36, tăng dần theo từng họ (`src/benchmark.py`).
  3 phương pháp (pairwise, order-window, order-pairs) × 2 bộ giải (CaDiCaL 1.9.5, Glucose 4),
  giới hạn 60 s cho mỗi F_k, tăng k từ lb. Tổng 314 dòng; 138 SAT, 170 UNSAT, 6 TIMEOUT.
- Registry thống nhất `src/instances.py` trả (name, family, graph) cho 24 đồ thị tự sinh và 13 file
  `matrix/*.mtx` (kèm sha256). Tên file chuẩn hoá: `can___24.mtx` -> `can_24` (tên cũ `hb/can_24` vẫn
  tra được qua alias). `benchmarks/known_optima.csv` giữ Cb* đã biết (từ `legacy/cbmp.py:TESTS`) và
  `src/summarize.py` audit mọi giá trị đó.
- Đồ thị Harwell–Boeing (n <= 100) chạy bằng `src/scale.py` với order-window + `fix1`, kèm tách thành
  phần và gap LB–UB; kết quả ở `results/scale/` và `docs/SCALE.md`. Encoding vẫn tăng theo n^2 nên các
  ma trận lớn hơn trong bộ HB chưa chạy nổi trong 300 s (xem giới hạn trong `docs/SCALE.md`).

## 6. Kết quả benchmark khởi đầu

Kiểm toán (`python src/summarize.py`) đạt: không trùng khoá, không ERROR, mọi lời giải SAT hợp lệ,
tối ưu giống nhau giữa các phương pháp và bộ giải trên mọi đồ thị mà các phương pháp đều hoàn tất,
và khớp giá trị đã biết (path và cycle: 1, complete: floor(n/2)).

- **Kích thước CNF** tại k tối ưu (xem `results/sizes.csv`, `figures/fig_cnf_size`): số mệnh đề của pairwise
  gấp 1.25 đến 2.66 lần order-window trên 24 đồ thị (2.66 ở n=32 và n=36), và gấp khoảng 1.14 đến 1.29 lần
  order-pairs. Ngược lại order có nhiều biến hơn hẳn do biến phụ của cardinality: ở mesh 6×6 (n=36) order
  có 16,730 biến so với 1,296 của pairwise.
- **Thời gian** (tổng các F_k cho tới khi tìm được k tối ưu): trên các đồ thị có n <= 16 mọi cấu hình đều
  xong dưới 0.25 s. Trên đồ thị lớn hơn, order-window nhanh hơn pairwise ở cả hai bộ giải trong cả 5 đồ thị
  có pairwise vượt 1 s. Trường hợp pairwise hoàn tất: mesh 2D 5×5 mất 5.2 s (CaDiCaL) và 9.9 s (Glucose) so
  với 0.52 s và 0.36 s của order-window; random 24 đỉnh 60 cạnh mất 6.2 s và 3.7 s so với 0.91 s và 0.46 s.
  Với ba đồ thị (mesh 6×6, mesh 3D 3×3×3, hypercube 5) pairwise **không hoàn tất**: một F_k với k < k* chạm
  giới hạn 60 s ở cả hai bộ giải (6 TIMEOUT, đều ở pairwise), nên chỉ biết thời gian tới tối ưu của pairwise là ít nhất
  65 đến 116 s (tổng các F_k đã chạy, tính timeout là 60 s). Order-window giải xong cả ba trong 1.2 đến 5.1 s và order-pairs trong 6 đến 26 s.
- Order-pairs chậm hơn order-window trên các đồ thị lớn (ví dụ hypercube 5: 25 s so với 5 s với CaDiCaL)
  và có nhiều mệnh đề hơn, dù hai dạng mô tả cùng ràng buộc.

## 7. Những điều chưa thể khẳng định

- Mỗi F_k chỉ chạy một lần, một máy (container đám mây), một đồ thị mỗi cấu hình, không kiểm định thống kê.
  Chênh lệch lớn như trên là tín hiệu rõ, còn chênh lệch dưới khoảng hai lần trên đồ thị nhỏ thì không diễn giải.
- Tách nguyên nhân: Phase 3 đã chạy ablation từng nhân tố (`experiments/design.csv`, `src/experiments.py`,
  `src/stats.py`, kết quả ở `docs/ABLATION.md`). Kết quả vẫn bị giới hạn bởi bộ 24 đồ thị nhỏ: chỉ 6 đồ thị
  đủ lớn để thời gian mã hoá chi phối, nên kiểm định ghép cặp không đạt ý nghĩa sau hiệu chỉnh Holm; các
  phát biểu hiện là ước lượng hiệu ứng (tổng thời gian, số đồ thị giải xong, Cliff's δ).
- Cận dưới lb và tối ưu chỉ kiểm chứng bằng brute-force với n <= 8 (và so khớp chéo giữa hai encoding
  với n tới 13); với đồ thị lớn hơn dựa vào sự đồng thuận của ba cấu hình và hai bộ giải.
- Bộ benchmark là đồ thị nhỏ tự sinh; chưa dùng 113 đồ thị trong bài báo tham khảo.

## 8. Checklist tuần đầu

- [x] Chốt quy ước nhãn 1..n và d_n(a,b)=min(|a-b|,n-|a-b|). Mục 1; `tests/test_cyclic_graph.py`.
- [x] Người A: biến x[v,i], ALO/AMO theo đỉnh và theo nhãn, mệnh đề cạnh. Mục 2; số mệnh đề khớp công thức (test).
- [x] Người B: biến y[v,i], đơn điệu, cardinality prefix, công thức EQ(v,a). Mục 3, hai dạng cạnh; số mệnh đề cạnh khớp công thức (test).
- [x] Cả hai đối chiếu ví dụ n=8, k=2 và cặp nhãn 1, 7. Mục 4; `test_spec_*`.
- [x] Bộ benchmark ban đầu và cách ghi n, m, k, SAT/UNSAT, thời gian, nghiệm. Mục 5, 6; `results/`.

Kiểm thử (115 test, `python -m pytest tests -q`): với mọi đồ thị 4 đỉnh (64 đồ thị) và mọi k, **tập nghiệm chiếu**
của mỗi cấu hình (8 cấu hình) bằng đúng tập các nhãn thoả CB<=k từ brute-force; tương tự với đồ thị ngẫu nhiên
n=5,6; SAT/UNSAT khớp brute-force với n tới 8; ba encoding đồng thuận trên đồ thị tới n=14. Ba lỗi cố ý
chèn thử (lệch cửa sổ, dùng |a-b| thay cho d_n, sai bound cardinality) đều làm test thất bại.

## 9. Bước tiếp theo (ngoài tuần đầu)

- So sánh SAT với ILP/CP (đã làm, Phase 4): `src/baselines/cpsat.py` (OR-Tools CP-SAT, minimize `cb` trực tiếp),
  `src/baselines/mip.py` (PuLP + CBC, big-M, giới hạn n <= 14), `src/baselines/local_search.py` (NILS, chỉ cận trên);
  driver `src/compare.py` chạy 4 paradigm trên cùng 24 đồ thị, cùng giới hạn 20 s, 3 lần lặp → `results/compare.csv`,
  bảng và hình trong `docs/COMPARE.md`. Không dùng CPLEX/Gurobi (bản miễn phí): kết quả chỉ nói về CP-SAT/CBC.
  Kiểm chứng chéo 4 mô hình trên 8 đồ thị n <= 9 khớp brute force (`tests/test_baselines.py`).
- Thử AMO/ALO khác (binary, commander, product, sequential) cho phần hoán vị.
- Phá đối xứng (đã cài, Phase 2): `symmetry` = `none` (mặc định) | `fix1` | `fix1+reflect` trong cả hai
  encoding. `fix1` cố định đỉnh bậc lớn nhất vào nhãn 1; `fix1+reflect` thêm ràng buộc "một láng giềng nằm
  trong nửa đầu cửa sổ của nhãn 1". Chứng minh WLOG nằm trong docstring, kiểm chứng exhaustive toàn bộ đồ thị
  n ≤ 5 sau khi chuẩn hoá theo nhóm quay/phản chiếu (`tests/test_symmetry.py`).
- Incremental SAT (đã cài, Phase 2): `solve.minimize_incremental` dùng một solver, bắt đầu k = n//2 và thêm
  mệnh đề khi tụt k. Số liệu: `docs/TUNING.md` — chỉ 5/27 cặp đạt speedup ≥ 2×, tập trung ở `hypercube_5`
  và `mesh3d_3x3x3`; trên đồ thị nhỏ gần như hoà hoặc chậm hơn, nên đây là kết quả âm ở mức tổng thể.
- Nguyên nhân pairwise vs order: `experiments/design.csv` + `src/experiments.py` + `src/stats.py`
  (ablation từng nhân tố); kết quả trong `docs/ABLATION.md`.
- Quy mô (đã làm, Phase 5): `src/instances.py` (registry + sha256), `src/preprocess.py` (tách thành phần,
  ghép khối nhãn có kiểm chứng), `src/scale.py` (chạy `matrix/`, ghi LB–UB gap, `peak_mb`), `docs/SCALE.md`;
  cột `peak_mb/conflicts/decisions` thêm cuối schema `results.csv`. Bản legacy chuyển sang `legacy/cbmp.py`.
  Đã tích hợp `cnsplots` vào quy trình tạo hình và báo cáo theo mẫu bài báo. `make report` (Phase 6) sinh 5 hình
  trong `results/figures/` (kích thước CNF, vòng tròn 4 đồ thị đại diện, k* theo n và theo bậc,
  cactus thời gian, heatmap phương pháp × đồ thị), 5 bảng LaTeX trong `results/tables/`, và
  `docs/REPORT.md` theo bố cục Elsevier; `src/report.py --check` xác nhận mọi số trong mục Kết quả
  và Thảo luận đều đọc từ CSV.
- AMO/ALO bổ sung: `src/encodings/pairwise.py` có commander, product, sequential counter, bitwise/binary,
  ladder; ALO có mệnh đề trực tiếp, cây nhị phân và mã hóa product chính xác-one theo hàng/cột.
  `make cardinality` chạy tám cấu hình trên sáu đồ thị, ba lần lặp; kết quả ở `results/cardinality/`
  và `docs/CARDINALITY.md`.
- Câu hỏi nên hỏi thầy: bài toán quyết định tăng dần k hay nhị phân; bộ dữ liệu và quy mô tối đa; có cần so sánh
  với metaheuristic NILS không; có cần Incremental SAT cho CBMP (đề chỉ yêu cầu cho BMP, BCP, GCP).

# CBMP: SAT vs CP-SAT, MIP and local search

Sinh tự động bởi `src/compare.py --write-doc` từ `results/compare.csv`; mọi con số
dưới đây đọc từ CSV đó, không có giá trị viết tay.

Chạy lại: `make compare` (chạy được tiếp nếu bị ngắt; mỗi lần chạy một dòng CSV).

## Thiết lập

- Bộ đồ thị: `src/benchmark.py:instances()` — 24 đồ thị, cùng bộ với benchmark gốc.
- Mỗi cặp (đồ thị, paradigm) chạy 3 lần, giới hạn 20 s cho mỗi lần, mỗi lần chạy trong một tiến trình riêng (killed at limit + 5 s).
- Máy: 12th Gen Intel(R) Core(TM) i5-12450HX (12 CPU), Python 3.14.4, CaDiCaL 1.9.dev21, OR-Tools 9.15.6755, PuLP 3.2.2 + CBC, commit `81ae525ca8fd9b11a43fb1c53e843e14cb41cb8d`.

| paradigm | mô hình | bộ giải | ghi chú |
|---|---|---|---|
| sat | order encoding, `edges=window`, `symmetry=fix1`, tăng dần k từ cận dưới | CaDiCaL 1.9.dev21 | chứng minh tối ưu: mọi k nhỏ hơn đều UNSAT |
| cpsat | `lab[v]` trong 1..n, AllDifferent, bảng cặp nhãn hợp lệ, `cb = max d_n`, Minimize(cb) | CP-SAT 9.15.6755, 1 luồng | bản miễn phí (Apache-2.0), không phải CPLEX/Gurobi |
| mip | `x[v,i]` nhị phân, mỗi đỉnh/mỗi nhãn đúng một, cặp xa hơn k bị cấm bằng big-M, minimize k | CBC (PuLP 3.2.2), 1 luồng | bản miễn phí; chỉ chạy khi n <= 14 |
| local_search | greedy theo bậc giảm dần, 2-swap, perturbation kiểu NILS, multi-start | không dùng solver | heuristic: chỉ cho cận trên, không chứng minh tối ưu |

## Thời gian theo họ đồ thị

Trung vị tổng thời gian mỗi đồ thị (giây, thời gian chạm giới hạn bị cắt tại giới hạn, nên một lần TIMEOUT không bao giờ được báo là nhanh).

| họ | sat | cpsat | mip | local_search |
|---|---|---|---|---|
| caterpillar | 0.00567 | 0.734 | 0.888 | 0.00652 |
| complete | 0.0079 | 0.256 | 0.0142 | 0.00634 |
| cycle | 0.00728 | 0.806 | 1.930 | 0.134 |
| hypercube | 0.00773 | 1.863 | 0.0429 | 0.0295 |
| kary_tree | 0.00365 | 0.23 | 1.190 | 0.00215 |
| mesh2d | 0.0171 | 1.503 | 0.765 | 20.000 |
| mesh3d | 0.131 | 10.330 | 2.229 | 10.007 |
| path | 0.00498 | 0.7 | 1.140 | 0.0145 |
| random | 0.0135 | 1.731 | 1.068 | 0.0379 |

Tổng hợp (mọi họ):

| paradigm | đồ thị | lần chạy | OPTIMAL | TIMEOUT | SKIPPED | trung vị (s) | tổng (s) |
|---|---|---|---|---|---|---|---|
| sat | 24 | 72 | 72 | 0 | 0 | 0.00707 | 2.096 |
| cpsat | 24 | 72 | 63 | 0 | 0 | 0.492 | 83.749 |
| mip | 12 | 36 | 36 | 0 | 36 | 0.978 | 11.236 |
| local_search | 24 | 72 | 54 | 0 | 0 | 0.0114 | 120.416 |

Hình: `results/compare_figures/time_by_family.png` (trung vị theo họ, thang log) và `results/compare_figures/time_vs_n.png` (thời gian theo n).

## k* trên các đồ thị nhỏ (n <= 12)

| đồ thị | n | m | k* SAT | k* CP-SAT | k* MIP | k* local search | đồng thuận |
|---|---|---|---|---|---|---|---|
| caterpillar_4_2 | 12 | 11 | 3 | 3 | 3 | 3 | có |
| complete_12 | 12 | 66 | 6 | 6 | 6 | 6 | có |
| complete_8 | 8 | 28 | 4 | 4 | 4 | 4 | có |
| cycle_12 | 12 | 12 | 1 | 1 | 1 | 1 | có |
| hypercube_3 | 8 | 12 | 2 | 2 | 2 | 2 | có |
| kary_2_3 | 7 | 6 | 2 | 2 | 2 | 2 | có |
| mesh2d_3x3 | 9 | 12 | 3 | 3 | 3 | 3 | có |
| mesh2d_3x4 | 12 | 17 | 3 | 3 | 3 | 3 | có |
| mesh3d_2x2x3 | 12 | 20 | 3 | 3 | 3 | 3 | có |
| path_10 | 10 | 9 | 1 | 1 | 1 | 1 | có |
| random_10_18 | 10 | 18 | 3 | 3 | 3 | 3 | có |

Cột đồng thuận: các paradigm tất định cho cùng k* và local search không thấp hơn k* đó — 11/11 đồ thị nhỏ.

## Đồ thị lớn hơn

k là giá trị tốt nhất ghi trong CSV; `*` = không chứng minh được tối ưu trong giới hạn,
`-` = paradigm không chạy hoặc không có lời giải.

| đồ thị | n | k SAT | k CP-SAT | k MIP | k local search |
|---|---|---|---|---|---|
| caterpillar_6_2 | 18 | 3 | 3 | - | 3 |
| cycle_24 | 24 | 1 | 1 | - | 1 |
| hypercube_4 | 16 | 4 | 4 | - | 4 |
| hypercube_5 | 32 | 8 | 8* | - | 9* |
| kary_2_4 | 15 | 3 | 3 | - | 3 |
| kary_3_3 | 13 | 3 | 3 | 3 | 3 |
| mesh2d_4x4 | 16 | 4 | 4 | - | 4* |
| mesh2d_5x5 | 25 | 5 | 5 | - | 5* |
| mesh2d_6x6 | 36 | 6 | 6* | - | 6/7* |
| mesh3d_3x3x3 | 27 | 7 | 7* | - | 7* |
| path_20 | 20 | 1 | 1 | - | 1 |
| random_16_40 | 16 | 5 | 5 | - | 5 |
| random_24_60 | 24 | 7 | 7 | - | 7* |

## Nhận xét

- **SAT (order-window + fix1, tăng dần k)** giải tối ưu 72/72 lần chạy, tổng 2.096 s cho 24 đồ thị. Trung vị 0.00707 s. Nó thắng trung vị thời gian ở 7/9 họ: caterpillar, cycle, hypercube, mesh2d, mesh3d, path, random.
- **CP-SAT** (minimize `cb` trực tiếp, không vòng k): 63/72 lần đạt OPTIMAL, tổng 83.749 s; không chứng minh được tối ưu trong 20 s ở: hypercube_5, mesh2d_6x6, mesh3d_3x3x3 (đó là các đồ thị mà sat vẫn OPTIMAL). Nó thắng ở họ: không họ nào.
- **MIP/CBC** chỉ chạy được 12/24 đồ thị (giới hạn n <= 14), 36/36 lần OPTIMAL, tổng 11.236 s, trung vị 0.978 s. Big-M cho mỗi cặp nhãn bị cấm làm nới lỏng LP rất yếu, và CBC là bản miễn phí nên kết quả không nói gì về CPLEX/Gurobi thương mại.
- **Local search (NILS)** đạt đúng k* ở 22/24 đồ thị; tệ nhất là `mesh2d_6x6` (k = 7 so với k* = 6), và 2 đồ thị kém hơn. Đây là heuristic: mọi con số của nó là cận trên, chỉ so chất lượng trong cùng thời gian, không so "tối ưu". Nó thắng trung vị thời gian ở: complete, kary_tree.
- **Kiểm chứng chéo**: 16 đồ thị có ít nhất hai paradigm tất định cùng chạy xong (chi tiết trong `results/compare_meta.json`, khoá `audit`): 0 trường hợp lệch k*, và local search không bao giờ thấp hơn k*.

## Giới hạn

- Mỗi paradigm chạy một luồng (CaDiCaL, CBC) hoặc `num_search_workers=1` (CP-SAT) để so
  sánh được, nên không dùng hết 12 CPU của máy.
- Thời gian chạm giới hạn 20 s bị cắt tại giới hạn; TIMEOUT không được suy ra k. Các dòng SKIPPED của MIP bị loại khỏi trung vị (không tính như thể đã dùng hết giới hạn).
- Đồ thị nhỏ: 127/288 lần chạy xong dưới 0.05 s, ở mức đó nhiễu khởi động chi phối hơn chất lượng mô hình; chỉ các đồ thị lớn mới đáng diễn giải về thời gian.
- CP-SAT/MIP là bản miễn phí (OR-Tools Apache-2.0, CBC EPL); không dùng CPLEX/Gurobi nên
  không kết luận gì về các solver thương mại.

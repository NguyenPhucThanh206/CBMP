# CBMP bằng SAT: pairwise encoding và order encoding

Bài toán quyết định F_k: tồn tại song ánh f: V -> {1..n} sao cho d_n(f(u), f(v)) <= k với mọi cạnh,
d_n(a, b) = min(|a - b|, n - |a - b|). Cyclic bandwidth nhỏ nhất tìm bằng cách tăng k dần.
Đặc tả đầy đủ và checklist: `docs/SPEC.md`.

## Cài đặt

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

## Chạy

```
python src/main.py --family cycle 8 --minimize                 # tìm cyclic bandwidth nhỏ nhất
python src/main.py --family mesh2d 3 4 --k 2 --encoding order  # giải F_k
python src/main.py graph.txt --minimize --encoding pairwise    # đồ thị từ file
python -m pytest tests -q                                      # kiểm thử
python src/benchmark.py --out results                          # benchmark (tiếp tục được nếu bị ngắt)
python src/summarize.py --results results                      # kiểm toán + bảng + hình
make report                                                    # hình, bảng LaTeX, docs/REPORT.md + audit số
make cardinality                                                # thí nghiệm AMO/ALO: pairwise, sequential, commander, product, binary
make ablation                                                  # ablation từng nhân tố (docs/ABLATION.md)
make compare                                                   # SAT vs CP-SAT, MIP, local search (docs/COMPARE.md)
make scale                                                     # Harwell–Boeing trong matrix/, 60 s mỗi đồ thị
make scale SCALE_LIMIT=300                                     # vòng 2 cho đồ thị chưa xong (docs/SCALE.md)
python src/compare.py --limit 20 --summary-only --write-doc docs/COMPARE.md   # dựng lại bảng/hình
```

Định dạng file đồ thị: dòng đầu `n m`, sau đó m dòng `u v` (đỉnh đánh số từ 0); hoặc file Matrix Market `.mtx`.
Mọi instance đi qua registry `src/instances.py` (đồ thị tự sinh + `matrix/`), nên tên trong CSV luôn khớp
giữa benchmark, ablation, compare và scale; `python src/instances.py` liệt kê tên, n, m và sha256.

## Cấu trúc

```
src/cyclic.py              d_n, cyclic bandwidth, brute-force tham chiếu (n <= 9)
src/graph.py               đồ thị, đọc/ghi file, các họ đồ thị benchmark
src/encodings/pairwise.py  biến x[v,i]; tuỳ chọn amo = pairwise | seqcounter | bitwise | ladder
src/encodings/order.py     biến y[v,i]; edges = window | pairs; card = seqcounter | totalizer | ...
src/bounds.py              cận dưới (bậc, mật độ, quả cầu, đồ thị con), tìm kiếm nhúng, brute force có phá đối xứng
src/instances.py           registry: 24 đồ thị tự sinh + mọi file matrix/*.mtx (sha256, tên chuẩn hoá)
src/preprocess.py          tách thành phần liên thông, ghép khối nhãn (cận trên có kiểm chứng)
src/scale.py               chạy matrix/ với order-window + fix1, ghi LB–UB gap, peak_mb
src/solve.py               giải F_k qua PySAT, tăng k dần từ cận dưới
src/baselines/cpsat.py     mô hình CP-SAT (OR-Tools): lab[v], AllDifferent, bảng cặp nhãn, minim\u1ec1 cb
src/baselines/mip.py       mô hình ILP (PuLP + CBC): x[v,i] nhị phân, minimize k, giới hạn n <= 14
src/baselines/local_search.py  NILS: greedy theo bậc, 2-swap, perturbation, multi-start (chỉ cận trên)
src/compare.py             4 paradigm trên cùng đồ thị + giới hạn, results/compare.csv, docs/COMPARE.md
src/main.py                dòng lệnh
src/benchmark.py           benchmark, ghi mỗi F_k một dòng CSV
src/summarize.py           kiểm toán kết quả, bảng tóm tắt
src/report.py              hình, bảng LaTeX và docs/REPORT.md từ CSV, audit số trong mục Kết quả
tests/                     kiểm thử
docs/LOWER_BOUNDS.md       các cận dưới, chứng minh, kết quả đo
docs/COMPARE.md            so sánh SAT / CP-SAT / MIP / local search (sinh từ compare.csv)
docs/SCALE.md              Harwell–Boeing: k tốt nhất, gap, thời gian, bộ nhớ (sinh từ scale/results.csv)
docs/REPORT.md             báo cáo đầy đủ (sinh từ CSV; mục 5–6 kiểm tra bằng src/report.py --check)
benchmarks/known_optima.csv  Cb* đã biết (Table A.1/A.2 qua legacy/cbmp.py) để audit
legacy/                    cbmp.py bản cũ, giữ làm tham chiếu (không nằm trong pipeline)
results/                   results.csv, meta.json, log.txt, summary.csv, figures/, tables/
```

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
```

Định dạng file đồ thị: dòng đầu `n m`, sau đó m dòng `u v` (đỉnh đánh số từ 0); hoặc file Matrix Market `.mtx`.

## Cấu trúc

```
src/cyclic.py              d_n, cyclic bandwidth, brute-force tham chiếu (n <= 9)
src/graph.py               đồ thị, đọc/ghi file, các họ đồ thị benchmark
src/encodings/pairwise.py  biến x[v,i]; tuỳ chọn amo = pairwise | seqcounter | bitwise | ladder
src/encodings/order.py     biến y[v,i]; edges = window | pairs; card = seqcounter | totalizer | ...
src/solve.py               giải F_k qua PySAT, tăng k dần
src/main.py                dòng lệnh
src/benchmark.py           benchmark, ghi mỗi F_k một dòng CSV
src/summarize.py           kiểm toán kết quả, bảng tóm tắt, hình
docs/PLAN.md               lộ trình 7 phase, phân công, prompt từng phase
tests/                     kiểm thử
results/                   results.csv, meta.json, log.txt, summary.csv, figures/
```

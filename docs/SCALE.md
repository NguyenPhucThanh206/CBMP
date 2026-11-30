# Quy mô: Harwell–Boeing và các đồ thị lớn

Sinh tự động bởi `src/scale.py --write-doc` từ `results/scale/results.csv`;
mọi con số dưới đây đọc từ CSV đó (không có giá trị viết tay).

```
python src/scale.py --limit 60                     # vòng 1, toàn bộ matrix/
python src/scale.py --limit 300 --only <tên> ...    # vòng 2 cho đồ thị chưa xong
python src/scale.py --summary-only --write-doc docs/SCALE.md
```

## Thiết lập

- 13 đồ thị từ registry `src/instances.py` (matrix/ + đồ thị tự sinh nếu có).
  Mỗi đồ thị có thể có nhiều dòng trong CSV (60 s rồi 300 s); bảng dưới đây giữ dòng tốt
  nhất cho mỗi đồ thị (OPTIMAL nếu có, ngược lại lần chạy lâu nhất).
- Giới hạn mỗi đồ thị: 60, 300 s (tiến trình riêng, hard kill ở limit + 10 s).
- Máy: 12th Gen Intel(R) Core(TM) i5-12450HX (12 CPU), Python 3.14.4, CaDiCaL 1.9.dev21, commit `b9c2b9ab6ff88cccf500c2dba4518354716501c1`.
- Encoding: `order`, edges = `window`, symmetry = `fix1`, solver `cadical195`.
- Tên file và sha256 của từng instance: `results/scale/meta.json`, khoá `instances`.

## Cách chạy một đồ thị

1. **Cận dưới** `lb0 = max(bậc/2, mật độ, quả cầu, đồ thị con)` từ `src/bounds.py`.
2. **Cận trên** (lấy giá trị nhỏ nhất trong ba nguồn):
   - tách thành phần liên thông, giải từng thành phần rồi ghép các khối nhãn liên tiếp;
   - bố cục cấu trúc: thứ tự BFS/RCM từ ba đỉnh xuất phát và thứ tự theo vector Fiedler,
     sau đó 2-swap tinh chỉnh 3 s;
   - NILS (2-swap + perturbation) trong ngân sách nhỏ.
   Mọi nhãn đều được đo lại bằng `cyclic_bandwidth` trước khi nhận — ghép khối chỉ là cận
   trên, vì khoảng cách vòng trên C_n có thể lớn hơn trên C_{n_i} của từng khối.
3. **Chứng minh**: giải F_k với k = lb, lb+1, …; UNSAT tại k chứng minh k+1 là tối ưu,
   SAT tại k chứng minh k là tối ưu (mọi k nhỏ hơn đã UNSAT). Hết giờ thì dừng và ghi
   gap = k_ub − k_lb; **không** gọi là tối ưu khi chỉ có cận trên.

## Kết quả

| đồ thị | n | m | max_deg | tp.liên thông | k_lb (cận) | k_lb | k_ub | gap | trạng thái | t (s) | đỉnh nhớ (MB) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| jgl009 | 9 | 32 | 8 | 1 | 4 | 4 | 4 | 0 | OPTIMAL | 0.0 | 68.8 |
| rgg010 | 10 | 45 | 9 | 1 | 5 | 5 | 5 | 0 | OPTIMAL | 0.0 | 68.8 |
| jgl011 | 11 | 49 | 10 | 1 | 5 | 5 | 5 | 0 | OPTIMAL | 0.0 | 68.8 |
| can_24 | 24 | 68 | 8 | 1 | 5 | 5 | 5 | 0 | OPTIMAL | 0.1 | 68.9 |
| pores_1 | 30 | 103 | 9 | 1 | 6 | 7 | 7 | 0 | OPTIMAL | 15.1 | 69.7 |
| bcspwr01 | 39 | 46 | 5 | 1 | 4 | 4 | 4 | 0 | OPTIMAL | 15.2 | 70.0 |
| bcsstk01 | 48 | 176 | 11 | 1 | 9 | 12 | 12 | 0 | OPTIMAL | 32.2 | 70.4 |
| bcspwr02 | 49 | 59 | 6 | 1 | 5 | 7 | 7 | 0 | OPTIMAL | 19.3 | 70.1 |
| curtis54 | 54 | 124 | 15 | 1 | 8 | 8 | 8 | 0 | OPTIMAL | 12.4 | 69.9 |
| will57 | 57 | 127 | 10 | 1 | 6 | 6 | 6 | 0 | OPTIMAL | 17.8 | 70.5 |
| impcol_b | 59 | 281 | 17 | 1 | 14 | 16 | 18 | 2 | TIMEOUT | 300.1 | 70.1 |
| ash85 | 85 | 219 | 9 | 1 | 8 | 9 | 9 | 0 | OPTIMAL | 30.0 | 70.5 |
| nos4 | 100 | 247 | 6 | 1 | 9 | 10 | 10 | 0 | OPTIMAL | 89.7 | 70.8 |

`k_lb` là cận dưới đã chứng minh (bằng bounds hoặc bằng chuỗi UNSAT); `k_ub` là giá trị
của một labeling đã kiểm chứng; `gap = k_ub − k_lb`, bằng 0 khi và chỉ khi OPTIMAL.

## Số liệu tổng hợp

- OPTIMAL: 12/13 đồ thị; TIMEOUT: 1; UB_ONLY: 0; ERROR: 0.
- Số đồ thị có gap > 0: 1.
- Gap lớn nhất: 2 ở `impcol_b` (n=59, k_lb=16, k_ub=18, TIMEOUT, limit=300 s).
- Đồ thị lớn nhất giải xong (chứng minh tối ưu): `nos4` n=100, m=247, k=10, 89.7 s trong giới hạn 300 s.
- Đỉnh bộ nhớ: 70.8 MB ở `nos4` (n=100); số đo là
  `ru_maxrss` của tiến trình con, nên gồm cả bộ nhớ kế thừa khi fork, không chỉ CNF.
- Trung vị thời gian: 15.2 s.

## Đối chiếu bảng giá trị đã biết

- 6 đồ thị trong `benchmarks/known_optima.csv` cũng có trong lần chạy này;
  6 khớp giá trị bảng, 0 khác.

Giá trị bảng là Cb* từ bài báo (cbmp.py cũ, `benchmarks/known_optima.csv`). Chỉ so khi
có k_ub; một dòng TIMEOUT không chứng minh được gì về cả hai phía.

## Giới hạn thực tế của encoding O(n²)

- Order encoding dùng n(n−1) biến chính cộng biến phụ của cardinality; ở `nos4` (n=100) lần giải cuối cùng có 343002 biến và 720169 mệnh đề (lần giải F_k cuối cùng trước khi chứng minh xong).
  Pairwise còn tốn n² biến với O(m·n·(n−2k)) mệnh đề, tức cùng bậc — nên ở n=100 đã là
  hàng trăm nghìn biến/mệnh đề, và bộ nhớ chứ không chỉ thời gian là ràng buộc chính
  khi tăng n.
- Một máy, một luồng, giới hạn 60, 300 s: thời gian của
  các dòng TIMEOUT chỉ là giới hạn, không phải thời gian cần để giải.
- Cận dưới là max của bốn cận rời rạc; gap > 0 nghĩa là chưa biết giá trị tối ưu, không
  phải là "gần đúng".
- 13 file trong `matrix/` là các ma trận thưa nhỏ (n ≤ 100); bộ Harwell–Boeing đầy đủ
  còn nhiều ma trận lớn hơn mà encoding hiện tại không chạy nổi trong 300 s.

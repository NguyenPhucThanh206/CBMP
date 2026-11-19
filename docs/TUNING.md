# Tuning: phá đối xứng và incremental SAT (Phase 2)

Số liệu thô: `results/incremental.csv` (mỗi lần chạy một dòng), tổng hợp:
`results/incremental_summary.csv`, meta: `results/incremental_meta.json`. Chạy lại:

```bash
./.venv/bin/python src/measure_incremental.py --out results --reps 3 --limit 60
```

Mỗi cấu hình chạy 3 lần trên 5 đồ thị khó (`mesh2d(5,5)`, `mesh2d(6,6)`, `mesh3d(3,3,3)`,
`hypercube(5)`, `random_graph(24,60,seed=3)`). Thời gian là median của 3 lần; mỗi lần là
tổng encode + solve của cả quá trình tìm k (thời gian encode được ghi riêng trong CSV).
Lần chạy vượt 60 s bị cắt và ghi `TIMEOUT`, nên một cấu hình timeout không bao giờ
được tính là nhanh.

- **Lặp (iterative)** = `minimize`: leo k từ cận dưới, mỗi k một solver mới.
- **Incremental** = `minimize_incremental`: một solver, bắt đầu k = n//2, mỗi bước thêm
  mệnh đề cho cặp nhãn `d_n = k` rồi thử k-1, dừng ở UNSAT đầu tiên. Luôn dùng dạng
  exact-pair (§5.1), vì mệnh đề cửa sổ (§5.2) không lồng nhau khi k giảm; do đó nó chỉ
  so sánh công bằng với baseline `order_pairs`/`pairwise`.
- **Đối xứng**: `fix1` cố định đỉnh bậc lớn nhất vào nhãn 1; `fix1+reflect` thêm một mệnh
  đề "có láng giềng của đỉnh đó nằm trong nửa đầu cửa sổ". Cả hai bảo toàn nghiệm tối ưu
  (quay và phản chiếu nhãn đều là đẳng cự của chu trình), được kiểm bằng
  `tests/test_symmetry.py` trên **toàn bộ** đồ thị n = 2..5 sau khi chuẩn hoá theo nhóm
  quay (∪ phản chiếu cho `fix1+reflect`).

`order_window` chỉ có chế độ lặp nên không có cột speedup; nó ở đây làm mốc tham chiếu.

| đồ thị | phương pháp | đối xứng | lặp (s) | incremental (s) | speedup | k* |
| --- | --- | --- | --- | --- | --- | --- |
| mesh2d_5x5 | pairwise | none | 3.53 | 3.54 | 1.00× | 5 |
| mesh2d_5x5 | pairwise | fix1 | 0.169 | 0.192 | 0.88× | 5 |
| mesh2d_5x5 | pairwise | fix1+reflect | 0.173 | 0.135 | 1.28× | 5 |
| mesh2d_5x5 | order_pairs | none | 0.713 | 0.563 | 1.27× | 5 |
| mesh2d_5x5 | order_pairs | fix1 | 0.193 | 0.192 | 1.00× | 5 |
| mesh2d_5x5 | order_pairs | fix1+reflect | 0.168 | 0.199 | 0.84× | 5 |
| mesh2d_6x6 | pairwise | none | — | — | timeout cả hai | — |
| mesh2d_6x6 | pairwise | fix1 | 4.65 | 4.21 | 1.10× | 6 |
| mesh2d_6x6 | pairwise | fix1+reflect | 3.99 | 4.07 | 0.98× | 6 |
| mesh2d_6x6 | order_pairs | none | 8.84 | 6.18 | 1.43× | 6 |
| mesh2d_6x6 | order_pairs | fix1 | 1.61 | 1.21 | 1.34× | 6 |
| mesh2d_6x6 | order_pairs | fix1+reflect | 2.19 | 1.19 | 1.85× | 6 |
| mesh3d_3x3x3 | pairwise | none | — | 43.00 | ≥1.40× (lặp timeout) | 7 |
| mesh3d_3x3x3 | pairwise | fix1 | 1.36 | 2.87 | 0.47× | 7 |
| mesh3d_3x3x3 | pairwise | fix1+reflect | 1.39 | 2.67 | 0.52× | 7 |
| mesh3d_3x3x3 | order_pairs | none | 3.05 | 2.15 | 1.42× | 7 |
| mesh3d_3x3x3 | order_pairs | fix1 | 1.01 | 0.471 | 2.14× | 7 |
| mesh3d_3x3x3 | order_pairs | fix1+reflect | 0.830 | 0.419 | 1.98× | 7 |
| hypercube_5 | pairwise | none | — | — | timeout cả hai | — |
| hypercube_5 | pairwise | fix1 | 39.42 | 17.19 | 2.29× | 8 |
| hypercube_5 | pairwise | fix1+reflect | 53.76 | 42.82 | 1.26× | 8 |
| hypercube_5 | order_pairs | none | 13.64 | 5.16 | 2.64× | 8 |
| hypercube_5 | order_pairs | fix1 | 3.56 | 1.26 | 2.81× | 8 |
| hypercube_5 | order_pairs | fix1+reflect | 3.12 | 1.41 | 2.21× | 8 |
| random_24_60 | pairwise | none | 3.94 | 4.61 | 0.85× | 7 |
| random_24_60 | pairwise | fix1 | 0.185 | 0.209 | 0.89× | 7 |
| random_24_60 | pairwise | fix1+reflect | 0.178 | 0.195 | 0.91× | 7 |
| random_24_60 | order_pairs | none | 1.21 | 1.21 | 1.00× | 7 |
| random_24_60 | order_pairs | fix1 | 0.277 | 0.290 | 0.95× | 7 |
| random_24_60 | order_pairs | fix1+reflect | 0.280 | 0.275 | 1.02× | 7 |

## Kết luận

1. **Incremental thắng rõ ở đúng những đồ thị mà bước tụt k phải giải lại F_k khó.** Trên
   `hypercube_5` nó nhanh hơn 1.26–2.81× ở các cặp đo được, trên
   `mesh3d_3x3x3` (order_pairs) tới 2.14×; trên
   `mesh2d_5x5` và `random_24_60` gần như hoà (median
   1.00× và
   0.93×).
2. **Kết quả âm ở mức tổng thể, nói rõ:** chỉ 5/27 cặp
   (đồ thị, phương pháp, đối xứng) đạt ≥ 2×, và 9 cặp incremental *chậm hơn* bản
   lặp, thấp nhất 0.47× (`mesh3d_3x3x3`/`pairwise`/`fix1`).
   Median speedup theo đồ thị: mesh2d_5x5 1.00×, mesh2d_6x6 1.34×, mesh3d_3x3x3 1.42×, hypercube_5 2.29×, random_24_60 0.93×.
   Cộng thêm 1 cặp mà bản lặp timeout còn incremental giải xong (cận dưới
   ≥ 1.40×), do đó *không* thể phát biểu "incremental
   nhanh hơn 2× nói chung": nó là công cụ cho đồ thị lớn, không phải cải thiện phổ quát.
3. **Phá đối xứng là đòn bẩy lớn hơn incremental.** `fix1` đưa `order_window` trên
   `hypercube_5` từ 3.10 s xuống 0.724 s,
   trên `mesh3d_3x3x3` từ 1.06 s xuống
   0.246 s, trên `mesh2d_6x6` từ
   2.41 s xuống 0.573 s; không có `fix1`
   thì `pairwise` trên `hypercube_5` timeout ở cả hai chế độ. `fix1+reflect` gần trung
   tính (có lúc nhanh hơn: `mesh2d_6x6`/order_pairs đạt
   1.85× so với lặp,
   `mesh2d_5x5`/pairwise 1.28×),
   nên giữ làm tuỳ chọn, không đặt mặc định.
4. **Khuyến nghị:** mặc định `order_window` + `fix1`; bật `incremental` khi đồ thị có
   nhiều bước k khó, vì nó tránh được việc mất trắng cả lần chạy do timeout và không tệ
   hơn đáng kể khi đồ thị nhỏ.
5. Test: `./.venv/bin/python -m pytest -q` → 93 test xanh, gồm kiểm chứng exhaustive đối
   xứng n ≤ 5 và so khớp incremental với lặp trên 8 cấu hình.

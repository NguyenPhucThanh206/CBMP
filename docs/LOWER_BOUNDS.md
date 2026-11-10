# Cận dưới cho cyclic bandwidth (Phase 1)

Mã: `src/bounds.py`. Kiểm thử: `tests/test_bounds.py`. Số liệu: `results/lower_bounds.csv`, `results/lower_bounds_mtx.csv`.

## 1. Nguyên lý chung

Nếu G có cách gán nhãn với CB <= k thì G nhúng được vào luỹ thừa chu trình C_n^k: các đỉnh vào các vị trí phân biệt của Z_n,
mỗi cạnh vào hai vị trí cách nhau không quá k theo d_n. Mọi đồ thị con của G cũng nhúng được. Vậy mỗi điều kiện
cần cho việc nhúng cho ta một cận dưới, và `lower_bound` lấy max của các cận. Mọi cận đều không vượt quá n//2
(vì F_(n//2) luôn thoả).

## 2. Các cận

| cận | phát biểu | chứng minh ngắn | độ phức tạp |
|---|---|---|---|
| bậc | k >= ceil(Δ/2) | Δ láng giềng của một đỉnh chiếm Δ vị trí phân biệt trong 2k vị trí cách nó không quá k | O(m) |
| mật độ | k >= ceil(e(S)/\|S\|) với mọi tập S | mỗi vị trí của C_n^k có tối đa 2k láng giềng nên G[S] có tối đa \|S\|·k cạnh. Dùng bóc dần đỉnh bậc nhỏ nhất (Charikar) để chọn S: tập nào tìm được cũng cho cận đúng | O(n²) |
| quả cầu | k >= ceil((\|B(v,r)\|-1)/(2r)) với mọi đỉnh v, bán kính r | các đỉnh cách v tối đa r bước nằm trong khoảng cách vòng k·r quanh vị trí của v (bất đẳng thức tam giác), mà chỉ có 2kr+1 vị trí như vậy. r=1 trở về cận bậc | O(n(n+m)) |
| đồ thị con | k nhỏ nhất để các quả cầu bán kính 2 (cắt còn <= 12 đỉnh) quanh 6 đỉnh bậc lớn nhất nhúng được vào C_n^k | đồ thị con nhúng được thì mới có thể nhúng cả đồ thị; nhúng kiểm bằng quay lui, cố định đỉnh đầu ở vị trí 0 (phép quay bảo toàn d_n) và đỉnh thứ hai ở nửa đầu chu trình (phép phản chiếu) | nhân tố mũ trong 12, có giới hạn 200000 nút. Hết giới hạn thì coi là nhúng được, nên cận vẫn đúng |

`brute_force_min_canonical` dùng cùng bộ tìm kiếm nhúng trên toàn đồ thị (n vị trí) với k tăng dần, nên là một bộ kiểm chứng
vét cạn độc lập với SAT, chạy được tới n khoảng 12.

## 3. Kiểm chứng

- Mọi cận <= tối ưu brute-force trên **tất cả 1024 đồ thị 5 đỉnh** và 20 đồ thị ngẫu nhiên mỗi cỡ n=6,7,8
  (n=8 dùng bộ vét cạn có phá đối xứng, vì đã được so với vét cạn thường trên n<=7).
- `embeds_into_cycle_power` khớp brute-force trên đồ thị n<=7 (nhúng vào đúng n vị trí) và khớp vét cạn đơn ánh khi
  nhúng đồ thị nhỏ vào chu trình 7 vị trí.
- `brute_force_min_canonical` bằng nghiệm SAT (`minimize`, order encoding) trên 10 đồ thị n=9,10 (path, cycle, mesh 3×3,
  cây, caterpillar, hypercube 3, ngẫu nhiên).
- Ba lỗi cố ý (bỏ -1 trong cận quả cầu, cộng 1 vào cận mật độ, cắt thiếu miền phá phản chiếu) đều làm test thất bại.

## 4. Kết quả trên 24 đồ thị của `src/benchmark.py`

| đồ thị | n | m | k tối ưu (SAT) | bậc | mật độ | quả cầu | đồ thị con | mới (max) | F_k tiết kiệm |
|---|---|---|---|---|---|---|---|---|---|
| path_10 | 10 | 9 | 1 | 1 | 1 | 1 | 0 | 1 | 0 |
| cycle_12 | 12 | 12 | 1 | 1 | 1 | 1 | 0 | 1 | 0 |
| complete_8 | 8 | 28 | 4 | 4 | 4 | 4 | 4 | 4 | 0 |
| mesh2d_3x3 | 9 | 12 | 3 | 2 | 2 | 2 | 3 | 3 | 1 |
| hypercube_3 | 8 | 12 | 2 | 2 | 2 | 2 | 2 | 2 | 0 |
| kary_2_3 | 7 | 6 | 2 | 2 | 1 | 2 | 2 | 2 | 0 |
| caterpillar_4_2 | 12 | 11 | 3 | 2 | 1 | 3 | 3 | 3 | 1 |
| random_10_18 | 10 | 18 | 3 | 3 | 2 | 3 | 3 | 3 | 0 |
| path_20 | 20 | 19 | 1 | 1 | 1 | 1 | 0 | 1 | 0 |
| cycle_24 | 24 | 24 | 1 | 1 | 1 | 1 | 0 | 1 | 0 |
| complete_12 | 12 | 66 | 6 | 6 | 6 | 6 | 6 | 6 | 0 |
| mesh2d_3x4 | 12 | 17 | 3 | 2 | 2 | 3 | 3 | 3 | 1 |
| mesh2d_4x4 | 16 | 24 | 4 | 2 | 2 | 3 | 3 | 3 | 1 |
| mesh2d_5x5 | 25 | 40 | 5 | 2 | 2 | 4 | 3 | 4 | 2 |
| mesh2d_6x6 | 36 | 60 | 6 | 2 | 2 | 4 | 3 | 4 | 2 |
| mesh3d_2x2x3 | 12 | 20 | 3 | 2 | 2 | 3 | 3 | 3 | 1 |
| mesh3d_3x3x3 | 27 | 54 | 7 | 3 | 2 | 5 | 4 | 5 | 2 |
| hypercube_4 | 16 | 32 | 4 | 2 | 2 | 3 | 4 | 4 | 2 |
| hypercube_5 | 32 | 80 | 8 | 3 | 3 | 5 | 4 | 5 | 2 |
| kary_2_4 | 15 | 14 | 3 | 2 | 1 | 3 | 2 | 3 | 1 |
| kary_3_3 | 13 | 12 | 3 | 2 | 1 | 3 | 3 | 3 | 1 |
| caterpillar_6_2 | 18 | 17 | 3 | 2 | 1 | 3 | 3 | 3 | 1 |
| random_16_40 | 16 | 40 | 5 | 4 | 3 | 4 | 5 | 5 | 1 |
| random_24_60 | 24 | 60 | 7 | 5 | 3 | 6 | 5 | 6 | 1 |

- Cận mới lớn hơn cận bậc ở **15/24** đồ thị. Cận bằng đúng tối ưu ở **18/24** đồ thị (cận bậc cũ: 9/24).
- Cận mới không bao giờ vượt tối ưu (0/24 trường hợp).
- Tiết kiệm **20 trên 30** bài toán quyết định UNSAT mà `minimize` phải giải
  (tổng khoảng cách tối ưu − cận bậc là 30 bước, còn 10 sau khi dùng cận mới: đóng được 66.7%).
- Thời gian tính cận tổng cộng 0.38 s cho 24 đồ thị (lớn nhất 0.28 s).
- Thời gian của các F_k bị bỏ qua (CaDiCaL, order, từ `results.csv`) là 1.93 s trên tổng 13.0 s của cấu hình này,
  tức khoảng 15%. Khoảng hở còn lại nằm ở bước k*-1, là bước UNSAT đắt nhất, nên cận chỉ
  loại các bước rẻ. Cận chưa chặt ở mesh 2D (cận 3-4 so với tối ưu 4-6), mesh 3D (5 so với 7) và hypercube 5 (5 so với 8).

## 5. Áp dụng cho 14 file Harwell–Boeing đã nhận (`.mtx`)

Đồ thị là mẫu thưa của ma trận (mọi phần tử được lưu, kể cả giá trị 0), đối xứng hoá, bỏ đường chéo.

| file | n | m | Δ | bậc | mật độ | quả cầu | đồ thị con | mới (max) | n//2 |
|---|---|---|---|---|---|---|---|---|---|
| jgl009 | 9 | 32 | 8 | 4 | 4 | 4 | 4 | 4 | 4 |
| rgg010 | 10 | 45 | 9 | 5 | 5 | 5 | 5 | 5 | 5 |
| jgl011 | 11 | 49 | 10 | 5 | 5 | 5 | 5 | 5 | 5 |
| can___24 | 24 | 68 | 8 | 4 | 3 | 5 | 5 | 5 | 12 |
| pores_1 | 30 | 103 | 9 | 5 | 4 | 6 | 5 | 6 | 15 |
| bcspwr01 | 39 | 46 | 5 | 3 | 2 | 4 | 3 | 4 | 19 |
| bcsstk01 | 48 | 176 | 11 | 6 | 4 | 9 | 6 | 9 | 24 |
| bcspwr02 | 49 | 59 | 6 | 3 | 2 | 5 | 3 | 5 | 24 |
| curtis54 | 54 | 124 | 15 | 8 | 3 | 8 | 6 | 8 | 27 |
| will57 | 57 | 127 | 10 | 5 | 3 | 6 | 5 | 6 | 28 |
| impcol_b | 59 | 281 | 17 | 9 | 6 | 14 | 7 | 14 | 29 |
| ash85 | 85 | 219 | 9 | 5 | 3 | 8 | 5 | 8 | 42 |
| nos4 | 100 | 247 | 6 | 3 | 3 | 9 | 5 | 9 | 50 |

Với jgl009 (n=9), rgg010 (n=10) và jgl011 (n=11) cận mới bằng n//2, mà CB <= n//2 luôn đúng, nên **tối ưu được xác định
không cần SAT**: lần lượt 4, 5 và 5. Các đồ thị còn lại cần SAT để đóng khoảng hở; riêng nos4 (n=100) có khoảng hở lớn
giữa cận 9 và cận trên n//2=50, nên cần cận trên (Phase sau) để dẫn dắt.

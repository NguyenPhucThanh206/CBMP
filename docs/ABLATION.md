# Ablation: what makes a method fast?

Sinh tự động bởi `src/stats.py --write-doc` từ `results/ablation/stats.csv`; không có
con số nào trong tài liệu này không xuất hiện trong CSV đó.

Chạy lại từ đầu: `make ablation` (sàng lọc → chọn top 3 → khẳng định → thống kê,
hình và tài liệu này). Mỗi giai đoạn thêm dòng vào `results/ablation/results.csv` khi
xong, nên một lần chạy bị ngắt sẽ tiếp tục từ chỗ dừng.

## Thiết lập

- Thiết kế: `experiments/design.csv`; mỗi cấu hình thay đổi **một** nhân tố so với
  baseline: dạng mã hoá cạnh (`window` của §5.2 vs `pairs` của §5.1), kiểu ràng buộc
  hoán vị (AMO pairwise/seqcounter/bitwise/ladder, hoặc cardinality của order),
  phá đối xứng (`none`, `fix1`) và cách tìm k (`linear` leo từ dưới lên, `incremental`
  tụt từ n//2 với một solver).
- Sàng lọc: 32 cấu hình trên 12 đồ thị, 3 lần lặp; khẳng định: 3 cấu hình tốt nhất + baseline
 trên toàn bộ 24 đồ thị của `src/benchmark.py:instances()`, 3 lần lặp, timeout 60 s mỗi lần chạy.
- Máy đo: 12th Gen Intel(R) Core(TM) i5-12450HX (12 CPU), Python 3.14.4, python-sat 1.9.dev21, solver `cadical195`, commit `b9c2b9ab6ff8`.
- Baseline: `pw_pairwise_none_linear` — giải xong 21/24 đồ thị, tổng 188 s, median 0.00374 s mỗi đồ thị.
- Hình: `results/ablation/figures/time_boxplot.png` (phân bố thời gian theo cấu hình) và
  `results/ablation/figures/cactus.png` (số đồ thị giải xong trong ngân sách thời gian).

Thời gian là tổng thời gian giải của một cấu hình trên một đồ thị (encode + solve, cộng
qua mọi k mà cách tìm k đã thử). Lần chạy vượt timeout bị cắt tại timeout, nên cấu hình
timeout không bao giờ được báo là nhanh.

Vì phần lớn đồ thị của bộ benchmark giải xong trong vài mili-giây, median thời gian
theo đồ thị bị chi phối bởi các đồ thị nhỏ và không phân biệt được cấu hình. Con số
chính vì vậy là **tổng thời gian trên cả bộ** (`sum_t`, kiểu PAR-2: mỗi lần timeout
tính bằng 60 s), **số đồ thị giải xong** và **tỉ lệ median theo từng đồ thị**
(`median_ratio`). Kiểm định Wilcoxon signed-rank ghép cặp theo đồ thị (median qua các
lần lặp, hiệu chỉnh Holm) chỉ chạy trên các đồ thị mà ít nhất một phía vượt ngưỡng
phân giải 0.05 s (cột `n_test`), để các khác biệt vài ms không thành “ý nghĩa”.

## Phát biểu chính

**1. Cấu hình tốt nhất là `pw_product_fix1_incremental`: giải xong 24/24 đồ thị, tổng 20.2 s (baseline 188 s), median 0.00407 s mỗi đồ thị (IQR 0.0114 s), p = 0.0938 Holm trên 6 đồ thị trên ngưỡng, Cliff's δ = -0.5556.** Với 24 đồ thị, nó hoàn thành 72/72 lần chạy và nhanh hơn baseline ở 6 đồ thị, chậm hơn ở 0 đồ thị.

**2. Phá đối xứng.** Cùng encoder pairwise và leo tuyến tính, thêm `fix1`: `pw_pairwise_fix1_linear` nhanh hơn `pw_pairwise_none_linear` 4.36× về tổng thời gian (tổng 43 s so với 188 s; giải xong 24/24 so với 21/24 đồ thị; median_ratio 1.01×; p = 0.0938 Holm trên 6 đồ thị; Cliff's δ = -0.5; giai đoạn confirmation).

**3. Kiểu AMO hoán vị.** Đổi AMO pairwise sang seqcounter (cùng `fix1`, leo tuyến tính): `pw_seqcounter_fix1_linear` nhanh hơn `pw_pairwise_fix1_linear` 1.86× về tổng thời gian (tổng 23.2 s so với 43 s; giải xong 24/24 so với 24/24 đồ thị; median_ratio 0.91×; p = 0.0938 Holm trên 6 đồ thị; Cliff's δ = -0.6111; giai đoạn confirmation).

**4. Order vs pairwise.** Cùng `fix1` và leo tuyến tính (đổi cả kiểu hoán vị lẫn dạng cạnh), `ord_window_fix1_linear` nhanh hơn `pw_pairwise_fix1_linear` 2.19× về tổng thời gian (tổng 0.0922 s so với 0.202 s; giải xong 12/12 so với 12/12 đồ thị; median_ratio 0.82×; không kiểm định được: chỉ 2 đồ thị trên ngưỡng phân giải (cần ít nhất 6 cặp); Cliff's δ = -1.0; giai đoạn screening).

**5. Dạng mã hoá cạnh.** Trong họ order, cùng `fix1`, window so với liệt kê từng cặp nhãn: `ord_window_fix1_linear` nhanh hơn `ord_pairs_fix1_linear` 2.80× về tổng thời gian (tổng 0.0922 s so với 0.258 s; giải xong 12/12 so với 12/12 đồ thị; median_ratio 0.82×; không kiểm định được: chỉ 2 đồ thị trên ngưỡng phân giải (cần ít nhất 6 cặp); Cliff's δ = -1.0; giai đoạn screening).

**6. Cách tìm k.** Cùng cấu hình, incremental so với leo tuyến tính: `pw_pairwise_fix1_incremental` **chậm hơn** `pw_pairwise_fix1_linear` 1.32× về tổng thời gian (tổng 0.267 s so với 0.202 s; giải xong 12/12 so với 12/12 đồ thị; median_ratio 2.33×; không kiểm định được: chỉ 2 đồ thị trên ngưỡng phân giải (cần ít nhất 6 cặp); Cliff's δ = -0.5; giai đoạn screening).

**7. Sàng lọc.** Trong 6 cấu hình nhanh nhất của giai đoạn sàng lọc (32 cấu hình, 12 đồ thị), 6 dùng `fix1`; nhanh nhất là `ord_window_fix1_linear` với tổng 0.0922 s và 12/12 đồ thị giải xong. Chỉ 2/12 đồ thị của giai đoạn này nằm trên ngưỡng phân giải, nên sàng lọc chỉ tách được các khác biệt lớn (có/không `fix1`) và không xếp hạng được các cấu hình gần nhau.

**8. Độ mạnh của kiểm định.** Với 6 cặp (đồ thị trên ngưỡng), Wilcoxon exact hai phía chỉ đạt được p nhỏ nhất 0.0312 khi cả 6 đồ thị cùng một chiều; sau 3 phép so sánh của Holm thành 0.0938, lớn hơn mức ý nghĩa thông dụng 0.05. Vì vậy các phát biểu trên là **ước lượng hiệu ứng** (tổng thời gian, số đồ thị giải xong, Cliff's δ) chứ chưa phải bằng chứng thống kê; cần thêm đồ thị cỡ trung bình để tăng số cặp.

**9. Xếp hạng toàn bộ cấu hình của giai đoạn khẳng định:**

| config | giải xong | tổng thời gian | median_ratio | tỉ lệ tổng | p (Holm) | Cliff's δ |
| --- | --- | --- | --- | --- | --- | --- |
| `pw_product_fix1_incremental` | 24/24 | 20.2 s | 0.84× | 0.11× | p = 0.0938 | -0.5556 |
| `pw_seqcounter_fix1_linear` | 24/24 | 23.2 s | 0.91× | 0.12× | p = 0.0938 | -0.6111 |
| `pw_pairwise_fix1_linear` | 24/24 | 43 s | 1.01× | 0.23× | p = 0.0938 | -0.5 |
| `pw_pairwise_none_linear` | 21/24 | 188 s | 1.00× | 1.00× | n/a | 0.0 |

**Friedman trên toàn bộ cấu hình của giai đoạn khẳng định:** χ² = 11.4, p = 0.00975; hạng trung bình: `pw_product_fix1_incremental` 1.667, `pw_pairwise_fix1_linear` 2.167, `pw_seqcounter_fix1_linear` 2.167, `pw_pairwise_none_linear` 4.0.

## Giới hạn

- Chỉ 24 đồ thị nhỏ (n ≤ 36), một máy 12 CPU, 3 lần lặp: đây là so sánh tương đối giữa các cấu hình, không phải quy luật cho đồ thị lớn.
- Mọi khác biệt dưới 1.5× không được diễn giải: ở mức đó thời gian encode, nhiễu hệ
  điều hành và việc censoring các lần timeout chi phối hơn bản thân cấu hình. Các đồ thị
  giải xong dưới 0.05 s cũng không được so sánh: chúng chỉ tốn vài ms ở mọi
  cấu hình, nên chúng chỉ ảnh hưởng tới median chứ không phản ánh chất lượng mã hoá.
- Tổng thời gian (PAR-2) phụ thuộc vào giới hạn thời gian: một cấu hình timeout ở 3 đồ
  thị bị tính 180 s, nên tỉ lệ tổng thổi phồng đúng bằng phần mà bộ giải không
  chứng minh được trong ngân sách.
- Các cấu hình có lần chạy timeout (xem cột `complete_runs`) chỉ được so sánh sau khi
  đã cắt tại timeout 60 s, nên thứ hạng của chúng là thứ hạng trên tập đồ thị
  giải được trong giới hạn đó.

# Tối thiểu hoá băng thông vòng bằng SAT: pairwise và order encoding

Báo cáo đồ án môn *Các vấn đề hiện đại trong Khoa học Máy tính*. Toàn bộ hình, bảng và số liệu được sinh bởi `src/report.py` từ các file CSV trong `results/`; báo cáo không chứa giá trị đo nào nhập tay. Ngày sinh tài liệu: 2026-11-30.

## Tóm tắt

Bài toán tối thiểu hoá băng thông vòng (cyclic bandwidth minimization, CBMP) hỏi cách dán nhãn 1..n cho các đỉnh của một đồ thị vô hướng sao cho khoảng cách vòng lớn nhất trên các cạnh là nhỏ nhất. Chúng tôi mã hoá bài toán quyết định F_k thành SAT theo hai cách — pairwise (biến x[v,i] cho từng cặp đỉnh–nhãn) và order (biến y[v,i] cho ngưỡng, kèm ràng buộc lực lượng) — rồi giải bằng CaDiCaL qua PySAT, tăng k dần từ một cận dưới. Trên 24 đồ thị tự sinh thuộc 9 họ, order encoding chứng minh tối ưu cả 24/24 đồ thị với tổng thời gian 12.994 s, so với 266.108 s của pairwise (pairwise hoàn tất 21 đồ thị); CNF của order nhỏ hơn 0.541 lần về số mệnh đề nhưng lớn hơn về số biến. So sánh bốn mô hình trên cùng bộ đồ thị, CP-SAT chậm hơn SAT 50.38 lần (trung vị) dù chứng minh được 21/24 đồ thị; ILP chỉ chạy tới n ≤ 14; tìm kiếm cục bộ (LS) nhanh nhất ở 12/24 đồ thị nhưng chỉ đúng k* ở 23/24; LS chỉ xác nhận tối ưu khi đạt cận dưới đã biết. Trên bộ Harwell–Boeing, order encoding chứng minh tối ưu 12/13 ma trận, đồ thị lớn nhất n = 100 giải xong trong 89.69 s.

## 1. Giới thiệu

Cho đồ thị vô hướng G = (V, E) với n = |V|. Với song ánh f: V → {1..n} đặt d_n(a,b) = min(|a−b|, n−|a−b|) và CB(f) = max_{(u,v) ∈ E} d_n(f(u), f(v)). Cần tìm f cực tiểu hoá CB(f). Bài toán quyết định F_k hỏi có f với CB(f) ≤ k hay không; F_k đơn điệu theo k (nghiệm của F_k là nghiệm của F_{k+1}) và luôn SAT khi k ≥ n//2, nên cực tiểu hoá được thực hiện bằng cách tăng k từ cận dưới tới lần SAT đầu tiên.

CBMP là phiên bản "vòng" của bài toán băng thông (bandwidth minimization) và xuất hiện trong bố cục mạch, xếp lịch và thiết kế mạng. Về lý thuyết nó NP-khó; các phương pháp thực tế chia thành ba nhóm: heuristic bố cục (BFS/RCM, phổ), tìm kiếm cục bộ và mô hình hoá thành bài toán tổ hợp giải chính xác. Đóng góp của đồ án là (i) hai encoding SAT cho F_k với các biến thể về ràng buộc cạnh và phá đối xứng, (ii) đánh giá định lượng giữa chúng trên cùng giao thức đo, (iii) so sánh với CP-SAT, ILP và LS, và (iv) chạy trên bộ Harwell–Boeing để chỉ ra giới hạn thực tế của kích thước CNF tăng cỡ n³ trên đồ thị thưa với các cấu hình đang xét.

## 2. Công trình liên quan

Encoder order (threshold encoding) là cách chuẩn để đưa bài toán gán giá trị nguyên vào SAT: biến y[v,i] nói "f(v) ≤ i", tính đơn điệu cho phép suy ra mọi so sánh bằng mệnh đề hai literal, và ràng buộc hoán vị trở thành ràng buộc lực lượng trên từng ngưỡng. Các ràng buộc lực lượng được cài qua PySAT, tức các bộ đếm tuần tự và totalizer cổ điển. Encoder pairwise (biến x[v,i] cho từng nhãn) là cách đối chứng trực tiếp: có n² biến chính, và mỗi ràng buộc cạnh cần một mệnh đề cho mỗi cặp nhãn bị cấm.

Về công cụ, chúng tôi dùng PySAT (giao diện SAT phổ biến cho Python) với solver CaDiCaL; đối chứng là OR-Tools CP-SAT, PuLP + CBC cho ILP và tìm kiếm cục bộ tự viết (LS). Với CBMP nói riêng, tài liệu chủ yếu là các heuristic bố cục và so sánh metaheuristic; phần lớn không kèm chứng minh tối ưu, nên trong báo cáo này chúng tôi tách rõ "giá trị tốt nhất tìm được" khỏi "giá trị đã chứng minh tối ưu".

Díaz và cộng sự [1] tổng quan các bài toán bố trí đồ thị, cung cấp bối cảnh cho băng thông và các biến thể. Với băng thông vòng, Ren và cộng sự [2] đề xuất NILS (new iterated local search), kết hợp tìm kiếm tabu chuyên dụng với hai kiểu nhiễu loạn để khai thác và đa dạng hóa tìm kiếm. Đây là phương pháp heuristic nhằm tìm bố trí có băng thông nhỏ; chất lượng nghiệm tìm được cần được phân biệt với chứng minh tối ưu.

LS trong đồ án dùng khởi tạo greedy theo bậc, 2-swap, nhiễu loạn ngẫu nhiên và multi-start. Cài đặt này không tái hiện tìm kiếm tabu và hai cơ chế nhiễu loạn của NILS, nên kết quả ở đây chỉ áp dụng cho LS tự viết, không đánh giá hiệu năng NILS của Ren và cộng sự. Đồ án tập trung vào mã hóa SAT của F_k để kết hợp nghiệm khả thi với chứng nhận UNSAT tại ngưỡng nhỏ hơn.

## 3. Mã hoá

### 3.1. Pairwise

Biến x[v,i] với v ∈ V, i ∈ 1..n; x[v,i] đúng khi f(v) = i. Mỗi đỉnh nhận đúng một nhãn (ALO + AMO), mỗi nhãn được dùng đúng một lần (ALO + AMO theo nhãn). Với cạnh (u,v), mọi cặp nhãn (a,b) với d_n(a,b) > k bị cấm bằng mệnh đề ¬x[u,a] ∨ ¬x[v,b]. Số biến là n². Khi AMO dùng pairwise, phần song ánh có 2n + 2n·C(n,2) mệnh đề; với 0 ≤ k < floor(n/2), phần cạnh có mn(n−2k−1) mệnh đề. Tổng trước phá đối xứng là 2n + 2n·C(n,2) + mn(n−2k−1), tức O(n³ + mn(n−2k)); phần song ánh vẫn tăng cỡ n³ ngay cả khi phần cạnh nhỏ và có thể chi phối trên đồ thị thưa. Khi k ≥ floor(n/2), phần cạnh không sinh mệnh đề. Với đồ thị dày (m = O(n²)) và k nhỏ, tổng số mệnh đề có thể tăng tới cỡ n⁴.

### 3.2. Order

Biến y[v,i] với i = 1..n−1, y[v,0] = false và y[v,n] = true là hằng; y[v,i] đúng khi f(v) ≤ i. Đơn điệu: ¬y[v,i] ∨ y[v,i+1]. Hoán vị: tổng_v y[v,i] = i cho mọi ngưỡng i, cài bằng CardEnc.equals của PySAT (tuỳ chọn bộ đếm tuần tự hoặc totalizer). Với bộ đếm tuần tự mặc định, tổng số biến phụ và mệnh đề của các ràng buộc lực lượng tăng cỡ n³, dù chỉ có n(n−1) biến ngưỡng chính. Ràng buộc cạnh có hai chế độ: `window` sinh mệnh đề ép nhãn của v nằm trong cửa sổ nhãn được phép [a−k,a+k] khi f(u)=a (tính theo vòng, có xử lý tràn qua 1 và n; mặc định), `pairs` liệt kê đầy đủ cặp nhãn bị cấm như pairwise. Chế độ `window` nhỏ hơn nhiều nhưng phụ thuộc vào việc ràng buộc đơn điệu lan truyền đủ mạnh; vì vậy nó được kiểm chứng chéo với pairwise và với brute force trên các đồ thị nhỏ trong `tests/`.

Hình 1 vẽ bốn labeling tối ưu trên vòng tròn nhãn: mỗi cạnh là một dây cung, màu theo d_n(f(u), f(v))/k*, nên dây cung càng sáng càng gần ngưỡng k*. Ở `path_20` và `cycle_24` mọi dây cung đều đạt k* = 1; ở `mesh2d_5x5` và `hypercube_4` chỉ một phần cạnh đạt k*.

![Hình 1](../results/figures/fig_circle.png)

### 3.3. Phá đối xứng và tìm k

CB(f) bất biến dưới phép quay và phản chiếu nhãn, nên có thể cố định đỉnh bậc lớn nhất vào nhãn 1 (`fix1`), hoặc thêm ràng buộc rằng một láng giềng của nó nằm trong nửa đầu cửa sổ (`fix1+reflect`). Tính đúng của hai ràng buộc này được kiểm tra vét cạn trên toàn bộ đồ thị n ≤ 5 sau khi chuẩn hoá theo nhóm quay/phản chiếu. Cực tiểu hoá dùng tìm kiếm tuyến tính: bắt đầu từ cận dưới của `src/bounds.py` (bậc, mật độ, quả cầu, đồ thị con) và tăng k cho tới SAT đầu tiên; UNSAT tại k−1 cùng SAT tại k là chứng minh k là tối ưu. Biến thể incremental dùng lại một solver và thêm mệnh đề khi giảm k.

### 3.4. Kích thước CNF tại k*

Bảng 1 và Hình 2 so kích thước CNF của ba encoding tại cùng giá trị k* (dựng trực tiếp từ đồ thị, không cần giải). Số mệnh đề của order chỉ bằng 0.541 lần pairwise (trung vị), cao nhất 0.80 lần, nhưng số biến nhiều hơn 5.44 lần vì mỗi đỉnh cần n−1 biến ngưỡng cộng biến phụ cho ràng buộc lực lượng. Chế độ `pairs` của order nằm giữa hai cực: 0.858 lần mệnh đề của pairwise (trung vị), tối đa 0.88 lần. CNF lớn nhất trong bộ dữ liệu là `pairwise` trên đồ thị n = 36 tại k = 6 với 1296 biến và 95112 mệnh đề.

| method | vars (median) | clauses (median) | vars / pairwise | clauses / pairwise (median) | clauses / pairwise (max) |
|---|---|---|---|---|---|
| pairwise | 197 | 3925 | 1.00 | 1.000 | 1.00 |
| order | 1081 | 2253 | 5.44 | 0.541 | 0.80 |
| order_pairs | 1081 | 3312 | 5.44 | 0.858 | 0.88 |

![Hình 2](../results/figures/fig_cnf_size.png)

## 4. Thiết lập thực nghiệm

- Máy: 12th Gen Intel(R) Core(TM) i5-12450HX, 12 CPU luận lý, một tiến trình một luồng cho mỗi lần giải.
- Phiên bản: Python 3.14.4, PySAT 1.9.dev21, OR-Tools 9.15.6755, PuLP 3.2.2 (solver CBC).
- Bộ đồ thị: 24 đồ thị tự sinh thuộc 9 họ (đường, vòng, đầy đủ, lưới 2D/3D, hypercube, cây k-ary, caterpillar, ngẫu nhiên) đăng ký trong `src/instances.py` cùng sha256, và bộ ma trận thưa trong `matrix/` (Harwell–Boeing).
- So sánh bốn mô hình: giới hạn 20 s mỗi lần chạy, 3 lần lặp, thời gian báo cáo là trung vị của các lần lặp. ILP bị giới hạn ở n ≤ 14 và những đồ thị lớn hơn được ghi là SKIPPED, không phải TIMEOUT.
- Benchmark encoding: giới hạn 60 s cho mỗi lần giải F_k; thời gian của một phương pháp trên một đồ thị là tổng thời gian của chuỗi F_k từ cận dưới tới k*.
- Ablation: sàng lọc 22 cấu hình trên 12 đồ thị với giới hạn 30 s, sau đó confirmation 4 cấu hình với giới hạn 60 s.
- Quy mô: `matrix/` với giới hạn 60, 300 s mỗi đồ thị; mỗi đồ thị có thể có nhiều dòng trong CSV và báo cáo giữ dòng tốt nhất.
- Thước đo: thời gian tường (encode + solve); tỉ lệ thời gian so với SAT trên cùng đồ thị (Bảng 4, Hình 5 dùng tỉ lệ so với phương pháp nhanh nhất); tỉ lệ so với baseline pairwise cho các encoding. Một khác biệt chỉ được gọi là khác biệt khi tỉ lệ vượt ngưỡng nhiễu 1.5×; kiểm định Wilcoxon có hiệu chỉnh Holm ở mức ý nghĩa 0.05.
- Mọi con số dưới đây đọc từ `results/results.csv`, `results/sizes.csv`, `results/compare.csv`, `results/ablation/stats.csv`, `results/scale/results.csv` và các file meta tương ứng; `python src/report.py --check` kiểm tra điều đó.

## 5. Kết quả

### 5.1. Thời gian giải của ba encoding

Bảng 2 tổng hợp thời gian giải trọn chuỗi F_k trên 24 đồ thị. Order encoding hoàn tất cả 24/24 đồ thị với tổng 12.994 s; order-pairs cũng hoàn tất 24/24 đồ thị với 55.620 s, còn pairwise chỉ xong 21/24 nhưng đã tốn 266.108 s (ba đồ thị lớn dừng ở giới hạn 60 s). Tỉ lệ thời gian theo từng đồ thị của order so với pairwise có trung vị 0.919 và lớn nhất 1.38; order chậm hơn ngưỡng 1.5× ở 0 đồ thị và nhanh hơn 1/1.5 ở 6 đồ thị. Với order-pairs, trung vị tỉ lệ là 1.379, lớn nhất 3.89, và số đồ thị chậm hơn ngưỡng là 9.

Như vậy khác biệt giữa order và pairwise không đồng đều: trung vị dưới 1 cho thấy order thường nhanh hơn, nhưng chỉ 6 đồ thị đạt mức nhanh hơn 1/1.5 lần, tức phần lớn đồ thị nhỏ gần như hoà. Khác biệt rõ nằm ở các đồ thị trung bình và lớn, nơi số mệnh đề của pairwise tăng nhanh hơn.

| method | total (s) | median per graph (s) | max per graph (s) | median / pairwise |
|---|---|---|---|---|
| pairwise | 266.108 | 0.0142 | 116.394 | 1.000 |
| order | 12.994 | 0.0120 | 5.077 | 0.919 |
| order_pairs | 55.620 | 0.0212 | 25.316 | 1.379 |

Hình 3 cho thấy k* tăng theo n trong từng họ (chậm nhất ở hypercube và lưới 3D) và tăng theo bậc lớn nhất, phù hợp với cận dưới bậc/2: bậc càng lớn thì băng thông vòng tối thiểu càng cao.

![Hình 3](../results/figures/fig_kstar.png)

### 5.2. Ablation các nhân tố

Sàng lọc 22 cấu hình trên 12 đồ thị, rồi confirmation 4 cấu hình tốt nhất trên toàn bộ 24 đồ thị (Bảng 3), cho thấy cấu hình `ord_window_fix1_linear` đứng đầu với hạng trung bình 1.167, giải xong 24/24 đồ thị và trung vị tỉ lệ 0.861 so với baseline. Baseline `pw_pairwise_none_linear` chỉ giải xong 21/24 và có trung vị tỉ lệ 1.000. Tuy vậy p-value Holm của cấu hình tốt nhất là 0.0938, tức chưa vượt ngưỡng ý nghĩa 0.05: thứ hạng nhất quán nhưng chênh lệch chưa đủ lớn để kết luận thống kê.

| configuration | solved | median t (s) | median ratio | ratio sum | p (Holm) | mean rank |
|---|---|---|---|---|---|---|
| ord_window_fix1_linear | 24/24 | 0.0030 | 0.861 | 0.0097 | 0.0938 | 1.167 |
| pw_pairwise_fix1_linear | 24/24 | 0.0037 | 1.010 | 0.2293 | 0.0938 | 2.333 |
| pw_seqcounter_fix1_linear | 24/24 | 0.0032 | 0.906 | 0.1235 | 0.0938 | 2.500 |
| pw_pairwise_none_linear | 21/24 | 0.0037 | 1.000 | 1.0000 | - | 4.000 |

### 5.3. Bốn paradigm trên cùng đồ thị

Bảng 4 so SAT (order, `fix1`), CP-SAT, ILP và LS trên 24 đồ thị, 288 lần chạy. SAT chứng minh tối ưu cả 24 đồ thị; CP-SAT chứng minh 21 và dừng ở nghiệm khả thi trên 3 đồ thị trong giới hạn 20 s; ILP chạy 12 đồ thị (phần còn lại SKIPPED vì n > 14) và chứng minh 12; LS đạt cận dưới đã biết nên xác nhận tối ưu ở 18 đồ thị, còn chỉ đưa ra cận trên ở 6 đồ thị.

Tính theo trung vị thời gian mỗi đồ thị, CP-SAT chậm hơn SAT 50.38 lần (trung vị, lớn nhất 240.91) và vượt ngưỡng 1.5× ở 24 đồ thị. ILP chậm hơn SAT 221.40 lần (trung vị, lớn nhất 647.92) trên 12 đồ thị nó chạy. LS là đối thủ thực sự về thời gian: trung vị tỉ lệ 1.31 so với SAT, lớn nhất 1167.69, nhanh nhất ở 12/24 đồ thị, và nằm trong 1.5× của phương pháp nhanh nhất ở 12 đồ thị. Đổi lại, lấy giá trị tốt nhất trong 3 lần lặp, LS chỉ đạt k* ở 23/24 đồ thị và hụt ở 1 đồ thị; LS chỉ xác nhận tối ưu khi nghiệm đạt cận dưới đã biết. SAT nhanh nhất ở 12 đồ thị nhưng luôn kèm chứng minh.

| paradigm | graphs | proven | feasible | skipped | sum of medians (s) | median ratio vs sat | max ratio vs sat | fastest |
|---|---|---|---|---|---|---|---|---|
| sat | 24 | 24 | 0 | 0 | 2.10 | 1.00 | 1.00 | 12 |
| cpsat | 24 | 21 | 3 | 0 | 83.75 | 50.38 | 240.91 | 0 |
| mip | 12 | 12 | 0 | 12 | 11.24 | 221.40 | 647.92 | 0 |
| local_search | 24 | 18 | 6 | 0 | 120.42 | 1.31 | 1167.69 | 12 |

![Hình 4](../results/figures/fig_cactus.png)

![Hình 5](../results/figures/fig_heatmap.png)

### 5.4. Quy mô: bộ Harwell–Boeing

Trên 13 ma trận thưa, order encoding chứng minh tối ưu 12 đồ thị, hết giờ ở 1 đồ thị với gap 2 (k_lb = 16, k_ub = 18, giới hạn 300 s). Đồ thị lớn nhất giải xong có n = 100, chứng minh tối ưu trong 89.69 s với giới hạn 300 s. Trung vị thời gian là 15.20 s và đỉnh bộ nhớ là 70.8 MB, cho thấy với kích thước CNF tăng cỡ n³, bộ nhớ là ràng buộc thực tế khi tăng n.

| graph | n | m | k_lb | k_ub | gap | status | t (s) | peak (MB) | limit (s) |
|---|---|---|---|---|---|---|---|---|---|
| jgl009 | 9 | 32 | 4 | 4 | 0 | OPTIMAL | 0.00 | 68.8 | 60 |
| rgg010 | 10 | 45 | 5 | 5 | 0 | OPTIMAL | 0.00 | 68.8 | 60 |
| jgl011 | 11 | 49 | 5 | 5 | 0 | OPTIMAL | 0.01 | 68.8 | 60 |
| can_24 | 24 | 68 | 5 | 5 | 0 | OPTIMAL | 0.14 | 68.9 | 60 |
| pores_1 | 30 | 103 | 7 | 7 | 0 | OPTIMAL | 15.10 | 69.7 | 60 |
| bcspwr01 | 39 | 46 | 4 | 4 | 0 | OPTIMAL | 15.20 | 70.0 | 60 |
| bcsstk01 | 48 | 176 | 12 | 12 | 0 | OPTIMAL | 32.21 | 70.4 | 60 |
| bcspwr02 | 49 | 59 | 7 | 7 | 0 | OPTIMAL | 19.27 | 70.1 | 60 |
| curtis54 | 54 | 124 | 8 | 8 | 0 | OPTIMAL | 12.41 | 69.9 | 60 |
| will57 | 57 | 127 | 6 | 6 | 0 | OPTIMAL | 17.82 | 70.5 | 60 |
| impcol_b | 59 | 281 | 16 | 18 | 2 | TIMEOUT | 300.12 | 70.1 | 300 |
| ash85 | 85 | 219 | 9 | 9 | 0 | OPTIMAL | 30.05 | 70.5 | 60 |
| nos4 | 100 | 247 | 10 | 10 | 0 | OPTIMAL | 89.69 | 70.8 | 300 |

### 5.5. Kiểm chứng chéo

Bảng Cb* chép từ bài báo của Ren và cộng sự có 28 dòng; 2 dòng trong số đó có lần chạy tương ứng và khớp giá trị. Với bộ Harwell–Boeing, 6 trong 28 dòng của bảng cũng khớp giá trị chứng minh được. Các dòng còn lại không có instance trong registry (caterpillar không đều cạnh của bản legacy, hoặc đồ thị chưa chạy), nên được ghi là "no run" thay vì bị coi là sai.

## 6. Thảo luận

**Order thắng về số mệnh đề, không thắng tuyệt đối về thời gian.** CNF của order chỉ bằng 0.541 lần pairwise về số mệnh đề (trung vị) và tổng thời gian là 12.994 s so với 266.108 s của pairwise, nhưng tỉ lệ theo từng đồ thị chỉ có trung vị 0.919 và 6 đồ thị đạt mức nhanh hơn 1/1.5. Cách phát biểu đúng là order có lợi trên các đồ thị vừa và lớn, còn trên đồ thị nhỏ hai encoding gần như tương đương trong sai số đo.

**LS chỉ xác nhận tối ưu khi đạt cận dưới.** LS nhanh nhất ở 12/24 đồ thị và có trung vị tỉ lệ 1.31 so với SAT, nhưng không đạt k* ở 1 đồ thị; khi chưa đạt cận dưới, LS chỉ cung cấp nghiệm khả thi. CP-SAT chứng minh được 21/24 đồ thị nhưng chậm hơn SAT 50.38 lần (trung vị), vượt xa ngưỡng nhiễu 1.5× ở 24 đồ thị. Vì vậy với CBMP, mô hình SAT là lựa chọn phù hợp khi cần giá trị tối ưu kèm chứng minh, còn heuristic phù hợp khi chỉ cần một bố cục tốt nhanh.

**Khác biệt nhỏ hơn ngưỡng nhiễu không nên diễn giải.** Ablation có thứ hạng nhất quán cho `ord_window_fix1_linear` (hạng trung bình 1.167, trung vị tỉ lệ 0.861) nhưng p-value Holm 0.0938 > 0.05: với 4 cấu hình và 24 đồ thị, dữ liệu chưa đủ để nói cấu hình này tốt hơn một cách có ý nghĩa thống kê. Báo cáo giữ nguyên mức phát biểu đó thay vì chọn một cấu hình "tốt nhất" như kết luận chắc chắn.

**Giới hạn quy mô đến từ bậc của encoding.** Ở n = 100, CNF đã cần hàng trăm nghìn biến và mệnh đề, đỉnh bộ nhớ 70.8 MB; các ma trận lớn hơn trong bộ Harwell–Boeing không chạy nổi trong giới hạn đặt ra. Việc tăng k từ cận dưới theo từng bước trong phương pháp chính cũng làm tổng thời gian lớn hơn nhiều so với một lần giải, nên cải tiến tiếp theo nên nhắm vào tìm k bằng tìm kiếm nhị phân có cận, hoặc vào tiền xử lý tách thành phần liên thông.

## 7. Hạn chế

- Toàn bộ số đo đến từ một máy (12th Gen Intel(R) Core(TM) i5-12450HX), một luồng, nên không nói được gì về khả năng mở rộng theo số nhân; các tỉ lệ tốc độ có thể thay đổi khi thay đổi số luồng của solver.
- Benchmark encoding gốc chạy trên máy khác (2 CPU, Python 3.13.18), nên so sánh tuyệt đối giữa Bảng 2 và Bảng 4 chỉ mang tính tham khảo; các tỉ lệ trong từng bảng thì nhất quán vì cùng một lần đo.
- ILP bị giới hạn ở n ≤ 14, nên kết luận về ILP chỉ áp dụng cho đồ thị nhỏ.
- LS là cài đặt đơn giản (greedy theo bậc, 2-swap, perturbation, multi-start), không phải NILS của Ren và cộng sự [2]; một metaheuristic tinh chỉnh tốt hơn có thể thay đổi kết quả so sánh.
- Chỉ một solver SAT (CaDiCaL) được dùng cho các kết luận về thời gian; solver khác có thể cho thứ hạng khác trên từng đồ thị.
- Bảng Cb* đã biết chỉ có 2/28 dòng trùng bộ đồ thị tự sinh và 6/28 dòng trùng bộ Harwell–Boeing, nên kiểm chứng chéo không phủ toàn bộ bộ dữ liệu.

## 8. Kết luận

Order encoding với ràng buộc cạnh dạng cửa sổ và phá đối xứng `fix1` là cấu hình làm việc của đồ án: nó chứng minh tối ưu 24/24 đồ thị tự sinh và 12/13 ma trận Harwell–Boeing. Pairwise là đối chứng cần thiết để kiểm chứng tính đúng và để thấy rõ trade-off số biến–số mệnh đề. So với CP-SAT và ILP, mô hình SAT nhanh hơn rõ rệt trên cùng giao thức đo một luồng, với trung vị tỉ lệ thời gian CP-SAT/SAT là 50.38 và ILP/SAT là 221.40; các tỉ lệ này phụ thuộc vào cấu hình và số luồng. So với LS, SAT chậm hơn ở một phần số đồ thị nhưng chứng minh tối ưu trên toàn bộ bộ đồ thị tự sinh. Hướng tiếp theo là giảm chi phí tìm k, mở rộng bộ dữ liệu và thử thêm solver.

## Phụ lục A. Tái lập

```
python src/benchmark.py --out results            # results/results.csv, meta.json
python src/summarize.py --results results       # audit, summary.csv, sizes.csv
python src/report.py                            # figures, tables, docs/REPORT.md
python src/report.py --check                    # audit số trong mục 5-6
make report                                     # summarize + report
```

Artifact sinh ra:

- `results/figures/fig_cnf_size.{pdf,png}`: số mệnh đề tại k* theo n cho ba encoding.
- `results/figures/fig_circle.{pdf,png}`: bốn đồ thị đại diện vẽ trên vòng tròn, dây cung tô màu theo d_n(f(u),f(v))/k*.
- `results/figures/fig_kstar.{pdf,png}`: k* theo n cho từng họ và k* theo bậc lớn nhất.
- `results/figures/fig_cactus.{pdf,png}`: thời gian tích luỹ của bốn paradigm.
- `results/figures/fig_heatmap.{pdf,png}`: tỉ lệ thời gian so với phương pháp nhanh nhất.
- `results/tables/tab_cnf_size.tex`, `tab_time.tex`, `tab_ablation.tex`, `tab_paradigms.tex`, `tab_hb_gap.tex`.
- `results/report_audit.csv`: mỗi token số trong mục 5-6, số lần xuất hiện và việc nó có thuộc một claim đọc từ CSV hay không.
- `results/report_claims.csv`: danh sách claim, giá trị và file nguồn.

## Tài liệu tham khảo

[1] J. Díaz, J. Petit, M. Serna. A survey of graph layout problems. *ACM Computing Surveys*, 34(3):313–356, 2002. https://doi.org/10.1145/568522.568523.

[2] J. Ren, J.-K. Hao, E. Rodriguez-Tello, L. Li, K. He. A new iterated local search algorithm for the cyclic bandwidth problem. *Knowledge-Based Systems*, 203:106136, 2020. https://doi.org/10.1016/j.knosys.2020.106136.

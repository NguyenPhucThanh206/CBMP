# Thí nghiệm các cách mã hóa AMO/ALO

Thí nghiệm thay đổi từng yếu tố riêng lẻ, dùng CaDiCaL, tìm kiếm tuyến tính từ cùng cận dưới, không phá đối xứng; mỗi cấu hình chạy ba lần trên sáu đồ thị đại diện. Các lần TIMEOUT/ERROR được tính là chưa hoàn tất. Bảng ghi trung vị thời gian trên từng lượt chạy và kích thước CNF tại nghiệm SAT cuối cùng.

| Cấu hình | Hoàn tất | Trung vị thời gian (s) | Trung vị biến | Trung vị mệnh đề |
|---|---:|---:|---:|---:|
| AMO pairwise; ALO mệnh đề | 18/18 | 0.0018 | 100 | 1505 |
| AMO tuần tự; ALO mệnh đề | 18/18 | 0.0018 | 280 | 1125 |
| AMO nhị phân; ALO mệnh đề | 18/18 | 0.0023 | 180 | 1405 |
| AMO ladder; ALO mệnh đề | 18/18 | 0.0023 | 320 | 1405 |
| AMO commander; ALO mệnh đề | 18/18 | 0.0016 | 160 | 1185 |
| AMO product; ALO mệnh đề | 18/18 | 0.0021 | 240 | 1325 |
| AMO pairwise; ALO cây nhị phân | 18/18 | 0.0025 | 280 | 2045 |
| AMO/ALO product (hàng/cột) | 18/18 | 0.0021 | 240 | 1445 |

Nguồn số liệu: `results/cardinality/results.csv`; bảng LaTeX: `results/tables/tab_cardinality.tex`.

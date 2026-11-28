# Slide thuyết trình CBMP

`CBMP_Thuyet_trinh.pptx` — 25 slide, 7 phần (đặt vấn đề → cơ sở lý thuyết → phương pháp SAT →
mô hình đối chứng → thiết lập thực nghiệm → kết quả → kết luận). Mỗi slide có speaker notes ghi
nguồn (`Nguồn: ...`) và nhắc giới hạn diễn giải.

## Nguồn số liệu

Deck **không chạy lại benchmark nào**; mọi con số đọc từ CSV đã lưu trong repo:

| Đợt | Máy / Python | Nguồn | Bảng |
| --- | --- | --- | --- |
| A | Linux, Python 3.13 | `results/` | `results.csv`, `sizes.csv`, `ablation/stats.csv` |
| B | Windows, Python 3.11 | `results_ablation/`, `results_cp_syn/` | `results.csv` |
| C | Windows, Python 3.11 | `results_hb/`, `results_cp_hb/` | `results.csv` |
| D | kiểm tra bổ sung | `results/incremental_summary.csv` | 3 lần chạy / cấu hình |

Metadata từng đợt nằm trong `meta.json` của thư mục tương ứng (thời điểm, phiên bản Python,
platform, số CPU, time limit, `argv`).

## evidence_summary.json

Deck viện dẫn `evidence_summary.json` (speaker notes slide 17 và 25). File này được sinh lại
từ CSV, không gõ tay:

```
python3 presentation/make_evidence.py           # tính lại, ghi evidence_summary.json
python3 presentation/make_evidence.py --check   # chỉ đối chiếu, exit 1 nếu lệch
```

Script đọc 8 file CSV + 5 `meta.json`, tính lại 40 mục bằng chứng theo đúng bộ lọc ghi trong
trường `derivation`, và so với giá trị slide đang ghi. Hiện tại **30 mục kiểm chứng được đều
khớp, 0 lệch**; 10 mục còn lại là số phụ (median, tổng thời gian, metadata) không có trên slide
nên chỉ ghi nhận.

Chạy `--check` sau mỗi lần cập nhật `results/` để chắc slide không lệch số.

## Còn thiếu trước khi nộp

1. **Slide 1: MSV của Đặng Công Anh đang là "chưa bổ sung"** — không có trong repo, cần điền tay
   trong `.pptx`.
2. **Slide 16 chưa nêu tên 4 instance minh họa** dù notes ghi "chọn bốn instance để minh họa";
   nên ghi tên vào notes để người nghe đối chiếu được với `sizes.csv`.
3. **Speaker notes slide 1 và 2 để trống sau chữ "Nguồn:"** — các slide còn lại đều có.
4. **Kissat chưa có số đo** (slide 11 và 25 đã nói rõ) — đây là giới hạn, không phải lỗi.
5. **Đợt B và C thiếu tên CPU trong metadata** (chỉ có số CPU luận lý) — deck đã ghi chú, giữ
   nguyên khi báo cáo.

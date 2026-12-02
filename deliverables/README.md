# Bộ tài liệu & báo cáo bàn giao M49 AnnotaBench

Thư mục này tập hợp các tài liệu bàn giao chính thức và báo cáo tổng hợp đã qua kiểm tra làm sạch dữ liệu riêng tư/bí mật của dự án **M49 — Human vs AI Annotation Benchmark Portal**.

## 1. Tài liệu & Slide trình bày

- [`M49_Presentation.pptx`](./M49_Presentation.pptx): Bài thuyết trình 17 slide (16:9), kèm speaker notes tiếng Việt và số liệu kiểm chứng tính đến ngày 01/12/2026.
- [`M49_Tai_Lieu_Ki_Thuat.docx`](./M49_Tai_Lieu_Ki_Thuat.docx): Tài liệu tổng hợp kiến trúc, thiết kế thí nghiệm, giao thức đánh giá và hướng dẫn kỹ thuật dự án.
- [`M49_Huong_Dan_Pilot_Den_Khoa_Final_StepByStep.docx`](./M49_Huong_Dan_Pilot_Den_Khoa_Final_StepByStep.docx): Hướng dẫn vận hành từng bước từ Pilot đến khóa Final cho chủ nhiệm (A5) và annotator (A1–A4).

## 2. Báo cáo tổng hợp (độc lập mã nguồn)

- [`reports/SUMMARY_A1_A4_Phan_Cong.md`](./reports/SUMMARY_A1_A4_Phan_Cong.md): Bảng phân công chéo cân bằng A1–A4 (12 Pilot + 48 Final) và kết quả 870/870 kiểm tra tự động cho 4 bộ kit mù.
- [`reports/CROSS_SCENARIO_SUMMARY.md`](./reports/CROSS_SCENARIO_SUMMARY.md): Báo cáo đánh giá **AI-only** YOLO11n CPU trên 7 tình huống BDD100K đa dạng (462 ảnh, không trùng 60 ảnh M49).
- [`reports/cross_scenario_summary.json`](./reports/cross_scenario_summary.json): Số liệu JSON chi tiết của 7 tình huống BDD100K và kiểm tra giấy phép các bộ dữ liệu mở.

## 3. Các gói dữ liệu ZIP (GitHub Release `v1.0-deliverables`)

Để giữ lịch sử Git gọn nhẹ và bảo vệ tính mù thí nghiệm giữa các vai, 11 tệp nén ZIP của nhóm (`A1_Manual_vs_AIAssisted.zip`..`A4_Manual_vs_AIAssisted.zip` và 7 gói `01_Clear_Daytime.zip`..`07_Rainy_Night_DeA282.zip`) được đính kèm tại GitHub Release **`v1.0-deliverables`** của repo private này.

> **Lưu ý:**
> - Giữ kín vai trò riêng và chỉ gửi đúng gói `A1..A4` cho từng annotator; không mở nhãn reference cho annotator trước khi khóa bài nộp.
> - Tuân thủ điều khoản sử dụng phi thương mại của **BDD100K** và các giấy phép nguồn đi kèm trong từng gói dữ liệu.
> - Không đưa `.cvat-session.json`, `.team-credentials.json`, cấu hình mạng riêng hay số liệu thí nghiệm người chưa thu thật vào tài liệu/báo cáo công khai.

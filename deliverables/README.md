# Bộ tài liệu & báo cáo bàn giao M49 AnnotaBench

Thư mục này tập hợp bộ tài liệu kỹ thuật, sơ đồ kiến trúc hiện hành và các báo cáo lưu trữ lịch sử đã qua kiểm tra làm sạch dữ liệu riêng tư/bí mật của repo công khai **M49 — Human vs AI Annotation Benchmark Portal**.

![Sơ đồ kiến trúc M49 AnnotaBench](./so-do-kien-truc.svg)

## 1. Tài liệu đặc tả, thiết kế, kiểm thử & sơ đồ kiến trúc hiện hành

Phản ánh kiến trúc **M49** hiện hành: taxonomy **5 lớp × 4 tầng** trên `BDD100K` và `KITTI 2D`, đồng bộ thời gian thao tác tự động từ **ClickHouse telemetry CVAT**, tùy chọn hàm **Nuclio COCO-BDD5**, giao diện buildless **Hallmark Cobalt / Dusk** 3 tab và chế độ xem cục bộ `--demo` / `--local-review`.

- [`dac-ta-he-thong.md`](./dac-ta-he-thong.md): Đặc tả bài toán, 5 ca sử dụng (`T1–T5`), điều kiện nghiệm thu, taxonomy 5 lớp × 4 tầng và phạm vi `--demo` / `--local-review`.
- [`thiet-ke-he-thong.md`](./thiet-ke-he-thong.md): Luồng dữ liệu từ ảnh đến báo cáo, cách đọc chỉ số (F1, COCO AP, 5 hành động sửa nhãn HITL, Anchoring Bias, IAA, Chi phí/ROI) và ranh giới triển khai của repository.
- [`tai-lieu-kiem-thu.md`](./tai-lieu-kiem-thu.md): Quy trình chạy kiểm thử cục bộ, kết quả bộ test tự động, E2E headless Chrome, benchmark hiệu năng, trạng thái GitHub Actions CI và giới hạn bằng chứng.
- **Tài liệu mở rộng (docs/):** [`openapi.json`](../docs/openapi.json) (OpenAPI 3.1) · [`architecture-diagrams.md`](../docs/architecture-diagrams.md) (5 sơ đồ Mermaid) · [`performance-benchmark.md`](../docs/performance-benchmark.md) (Pilot/Final, LRU & k6) · [`defense-runbook.md`](../docs/defense-runbook.md) (kịch bản bảo vệ 10–12 phút).
- **Sơ đồ kiến trúc:** [`so-do-kien-truc.svg`](./so-do-kien-truc.svg) (vector chính), [`so-do-kien-truc.png`](./so-do-kien-truc.png) (ảnh raster độ phân giải cao), [`so-do-kien-truc.mmd`](./so-do-kien-truc.mmd) (nguồn Mermaid) và [`so-do-kien-truc.dot`](./so-do-kien-truc.dot) (nguồn Graphviz DOT).

## 2. Báo cáo lưu trữ lịch sử giai đoạn v1.0 (`reports/`)

> **Lưu ý lịch sử:** Các tệp trong `reports/` được giữ nguyên để đối chiếu mốc **v1.0** (mô hình 4 lớp `car`/`truck`/`bus`/`pedestrian` và quy trình Timer web cũ), không phản ánh phiên bản **5 lớp × 4 tầng + ClickHouse telemetry** hiện hành.

- [`reports/SUMMARY_A1_A4_Phan_Cong.md`](./reports/SUMMARY_A1_A4_Phan_Cong.md): Bảng phân công chéo cân bằng A1–A4 giai đoạn v1.0 (12 Pilot + 48 Final) và kết quả 870/870 kiểm tra tự động cho 4 bộ kit mù.
- [`reports/CROSS_SCENARIO_SUMMARY.md`](./reports/CROSS_SCENARIO_SUMMARY.md): Báo cáo đánh giá **AI-only** YOLO11n CPU giai đoạn v1.0 trên 7 tình huống BDD100K đa dạng (462 ảnh, không trùng 60 ảnh M49).
- [`reports/cross_scenario_summary.json`](./reports/cross_scenario_summary.json): Số liệu JSON chi tiết của 7 tình huống BDD100K giai đoạn v1.0 và ghi chú giấy phép các bộ dữ liệu mở.

## 3. Release lịch sử `v1.0-deliverables`

Để giữ lịch sử Git gọn nhẹ và bảo toàn mốc bàn giao ban đầu, 11 tệp nén ZIP của giai đoạn v1.0 (`A1_Manual_vs_AIAssisted.zip`..`A4_Manual_vs_AIAssisted.zip` và 7 gói `01_Clear_Daytime.zip`..`07_Rainy_Night_DeA282.zip`) vẫn được giữ nguyên không thay đổi tại GitHub Release **`v1.0-deliverables`** của repo công khai **M49 — Human vs AI Annotation Benchmark Portal**.

> **Lưu ý an toàn & giấy phép:**
> - Giữ kín vai trò riêng và chỉ gửi đúng gói `A1..A4` cho từng annotator; không mở nhãn reference cho annotator trước khi khóa bài nộp.
> - Tuân thủ điều khoản sử dụng phi thương mại của **BDD100K**, **KITTI 2D** và các giấy phép nguồn đi kèm.
> - Không đưa `.cvat-session.json`, `.team-credentials.json`, cấu hình mạng riêng hay số liệu thí nghiệm người chưa thu thật vào tài liệu/báo cáo công khai.

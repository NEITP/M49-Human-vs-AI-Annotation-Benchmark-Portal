# Checklist nghiệm thu và trạng thái

Bảng dưới đây đối chiếu yêu cầu của hệ thống M49 với trạng thái mã nguồn và bằng chứng kiểm chứng hiện có. Lưu ý phân biệt rạch ròi giữa **phần mềm đã kiểm thử tự động (497/497 pass, GitHub Actions CI xanh)** và **dữ liệu thí nghiệm người thật qua CVAT/Pilot–Final hoàn chỉnh chờ triển khai**.

| Hạng mục | Điều kiện nghiệm thu | Trạng thái hiện tại |
| --- | --- | --- |
| **Data & Taxonomy** | Chuẩn hóa BDD100K & KITTI 2D về 5 lớp chuẩn (`car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`), 4 tầng `STRATA`, manifest SHA-256, loại `crowd` | Có mã và test (`test_core_unified.py`, `test_kitti.py`, `test_p2_hygiene.py`); chờ bộ BDD100K/KITTI đầy đủ thật |
| **Assignments** | 12 ordered pairs (`len(images) % 12 == 0`), mỗi ảnh/người xuất hiện 1 lần, cân bằng workflow và `block_order` đối trọng | Đã kiểm thử trên dữ liệu tổng hợp (`test_benchmark.py`) |
| **Inference & Nuclio** | Ghi hash model/manifest, timings từng ảnh (tách warm-up), hỗ trợ 2 ngưỡng `conf` / `cvat_seed_conf`, hàm Nuclio 5 lớp cho CVAT | Có CLI `infer`, notebook cloud và `nuclio-yolo-coco-bdd5` (đã test hợp đồng handler); chờ chạy Colab/Kaggle và cụm Nuclio thật |
| **CVAT Automation & Lock** | Import/export COCO bảo toàn ảnh (kể cả 0 bbox) và tọa độ, early `task_snapshots`, revision tham chiếu có audit, `verify_final_lock()` | Đã kiểm thử tự động và sandbox CVAT thật sai số `0.0 px` (`c02e-live-sandbox.json`); chờ vòng đời Pilot/Final người thật |
| **Evaluation & Metrics** | Matching 1–1, Precision/Recall/F1/IoU theo lớp & 4 tầng, COCO AP + tie sensitivity, 5 hành động HITL, Anchoring Bias Index, IAA (khi có overlap), bootstrap 95% CI | Đã kiểm thử tự động trên CPU (`test_benchmark.py`, `test_correction.py`, `test_core_unified.py`) |
| **Timing qua ClickHouse Telemetry** | Đồng bộ log sự kiện CVAT (`/api/events/export`) thành `active_seconds`/`wall_seconds` vào `timings.csv` khi job `completed`, tự đồng bộ ở `--step all`, khóa `409` sau `evaluated` | Có mã và test API/CLI (`test_c02c_timing.py`, `test_telemetry_api.py`); chờ đồng bộ trên phiên người thật |
| **Portal UI & Cost/ROI** | Giao diện buildless Hallmark Cobalt/Dusk 3 tab (`Tổng quan`, `Soi nhãn`, `Chi phí`), lớp phủ TP/FP/FN, lọc theo thành viên (`#annotator-filter`), soi thao tác HITL, giả lập ROI, xuất JSON/CSV | Đã kiểm thử API, `--demo` / `--local-review` và 17 kịch bản Node VM (`test_dashboard_ui.py`, `test_demo_and_prelabel_eval.py`, `dashboard_check.js`); chờ nghiệm thu trực quan đa trình duyệt & Excel thật |
| **Downstream YOLO** | Export YOLO + huấn luyện đa seed trên tập val độc lập, tự động chặn rò rỉ trùng filename/SHA-256 | Đã kiểm thử unit với mock YOLO (`test_downstream_nuclio.py`); chờ chạy train/val thật |
| **Reproducibility & Security** | Run lưu theo SHA-256 đầu vào, RBAC A1–A4 vs A5, CSRF, CVAT Gateway, hậu kiểm `analyze_pilot` / `build_evidence` / `build_delivery` quét bí mật | Đã kiểm thử toàn bộ (`497 passed`, GitHub Actions CI xanh); chờ kiểm chứng đăng nhập Tailscale khác mạng và Docker build thực tế |

## Tiến trình triển khai thí nghiệm

1. **Tuần 1:** Khóa taxonomy 5 lớp, chính sách hộp visible/amodal trong `docs/annotation-guide.md`, chuẩn bị dữ liệu Pilot và thiết lập CVAT/tài khoản riêng.
2. **Tuần 2:** Hoàn tất Pilot trên lô nhỏ (12 ảnh), kiểm tra đồng bộ thời gian thao tác từ ClickHouse telemetry CVAT, chạy `analyze_pilot.py` để chốt model và ngưỡng `cvat_seed_conf` (nếu dùng).
3. **Tuần 3:** Khóa cấu hình Final (`final-lock.json`), cấp phát 8 task Final (48 ảnh) và thu bài + timing đo thật từ A1–A4.
4. **Tuần 4:** Audit reference Final bởi A5, chạy benchmark chính thức, đánh giá downstream (nếu có tập val tách scene), xuất bảng bằng chứng (`build_evidence.py`) và tổng hợp báo cáo.

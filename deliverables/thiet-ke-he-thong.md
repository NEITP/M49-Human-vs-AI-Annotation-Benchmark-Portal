# Thiết kế hệ thống M49 · AnnotaBench

![Sơ đồ kiến trúc M49 AnnotaBench](so-do-kien-truc.svg)

> Xem thêm bản nguồn đồ thị: [Graphviz DOT](so-do-kien-truc.dot) · [Mermaid](so-do-kien-truc.mmd) · [Ảnh PNG](so-do-kien-truc.png).

## 1. Luồng dữ liệu từ ảnh đến báo cáo

1. **[Bộ xử lý dữ liệu](../src/annotabench/data.py)** chuẩn hóa và kiểm tra danh mục 5 lớp, 4 tầng `STRATA`, hình học bounding box và tính toàn vẹn ảnh theo SHA-256. **[CLI](../src/annotabench/cli.py)** (10 subcommand) đảm nhiệm chuẩn bị dữ liệu (`BDD100K` và `KITTI 2D`), phân công chéo đối trọng (`A1–A4`), suy luận AI, import/export CVAT, chấm điểm và huấn luyện downstream. Phải tách riêng tập Pilot, tập Final và tập validation đánh giá mô hình downstream.
2. **[Tự động hóa](../src/annotabench/automation.py)** điều phối các khối công việc CVAT, chụp snapshot sớm `task_snapshots` khi job hoàn tất, đồng bộ thời gian thao tác từ ClickHouse CVAT (`/api/events/export`) và kiểm tra khóa Final (`verify_final_lock()`). Hệ thống hỗ trợ chế độ hai ngưỡng: giữ snapshot confidence thấp (`conf`) để tính COCO AP và lọc bản `cvat_seed_conf` sang CVAT để đo công sửa. **[Hàm Nuclio COCO-BDD5](../nuclio-yolo-coco-bdd5/)** là lựa chọn gán nhãn tự động 5 lớp trên CVAT, không bắt buộc cho mọi lần chạy.
3. **[Portal FastAPI](../src/annotabench/api.py)** phục vụ giao diện buildless **[HTML, CSS và JavaScript](../src/annotabench/static/)** theo hệ giao diện **Hallmark Cobalt / Dusk**. Ở chế độ làm việc nhóm, người dùng đăng nhập bằng tài khoản CVAT riêng và phải nằm trong allowlist phân quyền (`A1–A4` vs `A5`). **[CVAT Gateway](../src/annotabench/cvat_gateway.py)** chuyển tiếp HTTPS tới CVAT, chặn tự đăng ký và giữ kiểm tra `Origin` bảo vệ credential. Không lưu tệp phiên hay bí mật vào repository.
4. `A5` quản lý và kiểm tra nhãn chuẩn theo **[phiên bản tham chiếu](../src/annotabench/references.py)** (`/reference.html`), đối chiếu thời gian thao tác từ ClickHouse theo từng khối đã `completed` và xác nhận audit trên `/workflow.html`. **[Quy trình đánh giá](../src/annotabench/pipeline.py)** tổng hợp đầu vào và ghi báo cáo JSON theo mã SHA-256 (`run_id`). Mã băm đảm bảo khả năng truy vết; chất lượng ngữ nghĩa của nhãn chuẩn vẫn do người phụ trách kiểm tra.
5. **Dashboard** đọc `GET /runs`, `/runs/{run_id}/metrics`, `/runs/{run_id}/images` và chi tiết từng ảnh. Chế độ `--demo` chỉ đọc dữ liệu kiểm thử tổng hợp trên loopback (`artifacts/demo/`). Chế độ `--local-review` chỉ đọc trên loopback để xem các run `real` sẵn có trong `artifacts/runs/` mà không mở cho mạng ngoài.

## 2. Cách đọc các chỉ số chính

- **Chất lượng phát hiện ([`evaluation.py`](../src/annotabench/evaluation.py)):** Ghép hộp 1–1 trên từng ảnh theo cùng lớp tại ngưỡng `IoU >= 0.50` (tối đa hóa số cặp `TP`, sau đó tối đa hóa tổng IoU) để tính `Precision`, `Recall`, `F1@0.50` và `Matched IoU` (toàn tập, theo lớp và theo 4 tầng). `Matched IoU` chỉ tính trên các cặp khớp nên cần đọc cùng `Recall`. Điểm `COCO AP` của người gán dùng độ tin cậy hằng (`1.0`), nên đi kèm kiểm tra độ nhạy thứ tự tie (`map_tie_sensitivity`).
- **Công sửa nhãn ròng & Anchoring Bias:** Ghép 2 pha ưu tiên khóa cặp cùng lớp lệch biên trong dung sai `1.0` pixel (`accepted`), sau đó ghép phần còn lại để phân loại `resized`, `relabeled`, `deleted` và `added`. Tỉ lệ sửa (`correction_rate`) là `(deleted + resized + relabeled) / initial_boxes`; tỉ lệ thêm (`addition_rate`) là `added / final_boxes`. Hộp vừa đổi lớp vừa đổi biên chỉ đóng góp một lần vào tỉ lệ sửa; mẫu số bằng 0 cho kết quả chưa xác định (`N/A`). Đây là thay đổi ròng giữa hai snapshot, không đếm số lần nhấp chuột. **Anchoring Bias Index** đo độ lệch tỷ lệ hộp khớp lỏng (`0.55 <= IoU < 0.80`) giữa `ai_assisted` và `manual`.
- **Chi phí & Đồng thuận (IAA):** Chi phí dự toán theo quy mô bằng số ảnh nhân tổng chi phí mỗi ảnh, với mỗi thành phần tính bằng `(số giây × đơn giá giờ) / 3.600` theo đơn vị tiền đã khai báo. **Inter-Annotator Agreement (IAA)** chỉ tính và báo `status="measured"` khi thực sự có ảnh giao nhau giữa từ hai annotator trở lên.

## 3. Ranh giới triển khai của repository

Repository công khai **M49 — Human vs AI Annotation Benchmark Portal** chứa đầy đủ mã nguồn Portal FastAPI, frontend buildless, CLI 10 subcommand, bộ kiểm thử tự động (Python + Node VM), cấu hình mẫu, Docker (`Dockerfile`, `compose.yaml`), notebook suy luận cloud và hàm Nuclio `nuclio-yolo-coco-bdd5/`.

Các tài nguyên nằm ngoài repository (không commit vào Git): dữ liệu ảnh/nhãn gốc `BDD100K` / `KITTI 2D`, trọng số checkpoint `.pt`, tài khoản và tệp phiên cục bộ (`.cvat-session.json`, `.team-credentials.json`, cấu hình mạng riêng) và hạ tầng máy chủ CVAT / ClickHouse vận hành thực tế.

[Đặc tả hệ thống](dac-ta-he-thong.md) · [Kiểm thử & bằng chứng](tai-lieu-kiem-thu.md) · [Cấu trúc BE/FE chi tiết](../docs/PROJECT_STRUCTURE_BE_FE.md) · [Hướng dẫn vận hành](../docs/automation.md)

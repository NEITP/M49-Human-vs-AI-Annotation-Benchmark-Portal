# Biên bản kiểm chứng M49 · AnnotaBench

## 1. Mốc khởi đầu · 27/11/2026 (17 test ban đầu)

Đã chạy 17 test bằng `pytest` trên CPU, tất cả thành công. Các bài test đầu tiên bao phủ IoU, duplicate boxes, tối đa số cặp matching, nhầm lớp, COCO AP, correction union, validation bbox/NaN/taxonomy/ảnh thiếu, remap CVAT, phân công 48 ảnh, tái lập run, API cơ bản và ràng buộc hash snapshot/metadata.

Ở thời điểm đó, notebook Colab/Kaggle mới được kiểm tra cú pháp các cell code (chưa chạy trên GPU cloud thật); vòng lặp UI CVAT thật, dữ liệu BDD100K thật và thí nghiệm người thật đều chưa triển khai.

## 2. Mốc kiểm chứng cổng vận hành · 30/11/2026 (383 passed)

Sau khi hoàn thiện chuỗi cổng kỹ thuật C-02a–f và các đợt gia cố ban đầu, bộ kiểm thử tự động trên Python 3.12 + Pillow 13.0.0 + Node đạt **383 passed, 0 failed, 0 skipped, 1 warning** (`StarletteDeprecationWarning`).

### CVAT thật trong sandbox cô lập

`artifacts/automation/validation/c02e-live-sandbox.json` ghi nhận lượt kiểm tra round-trip trên CVAT thật trong sandbox cô lập với 2 ảnh (1 ảnh có 3 hộp chạm sát bốn biên và 1 ảnh 0 bbox): `raw_out_of_bounds_count = 0`, `max_bbox_delta_pixels = 0.0`, `strict_validate_passed = true`, `zero_box_image_preserved = true`, `sandbox_task_deleted = true`; task tạm đã được xóa sau khi kiểm tra. Bằng chứng này bổ sung cho `artifacts/automation/validation/roundtrip-result.json` trước đó để xác nhận độ chính xác kỹ thuật của chuẩn hóa COCO-CVAT, không đại diện dữ liệu benchmark hay công sức người thật.

## 3. Cập nhật kiểm chứng hiện hành (sau hợp nhất W1–W5 & rà soát repo)

### Suite kiểm thử tự động (`pytest -q`)

Chạy trên Python 3.12.10, Pillow `>=13,<14` và Node.js v26.13.0 (tại thư mục gốc repository):

- **Kết quả sau rà soát 11/12/2026:** **480 passed, 0 failed, 0 skipped, 1 warning** (`StarletteDeprecationWarning` từ `fastapi/testclient.py` trong dependency hiện tại), chạy với `-p no:cacheprovider`.
- **Phạm vi bao phủ (22 file `test_*.py` + `conftest.py` + 2 script Node VM `*.js`):**
  - **Cốt lõi 5 lớp & 4 tầng (`test_core_unified.py`, `test_benchmark.py`, `test_correction.py`, `test_p2_hygiene.py`):** Taxonomy 5 lớp chuẩn (`car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`), 4 tầng `STRATA`, lọc bỏ `crowd`/`iscrowd`, matching 1–1, COCO AP + tie sensitivity, 5 hành động sửa nhãn HITL (`accepted`, `resized`, `relabeled`, `deleted`, `added`), Anchoring Bias Index, Inter-Annotator Agreement (`not_measured` / `measured`), bootstrap ghép cặp, kiểm tra `Dockerfile`, `compose.yaml`, `ci.yml`, `LICENSE` và phiên bản Pillow.
  - **Bảo mật, RBAC, Gateway & Khóa timing (`test_access.py`, `test_access_hardening.py`, `test_cvat_gateway.py`, `test_c02c_timing.py`, `auth_expiry_check.js`):** Phân quyền `A1–A4` vs `A5`, chặn `/reference.html` và `/runs` với annotator, gỡ bỏ `/timer.html` và `/automation/timings` cũ, CSRF, cookie `HttpOnly`/`SameSite=Strict`, chặn tự đăng ký trên CVAT Gateway, giữ trang khi hết phiên gửi ghi, tự đồng bộ timing từ ClickHouse CVAT ở `--step all` và khóa ghi sau `evaluated` (`409`).
  - **Workflow, Revision, Collect, Final Lock & 2 ngưỡng (`test_automation.py`, `test_references.py`, `test_c02d_workflow.py`, `test_c02e_collect.py`, `test_c02f_final_lock.py`, `test_two_threshold.py`, `test_runs_cache.py`):** `revise_reference.py`, early `task_snapshots`, watcher/lock/log rotation, `verify_final_lock()`, chế độ hai ngưỡng `conf` / `cvat_seed_conf` và cache run JSON.
  - **Đa dataset, Downstream, Nuclio & Telemetry (`test_kitti.py`, `test_demo_and_prelabel_eval.py`, `test_downstream_nuclio.py`, `test_telemetry_api.py`):** Adapter KITTI 2D (`van_policy`, `DontCare`), `--demo` loopback read-only, `evaluate-prelabel`, `downstream-export` / `downstream-train` (chống trùng filename/SHA-256 train/val), hợp đồng `nuclio-yolo-coco-bdd5` (`COCO_TO_BDD5`, `function.yaml` discovery spec) và API ClickHouse telemetry (`/automation/telemetry/{split}/sync`).
  - **Giao diện Dashboard Hallmark Cobalt/Dusk (`test_dashboard_ui.py`, `dashboard_check.js`):** 17 kịch bản Node VM kiểm tra render KPI, 3 tab (`Tổng quan`, `Soi nhãn`, `Chi phí`), biểu đồ, lọc theo tầng (`#stratum-filter`) & theo thành viên (`#annotator-filter`), so sánh 2 workflow, lớp phủ TP/FP/FN, thao tác HITL, giả lập ROI và xuất CSV UTF-8 BOM.
  - **Quét bí mật & đóng gói (`test_ops_tools.py`):** `analyze_pilot.py`, `build_evidence.py`, `build_delivery.py` quét toàn bộ repo thật (allowlist + phát hiện tên file/nội dung nhạy cảm + symlink + `SHA256SUMS.json`).
  - **Chuyển đổi dữ liệu `origin/main` & `--local-review` (`test_import_from_main.py`):** Kiểm thử `tools/import_from_main.py` (đối chiếu `gt_sealed.dat`, chuyển `xyxy`→`xywh`, clamp minh bạch hộp vượt biên, ẩn danh `A1`..`A5`, tách `val_100` chống overlap SHA-256) và chế độ xem cục bộ chỉ đọc `--local-review`.

### Kiểm chứng nhập và chấm điểm bộ 200 ảnh thật từ `origin/main`

Chạy `tools/import_from_main.py --git-ref origin/main --evaluate --confirm-reference-audit` trên dữ liệu thật của nhóm ở nhánh `origin/main` (`d6b7db9`):
- Chuyển đổi thành công **200 ảnh Golden** (`reference`: 2.362 hộp, `manual`: 1.131 hộp, `ai_prelabel`: 608 hộp, `ai_assisted`: 1.115 hộp) và **100 ảnh Held-out Val** (`val_100.reference.json`, 0 trùng `file_name` và `sha256` với tập Golden).
- Phát hiện và clamp minh bạch đúng 1 hộp vượt biên trong `ai_assisted` tại ảnh `c559b4de-a039e833.jpg` (`[804.66, -0.88, 1299.06, 694.12]` → `[804.66, 0.0, 475.34, 694.12]`).
- Đánh giá hoàn tất vào `artifacts/runs/1f478813d09dd7c1b79be92ab11b9cee64bb4930ce416c035120c7d2d2c7ab3d/` (`data_kind="real"`, gắn `attributes.annotators` đủ 40 ảnh `manual` và 40 ảnh `ai_assisted` cho mỗi thành viên `A1`–`A5`, `manual` 14.232,52s vs `ai_assisted` 8.271,86s; kiểm tra đọc qua API `ANNOTABENCH_LOCAL_REVIEW=1` trả `200 OK` trên toàn bộ route Dashboard/Viewer).

### Bổ sung sau rà soát toàn repo · 11/12/2026

- Ground truth: A5 tải COCO JSON theo split; lưu revision và chống ghi đè phiên bản cũ; giới hạn request 20 MiB tại máy chủ, kiểm tra cả upload chia chunk. Validation từ chối ID kiểu bool/float, kích thước không hữu hạn, bbox sai kiểu và đường dẫn Windows không an toàn kể cả trên Linux.
- Phân quyền: mỗi vai trò A1–A4 chỉ ánh xạ một tài khoản; A5 quản lý allowlist. Phiên đã thu hồi không hoạt động lại khi đổi về vai trò cũ; cấu hình lỗi chặn đăng nhập/truy cập.
- Timing: đồng bộ lại sau khi job được mở lại loại dòng timing cũ. `automate.ps1` hỗ trợ `telemetry`; script gộp CSV `merge_timings.py` cũ đã bỏ.
- Lưu tệp: JSON dùng tên tệp tạm riêng cho từng lượt ghi, dọn tệp tạm khi lỗi và thử lại ngắn khi Windows giữ file đích. Kiểm thử có ghi đồng thời và lỗi serialize, bảo toàn tệp cũ.
- Downstream: kiểm tra hash ảnh thực tế để chống trùng train/validation khi metadata chưa có hash; từ chối trùng basename/stem và dataset đầu ra đã tồn tại.
- Vận hành: launcher từ chối tái sử dụng Portal chỉ đọc làm Workflow có đăng nhập. `.dockerignore` loại runtime artifacts, weights và credential khỏi build context; gói bàn giao chứa cả quy tắc ignore.
- Đã thử tải ground truth và lưu phân quyền bằng trình duyệt Orca với dữ liệu mẫu cô lập. Gói ZIP mã nguồn thực tế qua bước quét bí mật và tạo checksum; không bao gồm dữ liệu nghiên cứu hay credential. Kiểm tra liên kết Markdown cục bộ và cú pháp Python/JSON/notebook là kiểm tra cấu trúc, không thay cho review nhãn bằng người.

### Rà soát 13 mục ngày 12/12/2026

- Suite Python và các kịch bản Node chạy qua pytest đạt **503 passed, 0 failed, 0 skipped, 1 warning**. Cảnh báo đến từ Starlette TestClient dùng httpx. Các kiểm thử phân quyền, telemetry và Nuclio dùng dữ liệu cô lập.
- Đã đối chiếu số TP/FP/FN từ các cặp ghép API với kết quả đã lưu của run `1f478813d09d…` cho 200 ảnh × 3 workflow. Cả 600 trường hợp khớp, gồm ảnh Manual ID 180 (10 TP, 1 FP, 15 FN). Đây là kiểm tra tính nhất quán, chưa xác nhận độ chính xác của nhãn.
- Compose qua kiểm tra cấu hình. Checkpoint YOLO11n từ bản phát hành v8.3.0 đã được đối chiếu SHA-256. Chưa chạy build Docker, triển khai Nuclio hay đồng bộ sự kiện người thật trong lượt này.

## 4. Các hạng mục chưa kiểm chứng thực tế

Các phần sau mới được kiểm tra qua unit test / mock hoặc cấu hình tĩnh, **chưa có bằng chứng vận hành thực tế**:

- Đăng nhập và phân quyền (`C-02b`) từ máy khách Tailscale khác mạng.
- Toàn bộ Dashboard trên nhiều trình duyệt/thiết bị và mở file CSV export bằng Excel thật (đã thử riêng hai form quản trị trên trình duyệt với dữ liệu mẫu).
- Chạy `docker build` / `docker compose up` và kích hoạt GitHub Actions CI từ xa.
- Triển khai và đo tốc độ thực tế hàm `nuclio-yolo-coco-bdd5` trên cụm Nuclio kết nối CVAT.
- Chuyển đổi và đánh giá trên bộ dữ liệu `BDD100K` / `KITTI 2D` đầy đủ ở quy mô thật.
- Thực thi notebook `Inference_Colab_Kaggle.ipynb` trên GPU Colab/Kaggle thật và chạy huấn luyện `downstream-train` trên bộ train/val thật.
- Toàn bộ chuỗi vận hành người thật `H-01 → C-05`: audit reference thực tế của `A5`, phiên gán nhãn Pilot/Final của `A1–A4`, timing đo thật, thu bài và phân tích kết quả benchmark người thật.

Các con số trong `synthetic_fixture` (`tools/create_fixture.py`, `--demo`) chỉ phục vụ kiểm tra phần mềm; không sử dụng làm kết quả nghiên cứu hoặc minh chứng hiệu năng AI/con người.

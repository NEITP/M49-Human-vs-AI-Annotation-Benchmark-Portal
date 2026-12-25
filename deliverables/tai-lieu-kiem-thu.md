# Kiểm thử và giới hạn bằng chứng M49 · AnnotaBench

## 1. Kiểm thử tự động cục bộ (`pytest -q`)

Chạy tại thư mục gốc repository trên **Python 3.12**, **Pillow 13** và **Node.js** (cần Node.js cho 2 kịch bản kiểm tra JavaScript `tests/auth_expiry_check.js` và `tests/dashboard_check.js`):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```

- **Kết quả kiểm thử tự động hiện hành:** **511 passed, 0 failed, 0 skipped, 1 warning** (`StarletteDeprecationWarning` từ `fastapi/testclient.py` dùng `httpx`) trên **25 file `test_*.py`** + **2 script Node VM**, kèm **E2E headless Chrome** ([`tests/e2e_portal.mjs`](../tests/e2e_portal.mjs)) kiểm tra cả Desktop `1440×900` và Mobile `375×812`.
- **Kiểm thử tải & hiệu năng:** Xem [`docs/performance-benchmark.md`](../docs/performance-benchmark.md) (k6 20 VUs × 20s: **6.226 requests**, **307,51 req/s**, **0,00% lỗi**, `p95 = 271,72 ms` trên 1 worker `uvicorn`).
- **GitHub Actions CI:** Workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) chạy trên `ubuntu-latest` với **Python 3.12** và **Node 20** cho mọi nhánh (`push`) và `pull_request`, bao gồm `pytest -q`, E2E headless Chrome và `docker build`.

| Phạm vi kiểm thử | Tệp kiểm thử đại diện |
| --- | --- |
| **T1 · Dữ liệu và tham chiếu** | [Taxonomy 5 lớp & 4 tầng](../tests/test_core_unified.py), [Adapter KITTI 2D](../tests/test_kitti.py), [Phiên bản GT](../tests/test_references.py) |
| **T2 · Quyền, Gateway và khóa Final** | [Phân quyền & RBAC](../tests/test_access.py), [Gia cố phiên & CSRF](../tests/test_access_hardening.py), [CVAT Gateway](../tests/test_cvat_gateway.py), [Khóa Final](../tests/test_c02f_final_lock.py) |
| **T3 · Ghép hộp, sửa nhãn HITL và 2 ngưỡng** | [Các trường hợp sửa hộp](../tests/test_correction.py), [Hai ngưỡng dự đoán](../tests/test_two_threshold.py), [Downstream & Nuclio](../tests/test_downstream_nuclio.py) |
| **T4–T5 · Giao diện, Telemetry, Demo & Đóng gói** | [Giao diện Dashboard](../tests/test_dashboard_ui.py), [Stage 3 UX](../tests/test_stage3_ui.py), [OpenAPI 3.1](../tests/test_openapi.py), [E2E Chrome](../tests/e2e_portal.mjs), [Demo & Local Review](../tests/test_demo_and_prelabel_eval.py), [API ClickHouse Telemetry](../tests/test_telemetry_api.py), [Benchmark](../tests/test_benchmark.py), [Hậu kiểm & quét bí mật](../tests/test_ops_tools.py) |

## 2. Kịch bản kiểm tra thủ công trên trình duyệt (`--demo`)

Chạy `.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000` rồi mở `http://127.0.0.1:8000`. Dữ liệu kiểm thử do [`tools/create_fixture.py`](../tools/create_fixture.py) tạo cô lập tại `artifacts/demo/`, gồm 3 ảnh có đối tượng và 1 ảnh trống (0 bbox):

1. **Tổng quan:** Xác nhận hiển thị cảnh báo dữ liệu kiểm thử tổng hợp (`synthetic_fixture`). `F1@0,50` lần lượt là `1,000 / 0,667 / 1,000` cho `manual`, `ai_prelabel` và `ai_assisted`; `Matched IoU` tương ứng `0,991 / 0,975 / 0,943`.
2. **Soi nhãn:** Chọn ảnh thứ hai, chọn `AI-prelabel`, bật lớp phủ TP/FP/FN và so sánh song song với `AI-assisted`. Bản sau sửa nhận đúng lớp `pedestrian`; toàn mẫu tổng hợp có `3/7` hộp AI bị sửa/xóa và `1/7` hộp cuối được thêm mới.
3. **Chi phí:** Thay đổi số ảnh mục tiêu trên bộ giả lập ROI (ví dụ từ `50.000` xuống `10.000` ảnh) để kiểm tra dự toán thay đổi tuyến tính theo quy mô. Thời gian trong fixture chỉ phục vụ kiểm tra phần mềm, không phải số đo công người thực tế.

## 3. Giới hạn bằng chứng hiện tại

- Đã xác minh kiểm thử tự động cục bộ, GitHub Actions CI trên `M49`, round-trip CVAT trong sandbox cô lập (sai số bbox `0.0 px`, bảo toàn ảnh 0 bbox) và quét bí mật đóng gói bàn giao (`tools/build_delivery.py`).
- Các hạng mục chưa có bằng chứng vận hành sản xuất đầy đủ: đăng nhập từ máy khách Tailscale khác mạng, build/run Docker trên môi trường triển khai, cụm Nuclio COCO-BDD5 thật gắn CVAT, bộ `BDD100K` / `KITTI 2D` đầy đủ ở quy mô thật, huấn luyện downstream trên GPU thật và trọn bộ vòng đời Pilot/Final với annotator thật.

Xem chi tiết lịch sử kiểm chứng và giới hạn tại [`docs/validation.md`](../docs/validation.md) · [`dac-ta-he-thong.md`](dac-ta-he-thong.md) · [`thiet-ke-he-thong.md`](thiet-ke-he-thong.md).

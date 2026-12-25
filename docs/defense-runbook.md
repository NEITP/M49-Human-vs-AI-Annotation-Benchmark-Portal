# Kịch bản triển khai & bảo vệ đồ án · M49 AnnotaBench

Tài liệu hướng dẫn trình diễn hệ thống trước hội đồng trong **10–12 phút**, bao gồm lệnh khởi chạy an toàn, demo phát hiện chỉnh sửa dữ liệu trực tiếp và câu hỏi phản biện thường gặp.

## 1. Lệnh khởi chạy nhanh

### Chế độ Demo cô lập (an toàn, chỉ đọc, dữ liệu tổng hợp)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```
Mở `http://127.0.0.1:8000`. Chế độ `--demo` tự sinh **2 kịch bản tổng hợp** để trình diễn ngay tính năng so sánh đa run (`#run-compare-panel`), chẩn đoán ma trận nhầm lẫn 5×5 và xác minh SHA-256 mà không ảnh hưởng dữ liệu thật.

### Chế độ Docker Compose
```powershell
docker compose up --build
```
Container chạy bằng user không đặc quyền `annotabench`, gắn healthcheck `/health` và chỉ bind cổng `127.0.0.1:8000`.

### Chế độ xem kết quả thật cục bộ (`--local-review`)
```powershell
.\.venv\Scripts\python.exe tools/serve.py --local-review --port 8000
```

## 2. Kịch bản demo bảo vệ (10–12 phút)

1. **Giới thiệu bài toán & kiến trúc (2 phút):**
   - Mở [`docs/architecture-diagrams.md`](architecture-diagrams.md) trình bày bài toán so sánh **Manual**, **AI-prelabel**, **AI-assisted** trên 5 lớp × 4 tầng và ranh giới RBAC fail-closed (`A1–A4` không bao giờ chạm vào ground truth).
2. **Tổng quan KPI & Provenance SHA-256 (2 phút):**
   - Trên tab **Tổng quan**, chỉ vào **badge xanh `✓ Provenance SHA-256 hợp lệ`**, 4 thẻ KPI (`ΔF1` kèm 95% CI, `Speedup`, `Chi phí/ảnh`, `Correction & Addition Rate`) và `research-strip` (`Anchoring Bias Index`, `IAA`, `Throughput`).
3. **So sánh đa run & Chẩn đoán lỗi 5×5 (2–3 phút):**
   - Ở khung **So sánh hai benchmark run**, chọn run tổng hợp thứ hai để cho thấy chênh lệch ΔF1, ΔmAP, ΔSpeedup, ΔCorrection và cảnh báo tự động khi khác phiên bản cấu hình/reference.
   - Cuộn xuống **Chẩn đoán lỗi & phân tích theo kích thước**: trình bày ma trận nhầm lẫn 5×5 (`GT \ Pred`), biểu đồ SVG theo kích thước vật thể COCO (`Small / Medium / Large`) và danh sách **Khung hình khó nhất**.
4. **Soi nhãn HITL, zoom & xuất báo cáo (2 phút):**
   - Bấm vào một khung hình trong **Khung hình khó nhất** → hệ thống tự nhảy sang tab **Soi nhãn** đúng ảnh đó.
   - Bật **Tô màu TP/FP/FN**, **So sánh 2 workflow** (`AI-assisted` vs `Manual`), bật **Hiện thao tác sửa HITL** (`[accepted]`, `[resized]`, `[relabeled]`, `[added]`), thử nút zoom `+` / `100%` và xuất báo cáo **Tải báo cáo Markdown** (`GET /runs/{id}/report.md`).
5. **Điểm nhấn: Demo phát hiện giả mạo artifact trực tiếp (2 phút):**
   ```powershell
   # Xác minh run hợp lệ (exit code 0)
   .\.venv\Scripts\python.exe -m annotabench.cli verify-run --run-dir artifacts/demo/runs/<run_id>

   # Sửa thử 1 tọa độ trong bản sao tạm manual.json -> lập tức báo MISMATCH (exit code 1)
   # Tải lại trang Portal -> badge chuyển đỏ "⚠ Phát hiện sai lệch artifact"
   ```
   Khôi phục lại tệp gốc và xác nhận badge quay về xanh `VERIFIED`.
6. **Kiểm chứng kỹ thuật & hiệu năng (1 phút):**
   - Mở [`docs/openapi.json`](openapi.json) (`/docs` trên Portal) và [`docs/performance-benchmark.md`](performance-benchmark.md): **307,5 req/s** ở tải 20 VUs với **0% lỗi** (k6), E2E headless Chrome kiểm tra cả Desktop `1440px` và Mobile `375px` trên GitHub Actions CI.

## 3. Câu hỏi phản biện thường gặp

- **Vì sao không cho `A1–A4` xem kết quả benchmark ngay khi đang làm bài?**
  Để tránh thiên lệch (anchoring/leakage) và bảo toàn giá trị khoa học. Middleware `access_control` áp dụng mô hình fail-closed allowlist: mọi endpoint `/runs*`, `/automation/reference*`, `/admin/*`, `/docs`, `/openapi.json` đều trả `403` cho `A1–A4`.
- **Nếu có người chỉnh tay 1 pixel trong `manual.json` sau khi chạy `evaluate` thì sao?**
  Hệ thống phát hiện ngay nhờ xác minh 3 lớp: (1) tồn tại & parse đủ 5 JSON chuẩn, (2) đối chiếu SHA-256 canonical từng tệp với `provenance`, (3) băm lại `provenance` đối chiếu `run_id` và tên thư mục. Kết quả trả `MISMATCH` cả trên UI lẫn CLI (`exit 1`).
- **Tại sao `p95` của k6 là 271,72 ms dù CPU chưa đầy?**
  Do server thử nghiệm chạy 1 worker `uvicorn` duy nhất trong khi 20 VUs đồng thời gọi batch 8 endpoint (160 request song song) và `/verify` cố ý băm lại tệp thật thay vì cache để không bỏ sót chỉnh sửa trái phép. Chạy nhiều worker sau reverse proxy sẽ giải quyết dễ dàng.
- **Số liệu trong demo có phải kết quả nghiên cứu thật không?**
  Không. Portal gắn nhãn rõ `DỮ LIỆU KIỂM THỬ TỔNG HỢP · Chỉ dùng kiểm tra phần mềm` và tách biệt hoàn toàn với run `real` bằng kiểm tra `data_kind` ở tầng API.

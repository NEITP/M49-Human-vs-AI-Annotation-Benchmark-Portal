# Báo cáo đo hiệu năng · M49 AnnotaBench

> **Phạm vi dữ liệu:** Tất cả số liệu bên dưới được đo trên **dữ liệu tổng hợp (`synthetic_fixture`)** để đánh giá hiệu năng phần mềm, không đại diện cho kết quả gán nhãn người thật trên `BDD100K` hoặc `KITTI 2D`.

## 1. Môi trường & công cụ đo

- **Hệ điều hành / Kiến trúc:** Windows AMD64 (cục bộ, single-worker `uvicorn`)
- **Python:** 3.12.10 (`FastAPI TestClient` cho benchmark đơn luồng)
- **Tải đồng thời:** Grafana **k6 v2.4.0** (20 VUs, 20 giây, `http.batch` gồm 8 endpoint mỗi vòng lặp)
- **Kịch bản đo:**
  - [`benchmarks/run_portal_benchmark.py`](../benchmarks/run_portal_benchmark.py)
  - [`benchmarks/k6/portal-load.js`](../benchmarks/k6/portal-load.js)

## 2. Phân rã thời gian pipeline đánh giá (`Pilot` vs `Final`)

Mỗi ảnh tổng hợp chứa 8 bounding box (Pilot: 12 ảnh / 96 hộp; Final: 48 ảnh / 384 hộp), gồm 3 workflow, 3 seed `coco_ap` và 1.000 mẫu `paired_bootstrap`.

| Bước xử lý | Pilot (12 ảnh · 96 hộp) | Final (48 ảnh · 384 hộp) | Tỷ lệ mở rộng (4× ảnh) |
| --- | ---: | ---: | ---: |
| `quality` (Manual + AI-assisted) | 5,08 ms | 23,05 ms | 4,54× |
| `coco_ap` (3 seed tie-breaking) | 112,69 ms | 316,53 ms | 2,81× |
| `paired_bootstrap` (1.000 mẫu) | 16,95 ms | 36,44 ms | 2,15× |
| `correction` (5 hành động HITL) | 3,09 ms | 13,81 ms | 4,47× |
| `compute_diagnostics` (5×5 CM + COCO scale + hardest) | 7,35 ms | 29,98 ms | 4,08× |
| `verify_run_integrity` (SHA-256 3 lớp) | 3,57 ms | 9,45 ms | 2,65× |
| **Tổng `evaluate_run` end-to-end** | **408,47 ms** | **1.019,42 ms** | **2,50×** |

**Nhận xét:**
- `coco_ap` chiếm tỷ trọng lớn nhất (~28–31% tổng thời gian `evaluate_run`) do `pycocotools` chạy 3 seed giải quyết đồng điểm.
- Toàn bộ chẩn đoán lỗi 5×5 + phân tích kích thước và xác minh SHA-256 3 lớp chỉ mất dưới **40 ms** ở quy mô Final (48 ảnh).

## 3. Độ trễ Portal API: Cold cache vs Warm LRU cache (`40` vòng lặp)

| Endpoint | Cold (ms) | Warm p50 (ms) | Warm p95 (ms) | Warm p99 (ms) | Cold / p50 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `GET /health` | 22,345 | 7,212 | 8,405 | 8,653 | 3,10× |
| `GET /runs` | 11,635 | 8,337 | 9,071 | 9,111 | 1,40× |
| `GET /runs/{id}/metrics` | 10,914 | 11,674 | 12,957 | 13,204 | 0,93× |
| `GET /runs/{id}/images/1` | 14,770 | 9,812 | 10,721 | 11,162 | 1,51× |
| `GET /runs/{id}/diagnostics` | 12,895 | 9,721 | 10,584 | 11,204 | 1,33× |
| `GET /runs/{id}/verify` | 10,281 | 10,616 | 12,063 | 13,432 | 0,97× |
| `GET /runs/compare` | 11,931 | 11,179 | 12,075 | 13,214 | 1,07× |

> Trên fixture 4 ảnh, chi phí trung gian của `TestClient` (~7 ms) chiếm phần lớn độ trễ. Với các run lớn hơn (48+ ảnh), `@functools.lru_cache` trên `_cached_run`, `_cached_run_summary` và `_cached_diagnostics` loại bỏ hoàn toàn chi phí đọc/parse JSON lặp lại và tính lại ghép hộp tối ưu.

## 4. Kiểm thử tải đồng thời bằng k6 (`20` VUs × `20s`)

Mỗi vòng lặp của một VU gửi đồng thời **8 request** (`http.batch`) tới `/health`, `/runs`, `/runs/{id}/metrics`, `/runs/{id}/images`, `/runs/{id}/images/{img}`, `/runs/{id}/diagnostics`, `/runs/{id}/verify`, `/runs/compare`, sau đó nghỉ `0.1s`.

| Chỉ số | Kết quả đo thực tế | Ngưỡng mục tiêu | Trạng thái |
| --- | ---: | ---: | --- |
| Tổng số HTTP request | **6.226** | — | Đã đo |
| Throughput | **307,51 req/s** | — | Đã đo |
| Số vòng lặp batch hoàn tất | 778 (38,43 iter/s) | — | Đã đo |
| Tỷ lệ lỗi (`http_req_failed`) | **0,00%** (0 / 6.226) | `< 1%` | ✅ Đạt |
| Kiểm tra trạng thái 200 (`checks`) | **100,00%** (6.225 / 6.225) | `100%` | ✅ Đạt |
| Độ trễ trung bình / trung vị | 208,14 ms / 207,46 ms | — | Ghi nhận |
| Độ trễ **p90 / p95** | 258,67 ms / **271,72 ms** | `p95 < 200 ms` | ⚠️ Vượt ngưỡng trên 1 worker |
| Băng thông nhận / gửi | 24 MB (1,2 MB/s) / 877 kB | — | Đã đo |

**Phân tích trung thực:**
- Hệ thống đạt **0% lỗi** ở tải **307,5 req/s** (160 request đồng thời khi 20 VUs gọi batch 8 endpoint cùng lúc).
- `p95 = 271,72 ms` vượt ngưỡng `200 ms` do máy chủ thử nghiệm chạy **1 worker `uvicorn` duy nhất** và endpoint `/runs/{id}/verify` cùng `/runs/{id}/metrics` vẫn đọc & băm lại tệp JSON trên đĩa để đảm bảo phát hiện chỉnh sửa tức thì (không cache kết quả xác minh bảo mật).
- Khi triển khai sản xuất nhiều người dùng, có thể chạy `--workers 2` hoặc `--workers 4` phía sau reverse proxy.

## 5. Cách tái lập phép đo

```powershell
# 1. Đo pipeline Pilot/Final và API cold vs warm LRU
.\.venv\Scripts\python.exe benchmarks/run_portal_benchmark.py --iterations 40

# 2. Chạy k6 với máy chủ --demo cô lập
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000 --demo-dir artifacts/bench-demo
k6 run --env BASE_URL=http://127.0.0.1:8000 benchmarks/k6/portal-load.js
```

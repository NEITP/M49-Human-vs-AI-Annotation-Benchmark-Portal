# Bản đồ Cấu trúc Dự án M49 · AnnotaBench (Backend, Frontend, Tài liệu & Điểm sửa)

Tài liệu này định vị nhanh các thành phần **Backend (BE)**, **Frontend buildless (FE)**, **tài liệu nghiệp vụ**, **công cụ vận hành** và **vị trí cần mở khi chỉnh sửa**.

---

## 1. Cấu trúc Thư mục trong Repository

```text
.
├── .github/workflows/ci.yml              # GitHub Actions CI (Python 3.12 + Node 20 + pytest)
├── nuclio-yolo-coco-bdd5/                # Hàm Nuclio CVAT prelabel 5 lớp chuẩn COCO → BDD5
│   ├── function.yaml                     # Khai báo runtime, env (YOLO_WEIGHTS, YOLO_DEVICE) & nhãn
│   ├── main.py                           # Handler ánh xạ COCO_TO_BDD5 và suy luận YOLO
│   └── README.md                         # Hướng dẫn cấu hình & triển khai nuctl
├── src/annotabench/                      # [BACKEND + FRONTEND] Package Python chính
│   ├── __init__.py                       # [BE] Khởi tạo package
│   ├── access.py                         # [BE] Đăng nhập qua CVAT, session 4h, brute-force limit, RBAC, CSRF
│   ├── api.py                            # [BE] FastAPI server, RBAC middleware, --demo, /auth, /automation, /runs
│   ├── automation.py                     # [BE] CVAT REST API, early task_snapshots, ClickHouse telemetry, verify_final_lock()
│   ├── cli.py                            # [BE] CLI 10 subcommand (python -m annotabench.cli ...)
│   ├── cvat_gateway.py                   # [BE] Reverse proxy tới CVAT (:18080 -> :8080), chặn tự đăng ký, check Origin
│   ├── data.py                           # [BE] Taxonomy 5 lớp, 4 tầng STRATA, chuẩn hóa COCO, SHA-256 & validate()
│   ├── downstream.py                     # [BE] Xuất dataset YOLO chống trùng train/val & runner multi-seed
│   ├── evaluation.py                     # [BE] Matching 1–1, F1, COCO AP, 5 hành động HITL, Anchoring Bias, IAA, bootstrap
│   ├── pipeline.py                       # [BE] BDD100K/KITTI prep, crossover assignments, infer, 2 ngưỡng, evaluate
│   ├── references.py                     # [BE] Revision nhãn tham chiếu, lưu lịch sử diff & audit theo SHA-256
│   └── static/                           # [FRONTEND BUILDLESS] HTML/CSS/JS chạy trực tiếp trên trình duyệt
│       ├── index.html, app.js            # [FE] Dashboard Hallmark Cobalt/Dusk 3 tab (Tổng quan, Soi nhãn, Chi phí)
│       ├── workflow.html, workflow.js    # [FE] Điều phối A1–A4 Bước 1/2 (Mở CVAT); A5 đồng bộ ClickHouse timing, audit & khóa Final
│       ├── reference.html, reference.js  # [FE] A5 tải ground truth COCO JSON và soi nhãn theo phiên bản
│       ├── members.html, members.js      # [FE] A5 cấp/thu hồi quyền Portal, mỗi A1–A4 gắn một tài khoản
│       ├── login.html, login.js          # [FE] Trang đăng nhập Portal M49 & dịch thông báo lỗi sang tiếng Việt
│       ├── auth.js                       # [FE] Khôi phục theme, /auth/me, ẩn [data-manager], tự gắn X-M49-CSRF
│       └── style.css                     # [FE] Bộ CSS Cobalt (sáng) / Dusk (tối) dùng chung toàn Portal
├── configs/                              # [CẤU HÌNH THÍ NGHIỆM]
│   ├── automation.json                   # Đường dẫn weights, conf, cvat_seed_conf (tùy chọn), nms_iou, imgsz, device
│   └── benchmark.json                    # tie_seeds, correction_match_iou, geometry_pixels, bootstrap_samples, đơn giá VND
├── tools/                                # [SCRIPT VẬN HÀNH & HẬU KIỂM]
│   ├── serve.py                          # Khởi chạy Portal cục bộ (--demo và --local-review chỉ đọc)
│   ├── import_from_main.py               # Chuyển đổi & đánh giá bộ 200 ảnh + 100 val từ nguồn m49_portal.db vào artifacts/
│   ├── watch_workflow.py                 # Watcher nền theo dõi CVAT/timing, .watch.lock, log rotation
│   ├── analyze_pilot.py                  # Phân tích ngưỡng Pilot chọn cvat_seed_conf
│   ├── build_evidence.py                 # Tạo sổ bằng chứng hash & bảng kết quả từ result.json
│   ├── build_delivery.py                 # Đóng gói ZIP theo allowlist + quét bí mật fail-closed + SHA256SUMS.json
│   ├── create_fixture.py                 # Sinh synthetic_fixture kiểm thử phần mềm (cô lập khỏi dữ liệu thật)
│   ├── provision_team.py                 # Tạo tài khoản worker A1–A4 & đăng ký A5
│   ├── revise_reference.py               # Cập nhật revision tham chiếu giữ nguyên task và bài người
│   ├── connect_cvat.py                   # Lấy cookie phiên CVAT cục bộ vào .cvat-session.json
│   ├── make_cloud_bundle.py              # Đóng gói ảnh/manifest rỗng nhãn để chạy GPU cloud
│   ├── automate.ps1                      # Wrapper PowerShell chạy từng step của annotabench.automation
│   ├── start_private_access.ps1          # Bật Portal + CVAT Gateway qua Tailscale Serve HTTPS
│   └── start_workflow.ps1                # Khởi động Portal và watcher Pilot/Final
├── notebooks/
│   └── Inference_Colab_Kaggle.ipynb      # Notebook chạy YOLO inference trên Colab/Kaggle GPU
├── tests/                                # [KIỂM THỬ TỰ ĐỘNG] 22 file test_*.py + conftest.py + 2 script Node VM (503 passed)
├── docs/                                 # [TÀI LIỆU & HƯỚNG DẪN] (9 file Markdown)
├── deliverables/                         # [TÀI LIỆU BÀN GIAO] Word, PPTX và báo cáo tổng hợp
├── artifacts/                            # [RUNTIME — KHÔNG COMMIT] Ảnh, nhãn, models, automation, runs
├── Dockerfile, compose.yaml              # Container chạy Portal với user không đặc quyền
├── .dockerignore, .gitignore             # Loại artifacts/credential/cache khỏi build context và Git
├── pyproject.toml                        # Khai báo package Python (.[test], .[inference])
├── LICENSE                               # Giấy phép MIT chính thức (test_p2_hygiene.py kiểm tra)
├── START_HERE.txt                        # Điểm vào nhanh cho người vận hành & đánh giá
└── README.md                             # Tài liệu tổng quan & hướng dẫn chạy nhanh
```

Workflow CI nằm ở gốc repository: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

> [!WARNING]
> **`artifacts/automation/`** có thể chứa dữ liệu nhạy cảm trên máy vận hành (`.cvat-session.json`, `.team-credentials.json`, cookie/token); **tuyệt đối không đọc, in hoặc commit**.

---

## 2. Bản đồ Tài liệu Nghiệp vụ & Hướng dẫn (`docs/`)

| Hạng mục | File chính xác | Vai trò cụ thể |
| --- | --- | --- |
| **Phương pháp nghiên cứu & công thức** | [`docs/protocol.md`](protocol.md) | 3 quy trình, 5 lớp, 4 tầng, crossover 12/48 ảnh, matching/AP, 5 hành động HITL, Anchoring Bias, IAA, ClickHouse telemetry, Cost/ROI & downstream. |
| **Checklist nghiệm thu & mốc tiến độ** | [`docs/acceptance.md`](acceptance.md) | Bảng tiêu chí bàn giao giữa năng lực phần mềm đã kiểm thử và phần thực nghiệm người thật. |
| **Quy tắc gán nhãn (khóa SHA-256)** | [`docs/annotation-guide.md`](annotation-guide.md) | Định nghĩa 5 lớp chuẩn (`ID 1..5`), ánh xạ BDD100K/COCO/KITTI, 4 tầng `STRATA` và quy tắc vẽ bounding box. |
| **Hướng dẫn nhanh Annotator & A5** | [`docs/annotator-quickstart.md`](annotator-quickstart.md) | Thao tác cho `A1–A4` (đăng nhập, Workflow, làm trên CVAT, đo timing tự động qua ClickHouse) và checklist vận hành cho `A5`. |
| **Vận hành tự động hóa & công cụ** | [`docs/automation.md`](automation.md) | RBAC, Tailscale private access, watcher, C-02a–f, ClickHouse telemetry, 2 ngưỡng, downstream và công cụ hậu kiểm. |
| **Biên bản kiểm chứng kỹ thuật** | [`docs/validation.md`](validation.md) | Lịch sử các mốc kiểm thử (`17` → `383` → **503 passed**), sandbox CVAT `0.0 px`, nhập dữ liệu `origin/main` và các hạng mục chưa kiểm chứng thực tế. |
| **Tài liệu tham khảo gốc** | [`docs/references.md`](references.md) | Liên kết chính thức tới BDD100K, KITTI 2D, COCOeval, CVAT/Nuclio, Ultralytics, Colab/Kaggle, SciPy, FastAPI. |
| **Giấy phép (bản dịch tham khảo)** | [`docs/LICENSE_VI.md`](LICENSE_VI.md) | Dịch MIT License & điều khoản bên thứ ba (`ultralytics` AGPL-3.0, `BDD100K`, `KITTI`); bản pháp lý gốc là [`../LICENSE`](../LICENSE). |

---

## 3. Điểm sửa Backend (BE)

Backend hoàn toàn dùng **Python 3.10+** trong `src/annotabench/*.py` và `tools/`:

| Muốn thay đổi gì ở Backend? | Mở đúng file này | Thành phần trọng tâm | Lệnh `pytest` kiểm tra lại |
| --- | --- | --- | --- |
| **REST API, RBAC (`A1–A4` vs `A5`), CSRF, khóa timing `409`, `--demo`, `--local-review`, sync telemetry, `/runs*`** | `src/annotabench/api.py` | `access_control()`, `is_demo_request()`, `is_local_review_request()`, `automation_status()`, `sync_telemetry()`, `confirm_reference_audit()`, `lock_final()`, `detail()` | `.\.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py tests/test_telemetry_api.py tests/test_demo_and_prelabel_eval.py tests/test_import_from_main.py` |
| **Đăng nhập Portal qua CVAT, timeout 4h, brute-force limit, allowlist role** | `src/annotabench/access.py` | `login()`, `identity()`, `valid_csrf()`, `members()` | `.\.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py` |
| **Reverse proxy CVAT & chặn tự đăng ký `/api/auth/register`** | `src/annotabench/cvat_gateway.py` | `public_origin()`, `rewrite_links()`, `proxy()` | `.\.venv\Scripts\python.exe -m pytest tests/test_cvat_gateway.py` |
| **Taxonomy 5 lớp, 4 tầng `STRATA`, hash SHA-256, `validate()`** *(không nới lỏng check an toàn)* | `src/annotabench/data.py` | `CLASSES`, `STRATA`, `classify_stratum()`, `digest()`, `file_hash()`, `validate()`, `import_coco()` | `.\.venv\Scripts\python.exe -m pytest tests/test_core_unified.py tests/test_benchmark.py tests/test_p2_hygiene.py` |
| **Matching 1–1, F1/IoU, COCO AP, 5 hành động HITL, Anchoring Bias, IAA, bootstrap** | `src/annotabench/evaluation.py` | `iou()`, `match()`, `quality()`, `correction()`, `correction_box_actions()`, `anchoring_bias()`, `inter_annotator_agreement()`, `coco_ap()`, `paired_bootstrap()` | `.\.venv\Scripts\python.exe -m pytest tests/test_benchmark.py tests/test_correction.py tests/test_core_unified.py` |
| **Chuẩn bị BDD100K/KITTI, assignments, infer, 2 ngưỡng, `evaluate_run()`, `evaluate_prelabel()`** | `src/annotabench/pipeline.py` | `prepare()`, `prepare_kitti()`, `assignments()`, `infer()`, `filter_predictions()`, `evaluate_run()`, `evaluate_prelabel()` | `.\.venv\Scripts\python.exe -m pytest tests/test_kitti.py tests/test_two_threshold.py tests/test_demo_and_prelabel_eval.py` |
| **Xuất YOLO chống rò rỉ train/val & runner multi-seed** | `src/annotabench/downstream.py` | `export_yolo_dataset()`, `run_downstream_benchmark()`, `_check_overlap()` | `.\.venv\Scripts\python.exe -m pytest tests/test_downstream_nuclio.py` |
| **Revision nhãn tham chiếu giữ task/bài người & lịch sử diff** | `src/annotabench/references.py` | `manifest_hash()`, `archive_reference()`, `current_audit()`, `revise_reference()` | `.\.venv\Scripts\python.exe -m pytest tests/test_references.py` |
| **CVAT REST, ClickHouse events parser/sync ghi `timings.csv`, early `task_snapshots`, `verify_final_lock()`** | `src/annotabench/automation.py` | `CVAT`, `parse_cvat_events_csv()`, `fetch_cvat_telemetry()`, `sync_cvat_telemetry()`, `synchronize()`, `collect()`, `validate_seed_conf()`, `verify_final_lock()` | `.\.venv\Scripts\python.exe -m pytest tests/test_automation.py tests/test_c02c_timing.py tests/test_c02d_workflow.py tests/test_c02e_collect.py tests/test_c02f_final_lock.py tests/test_telemetry_api.py` |
| **CLI 10 subcommand (`python -m annotabench.cli ...`)** | `src/annotabench/cli.py` | `main()` (`prepare`, `prepare-kitti`, `assign`, `infer`, `import-cvat`, `export-cvat`, `evaluate-prelabel`, `evaluate`, `downstream-export`, `downstream-train`) | `.\.venv\Scripts\python.exe -m pytest tests/test_two_threshold.py tests/test_kitti.py tests/test_telemetry_api.py` |
| **Hàm Nuclio prelabel 5 lớp trên CVAT** | `nuclio-yolo-coco-bdd5/main.py`, `function.yaml` | `COCO_TO_BDD5`, `init_context()`, `handler()` | `.\.venv\Scripts\python.exe -m pytest tests/test_downstream_nuclio.py` |
| **Máy chủ demo, watcher & công cụ hậu kiểm** | `tools/serve.py`, `tools/watch_workflow.py`, `tools/analyze_pilot.py`, `tools/build_evidence.py`, `tools/build_delivery.py` | Từng script độc lập trong `tools/` | `.\.venv\Scripts\python.exe -m pytest tests/test_ops_tools.py tests/test_c02d_workflow.py tests/test_demo_and_prelabel_eval.py` |
| **Trọng số, ngưỡng `conf`/`cvat_seed_conf`, đơn giá VND, bootstrap** *(chỉ đổi trước khi khóa Final)* | `configs/automation.json`, `configs/benchmark.json` | JSON cấu hình thuần | `.\.venv\Scripts\python.exe -m pytest -q` |

---

## 4. Điểm sửa Frontend (FE)

Frontend dùng kiến trúc **buildless (HTML + CSS + JavaScript thuần)** trong `src/annotabench/static/`, được FastAPI mount trực tiếp ở cuối `src/annotabench/api.py`. Khi chỉnh sửa không cần bước build (`npm` / `Vite`), chỉ cần tải lại trình duyệt (`Ctrl+F5`) và chạy `pytest -q` (yêu cầu **Node.js** cho 2 test VM).

| Màn hình / Tính năng Frontend | File cần mở | Thành phần & lưu ý khi sửa | Lệnh `pytest` kiểm tra |
| --- | --- | --- | --- |
| **Dashboard A5 (`/`): 3 tab (`#tab-btn-dashboard`, `#tab-btn-inspector`, `#tab-btn-cost`), strip KPI/research, 4 tầng stratum, lọc theo thành viên (`#annotator-filter`), 5 hành động HITL, so sánh 2 workflow, lớp phủ TP/FP/FN, giả lập ROI (`#roi-section`), xuất JSON/CSV** | `src/annotabench/static/index.html`<br>`src/annotabench/static/app.js` | Giữ nguyên các ID DOM được `tests/dashboard_check.js` và `tests/test_dashboard_ui.py` kiểm tra (`#kpi-cards`, `#research-strip`, `#stratum-section`, `#annotator-filter`, `#action-stacked-bars`, `#roi-section`, `#viewer`, `#compare-pane`, `#action-mode`, `#canvas`, `#canvas-compare`, `#download-csv`). | `.\.venv\Scripts\python.exe -m pytest tests/test_dashboard_ui.py` |
| **Trang Quy trình (`/workflow.html`): Bước 1 → Bước 2 (`Mở CVAT`) cho `A1–A4`; cảnh báo watcher, bảng thời gian ClickHouse CVAT (`#telemetry-panel-*`), xem reference, form audit & khóa Final cho `A5`** | `src/annotabench/static/workflow.html`<br>`src/annotabench/static/workflow.js` | `workflow.js` poll `/automation/status` mỗi 30 giây, giữ bản nháp `drafts` khi form đang focus và ẩn/hiện panel theo dữ liệu từ backend. | `.\.venv\Scripts\python.exe -m pytest tests/test_c02d_workflow.py tests/test_c02f_final_lock.py tests/test_telemetry_api.py` |
| **Trang Ground truth (`/reference.html?split=pilot|final`) dành cho A5** | `src/annotabench/static/reference.html`<br>`src/annotabench/static/reference.js` | Tải COCO JSON bằng `POST /automation/reference/{split}`, kiểm tra phiên bản/hash, ghi chú nguồn và soi bbox. Máy chủ giới hạn request 20 MiB; audit xác nhận riêng tại Workflow. | `.\.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_dashboard_ui.py` |
| **Trang Phân quyền (`/members.html`) dành cho A5** | `src/annotabench/static/members.html`<br>`src/annotabench/static/members.js` | Đọc/lưu allowlist qua `/admin/members`, chống ghi đè phiên bản cũ, giữ A5 hiện tại; đổi quyền thu hồi phiên, mỗi A1–A4 gắn một tài khoản. | `.\.venv\Scripts\python.exe -m pytest tests/test_access.py` |
| **Trang Đăng nhập (`/login.html`)** | `src/annotabench/static/login.html`<br>`src/annotabench/static/login.js` | Gửi `POST /auth/login`, xóa `#password` sau phản hồi và chuyển tới `/workflow.html`. | `.\.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py` |
| **Bảo vệ phiên, theme & CSRF dùng chung** | `src/annotabench/static/auth.js` | Khởi tạo theme `cobalt`/`dusk` từ `localStorage`, kiểm tra `/auth/me`, ẩn `[data-manager]` khi khác `A5`, giữ trang với `#session-expired` khi 401 ở yêu cầu ghi và tự gắn `X-M49-CSRF`. | `.\.venv\Scripts\python.exe -m pytest tests/test_access_hardening.py` |
| **Hệ thống giao diện Cobalt / Dusk (`style.css`)** | `src/annotabench/static/style.css` | Biến CSS cho theme sáng Cobalt & tối Dusk, topbar, key tray, bảng ledger, đồ thị thanh và legend TP/FP/FN. | `.\.venv\Scripts\python.exe -m pytest tests/test_dashboard_ui.py` |

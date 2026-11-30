# Bản đồ Cấu trúc Dự án M49 · AnnotaBench (Backend, Frontend, Yêu cầu Bài & Điểm Sửa)

Tài liệu này giúp bạn định vị nhanh **đâu là Backend (BE)**, **đâu là Frontend (FE)**, **thư mục nào chứa yêu cầu gốc & tài liệu báo cáo/demo**, và **muốn sửa tính năng nào thì mở đúng file nào**.

---

## 1. Tổng quan Cấu trúc Thư mục Dự án

```text
m49/
├── src/annotabench/                  # [BACKEND + FRONTEND CHÍNH] Mã nguồn cài đặt của gói annotabench
│   ├── __init__.py                   # [BE] Khởi tạo package Python
│   ├── api.py                        # [BE] FastAPI server, RBAC, CSRF, --demo, endpoint /auth, /automation, /runs
│   ├── access.py                     # [BE] Quản lý phiên đăng nhập, xác thực qua CVAT, allowlist vai trò A1–A5, CSRF
│   ├── cvat_gateway.py               # [BE] Reverse proxy tới CVAT (:18080 -> :8080), chặn tự đăng ký, kiểm tra Origin
│   ├── data.py                       # [BE] Taxonomy 4 lớp, chuẩn hóa COCO, SHA-256 hash & kiểm tra chặt validate()
│   ├── evaluation.py                 # [BE] Engine khoa học: IoU, matching 1-1, F1, COCO mAP, correction 2 pha, bootstrap
│   ├── pipeline.py                   # [BE] BDD100K/KITTI prep, chia block crossover, YOLO infer, 2-ngưỡng, timing & evaluate
│   ├── references.py                 # [BE] Quản lý phiên bản tham chiếu, lưu vết diff & audit theo SHA-256
│   ├── automation.py                 # [BE] Điều phối CVAT REST API, early task_snapshots, verify_final_lock()
│   ├── cli.py                        # [BE] Giao diện dòng lệnh 8 subcommand (python -m annotabench.cli ...)
│   └── static/                       # [FRONTEND BUILDLESS] Toàn bộ HTML/CSS/JS chạy trực tiếp trên trình duyệt
│       ├── index.html, app.js        # [FE] Trang Dashboard A5 (bảng KPI, biểu đồ, lớp phủ TP/FP/FN, xuất CSV/JSON)
│       ├── workflow.html, workflow.js# [FE] Trang điều phối chung (A1–A4 chọn Bước 1/2; A5 audit & khóa Final)
│       ├── timer.html, timer.js      # [FE] Đồng hồ bấm giờ (khóa 1 tab 10s, auto-pause > 5p, localStorage, CSV)
│       ├── timer-identity.js         # [FE] Ràng buộc annotator/block từ /auth/me trước khi bật nút Timer
│       ├── reference.html, reference.js # [FE] Trình duyệt xem ảnh & nhãn tham chiếu chỉ đọc dành riêng cho A5
│       ├── login.html, login.js      # [FE] Trang đăng nhập Portal M49
│       ├── auth.js                   # [FE] Tải phiên /auth/me, ẩn/hiện menu A5, tự gắn header X-M49-CSRF
│       └── style.css                 # [FE] Bộ CSS dùng chung cho toàn bộ trang HTML
│
├── configs/                          # [CẤU HÌNH THÍ NGHIỆM] Tham số inference & công thức benchmark/chi phí
│   ├── automation.json               # Model weights, conf, cvat_seed_conf (tùy chọn), nms_iou, imgsz, device
│   └── benchmark.json                # seed tie AP, ngưỡng IoU matching, bootstrap_samples, đơn giá VND
│
├── tools/                            # [SCRIPT VẬN HÀNH & HẬU KIỂM] Chạy độc lập từ dòng lệnh / PowerShell
│   ├── serve.py                      # Khởi chạy Portal cục bộ & chế độ --demo chỉ đọc an toàn
│   ├── watch_workflow.py             # Tiến trình nền theo dõi CVAT/timing, lock file, log rotate, thu bài
│   ├── analyze_pilot.py              # Quét ngưỡng Pilot chọn cvat_seed_conf
│   ├── build_evidence.py             # Tạo sổ bằng chứng AG-04 và bảng kết quả Markdown AG-05 từ result.json
│   ├── build_delivery.py             # Đóng gói ZIP bàn giao theo allowlist + quét bí mật fail-closed + SHA256SUMS
│   ├── create_fixture.py             # Sinh dữ liệu tổng hợp kiểm thử phần mềm (tách biệt dữ liệu thật)
│   ├── provision_team.py             # Cấp tài khoản CVAT riêng cho A1–A4 & đăng ký A5
│   ├── revise_reference.py           # Cập nhật phiên bản tham chiếu giữ nguyên task/bài người
│   ├── connect_cvat.py, make_cloud_bundle.py, merge_timings.py, *.ps1
│
├── notebooks/                        # [CLOUD INFERENCE] Notebook chạy YOLO trên Colab/Kaggle GPU
│   └── Inference_Colab_Kaggle.ipynb  # Notebook duy nhất để inference GPU cloud (đã bỏ bản trùng ở gốc)
│
├── tests/                            # [KIỂM THỬ TỰ ĐỘNG] 22 file pytest + Node VM check (hiện đạt 383 passed)
│   ├── test_*.py                     # Kiểm thử unit, API RBAC, CVAT mock, KITTI, 2-ngưỡng, công cụ vận hành
│   └── *.js                          # Script test DOM/VM Node cho app.js, auth.js, timer.js, timer-identity.js
│
├── docs/                             # [YÊU CẦU BÀI, TÀI LIỆU NGHIỆM THU, HƯỚNG DẪN & BẢN ĐỒ CODE]
│   ├── protocol.md, acceptance.md    # Yêu cầu đề tài M49, tiêu chí nghiệm thu & phương pháp benchmark
│   ├── annotation-guide.md           # Quy tắc gán nhãn 4 lớp chuẩn (car, truck, bus, pedestrian)
│   ├── automation.md, validation.md  # Quy trình tự động hóa, công cụ & biên bản kiểm chứng kỹ thuật
│   ├── annotator-quickstart.md       # Hướng dẫn nhanh gán nhãn AG-02 cho A1–A4
│   ├── references.md                 # Tài liệu tham khảo gốc (paper, thư viện, dataset)
│   ├── PROJECT_STRUCTURE_BE_FE.md    # File này: phân định BE / FE / Yêu cầu & vị trí sửa code
│   └── LICENSE_VI.md                 # Bản dịch tiếng Việt tham khảo cho giấy phép MIT & điều khoản dataset
│
├── artifacts/                        # [DỮ LIỆU RUNTIME - KHÔNG COMMIT] Dữ liệu ảnh, nhãn, models, automation
├── Dockerfile, compose.yaml          # Đóng gói container chạy Portal không đặc quyền (non-root)
├── .github/workflows/ci.yml          # Cấu hình CI GitHub Actions (Python 3.12 + Node 20 -> pytest -q)
├── pyproject.toml                    # Khai báo package Python (.[test], .[inference]) & dependencies
├── LICENSE                           # Giấy phép MIT bản tiếng Anh chính thức (test_p2_hygiene.py kiểm tra)
└── README.md, START_HERE.txt         # Tài liệu tổng quan & điểm vào nhanh bằng tiếng Việt
```

---

## 2. Thư mục nào Chứa Yêu cầu của Bài & Tài liệu Báo cáo / Demo?

| Hạng mục | Thư mục / File chính xác | Vai trò cụ thể |
|---|---|---|
| **Yêu cầu gốc của đề tài & phương pháp** | [`docs/protocol.md`](protocol.md) | Quy định 3 quy trình (`manual`, `ai_prelabel`, `ai_assisted`), chia 12/48 ảnh crossover, công thức IoU/mAP/correction/chi phí VND/bootstrap. |
| **Checklist nghiệm thu gốc & mốc tiến độ** | [`docs/acceptance.md`](acceptance.md) | Bảng tiêu chí bàn giao gốc và lịch trình từ Pilot đến Final. |
| **Quy tắc gán nhãn (khóa theo hash Final)** | [`docs/annotation-guide.md`](annotation-guide.md) | Định nghĩa 4 lớp chuẩn `car`, `truck`, `bus`, `pedestrian` và xử lý `rider`/xe buýt/che khuất. |
| **Bằng chứng kiểm chứng & giới hạn khoa học** | [`docs/validation.md`](validation.md) | Ghi 17 test MVP ban đầu + cập nhật **383 passed**, sandbox CVAT **0.0 px**, kiểm tra allowlist và 5 phần chờ người thật. |
| **Hướng dẫn nhanh cho Annotator** | [`docs/annotator-quickstart.md`](annotator-quickstart.md) | Hướng dẫn tác nghiệp AG-02 bằng chữ gọn cho `A1–A4`. |
| **Tài liệu tham khảo nguồn** | [`docs/references.md`](references.md) | Liên kết chính thức tới paper BDD100K/KITTI, COCOeval, Ultralytics, CVAT, FastAPI. |
| **Giấy phép (bản dịch báo cáo)** | [`docs/LICENSE_VI.md`](LICENSE_VI.md) (tham khảo từ [`../LICENSE`](../LICENSE)) | Dịch điều khoản MIT, Ultralytics AGPL-3.0 và dataset BDD100K/KITTI sang tiếng Việt. |
| **Điểm vào nhanh & tổng quan repo** | [`../README.md`](../README.md), [`../START_HERE.txt`](../START_HERE.txt), [`docs/automation.md`](automation.md) | Toàn bộ đã viết bằng tiếng Việt, dùng trực tiếp khi hướng dẫn chạy demo hoặc đóng gói nộp bài. |
| **Bộ Office tổng hợp & Slide thuyết trình** | Lưu **ngoài repo** tại thư mục cha (`../M49_Tong_Hop_Tai_Lieu_Du_An.docx` và `../M49_Presentation.pptx`) | Chứa bản Word tổng hợp full + 13 hình step-by-step và bộ 16 slide báo cáo/demo để repo `m49/` luôn gọn nhẹ. |

> [!WARNING]
> - **`artifacts/automation/`** chứa file nhạy cảm trên máy vận hành (`.cvat-session.json`, `.team-credentials.json`, cookie/token); **tuyệt đối không đọc, in hoặc commit**.
> - Các file thừa/trùng lặp và thư mục lịch sử cũ (`docs/planning/`, `docs/pytest-result.txt`, `package.json`, `SHA256SUMS.json`, bản trùng ở root) đã được lược bỏ để giữ repository tinh gọn, dễ bảo trì.

---

## 3. Nếu Tôi Muốn Sửa Backend (BE) thì Sửa ở Đâu?

Backend hoàn toàn dùng **Python 3.10+**, đặt trong **`src/annotabench/*.py`** (phần logic lõi & FastAPI) và **`tools/`** (script chạy nền / CLI vận hành).

| Bạn muốn thay đổi điều gì ở Backend? | Mở đúng file này | Hàm / thành phần trọng tâm | Lệnh `pytest` kiểm tra lại ngay |
|---|---|---|---|
| **Sửa REST API, phân quyền RBAC (`A1–A4` vs `A5`), CSRF, khóa timing `409`, chế độ `--demo` hoặc đường dẫn tải ảnh** | `src/annotabench/api.py` | `middleware` RBAC, `is_demo_request()`, `automation_status()`, `record_timing()`, `confirm_reference_audit()`, `lock_final()`, `/runs*` | `.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py tests/test_demo_and_prelabel_eval.py` |
| **Sửa cách đăng nhập Portal qua CVAT, timeout phiên 4 giờ, chống brute-force hoặc allowlist role** | `src/annotabench/access.py` | `login()`, `identity()`, `valid_csrf()`, `members()` | `.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py` |
| **Sửa reverse proxy CVAT hoặc luật chặn tự đăng ký `/api/auth/register` (`L11`)** | `src/annotabench/cvat_gateway.py` | `public_origin()`, `rewrite_links()`, `proxy()` | `.venv\Scripts\python.exe -m pytest tests/test_cvat_gateway.py` |
| **Sửa danh sách 4 lớp (`car`, `truck`, `bus`, `pedestrian`), hash SHA-256 hay kiểm tra dữ liệu đầu vào** *(không được nới lỏng check an toàn)* | `src/annotabench/data.py` | `CLASSES`, `digest()`, `file_hash()`, `validate()`, `import_coco()` | `.venv\Scripts\python.exe -m pytest tests/test_benchmark.py tests/test_p2_hygiene.py` |
| **Sửa công thức tính Precision/Recall/F1/IoU, matching 1–1, COCO AP, `correction()` 2 pha hoặc `paired_bootstrap()`** | `src/annotabench/evaluation.py` | `iou()`, `match()`, `quality()`, `correction()`, `coco_ap()`, `paired_bootstrap()` | `.venv\Scripts\python.exe -m pytest tests/test_benchmark.py tests/test_correction.py` |
| **Sửa lọc `BDD100K`, adapter `KITTI 2D` (`van_policy`, `DontCare`), chia block, chạy YOLO `infer`, lọc hai ngưỡng `cvat_seed_conf` hay `evaluate-prelabel`** | `src/annotabench/pipeline.py` | `prepare()`, `prepare_kitti()`, `assignments()`, `infer()`, `filter_predictions()`, `evaluate_run()`, `evaluate_prelabel()` | `.venv\Scripts\python.exe -m pytest tests/test_kitti.py tests/test_two_threshold.py tests/test_demo_and_prelabel_eval.py` |
| **Sửa quy trình cập nhật nhãn tham chiếu giữ nguyên task/bài người & lịch sử diff** | `src/annotabench/references.py` | `manifest_hash()`, `archive_reference()`, `current_audit()`, `revise_reference()` | `.venv\Scripts\python.exe -m pytest tests/test_references.py` |
| **Sửa giao tiếp CVAT REST, trạng thái Pilot/Final, chụp sớm `task_snapshots` hay kiểm tra khóa Final** | `src/annotabench/automation.py` | `CVAT`, `synchronize()`, `collect()`, `validate_seed_conf()`, `verify_final_lock()` | `.venv\Scripts\python.exe -m pytest tests/test_automation.py tests/test_c02d_workflow.py tests/test_c02e_collect.py tests/test_c02f_final_lock.py` |
| **Thêm/sửa tham số dòng lệnh CLI (`python -m annotabench.cli ...`)** | `src/annotabench/cli.py` | `main()` (8 subcommand: `prepare`, `prepare-kitti`, `assign`, `infer`, `import-cvat`, `export-cvat`, `evaluate-prelabel`, `evaluate`) | `.venv\Scripts\python.exe -m pytest tests/test_two_threshold.py tests/test_kitti.py tests/test_demo_and_prelabel_eval.py` |
| **Sửa máy chủ demo, watcher nền hoặc 3 công cụ hậu kiểm (`analyze_pilot`, `build_evidence`, `build_delivery`)** | `tools/serve.py`, `tools/watch_workflow.py`, `tools/analyze_pilot.py`, `tools/build_evidence.py`, `tools/build_delivery.py` | Từng script độc lập trong `tools/` | `.venv\Scripts\python.exe -m pytest tests/test_ops_tools.py tests/test_c02d_workflow.py tests/test_demo_and_prelabel_eval.py` |
| **Thay đổi trọng số model, `conf` / `cvat_seed_conf`, đơn giá VND hoặc số lần bootstrap** *(chỉ đổi trước khi khóa Final)* | `configs/automation.json`, `configs/benchmark.json` | JSON cấu hình thuần | `.venv\Scripts\python.exe -m pytest -q` |

---

## 4. Nếu Tôi Muốn Sửa Frontend (FE) thì Sửa ở Đâu?

Frontend sử dụng kiến trúc **buildless (HTML + CSS + JavaScript thuần)** nằm hoàn toàn trong **`src/annotabench/static/`** và được FastAPI phục vụ trực tiếp ở cuối file `src/annotabench/api.py` (`app.mount("/", StaticFiles(directory=STATIC, html=True))`).

> [!TIP]
> Khi sửa giao diện Frontend trong `src/annotabench/static/`, bạn **không cần cài đặt hay chạy `npm run build` / Webpack / Vite**. Chỉ cần tải lại trang trên trình duyệt (`Ctrl+F5` để xóa cache JS/CSS), sau đó chạy `.venv\Scripts\python.exe -m pytest -q` (cần có **Node.js** để 4 test JS kiểm tra DOM/VM không bị hỏng).

| Màn hình / Tính năng Frontend muốn sửa | Mở đúng file này | Vai trò & lưu ý khi sửa | Lệnh `pytest` kiểm tra |
|---|---|---|---|
| **Dashboard phân tích (`/`): bảng KPI 3 quy trình, dòng `cvat_seed_conf`, `Speedup`, 2 biểu đồ thanh, bảng `by_timeofday`/annotator/block, nút tải JSON/CSV, vẽ canvas & lớp phủ TP/FP/FN** | `src/annotabench/static/index.html`<br>`src/annotabench/static/app.js` | Giữ đúng các `id` (`#run`, `#class`, `#metrics`, `#bars`, `#speed-summary`, `#time-bars`, `#correction-bars`, `#timeofday-body`, `#annotator-timing-body`, `#block-timing-body`, `#download`, `#download-csv`, `#image`, `#workflow`, `#gt`, `#error-mode`, `#canvas`, `#image-metrics`) vì `tests/dashboard_check.js` kiểm tra trực tiếp. | `.venv\Scripts\python.exe -m pytest tests/test_dashboard_ui.py` |
| **Trang Workflow (`/workflow.html`): danh sách Bước 1 → Bước 2 cho `A1–A4`, cảnh báo watcher, link `Xem reference (A5)`, form `Xác nhận audit tham chiếu` và form `Khóa final` của `A5`** | `src/annotabench/static/workflow.html`<br>`src/annotabench/static/workflow.js` | `workflow.js` gọi `/automation/status`, tự poll mỗi 30 giây, giữ bản nháp `drafts` khi form đang nhập dở, và khóa các quyền quản trị theo role từ backend. | `.venv\Scripts\python.exe -m pytest tests/test_c02d_workflow.py tests/test_c02f_final_lock.py` |
| **Trang Timer (`/timer.html` & block timer nhúng dưới Dashboard): đồng hồ hoạt động, khóa 1 tab 10s, auto-pause > 5 phút, khôi phục `localStorage`, xuất CSV & gửi `/automation/timings`** | `src/annotabench/static/timer.html`<br>`src/annotabench/static/timer.js`<br>`src/annotabench/static/timer-identity.js` | Giữ nguyên hằng `LOCK_TTL_MS=10000`, `SLEEP_GAP_MS=300000`, cơ chế khóa `#annotator` cho `A1–A4` và khóa nút Resume khi đã có `finishedRecord`; `tests/timer_hardening_check.js` kiểm tra trực tiếp logic này. | `.venv\Scripts\python.exe -m pytest tests/test_c02c_timing.py tests/test_access.py` |
| **Trang Xem Tham chiếu chỉ đọc (`/reference.html`) dành riêng cho A5** | `src/annotabench/static/reference.html`<br>`src/annotabench/static/reference.js` | Hiển thị `Reference SHA256`, selector ảnh (gồm ảnh `0 bbox`) và vẽ bbox xanh lá trên `<canvas>` từ `/automation/reference/{split}`. | `.venv\Scripts\python.exe -m pytest tests/test_access_hardening.py` |
| **Trang Đăng nhập (`/login.html`)** | `src/annotabench/static/login.html`<br>`src/annotabench/static/login.js` | Gửi `POST /auth/login`, xóa trắng `#password` ngay sau phản hồi và chuyển hướng tới `/workflow.html`. | `.venv\Scripts\python.exe -m pytest tests/test_access.py tests/test_access_hardening.py` |
| **Lớp bảo vệ phiên & CSRF dùng chung cho mọi trang sau đăng nhập** | `src/annotabench/static/auth.js` | Kiểm tra `/auth/me`, ẩn phần tử `[data-manager]` nếu không phải `A5`, chặn mất dữ liệu timer chưa lưu khi 401 hoặc bấm Đăng xuất, tự chèn header `X-M49-CSRF` cho `POST`/`PUT`/`DELETE`. | `.venv\Scripts\python.exe -m pytest tests/test_access_hardening.py` |
| **Màu sắc, font chữ, khoảng cách, bảng, biểu đồ thanh, màu TP/FP/FN dùng chung toàn bộ Portal** | `src/annotabench/static/style.css` | CSS biến chuẩn (`--ink`, `--accent`, `.legend-tp`, `.legend-fp`, `.legend-fn`...); chỉnh một nơi sẽ áp dụng cho mọi trang. | `.venv\Scripts\python.exe -m pytest tests/test_dashboard_ui.py` |

---

## 5. Rà soát Ngôn ngữ Tài liệu Phục vụ Báo cáo & Demo

Qua kiểm tra toàn bộ repository (và bộ tài liệu bàn giao ở thư mục cha `M49_Full_Delivery/`), hiện trạng ngôn ngữ như sau:
1. **Đã hoàn toàn bằng tiếng Việt trong repo:** `README.md`, `START_HERE.txt`, `docs/protocol.md`, `docs/acceptance.md`, `docs/annotation-guide.md`, `docs/annotator-quickstart.md`, `docs/automation.md`, `docs/validation.md`, `docs/references.md`, `notebooks/Inference_Colab_Kaggle.ipynb`, `docs/PROJECT_STRUCTURE_BE_FE.md`.
2. **Đã tạo bản dịch tiếng Việt tham khảo:** [`docs/LICENSE_VI.md`](LICENSE_VI.md) dịch đầy đủ giấy phép MIT & điều khoản bên thứ ba (`ultralytics` AGPL-3.0, `BDD100K`, `KITTI`), giữ nguyên [`LICENSE`](../LICENSE) bản tiếng Anh để không làm gãy kiểm tra pháp lý/CI (`test_p2_hygiene.py`).
3. **Tài liệu Office tổng hợp & thuyết trình lưu ngoài repo (`../`):**
   - `../M49_Tong_Hop_Tai_Lieu_Du_An.docx`: gộp toàn bộ tài liệu kỹ thuật, cấu trúc BE/FE, hướng dẫn A1–A5 kèm **13 hình step-by-step**, đề cương demo và bản dịch giấy phép.
   - `../M49_Presentation.pptx`: bộ 16 slide thuyết trình 16:9 kèm Speaker Notes tiếng Việt.

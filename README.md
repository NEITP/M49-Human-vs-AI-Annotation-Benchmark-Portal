# M49 · AnnotaBench

Hệ thống benchmark ba quy trình gán nhãn **Manual**, **AI-prelabel** và **AI-assisted** trên tập ảnh giao thông đô thị (`BDD100K` và `KITTI 2D`) với taxonomy chuẩn 5 lớp (`car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`) và 4 tầng điều kiện cảnh (`day_clear`, `night_clear`, `adverse_weather`, `dense_occluded`). Portal xây dựng trên FastAPI với giao diện HTML/CSS/JavaScript buildless (giao diện **Hallmark Cobalt / Dusk** 3 tab), kho run JSON theo hash SHA-256, hỗ trợ inference CPU hoặc GPU cloud qua [`notebooks/Inference_Colab_Kaggle.ipynb`](notebooks/Inference_Colab_Kaggle.ipynb), hàm Nuclio [`nuclio-yolo-coco-bdd5/`](nuclio-yolo-coco-bdd5/) và runner huấn luyện downstream YOLO chống rò rỉ. Điểm vào nhanh xem tại [`START_HERE.txt`](START_HERE.txt).

## Trạng thái hệ thống

Hệ thống đã hoàn thiện các cổng kỹ thuật từ C-02a–f và các đợt nâng cấp W1–W5:

- **Quản lý truy cập & bảo mật:** Tài khoản CVAT riêng, RBAC phân tách `A1–A4` và `A5`, cookie phiên `HttpOnly`/`SameSite=Strict`, CSRF header `X-M49-CSRF` và [`cvat_gateway.py`](src/annotabench/cvat_gateway.py); annotator không thể truy cập nhãn tham chiếu hoặc dashboard đối chiếu.
- **Tham chiếu, Timing CVAT & Khóa Final:** Revision/audit tham chiếu theo SHA-256 qua `tools/revise_reference.py`; thời gian thao tác (`active_seconds`, `wall_seconds`) tự động tổng hợp vào `timings.csv` từ log sự kiện CVAT ClickHouse cho block đã `completed` và khóa chỉnh sửa sau `evaluated` (`409`); early `task_snapshots`, watcher health/log rotation, `block_order` và `verify_final_lock()`.
- **Ngưỡng vận hành & đa dataset:** Chế độ hai ngưỡng `conf` / `cvat_seed_conf` giữ snapshot confidence thấp để tính AP và lọc seed cho CVAT/correction; adapter `KITTI 2D` và lệnh `evaluate-prelabel` chấm AI độc lập.
- **Engine khoa học 5 lớp & 4 tầng:** Tổng hợp theo 4 tầng (`day_clear`, `night_clear`, `adverse_weather`, `dense_occluded`), phân loại 5 hành động sửa nhãn HITL (`accepted`, `resized`, `relabeled`, `deleted`, `added`), **Anchoring Bias Index**, **Inter-Annotator Agreement (IAA)** khi có overlap thực tế và bootstrap ghép cặp 95% CI.
- **Dashboard Hallmark Cobalt/Dusk & Telemetry:** Giao diện 3 tab (**Tổng quan**, **Soi nhãn**, **Chi phí**), chuyển đổi theme sáng Cobalt / tối Dusk, lớp phủ TP/FP/FN, lọc theo thành viên (`#annotator-filter`), soi 5 hành động HITL, so sánh 2 workflow song song, giả lập **Cost & ROI** theo quy mô và bảng **Thời gian thao tác từ ClickHouse CVAT (A5)** trên `/workflow.html`.
- **Downstream & Hậu kiểm:** Runner `downstream-export` / `downstream-train` cho YOLO26n/s kèm kiểm tra chống trùng filename/SHA-256 giữa train và val; ba công cụ hậu kiểm [`tools/analyze_pilot.py`](tools/analyze_pilot.py), [`tools/build_evidence.py`](tools/build_evidence.py), [`tools/build_delivery.py`](tools/build_delivery.py); Docker và CI, giấy phép MIT, Pillow 13.

Bằng chứng phần mềm hiện tại: **511 passed, 0 failed, 0 skipped, 1 warning** (25 file `test_*.py` + 2 script kiểm tra Node JS + **1 bộ E2E headless Chrome** `tests/e2e_portal.mjs` trên Desktop `1440px` và Mobile `375px`); **GitHub Actions CI** trên repo `M49` chạy tự động pytest, Chrome E2E và Docker build trên Python 3.12 / Node 20; CVAT thật trong sandbox cô lập có sai số bbox **0.0 px**; đồng thời hỗ trợ chế độ xem cục bộ chỉ đọc `--local-review` cho các run `real` lưu sẵn trong `artifacts/runs/`. Chi tiết và giới hạn xem tại [`docs/validation.md`](docs/validation.md), [`docs/performance-benchmark.md`](docs/performance-benchmark.md) và [`deliverables/tai-lieu-kiem-thu.md`](deliverables/tai-lieu-kiem-thu.md). Các bước chưa kiểm chứng thực tế gồm đăng nhập từ máy khách Tailscale khác mạng, audit thực tế của A5 qua quy trình Pilot/Final mới, cụm Nuclio COCO-BDD5 sản xuất, bộ KITTI thật và huấn luyện downstream thật.

![Sơ đồ kiến trúc M49 AnnotaBench](deliverables/so-do-kien-truc.svg)

## Xem nhanh Demo cục bộ (`--demo`) & Xem kết quả thật (`--local-review`)

Chạy từ thư mục gốc repository (nơi chứa `pyproject.toml`) trên PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```

Mở `http://127.0.0.1:8000`. Chế độ `--demo` chỉ chạy trên loopback, tạo fixture tổng hợp cô lập ở `artifacts/demo/` và chỉ cho đọc run `synthetic_fixture`. Chế độ này chặn thao tác ghi, run `real` và các endpoint tham chiếu; số liệu tổng hợp chỉ dùng để kiểm tra phần mềm. Không chạy `tools/create_fixture.py` trực tiếp tại workspace có dữ liệu thật.

Khi máy cục bộ đã có sẵn các run đánh giá thật (`data_kind = "real"`) trong `artifacts/runs/` và ảnh tương ứng trong `artifacts/images/`, có thể mở chế độ xem cục bộ chỉ đọc mà không cần khởi động CVAT (không commit nội dung `artifacts/`):

```powershell
.\.venv\Scripts\python.exe tools/serve.py --local-review --port 8000
```

Chế độ `--local-review` chỉ chạy trên loopback, chỉ đọc, chặn mọi `POST`/`PUT`/`DELETE` và chặn `/automation/reference*`, chỉ khác `--demo` ở chỗ cho phép mở xem các run `data_kind = "real"` trong `artifacts/runs/`.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Cần **Node.js** để chạy 2 script kiểm tra JavaScript Auth/Dashboard (`tests/*.js`), tránh bị bỏ qua. Dependency Pillow là `>=13,<14`. GitHub Actions tại [`.github/workflows/ci.yml`](.github/workflows/ci.yml) chạy tự động trên Python 3.12 và Node 20 (đã kiểm chứng xanh trên `main` và `pull_request`).

## CLI đa dataset, Đánh giá & Downstream (`10 subcommand`)

Các lệnh dùng `python` của môi trường đã cài package. Chỉ chạy khi có dữ liệu hợp lệ và quyền sử dụng dataset. Chọn **một** lệnh chuẩn bị dataset (`prepare` hoặc `prepare-kitti`) cho mỗi thí nghiệm và không ghi đè bộ đang thu bài:

```powershell
python -m annotabench.cli prepare --labels inputs/bdd100k_labels_images_val.json --images artifacts/images --output artifacts/data --pilot 12 --final 48 --seed 17
python -m annotabench.cli prepare-kitti --labels-dir inputs/kitti/label_2 --images inputs/kitti/image_2 --output artifacts/data --pilot 12 --final 48 --seed 17 --van-policy exclude --skip-dontcare-images
python -m annotabench.cli assign --reference artifacts/data/final.reference.json --output artifacts/data/assignments.json
python -m annotabench.cli infer --reference artifacts/data/final.reference.json --images artifacts/images --weights inputs/yolo11n.pt --output artifacts/cloud/ai_prelabel.json --device cpu --conf 0.05 --nms-iou 0.7 --imgsz 640
python -m annotabench.cli export-cvat --annotations artifacts/cloud/ai_prelabel.json --output artifacts/prelabels_cvat.zip
python -m annotabench.cli import-cvat --reference artifacts/data/final.reference.json --exports inputs/manual_A1.json inputs/manual_A2.json inputs/manual_A3.json inputs/manual_A4.json --output artifacts/manual.json --confirm-complete
python -m annotabench.cli import-cvat --reference artifacts/data/final.reference.json --exports inputs/assisted_A1.json inputs/assisted_A2.json inputs/assisted_A3.json inputs/assisted_A4.json --output artifacts/ai_assisted.json --confirm-complete
python -m annotabench.cli evaluate-prelabel --reference artifacts/data/final.reference.json --ai-prelabel artifacts/cloud/ai_prelabel.json --config configs/benchmark.json --inference-metadata artifacts/cloud/ai_prelabel.json.metadata.json --output artifacts/prelabel-evaluation.json --seed-conf 0.25
python -m annotabench.cli evaluate --reference artifacts/data/final.reference.json --manual artifacts/manual.json --ai-prelabel artifacts/cloud/ai_prelabel.json --ai-assisted artifacts/ai_assisted.json --config configs/benchmark.json --timings artifacts/timings.csv --inference-metadata artifacts/cloud/ai_prelabel.json.metadata.json --output artifacts/runs
python -m annotabench.cli downstream-export --train inputs/train.json --val inputs/val.json --images artifacts/images --output artifacts/downstream/export
python -m annotabench.cli downstream-train --manual inputs/manual.train.json --ai-prelabel inputs/ai.train.json --ai-assisted inputs/assisted.train.json --val inputs/val.json --images artifacts/images --output artifacts/downstream/benchmark --weights inputs/yolo26n.pt --epochs 40 --imgsz 640 --seeds 17,23,31 --device cpu
```

- **Chuẩn bị BDD100K (`prepare`):** Đọc JSON record `name`/`labels`/`category`/`box2d`, hợp nhất về 5 lớp chuẩn (`person` → `pedestrian`, `truck`/`bus`/`train` → `heavy_vehicle`, `bicycle`/`motorcycle`/`rider`/`motor` → `two_wheeler`), loại hộp `crowd`/`iscrowd` và phân tầng 4 stratum.
- **Chuẩn bị KITTI 2D (`prepare-kitti`):** Hỗ trợ `--van-policy exclude|car|heavy_vehicle` (mặc định `exclude`). KITTI không có `traffic_light`; `Tram`, `Person_sitting`, `Misc` bị loại; vùng `DontCare` chỉ được đếm (hoặc loại cả ảnh nếu bật `--skip-dontcare-images`).
- **Suy luận & Trọng số (`infer`, `downstream-train`):** Cần cài thêm dependency tùy chọn `.[inference]`. Cấu hình [`configs/automation.json`](configs/automation.json) và notebook cloud mặc định `yolo11n.pt`; runner `downstream-train` mặc định `yolo26n.pt` (có thể chọn `yolo26s.pt`). Runner downstream kiểm tra không trùng filename/SHA-256 giữa train và val; nhóm vẫn cần tách dữ liệu theo scene và kiểm tra nguồn checkpoint.
- **Hai ngưỡng & Đánh giá (`evaluate`, `evaluate-prelabel`):** Khi bật hai ngưỡng, cấu hình `inference.cvat_seed_conf` trong `configs/automation.json` trước khi khóa Final (`conf <= cvat_seed_conf <= 1`), truyền `--prelabel-seed` vào `evaluate`. `evaluate-prelabel` chỉ chấm AI độc lập, không thay thế benchmark ba workflow.

## Vận hành nhóm 5 người & Công cụ hậu kiểm

Thực hiện sau khi người phụ trách cho phép thao tác tài khoản, CVAT và script vận hành:

1. `tools/provision_team.py`: tạo tài khoản riêng A1–A4, gán task/job và đăng ký tài khoản quản lý ở vai A5; giữ credential cục bộ, không đưa vào gói bàn giao.
2. `tools/start_private_access.ps1` và `tools/start_workflow.ps1`: chạy portal, `cvat_gateway.py` (qua Tailscale Serve) và watcher Pilot/Final. Annotator tác nghiệp theo [`docs/annotator-quickstart.md`](docs/annotator-quickstart.md) (thời gian được tự động đồng bộ từ CVAT ClickHouse, không cần bật timer thủ công); A5 có thể bấm **Đồng bộ log ClickHouse (A5)** trên `/workflow.html` hoặc để `--step all` / `--step telemetry` cập nhật `timings.csv` từ các block đã `completed`.
3. A5 dùng liên kết **Ground truth Pilot/Final** trên Workflow để tải/cập nhật COCO JSON và soi nhãn, rồi xác nhận audit đúng revision. Công cụ `tools/revise_reference.py` vẫn hỗ trợ revision ngoại tuyến. **Phân quyền** cho phép quản lý allowlist Portal bằng username/ID CVAT.
4. `tools/analyze_pilot.py`: quét ngưỡng trên snapshot Pilot (mặc định chặn Final); `tools/build_evidence.py`: lập sổ bằng chứng/hash và bảng kết quả từ `result.json` có sẵn.
5. `tools/build_delivery.py`: đóng gói ZIP theo allowlist, quét bí mật fail-closed và sinh `SHA256SUMS.json` mới:

```powershell
python tools/build_delivery.py --workspace . --output delivery.zip --include-file START_HERE.txt
```

Xem chi tiết toàn bộ quy trình và cờ công cụ tại [`docs/automation.md`](docs/automation.md).

## Bộ tài liệu, sơ đồ kiến trúc & báo cáo (`deliverables/`)

Thư mục [`deliverables/`](deliverables/README.md) lưu giữ bộ tài liệu đặc tả/thiết kế/kiểm thử, sơ đồ kiến trúc hiện hành và báo cáo lưu trữ lịch sử v1.0:

- [`deliverables/dac-ta-he-thong.md`](deliverables/dac-ta-he-thong.md): Đặc tả bài toán, 5 ca sử dụng (`T1–T5`), điều kiện nghiệm thu và phạm vi `--demo` / `--local-review`.
- [`deliverables/thiet-ke-he-thong.md`](deliverables/thiet-ke-he-thong.md): Kiến trúc hệ thống, luồng dữ liệu từ ảnh đến báo cáo và cách đọc chỉ số.
- [`deliverables/tai-lieu-kiem-thu.md`](deliverables/tai-lieu-kiem-thu.md): Hướng dẫn kiểm thử, kết quả 497 passed, trạng thái GitHub Actions CI và giới hạn bằng chứng.
- Sơ đồ kiến trúc: [`deliverables/so-do-kien-truc.svg`](deliverables/so-do-kien-truc.svg) · [`deliverables/so-do-kien-truc.png`](deliverables/so-do-kien-truc.png) · [`deliverables/so-do-kien-truc.mmd`](deliverables/so-do-kien-truc.mmd) · [`deliverables/so-do-kien-truc.dot`](deliverables/so-do-kien-truc.dot).
- [`deliverables/reports/`](deliverables/README.md): Lưu trữ lịch sử giai đoạn v1.0 (mô hình 4 lớp / Timer web cũ), gồm [`SUMMARY_A1_A4_Phan_Cong.md`](deliverables/reports/SUMMARY_A1_A4_Phan_Cong.md), [`CROSS_SCENARIO_SUMMARY.md`](deliverables/reports/CROSS_SCENARIO_SUMMARY.md) và [`cross_scenario_summary.json`](deliverables/reports/cross_scenario_summary.json).

## Docker, Giấy phép & Danh mục tài liệu

- **Container:** [`Dockerfile`](Dockerfile) dùng Python 3.12-slim, user không đặc quyền `annotabench` và healthcheck `/health`; [`compose.yaml`](compose.yaml) bind portal về `127.0.0.1:8000` và mount `./artifacts`, `./configs:ro`, `./docs:ro`. Chưa chạy `docker build` thực tế trong phiên bàn giao.
- **Giấy phép:** [`LICENSE`](LICENSE) là MIT cho mã dự án (bản dịch tham khảo ở [`docs/LICENSE_VI.md`](docs/LICENSE_VI.md)). Optional `ultralytics` (`[inference]`) tuân theo AGPL-3.0; dataset `BDD100K`/`KITTI` và trọng số model giữ điều khoản riêng.

| Tài liệu | Nội dung chính |
| --- | --- |
| [`START_HERE.txt`](START_HERE.txt) | Điểm vào nhanh, lệnh chạy `--demo` / `--local-review`, kiểm thử và tổng quan tài liệu |
| [`nuclio-yolo-coco-bdd5/README.md`](nuclio-yolo-coco-bdd5/README.md) | Hàm Nuclio prelabel 5 lớp COCO → BDD5 cho CVAT và xác thực SHA-256 checkpoint |
| [`deliverables/README.md`](deliverables/README.md) | Bộ tài liệu đặc tả, thiết kế, kiểm thử, sơ đồ kiến trúc hiện hành và lưu trữ lịch sử v1.0 |
| [`docs/annotator-quickstart.md`](docs/annotator-quickstart.md) | Hướng dẫn tác nghiệp nhanh AG-02 cho A1–A4 và checklist vận hành cho A5 |
| [`docs/annotation-guide.md`](docs/annotation-guide.md) | Quy ước 5 lớp chuẩn, 4 stratum và quy tắc vẽ/kiểm tra bounding box |
| [`docs/protocol.md`](docs/protocol.md) | Thiết kế thí nghiệm, công thức matching/AP/correction/Anchoring Bias/IAA/chi phí & downstream |
| [`docs/automation.md`](docs/automation.md) | Vận hành CVAT, RBAC, ClickHouse telemetry, khóa Final và công cụ hậu kiểm |
| [`docs/openapi.json`](docs/openapi.json) | Đặc tả OpenAPI 3.1 xuất tự động từ FastAPI kèm kiểm tra chống lệch schema |
| [`docs/architecture-diagrams.md`](docs/architecture-diagrams.md) | 5 sơ đồ Mermaid (kiến trúc, RBAC fail-closed, vòng đời, HITL/confusion, xác minh SHA-256 3 lớp) |
| [`docs/performance-benchmark.md`](docs/performance-benchmark.md) | Benchmark pipeline Pilot/Final, độ trễ API cold/warm LRU và tải đồng thời k6 (20 VUs) |
| [`docs/defense-runbook.md`](docs/defense-runbook.md) | Kịch bản demo bảo vệ 10–12 phút, demo phát hiện chỉnh sửa artifact và Q&A |
| [`docs/validation.md`](docs/validation.md) | Nhật ký kiểm chứng tự động, trạng thái CI và các phần chưa kiểm chứng |
| [`docs/acceptance.md`](docs/acceptance.md) | Checklist nghiệm thu tổng thể và trạng thái bàn giao |
| [`docs/PROJECT_STRUCTURE_BE_FE.md`](docs/PROJECT_STRUCTURE_BE_FE.md) | Bản đồ cấu trúc Backend, Frontend buildless và điểm cần sửa |
| [`docs/references.md`](docs/references.md) | Nguồn tài liệu chính thức (paper, toolkit, COCOeval, CVAT/Nuclio, Ultralytics, FastAPI) |
| [`docs/LICENSE_VI.md`](docs/LICENSE_VI.md) | Bản dịch tiếng Việt tham khảo cho `LICENSE` và điều khoản bên thứ ba |

## Ground truth và phân quyền trên Portal

Đăng nhập bằng tài khoản A5, mở **Quy trình CVAT** rồi chọn **Ground truth Pilot** hoặc **Ground truth Final**. Chọn tệp COCO JSON, nhập nguồn/lý do cập nhật và bấm **Lưu ground truth**; máy chủ giới hạn toàn bộ yêu cầu ở 20 MiB, gồm nhãn và ghi chú. JSON cần có `images`, `categories`, `annotations`; category ID 1–5 lần lượt là `car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`. Bbox dùng `[x, y, width, height]`, nằm trong ảnh. Ảnh gốc phải có sẵn trong thư mục `ANNOTABENCH_IMAGES`; form chỉ tải nhãn JSON.

Bản đầu được lưu tại `artifacts/data/{split}.reference.json`. Khi cập nhật, ảnh/metadata/taxonomy phải giữ nguyên; bản cũ và lịch sử được lưu theo hash trong `artifacts/automation/{split}/references/`. Tải lên không thay cho human audit: soi nhãn rồi xác nhận ở Workflow. Form từ chối thay đổi sau khi split đã `evaluated`, hoặc Pilot đã khóa Final, và từ chối ghi đè nếu phiên bản đã đổi từ lúc mở trang.

Trong **Phân quyền**, A5 thêm/sửa/gỡ tài khoản bằng username và ID CVAT đã có, chọn A1–A5 rồi lưu. Mỗi vai trò A1–A4 gắn với đúng một tài khoản; có thể có nhiều A5. A1–A4 chỉ xem block của vai trò được giao; A5 được xem benchmark, ground truth, audit và đồng bộ telemetry. Quyền được kiểm tra ở API; thay đổi/gỡ quyền thu hồi phiên cũ, kể cả khi sau đó đổi về vai trò ban đầu. Người đang thao tác phải giữ quyền A5 của mình. Trang này quản lý allowlist Portal (`ANNOTABENCH_ACCESS`), không tạo tài khoản hoặc nâng quyền CVAT; A1–A4 vẫn cần nhóm `worker` trên CVAT.

Xuất downstream kiểm tra cả hash nội dung ảnh thực tế giữa train/validation, từ chối ảnh trùng tên hoặc trùng tên nhãn sau khi bỏ phần mở rộng, và yêu cầu thư mục dataset đầu ra mới để tránh trộn dữ liệu với lượt trước. Script gộp CSV timing cũ đã bỏ; `timings.csv` được đồng bộ từ telemetry CVAT.

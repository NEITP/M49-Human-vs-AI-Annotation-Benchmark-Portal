# Tự động hóa CVAT, Telemetry và Benchmark M49

Hệ thống kết hợp CVAT REST API với Portal FastAPI để điều phối khép kín từ chuẩn bị dữ liệu, suy luận AI, thu bài annotator, đồng bộ thời gian thao tác từ ClickHouse CVAT, đánh giá khoa học tới đóng gói bàn giao. Năng lực phần mềm đã được kiểm chứng tự động (**503 passed**) không đồng nghĩa đã hoàn tất thu bài hoặc audit thí nghiệm người thật.

**Nguyên tắc bất biến:** Không tự đánh dấu job hoàn tất; không tạo timing giả; không coi nhãn AI là công người; không ghi đè nhãn người; không cho `A1–A4` thấy reference hoặc telemetry/dashboard; chỉ ghi `timings.csv` từ ClickHouse khi job của block đã `completed` và khóa chỉnh sửa sau `evaluated`.

### Quy tắc vận hành sau rà soát

- Đăng nhập bằng đúng tên CVAT, kể cả chữ hoa/thường. Portal phân biệt lỗi xác thực (401), giới hạn tần suất (429) và CVAT không sẵn sàng (503).
- Khi dùng Docker Compose, Portal gọi CVAT qua `http://host.docker.internal:8080` và gửi Host `localhost:8080` cho Traefik. Đổi `ANNOTABENCH_CVAT` nếu dùng địa chỉ nội bộ khác và `ANNOTABENCH_CVAT_PUBLIC` cho liên kết trình duyệt. Cổng CVAT phải truy cập được từ mạng container. Phiên vận hành phải khớp origin nội bộ.
- Đồng bộ thời gian chỉ dùng sự kiện của người được giao job, ưu tiên `user_id`, đối chiếu tên khi thiếu ID. Không tính sự kiện không rõ danh tính. Mỗi job cần thời gian dương trước khi chốt block. Nếu bản xuất thiếu cột danh tính, đồng bộ dừng và giữ CSV cũ. Với split chưa đánh giá đã có timing từ phiên bản cũ, đồng bộ lại trước khi chấm.
- Import từ `member_assignments.active_time_sec` giữ thời gian thao tác. Nguồn này không đo tổng thời gian phiên nên CSV để trống `wall_seconds` và ghi `wall_source=unavailable`. JSON trả null, Dashboard hiển thị N/A. Với run nhập cũ, Dashboard ẩn giá trị wall sao chép từ active, tệp gốc vẫn giữ số liệu lịch sử.
- Portal, CLI và watcher dùng khóa ghi theo split. Sau `evaluated`, automation trả trạng thái đã lưu, từ chối đồng bộ timing và khóa sửa ground truth. Pilot cũng khóa sửa khi đã có khóa Final. Khóa Final bắt buộc đủ hash của checkpoint, benchmark, manifest, phân công và hướng dẫn. Khóa cũ thiếu hash bị từ chối. Cần A5 đối chiếu lại đầu vào gốc trước khi lập thí nghiệm mới.
- Để chạy lại suite từ ZIP bàn giao, giải nén rồi đứng tại thư mục gốc gói (chứa `pyproject.toml`, `.github/workflows/ci.yml` và `nuclio-yolo-coco-bdd5/`). Cài `.[test]` trong môi trường riêng và chạy `python -m pytest -q` với Node.js có trong PATH.

## 1. Môi trường và chạy Demo cục bộ

Từ thư mục gốc repository (chứa `pyproject.toml`, Python 3.10+, Pillow `>=13,<14`, Node.js cho kiểm thử JS):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```

Chế độ `--demo` chỉ chạy loopback, chỉ đọc `synthetic_fixture` từ thư mục cô lập `artifacts/demo/`, chặn run `real`, chặn endpoint reference và mọi thao tác `POST`/`PUT`/`DELETE`. Không chạy `tools/create_fixture.py` trực tiếp tại workspace đang chứa dữ liệu thật. Tính năng `infer` và `downstream-train` cần cài thêm gói tùy chọn `.[inference]` sau khi được người phụ trách cho phép.

## 2. Tài khoản riêng, RBAC và truy cập nhóm

Các script vận hành dưới đây chỉ dành cho người phụ trách sau khi được cho phép; không chạy đồng thời hai thao tác ghi trên cùng một split:

- `tools/provision_team.py`: dùng phiên quản trị CVAT hiện có (`.cvat-session.json`), tạo 4 tài khoản `m49_a1`..`m49_a4` nhóm `worker`, gán quyền sở hữu task/job tương ứng và đăng ký tài khoản quản trị ở vai `A5` trong `artifacts/automation/access.json`. Lưu credential cục bộ trong `.team-credentials.json` với phân quyền chặt, không in ra log hay đưa vào gói bàn giao.
- `tools/start_private_access.ps1`: khởi chạy portal (`:8000`) và `annotabench.cvat_gateway:app` (`:18080`) trên loopback, công bố HTTPS qua Tailscale Serve (`:443` và `:8443`). Không đưa hostname tailnet thật vào tài liệu công khai.
- `src/annotabench/cvat_gateway.py`: reverse proxy tới CVAT, chặn tự đăng ký `/api/auth/register`, tách cookie portal và kiểm tra `Origin` để bảo vệ credential. Kiểm thử gateway bằng mock chưa thay thế kiểm tra đăng nhập thực tế từ máy khách Tailscale khác mạng (`C-02b`).
- `tools/connect_cvat.py --page <browserPageId>`: trích xuất cookie phiên CVAT cục bộ đã đăng nhập (chỉ domain `localhost`) lưu nguyên tử vào `artifacts/automation/.cvat-session.json` mà không in bí mật ra màn hình.

```powershell
.\.venv\Scripts\python.exe tools/provision_team.py
powershell -ExecutionPolicy Bypass -File tools/start_private_access.ps1
powershell -ExecutionPolicy Bypass -File tools/start_workflow.ps1
```

## 3. Watcher và trạng thái

`tools/start_workflow.ps1` khởi động portal và watcher cho cả `pilot` và `final` (hỗ trợ `-Port 8001` khi không dùng private access, hoặc `-NoWatchers` để chỉ chạy portal). Private access yêu cầu port `8000`.

- Watcher (`tools/watch_workflow.py`) giữ khóa tệp OS `.watch.lock` chống chạy trùng, kiểm tra định kỳ mỗi 30 giây và tự dừng sau khi split đạt `evaluated` hoặc khi có tệp `STOP` trong `artifacts/automation/<split>/`.
- `artifacts/automation/<split>/watcher.json` lưu heartbeat và mã thoát; quá 120 giây không cập nhật trên `/workflow.html` được đánh dấu `stale` (`Cảnh báo watcher`).
- `watch.log` tự xoay sang `watch.log.1` khi vượt 2 MiB trước lượt xử lý kế tiếp; log launcher tách riêng tại `launcher.log` / `launcher-error.log`.

## 4. Quy trình Pilot → Final

1. **Chuẩn bị và plan:** Dùng `cli.py prepare` (BDD100K) hoặc `prepare-kitti` (KITTI 2D), tiếp theo `assign`. Bước `plan` tạo 8 task mỗi split (`A1–A4` × `manual`/`ai_assisted`) kèm `block_order` đối trọng (`A1`/`A3` làm `manual` trước, `A2`/`A4` làm `ai_assisted` trước).
2. **Infer:** Đọc `configs/automation.json`, chạy model một lần và lưu snapshot cùng metadata/hash. Chỉ tái sử dụng snapshot khi hash manifest, cấu hình inference và checksum model khớp hoàn toàn; không đổi snapshot trong khi Pilot đang thu bài.
3. **Sync và chụp sớm `task_snapshots`:** `manual` bắt đầu từ task trống; `ai_assisted` seed hộp AI (hoặc bản lọc `cvat_seed_conf`) đúng một lần khi job còn trạng thái `new`, không upload reference lên CVAT. Trong bước `collect`, mọi task đã `completed` được chụp sớm nhãn và SHA-256 vào `submissions/task_snapshots`; nếu phát hiện task bị sửa sau khi đã chụp snapshot, pipeline báo lỗi và dừng để điều tra.
4. **Reference revision & audit (`C-02a`):** `A5` mở `/reference.html?split=pilot|final`, kiểm tra thực tế và xác nhận audit đúng SHA-256 hiện hành. Nếu cần chỉnh sửa nhãn tham chiếu mà vẫn giữ task/bài người (cùng ảnh và taxonomy), dùng:
   ```powershell
   .\.venv\Scripts\python.exe tools/revise_reference.py --split pilot --candidate inputs/pilot.reference.revised.json --reviewer A5 --notes "Pilot reference review"
   ```
   Lệnh này lưu bản cũ theo phiên bản và vô hiệu hóa audit cũ để bắt buộc `A5` audit lại bản mới.
5. **Làm bài trên CVAT & ghi nhận timing tự động:** Annotator mở job CVAT trực tiếp từ `/workflow.html` theo đúng thứ tự Bước 1 → Bước 2; thời gian thao tác chủ động (`active_seconds`) và tổng thời gian phiên (`wall_seconds`) được lấy tự động từ log sự kiện CVAT (ClickHouse) qua `/api/events/export`, không còn dùng timer thủ công trên trình duyệt.
6. **Thu bài & Đánh giá (`collect`, `evaluate`):** Chỉ thu bài khi đủ job `completed`; chuẩn hóa COCO export về ID reference (yêu cầu đủ cả ảnh 0 bbox). Khi chạy `--step all` và thiếu `timings.csv`, pipeline tự gọi `sync_cvat_telemetry()` để đồng bộ từ ClickHouse trước khi kiểm tra `missing_timing_blocks()`; nếu vẫn thiếu sẽ báo `waiting_for_measured_timings` kèm `missing_blocks`. Sau khi split đạt `evaluated`, API khóa đồng bộ telemetry/timing (`409 Conflict`).
7. **Duyệt Pilot & Khóa Final (`C-04`):** Trên `/workflow.html`, `A5` duyệt Pilot đã `evaluated` và bấm **Khóa final** để ghi `artifacts/automation/final-lock.json` gồm cấu hình inference, đường dẫn/SHA-256 weights, `configs/benchmark.json`, `assignments.json`, `docs/annotation-guide.md` và manifest ảnh/taxonomy Final. `verify_final_lock()` đối chiếu toàn bộ các hash này trước khi chạy Final.
8. **Final & Dashboard:** Watcher tự tiếp tục với Final sau khi có `final-lock.json`. Dashboard `/` (3 tab **Tổng quan**, **Soi nhãn**, **Chi phí**) chỉ dành cho `A5`.

## 5. Tùy chọn hai ngưỡng cho Final (`cvat_seed_conf`)

Trước khi khóa Final, dùng kết quả Pilot để quyết định có đặt `inference.cvat_seed_conf` trong `configs/automation.json` hay không (`conf <= cvat_seed_conf <= 1`, hữu hạn và dương).

- Automation giữ `ai_prelabel.json` (ngưỡng `conf` thấp) để tính `COCO AP` cho `metrics.ai_prelabel`, đồng thời tạo `ai_prelabel_seed.json` (lọc tại `cvat_seed_conf`) để seed CVAT và tính correction/hành động sửa nhãn HITL.
- Kết quả JSON ghi thêm `ai_prelabel_operating` ở ngưỡng seed. Khi chạy CLI `evaluate` thủ công cho chế độ hai ngưỡng, truyền `--prelabel-seed` và đặt `cvat_seed_conf` tương ứng trong cấu hình benchmark.

## 6. Đồng bộ ClickHouse Telemetry & ghi `timings.csv` (A5 / `--step all`)

Endpoint `POST /automation/telemetry/{split}/sync` (`split` là `pilot` hoặc `final`) và CLI `--step telemetry` (cũng tự chạy khi thiếu `timings.csv` trong `--step all`) trích xuất sự kiện thao tác CVAT từ `/api/events/export` để tổng hợp thời gian chính thức theo block:

- **Bảo mật & Phân quyền:** Yêu cầu phiên `A5`, cùng `Origin` và header `X-M49-CSRF`; bị chặn ở `--demo` và `--local-review` (`403`). Credential CVAT đọc hoàn toàn ở phía server qua `ANNOTABENCH_CVAT` (mặc định `http://localhost:8080`) và `ANNOTABENCH_CVAT_CREDENTIALS` (mặc định `artifacts/automation/.cvat-session.json`); nếu payload gửi lên chứa `username`, `password`, `token`, `cvat_url`... server từ chối `422`.
- **Tham số & Mã lỗi:** Body JSON tùy chọn `{"idle_cutoff_sec": 60}` với ngưỡng hữu hạn trong `(0, 600]`. Trả `409` nếu split chưa sync task hoặc đã ở trạng thái `evaluated` (khóa timing bất biến); trả `502` nếu CVAT events/export lỗi hoặc mất kết nối.
- **Đầu ra:** Ghi nguyên tử vào `artifacts/automation/<split>/telemetry.json` (gồm `synced_at`, `idle_cutoff_sec`, `synced_tasks`, `recorded_blocks`, `timing_source: "cvat_clickhouse"` và danh sách `blocks` với `clickhouse_seconds`, `wall_seconds`, `job_status`, `job_states`, `idle_gaps_skipped`, `recorded_to_timings`). Với các block có mọi job đều `completed` và `active_seconds > 0`, hệ thống tự động ghi nguyên tử `artifacts/automation/<split>/timings.csv` (kèm `session_id` UUID5 tất định theo `task_id` và `block`) làm đầu vào trực tiếp cho `evaluate_run()`.

## 7. Chạy riêng từng bước & Downstream YOLO

Chạy thủ công từng bước automation (chỉ khi không có watcher đang chạy cùng split):

```powershell
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step plan
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step infer
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step all
```

Các step hợp lệ: `plan`, `infer`, `sync`, `collect`, `telemetry`, `evaluate`, `all`. Để chuẩn bị gói ảnh chạy GPU cloud (không chứa nhãn tham chiếu), dùng `tools/make_cloud_bundle.py` cùng [`notebooks/Inference_Colab_Kaggle.ipynb`](../notebooks/Inference_Colab_Kaggle.ipynb).

Để đánh giá chất lượng downstream trên tập validation độc lập (yêu cầu cài `.[inference]` và đã tách tập train/val hợp lệ):

```powershell
python -m annotabench.cli downstream-export --train inputs/train.json --val inputs/val.json --images inputs/images --output artifacts/downstream/export
python -m annotabench.cli downstream-train --manual inputs/manual.train.json --ai-prelabel inputs/ai.train.json --ai-assisted inputs/assisted.train.json --val inputs/val.json --images inputs/images --output artifacts/downstream/benchmark --weights inputs/yolo26n.pt --epochs 40 --imgsz 640 --seeds 17,23,31 --device cpu
```

`downstream-export` và `downstream-train` mặc định từ chối nếu phát hiện trùng `file_name` hoặc `sha256` ảnh giữa train và val; nhóm vẫn cần tách theo scene/video và kiểm tra nguồn checkpoint (`yolo26n.pt` hoặc `yolo26s.pt`).

## 8. Công cụ hậu kiểm, lập bằng chứng và đóng gói bàn giao

Ba công cụ chạy độc lập, chỉ đọc dữ liệu có sẵn và ghi ra tệp đích mới ngoài vùng dữ liệu nguồn:

```powershell
python tools/analyze_pilot.py --reference artifacts/data/pilot.reference.json --prelabel artifacts/automation/pilot/ai_prelabel.json --thresholds .05,.10,.25,.50 --output-json pilot-analysis.json --output-md pilot-analysis.md
python tools/build_evidence.py --workspace . --mode preflight --split final --output-json evidence.json --output-md evidence.md
python tools/build_delivery.py --workspace . --output delivery.zip
```

- `analyze_pilot.py`: thống kê số hộp, tỷ lệ giảm hộp, ảnh 0 bbox, phân bố lớp và Precision/Recall/F1 theo ngưỡng trên Pilot (truyền thêm `--assisted` để tính correction baseline). Mặc định chặn quét ngưỡng trên `final`; chỉ mở khi có `--allow-posthoc-analysis` phục vụ phân tích hậu nghiệm.
- `build_evidence.py`: lập sổ bằng chứng hash byte (`file_sha256`) và hash JSON chuẩn hóa (`canonical_json_sha256`) theo allowlist; `--mode preflight` kiểm tra đủ hồ sơ và audit hiện hành; `--mode final --run-dir <run-directory> --results-md results.md` trích xuất bảng kết quả từ `result.json`, giữ nguyên `N/A` khi thiếu số liệu.
- `build_delivery.py`: chỉ đóng gói mã nguồn, tài liệu, cấu hình, test, notebook và `.github` theo allowlist; từ chối fail-closed nếu phát hiện symlink, tên file cấm (`.cvat-session.json`, `.team-credentials.json`, `private-access.json`, `.env`, `*.pem`, `*.key`) hoặc nội dung nhạy cảm (tailnet hostname, đường dẫn cá nhân Windows, token, cookie phiên, private key) rồi tạo `SHA256SUMS.json` mới. Có thể thêm `--include-run <hex_run_dir>` hoặc `--include-file <report>` (đặt trong `delivery_runs/` và `delivery_reports/`, vẫn chịu quét đầy đủ).

## 9. Nhập dữ liệu 200 ảnh từ nhánh `main` & chế độ `--local-review`

Khi cần tái lập và phân tích lại bộ 200/200 ảnh BDD100K đã thu thập trên nhánh `origin/main` (`backend/data/m49_portal.db` + `curated/images/` + `gt_sealed.dat`) bằng engine chuẩn hóa của nhánh hiện tại:

```powershell
.\.venv\Scripts\python.exe tools/import_from_main.py --git-ref origin/main --evaluate --confirm-reference-audit
.\.venv\Scripts\python.exe tools/serve.py --local-review --port 8000
```

- `import_from_main.py` giải nén an toàn dữ liệu từ `origin/main` (hoặc `--source-dir`), đối chiếu `gt_sealed.dat` và kích thước ảnh, chuyển `[x1, y1, x2, y2]` → COCO `[x, y, width, height]` (clamp minh bạch hộp vượt biên và ghi vết vào `import_stats.clipped_boxes`), đổi `ai_human` → `ai_assisted`, ẩn danh hóa `member_id` thành `A1`..`A5` trong `timings.csv`, xuất thêm `val_100.reference.json` không trùng lặp cho downstream và ghi tất cả vào `artifacts/` (được gitignore). Yêu cầu truyền tường minh `--confirm-reference-audit` khi chạy `--evaluate`.
- `serve.py --local-review` bật `ANNOTABENCH_LOCAL_REVIEW=1` chỉ trên loopback (`127.0.0.1`/`::1`/`localhost`), chặn mọi thao tác ghi (`403`) và chặn endpoint `/automation/reference*` (`403`), cho phép mở xem trực tiếp các run `real` trong `artifacts/runs/` mà không cần server CVAT.

## 10. Tóm tắt kiểm chứng & giới hạn

- Bộ test tự động (`pytest -q` trên Python 3.12 + Pillow 13 + Node): **503 passed, 0 failed, 0 skipped, 1 warning**.
- Kiểm chứng CVAT thật trong sandbox cô lập (`c02e-live-sandbox.json`): sai số bbox **0.0 px**, bảo toàn ảnh 0 bbox.
- Các phần chưa kiểm chứng thực tế gồm: Tailscale từ máy khách khác mạng, `docker build`, CI từ xa, cụm Nuclio sản xuất, bộ KITTI thật, chạy Colab/Kaggle thật, huấn luyện downstream thật, kiểm tra trực quan trình duyệt/Excel thật và phiên Pilot/Final với người tham gia thật. Xem chi tiết tại [`docs/validation.md`](validation.md).

# M49 · AnnotaBench

Benchmark manual / AI-prelabel / AI-assisted trên BDD100K và KITTI 2D. Python 3.10+, portal FastAPI với HTML/CSS/JavaScript buildless và kho run JSON theo hash. Inference hỗ trợ CPU hoặc Colab/Kaggle qua `notebooks/Inference_Colab_Kaggle.ipynb`.

## Trạng thái hệ thống

Các cổng kỹ thuật trước Pilot/Final đã được triển khai qua C-02a–f, AG-02 và Wave 2–3:

- Đa người dùng với tài khoản riêng, RBAC A1–A4/A5, CSRF, cookie phiên và CVAT Gateway; annotator không được xem reference hoặc dashboard đối chiếu.
- Revision/audit tham chiếu có phiên bản; sửa nhãn giữ task và bài người, yêu cầu audit lại đúng hash. Timer được gia cố, kiểm tra block/session và khóa timing sau `evaluated`.
- Early `task_snapshots`, watcher health/log rotation, `block_order` và khóa Final mở rộng qua `verify_final_lock()`.
- Tùy chọn hai ngưỡng `conf` / `cvat_seed_conf`: giữ snapshot confidence thấp để tính AP, seed CVAT đã lọc để đo công sửa. Adapter KITTI 2D và `evaluate-prelabel` đánh giá AI độc lập đa dataset.
- Dashboard có lớp phủ TP/FP/FN, chỉ số từng ảnh, biểu đồ F1/thời gian/chỉnh sửa, phân rã timing, JSON và CSV; AG-02 có hướng dẫn annotator riêng.
- Ba công cụ hậu kiểm `analyze_pilot.py`, `build_evidence.py`, `build_delivery.py`; cấu hình CI và Docker, giấy phép MIT, Pillow 13.

Bằng chứng phần mềm hiện tại: **383 passed, 0 failed, 0 skipped, 1 warning**; CVAT thật trong sandbox cô lập có sai số bbox **0.0 px**. Chi tiết và giới hạn ở [docs/validation.md](docs/validation.md). Đây là kiểm chứng kỹ thuật, chưa phải kết quả benchmark người. Các bước vận hành tiếp theo gồm đăng nhập từ máy khách Tailscale khác mạng, audit thực tế của A5, phiên gán nhãn Pilot/Final và thu bài; KITTI thật, build container và CI từ xa cũng chưa được kiểm chứng thực tế.

## Xem nhanh Demo cục bộ (`--demo`, chỉ đọc, không chạm dữ liệu thật)

Chạy từ thư mục chứa `pyproject.toml`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```

Mở `http://127.0.0.1:8000`. `--demo` chỉ chạy trên loopback, tạo fixture tổng hợp cô lập ở `artifacts/demo/`, chỉ cho đọc run `synthetic_fixture`. Chế độ này chặn ghi, run `real` và endpoint tham chiếu; số liệu tổng hợp chỉ dùng kiểm tra phần mềm. Không chạy `tools/create_fixture.py` trực tiếp tại workspace có dữ liệu thật.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Cần Node để chạy kiểm thử JavaScript Timer/Dashboard, tránh skip. Dependency Pillow là `>=13,<14`. GitHub Actions tại [.github/workflows/ci.yml](.github/workflows/ci.yml) dùng Python 3.12 và Node 20; có cấu hình CI chưa chứng minh lượt chạy từ xa thành công.

## CLI đa dataset (`BDD100K` & `KITTI`)

Các lệnh dùng `python` của môi trường đã cài package. Chỉ chạy khi có dữ liệu hợp lệ và quyền dùng dataset. Đường dẫn là ví dụ tương đối; chọn **một** lệnh chuẩn bị dataset cho mỗi thí nghiệm, không ghi đè bộ đang thu bài.

```powershell
python -m annotabench.cli prepare --labels inputs/bdd100k_labels_images_val.json --images artifacts/images --output artifacts/data --pilot 12 --final 48 --seed 17
python -m annotabench.cli prepare-kitti --labels-dir inputs/kitti/label_2 --images inputs/kitti/image_2 --output artifacts/data --pilot 12 --final 48 --seed 17 --van-policy exclude --skip-dontcare-images
python -m annotabench.cli assign --reference artifacts/data/final.reference.json --output artifacts/data/assignments.json
python -m annotabench.cli infer --reference artifacts/data/final.reference.json --images artifacts/images --weights inputs/yolo11n.pt --output artifacts/cloud/ai_prelabel.json --device cpu --conf 0.05 --nms-iou 0.7 --imgsz 640
python -m annotabench.cli export-cvat --annotations artifacts/cloud/ai_prelabel.json --output artifacts/prelabels_cvat.zip
python -m annotabench.cli import-cvat --reference artifacts/data/final.reference.json --exports inputs/manual_A1.json inputs/manual_A2.json inputs/manual_A3.json inputs/manual_A4.json --output artifacts/manual.json --confirm-complete
python -m annotabench.cli import-cvat --reference artifacts/data/final.reference.json --exports inputs/assisted_A1.json inputs/assisted_A2.json inputs/assisted_A3.json inputs/assisted_A4.json --output artifacts/ai_assisted.json --confirm-complete
python -m annotabench.cli evaluate --reference artifacts/data/final.reference.json --manual artifacts/manual.json --ai-prelabel artifacts/cloud/ai_prelabel.json --ai-assisted artifacts/ai_assisted.json --config configs/benchmark.json --timings artifacts/timings.csv --inference-metadata artifacts/cloud/ai_prelabel.json.metadata.json --output artifacts/runs
python -m annotabench.cli evaluate-prelabel --reference artifacts/data/final.reference.json --ai-prelabel artifacts/cloud/ai_prelabel.json --config configs/benchmark.json --inference-metadata artifacts/cloud/ai_prelabel.json.metadata.json --output artifacts/prelabel-evaluation.json --seed-conf 0.25
```

BDD100K `prepare` đọc JSON danh sách record `name`/`labels`/`category`/`box2d`, chuẩn hóa `person` thành `pedestrian`, loại hộp `crowd`/`iscrowd` và ghi số hộp loại trong metadata. Kiểm tra taxonomy và bản nhãn đã tải trước khi khóa. Với KITTI, ảnh vẫn ở thư mục `--images`; dùng cùng thư mục đó khi inference, không mặc định đã sao chép sang `artifacts/images`.

KITTI `prepare-kitti` hỗ trợ `--van-policy exclude|car|truck` (mặc định `exclude`). KITTI không có lớp `bus` gốc; `Tram` bị loại, không ánh xạ sang `bus`. `DontCare` chỉ được đếm, chưa có ignore-region trong evaluator, nên dự đoán ở đó có thể thành FP. `--skip-dontcare-images` loại toàn bộ ảnh có vùng này. Adapter là bbox 2D, chưa kiểm chứng chuyển đổi bộ KITTI thật.

`infer` cần optional dependency `.[inference]` được cài riêng trước khi dùng. `--confirm-complete` của `import-cvat` xác nhận người vận hành đã review đủ ảnh, gồm ảnh 0 bbox; không thay thế audit. Giữ export COCO gốc và không đưa reference cho annotator.

Ở chế độ hai ngưỡng, đặt `inference.cvat_seed_conf` trong `configs/automation.json` trước khi khóa Final, với `conf <= cvat_seed_conf <= 1` và giá trị hữu hạn, dương. Automation giữ `ai_prelabel.json` cho AP, tạo `ai_prelabel_seed.json` cho CVAT và correction. Với CLI `evaluate`, thêm tùy chọn `--prelabel-seed artifacts/automation/final/ai_prelabel_seed.json` và đặt `cvat_seed_conf` tương ứng trong cấu hình benchmark dùng đánh giá; input phải khớp snapshot đã khóa. Bỏ tùy chọn này cho chế độ một ngưỡng.

`evaluate-prelabel` xuất JSON đánh giá AI độc lập cho cả hai dataset, không cần bài người hay timing. `--seed-conf` là tùy chọn để thêm operating point của seed. Kết quả AI không được tính là công người hoặc thay thế benchmark ba workflow. AP chỉ mô tả tập hộp đã xuất ở ngưỡng inference; đọc F1 cùng precision/recall và giới hạn dataset.

## Vận hành nhóm 5 người & Công cụ hậu kiểm

Thực hiện sau khi người phụ trách cho phép các thao tác tài khoản, CVAT và script vận hành:

1. `tools/provision_team.py` tạo tài khoản riêng A1–A4, gán task/job, đăng ký tài khoản quản lý hiện có ở vai A5; giữ credential cục bộ, không đưa vào gói bàn giao.
2. `tools/start_private_access.ps1` phục vụ portal và `cvat_gateway.py` qua Tailscale Serve; `tools/start_workflow.ps1` khởi động portal/watcher Pilot và Final. Đăng nhập, nhận đúng `block_order`, dùng Timer và review mọi ảnh theo [quickstart](docs/annotator-quickstart.md).
3. A5 kiểm tra `/reference.html`, ghi audit đúng revision. `tools/revise_reference.py` đăng ký sửa nhãn cùng manifest/taxonomy, giữ bài người và yêu cầu audit mới; không tự ký thay A5. Sau pilot, khóa Final rồi thu bài và timing thật.
4. `tools/analyze_pilot.py` phân tích ngưỡng từ snapshot Pilot, không chạy lại inference hoặc sửa nhãn; `tools/build_evidence.py` tạo ledger hash/checklist và bảng kết quả từ run có sẵn, giữ thiếu dữ liệu là N/A.
5. `tools/build_delivery.py` đóng gói theo allowlist, quét bí mật trước khi tạo ZIP và sinh `SHA256SUMS.json` mới. Không tự lấy dataset, credential hoặc toàn bộ `artifacts/`. Thêm `--include-file START_HERE.txt` để đưa điểm vào nhanh vào gói (file này chưa có trong allowlist mặc định):

```powershell
python tools/build_delivery.py --workspace . --output delivery.zip --include-file START_HERE.txt
```

File thêm tường minh cũng phải vượt kiểm tra tên/nội dung; gói đặt file đó tại `delivery_reports/START_HERE.txt`. Xem quy trình, cờ công cụ và bằng chứng ở [docs/automation.md](docs/automation.md).

## Docker, Giấy phép & Tài liệu quan trọng

[Dockerfile](Dockerfile) dùng Python 3.12, user không đặc quyền và healthcheck; [compose.yaml](compose.yaml) bind portal về loopback, mount artifact để ghi timing/audit/lock. `docker compose up --build` là cách triển khai sau khi chuẩn bị artifact và quyền truy cập; chưa chạy build container thực tế. Demo an toàn dùng lệnh `tools/serve.py --demo` ở trên.

[LICENSE](LICENSE) là MIT cho mã dự án. Optional Ultralytics có điều khoản AGPL-3.0; dataset BDD100K/KITTI và checkpoint có giấy phép riêng cần đối chiếu trước khi dùng/phân phối.

- [docs/annotator-quickstart.md](docs/annotator-quickstart.md): AG-02, thao tác annotator.
- [docs/annotation-guide.md](docs/annotation-guide.md): taxonomy và quy tắc hộp.
- [docs/protocol.md](docs/protocol.md): thiết kế và công thức benchmark.
- [docs/automation.md](docs/automation.md): vận hành và công cụ hậu kiểm.
- [docs/validation.md](docs/validation.md): kiểm chứng mới và lịch sử bàn giao.
- [docs/acceptance.md](docs/acceptance.md): checklist ban đầu; đối chiếu cập nhật ở validation.
- [docs/references.md](docs/references.md): nguồn chính thức.
- [docs/PROJECT_STRUCTURE_BE_FE.md](docs/PROJECT_STRUCTURE_BE_FE.md): bản đồ thư mục Backend/Frontend/yêu cầu bài và hướng dẫn vị trí cần sửa.
- [docs/LICENSE_VI.md](docs/LICENSE_VI.md): bản dịch tiếng Việt tham khảo cho giấy phép MIT & điều khoản bên thứ ba.

Các lựa chọn buildless/run JSON thay React/Recharts/SQLite là quyết định kỹ thuật, không phải số liệu thực nghiệm.

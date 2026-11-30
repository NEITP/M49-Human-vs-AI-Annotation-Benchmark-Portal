# Tự động hóa CVAT và benchmark M49

Cập nhật 30/11/2026 sau C-02a–f và Wave 2–3. Hệ thống có tài khoản riêng/RBAC, revision tham chiếu, Timer được gia cố, snapshot sớm, khóa Final mở rộng và công cụ hậu kiểm. AG-02 được hướng dẫn ở `docs/annotator-quickstart.md`. Năng lực phần mềm đã kiểm chứng không đồng nghĩa đã thu bài hoặc audit benchmark người thật.

Pipeline dùng CVAT REST API, giữ snapshot AI, tạo task riêng theo annotator và workflow. Không tự đánh dấu job hoàn tất, không tạo timing giả, không coi nhãn AI là công người, không ghi đè nhãn người và không để annotator thấy reference. Repository đã có Git; chỉ đưa source và tài liệu an toàn vào quản lý phiên bản, giữ dữ liệu/bí mật ngoài gói công khai.

## Môi trường và demo

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe tools/serve.py --demo --port 8000
```

Demo chỉ loopback, chỉ đọc `synthetic_fixture`, tạo fixture cô lập ở `artifacts/demo/`, chặn run `real`, endpoint reference và mọi thao tác ghi. Không chạy `tools/create_fixture.py` trực tiếp trong workspace có dữ liệu thật. Inference cần optional dependency `.[inference]` được cài riêng sau khi được phép thay đổi dependency. Node cần cho test Timer/Dashboard; Pillow `>=13,<14`.

## Tài khoản riêng, RBAC và truy cập nhóm

Các lệnh vận hành dưới đây là hướng dẫn cho người được ủy quyền, không phải bước khởi chạy demo. Cần được phép trước khi provision, kết nối CVAT, sửa reference, chạy watcher hoặc script PowerShell; không chạy đồng thời hai thao tác thay đổi cùng split.

- `tools/provision_team.py`: dùng phiên quản lý CVAT hiện có, tạo tài khoản riêng A1–A4, gán worker/task/job và đăng ký người quản lý ở vai A5. A1–A5 là mã nghiên cứu, không dùng tên thật trong tài liệu công khai.
- `tools/start_private_access.ps1`: chạy portal cùng `annotabench.cvat_gateway:app` trên loopback, công bố qua Tailscale Serve HTTPS. Không đưa hostname hoặc cấu hình mạng riêng vào tài liệu/gói bàn giao.
- Portal có cookie phiên HttpOnly/SameSite, Secure khi HTTPS, kiểm tra CSRF và origin cho thao tác ghi. A1–A4 chỉ xem block của mình và gửi timing đúng vai; dashboard, reference, audit và khóa Final dành cho A5.
- `src/annotabench/cvat_gateway.py` proxy tới CVAT, chặn tự đăng ký, tách cookie portal và giữ kiểm tra origin bảo vệ credential; CVAT tiếp tục xác thực/phân quyền tài nguyên. Test gateway không thay thế thử đăng nhập thật từ máy khách Tailscale khác mạng (C-02b còn bước xác minh vận hành).

```powershell
.\.venv\Scripts\python.exe tools/provision_team.py
powershell -ExecutionPolicy Bypass -File tools/start_private_access.ps1
powershell -ExecutionPolicy Bypass -File tools/start_workflow.ps1
```

Đăng nhập tại `/login.html`, mở `/workflow.html`. Khi cần kết nối phiên CVAT qua trình duyệt đã đăng nhập, `tools/connect_cvat.py` nhận `--page <browserPageId>`; có đường dùng credential cục bộ theo công cụ. Không in, đọc để báo cáo hoặc chia sẻ session, cookie/token hay file credential. Khi phiên hết hạn, người vận hành kết nối lại; không thay mật khẩu hoặc nới kiểm tra origin để vượt lỗi.

## Watcher và trạng thái

`tools/start_workflow.ps1` khởi động portal và watcher từng split; hỗ trợ `-Port 8001` khi không dùng cấu hình private access, hoặc `-NoWatchers` để chỉ khởi động portal. Private access yêu cầu port 8000. Watcher Pilot xử lý ngay; Final chờ `artifacts/automation/final-lock.json`. Mỗi split có khóa hệ điều hành chống chạy watcher trùng; mặc định kiểm tra mỗi 30 giây và kết thúc sau `evaluated`.

`artifacts/automation/<split>/watcher.json` ghi heartbeat/kết quả lần kiểm tra. Portal hiển thị health `ok`, `stale`, `error`, `stopped` hoặc `not_running` và thời điểm kiểm tra cuối; heartbeat quá 120 giây được coi là stale. `watch.log` xoay sang `watch.log.1` khi vượt 2 MiB trước lượt xử lý tiếp theo. Log launcher tách riêng. File `STOP` trong thư mục split yêu cầu dừng; muốn chạy lại phải xử lý STOP có chủ đích và khởi động lại, không bỏ qua lỗi watcher.

## Quy trình Pilot → Final

1. **Chuẩn bị và plan:** CLI `prepare` cho BDD100K lọc crowd; `prepare-kitti` cho KITTI 2D có chính sách Van/DontCare (xem README). `assign` tạo assignment; `plan` chia A1–A4 × manual/assisted thành 8 task mỗi split. `block_order` xác định thứ tự manual/assisted từng người trên workflow. Kiểm tra manifest, taxonomy và cân bằng trước khi khóa.
2. **Infer:** đọc `configs/automation.json`, chạy model và ghi hash checkpoint/manifest/prediction cùng thời gian thật. Dùng lại snapshot đã có chỉ khi hash/cấu hình khớp; không ghi đè hoặc đổi snapshot khi Pilot đang thu bài.
3. **Sync và early snapshot:** manual bắt đầu trống; assisted seed AI một lần, không upload reference; chạy lại không ghi đè bài người. Trong bước collect, `submissions/task_snapshots` lưu nhãn và hash của từng task đã completed ngay cả khi còn chờ task khác. Nếu task đã chụp thay đổi trước khi thu đủ bài, công cụ từ chối và giữ snapshot để kiểm tra. Đây là snapshot bài đã hoàn tất, tách biệt snapshot AI ban đầu; giữ cả raw export CVAT để truy vết.
4. **Reference revision/audit (C-02a):** A5 mở `/reference.html?split=pilot` hoặc `final`, review thực tế và xác nhận audit đúng hash trước thu bài. `tools/revise_reference.py --split pilot --candidate inputs/pilot.reference.revised.json --reviewer A5 --notes "Pilot reference review"` đăng ký revision nhãn, lưu lịch sử và làm audit cũ hết hiệu lực. Cùng manifest/taxonomy thì giữ task và bài người; đổi ảnh/taxonomy cần thí nghiệm mới. AI không ký thay A5. Sau revision cần A5 audit lại đúng bản đang dùng; evaluation chỉ nhận audit hiện hành.
5. **Làm bài và Timer:** annotator làm đúng thứ tự block, bắt đầu Timer trước khi mở CVAT, pause khi nghỉ, review mọi ảnh kể cả ảnh 0 bbox rồi hoàn tất job. Timer giữ trạng thái để khôi phục có pause, ngăn đổi block khi phiên đang chạy và hỗ trợ gửi lại khi lỗi mạng; chỉ dùng một tab hoạt động. Session UUID gắn vai/workflow/block phải hợp lệ; server yêu cầu `0 < active_seconds <= wall_seconds`, không nhận sửa khác nội dung của UUID cũ. CSV bản sao không thay thế xác minh session thật.
6. **Collect/evaluate:** chỉ collect khi mọi job `completed`; chuẩn hóa export về ID reference. Evaluation đợi đủ bài người, audit hiện hành và timing đo của tất cả block. Khi thiếu, trạng thái `waiting_for_measured_timings` có `missing_blocks`, workflow chỉ rõ block còn thiếu. Sau `evaluated`, API khóa ghi timing (409), giữ timing đã dùng để tái lập. Đơn giá chưa biết giữ N/A.
7. **Review Pilot và khóa Final:** người phụ trách xem kết quả Pilot và xác nhận khóa qua workflow. `final-lock.json` chứa người review, inference settings/checkpoint hash và khóa mở rộng hash benchmark config, assignment Final, annotation guide và manifest ảnh/taxonomy Final. `verify_final_lock()` đối chiếu đầu vào, từ chối sai khác; hash mở rộng được kiểm tra khi có trong lock (tương thích lock cũ). Không đổi model, threshold hoặc assignment sau khóa. Revision nhãn cùng manifest là luồng có phiên bản/audit riêng.
8. **Final:** watcher tiếp tục sau khóa, tạo task/thu bài/audit/evaluate theo cùng các cổng. Dashboard phục vụ A5, có lớp phủ TP/FP/FN, chỉ số từng ảnh, biểu đồ F1/thời gian/chỉnh sửa, phân rã timing và tải JSON/CSV. Kiểm thử JS chưa thay thế kiểm tra trực quan trình duyệt/Excel thật.

## Tùy chọn hai ngưỡng cho Final

Trước khóa Final, dùng chẩn đoán Pilot để quyết định `inference.cvat_seed_conf` (tùy chọn) trong `configs/automation.json`. `conf` giữ hộp confidence thấp phục vụ AP; `cvat_seed_conf` lọc seed CVAT, phải hữu hạn, dương và `conf <= cvat_seed_conf <= 1`. Cả hai nằm trong cấu hình inference đã khóa. Không điều chỉnh seed đang dùng để thu Pilot hoặc tối ưu threshold trên Final.

Automation giữ `ai_prelabel.json` và metadata đầy đủ, tạo `ai_prelabel_seed.json` dùng cho assisted/correction. Evaluation có `ai_prelabel_operating` riêng cho seed, còn `metrics.ai_prelabel` giữ bộ AP confidence thấp. Với CLI `evaluate`, truyền `--prelabel-seed` và cấu hình benchmark có `cvat_seed_conf` tương ứng. Không cấu hình seed thì giữ chế độ một ngưỡng. CLI `evaluate-prelabel --seed-conf` đánh giá AI độc lập trên BDD100K/KITTI, không đại diện công người hoặc thay thế benchmark ba workflow.

## Chạy riêng từng bước

```powershell
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step plan
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step infer
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step all
```

Các step hiện có: `plan`, `infer`, `sync`, `collect`, `evaluate`, `all`. Nếu watcher đang sở hữu split, theo dõi trạng thái/log thay vì khởi chạy thêm thao tác thay đổi. Notebook cloud ở `notebooks/Inference_Colab_Kaggle.ipynb`; bản cloud và automation phải giữ provenance snapshot, không hoán đổi model âm thầm.

## Ba công cụ hậu kiểm, bằng chứng và bàn giao

Các ví dụ ghi file mới ngoài `artifacts/`, không sửa nhãn, snapshot hoặc timing nguồn:

```powershell
python tools/analyze_pilot.py --reference artifacts/data/pilot.reference.json --prelabel artifacts/automation/pilot/ai_prelabel.json --thresholds .05,.10,.25,.50 --output-json pilot-analysis.json --output-md pilot-analysis.md
python tools/build_evidence.py --workspace . --mode preflight --split final --output-json evidence.json --output-md evidence.md
python tools/build_delivery.py --workspace . --output delivery.zip --include-file START_HERE.txt
```

- `analyze_pilot.py` báo box reduction, ảnh 0 bbox, phân bố lớp, precision/recall/F1 theo ngưỡng từ snapshot có sẵn; tùy chọn `--assisted` phân tích correction. Mặc định chặn sweep Final; `--allow-posthoc-analysis` chỉ dành cho phân tích hậu nghiệm ghi rõ, không dùng chọn lại cấu hình Final.
- `build_evidence.py` dùng allowlist bằng chứng, không mở file bí mật. `--mode preflight` báo thiếu hồ sơ và audit đúng hash; `--mode final --run-dir <run-directory> --results-md results.md` đọc run có sẵn để tạo bảng quality/timing/correction, provenance và limitations. Luôn cần `--output-json`/`--output-md`; dữ liệu thiếu giữ N/A, trạng thái đủ file không chứng nhận người đã làm thật.
- `build_delivery.py` chỉ chọn source/tài liệu/cấu hình theo allowlist, chặn tên file bí mật, symlink và nội dung nhạy cảm trước khi tạo ZIP, sinh `SHA256SUMS.json` mới. Dataset, credential và toàn bộ `artifacts/` không được lấy mặc định. `--include-run` thêm run JSON có run_id khớp tên thư mục hex hợp lệ; `--include-file` thêm báo cáo chỉ định, vẫn chịu quét. `START_HERE.txt` chưa nằm trong allowlist mặc định nên phải thêm như ví dụ, nằm ở `delivery_reports/START_HERE.txt` trong ZIP. Không đóng gói session, credential, thông tin mạng riêng hoặc reference cho annotator. Manifest `SHA256SUMS.json` ở gốc repo giữ lịch sử đợt đầu 27/11, không dùng xác nhận bản hiện tại.

## Bằng chứng kỹ thuật và giới hạn vận hành

`artifacts/automation/validation/roundtrip-result.json` là kiểm tra export COCO thật từ CVAT trước đó; round-trip cho phép sai số dưới 0.02 px do làm tròn, thấp hơn ngưỡng correction geometry 1 px. Bằng chứng bổ sung `artifacts/automation/validation/c02e-live-sandbox.json` kiểm tra sandbox cô lập trên CVAT thật: 2 ảnh, 3 hộp chạm bốn biên và một ảnh 0 bbox, `raw_out_of_bounds_count = 0`, `max_bbox_delta_pixels = 0.0`, `strict_validate_passed = true`; task tạm đã xóa. Đây là kiểm chứng kỹ thuật, không phải bài người hay dữ liệu benchmark; không nới `validate()` để chấp nhận bbox lỗi.

Mốc kiểm thử 30/11: 383 passed, 0 failed, 0 skipped, 1 warning, gồm quét/đóng gói repo qua `tests/test_ops_tools.py`. CI/Docker đã có cấu hình; `docker build`, CI từ xa, kiểm tra trình duyệt/Excel, KITTI thật, đăng nhập từ máy khách Tailscale khác mạng, audit A5 và phiên Pilot/Final chưa được kiểm chứng thực tế. Xem `docs/validation.md`; giữ hồ sơ lịch sử 27/11 và `docs/pytest-result.txt` nguyên trạng.

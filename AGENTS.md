# M49 AnnotaBench: quy tắc cho agent

File này dùng chung cho mọi agent làm việc trong repository công khai **M49 — Human vs AI Annotation Benchmark Portal**.

## Dự án & cấu trúc hiện hành

- Benchmark ba quy trình gán nhãn **Manual**, **AI-prelabel** và **AI-assisted** trên tập ảnh giao thông đô thị (`BDD100K` và `KITTI 2D`) theo taxonomy chuẩn **5 lớp** (`car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`) × **4 tầng** (`day_clear`, `night_clear`, `adverse_weather`, `dense_occluded`).
- Thời gian thao tác của annotator được đồng bộ tự động từ **ClickHouse telemetry CVAT** (`/api/events/export`); Portal chạy trên **Python 3.10+** / **FastAPI** với giao diện buildless **Hallmark Cobalt / Dusk**. Máy vận hành của nhóm dùng Windows và PowerShell.
- Cấu trúc chính:
  - `src/annotabench/`: lõi backend FastAPI, đánh giá, tự động hóa CVAT/ClickHouse, downstream YOLO và frontend buildless `static/`.
  - `nuclio-yolo-coco-bdd5/`: hàm Nuclio prelabel 5 lớp COCO → BDD5 cho CVAT.
  - `tools/`: script phục vụ cục bộ (`serve.py` hỗ trợ `--demo` và `--local-review`), watcher, hậu kiểm (`analyze_pilot.py`, `build_evidence.py`, `build_delivery.py`) và vận hành CVAT.
  - `tests/`: kiểm thử tự động `pytest` (Python + kịch bản Node VM).
  - `configs/`: cấu hình benchmark và inference (`benchmark.json`, `automation.json`).
  - `docs/`: tài liệu nghiệp vụ, quy trình và biên bản kiểm chứng.
  - `deliverables/`: đặc tả, thiết kế, kiểm thử, sơ đồ kiến trúc hiện hành và lưu trữ báo cáo lịch sử v1.0 (`reports/`).
- Đọc trước khi sửa phần liên quan: `docs/protocol.md`, `docs/annotation-guide.md`, `docs/acceptance.md`, `docs/automation.md`, `deliverables/dac-ta-he-thong.md`, `deliverables/thiet-ke-he-thong.md`.

## Lệnh thường dùng

```powershell
.venv\Scripts\python.exe -m pip install -e ".[test]"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe tools/serve.py --demo --port 8000
.venv\Scripts\python.exe tools/serve.py --local-review --port 8000
.venv\Scripts\python.exe -m uvicorn annotabench.api:app --host 127.0.0.1 --port 8000
```

- Một số test chạy JavaScript (`tests/*.js`) và cần **Node.js** trong `PATH` để không bị bỏ qua.
- Báo đúng số test `passed`, `failed`, `skipped` của lần chạy thực tế; không ghi "test pass" nếu chưa chạy.
- `tools/create_fixture.py` ghi vào `artifacts/images`, `artifacts/fixture`, `artifacts/runs` của thư mục đích. Không chạy trực tiếp vào workspace có dữ liệu thật trừ khi được yêu cầu (dùng `--demo` để cô lập tại `artifacts/demo/`).
- Trong git worktree phụ mà dùng `.venv` của checkout chính: đặt `$env:PYTHONPATH="src"` trước khi chạy và kiểm tra `python -c "import annotabench; print(annotabench.__file__)"`. Không `pip install -e` từ worktree phụ vào `.venv` dùng chung.

## Ràng buộc bắt buộc

### Bảo mật cho repository công khai

- Không đọc, in, sao chép hoặc commit `artifacts/automation/.cvat-session.json`, `.team-credentials.json`, cookie, token, private key hay biến môi trường bí mật.
- Không đưa tên máy tailnet (`*.ts.net`), tên tài khoản quản trị, danh sách thành viên/mã định danh cá nhân hay đường dẫn máy cá nhân vào tệp được commit.

### Tính hợp lệ & toàn vẹn thí nghiệm

- Không ghi đè nhãn do người làm.
- Không bịa hoặc tự điền số liệu thời gian.
- Nhãn do AI tạo không được tính là công của người.
- AI không ký thay phần audit reference của người phụ trách (`A5`).
- Không để annotator (`A1–A4`) thấy nhãn reference hoặc dashboard đối chiếu.
- Không đổi prelabel snapshot trong lúc pilot; không đổi model hoặc threshold sau khi khóa Final (`final-lock.json`).
- Không nới lỏng kiểm tra trong `validate()` để cho dữ liệu hoặc test đi qua.
- Giữ kiểm tra `Origin` của CVAT Gateway đang bảo vệ credential.

### Thao tác cần người dùng / điều phối viên cho phép rõ ràng trước khi làm

- `git commit`, `git push`.
- Tạo, sửa, xóa task hoặc job trên CVAT.
- Chạy `tools/provision_team.py`, `tools/connect_cvat.py`, `tools/revise_reference.py`, `tools/watch_workflow.py` hoặc các script `.ps1` trong `tools/`.
- Xóa hoặc ghi đè file trong `artifacts/`.
- Thêm hoặc đổi dependency trong `pyproject.toml`.

## Quy tắc khi làm worker theo nhiệm vụ được giao

- Chạy `git status` trước khi sửa; chỉ chỉnh sửa trong phạm vi nhiệm vụ, không refactor hoặc format ngoài phạm vi.
- Không chạy lệnh hủy thay đổi trên working tree dùng chung có việc của người khác (`git reset`, `git checkout --`, `git restore`, `git stash`, `git clean`), trừ khi nhiệm vụ chỉ định rõ trên worktree riêng mới tạo.
- Khi sửa lỗi: viết test tái hiện lỗi, xác nhận lỗi, sửa mã rồi chạy lại toàn bộ bộ test.
- Báo cáo trung thực tệp đã đọc/sửa, lệnh đã chạy cùng kết quả thực tế và mọi phần chưa kiểm chứng.

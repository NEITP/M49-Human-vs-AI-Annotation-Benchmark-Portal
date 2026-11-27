# M49 · AnnotaBench

Portal benchmark manual / AI-prelabel / AI-assisted. Python 3.10+, chạy CPU tại máy cá nhân. Inference hỗ trợ Colab/Kaggle qua notebook trong `notebooks/`.

## Trạng thái bàn giao

MVP có CLI chuẩn bị BDD100K, tạo assignment, inference, cầu nối COCO với CVAT, evaluator, dashboard, lớp phủ hộp, timer CSV và notebook cloud. Bộ kiểm thử sử dụng nhãn hình học nhỏ. Chưa thu benchmark trên BDD100K, chưa thực hiện các phiên gán nhãn người, chưa chạy notebook trên tài khoản Colab/Kaggle hoặc tích hợp trực tiếp với phiên bản CVAT thực tế của nhóm.

Thiết kế dùng FastAPI phục vụ giao diện HTML/CSS/JavaScript và các run JSON bất biến. Đây là lựa chọn triển khai để giảm phụ thuộc cho máy CPU. React, Recharts và SQLite trong đề xuất ban đầu được thay bằng giao diện buildless và kho artifact theo hash. Các thay đổi này là quyết định kỹ thuật, các yêu cầu chính thức vẫn được ánh xạ trong `docs/protocol.md`.

## Chạy nhanh trên CPU

Từ thư mục chứa `pyproject.toml`, tạo môi trường ảo và cài package.

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell dùng .venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python tools/create_fixture.py
uvicorn annotabench.api:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000`. Chọn run có nhãn `synthetic_fixture`. Fixture được tạo có chủ đích để kiểm thử phần mềm, mọi số liệu của fixture chỉ có ý nghĩa kiểm tra công thức và giao diện. Khi soạn báo cáo thực nghiệm, dùng run `real`.

```bash
pytest -q
```

Lựa chọn Docker chỉ chạy portal CPU sau khi có artifact.

```bash
docker compose up --build
```

## Pipeline dữ liệu thật

Tải bộ ảnh 100K và nhãn detection BDD100K theo điều khoản của đơn vị cung cấp. `prepare` hiện đọc JSON dạng danh sách record có `name`, `labels`, `category`, `box2d`. Đối với định dạng Scalabel khác, cần chuyển về cấu trúc này và kiểm tra tọa độ trước khi dùng. Đặt ảnh vào `artifacts/images/`.

Tên lớp `person` trong biến thể detection cũ được chuẩn hóa thành `pedestrian` và phép ánh xạ được ghi trong metadata reference. Trước khi final, đối chiếu phiên bản nhãn và taxonomy thực tế của dataset đã tải.

```bash
annotabench prepare --labels artifacts/bdd100k_labels_images_val.json --images artifacts/images --output artifacts/data --pilot 12 --final 48
annotabench assign --reference artifacts/data/final.reference.json --output artifacts/data/assignments.json
```

Giữ `final.reference.json` ở máy của người phụ trách tham chiếu. Audit taxonomy, box và ảnh theo `docs/annotation-guide.md`. Không gửi nhãn tham chiếu cho annotator. Số ảnh 12 và 48 là kế hoạch. Cần khóa lại trước thí nghiệm sau khi pilot cho biết tải công việc. Assignment cân bằng số ảnh và cặp người. Kiểm tra và điều chỉnh điều kiện ảnh trong assignment trước khi khóa.

Tạo gói cloud chỉ chứa ảnh, manifest rỗng nhãn và mã nguồn cần cho inference.

```bash
python tools/make_cloud_bundle.py --reference artifacts/data/final.reference.json --images artifacts/images --output artifacts/cloud_bundle.zip
```

Mở `notebooks/Inference_Colab_Kaggle.ipynb` trên Colab hoặc Kaggle. Chạy notebook, tải `inference_artifacts.zip` và giải nén về `artifacts/cloud/`. Nếu hết tài nguyên GPU, notebook cho phép chuyển CPU và ghi đúng loại thiết bị. Ghi riêng thời gian tải dữ liệu, tải checkpoint và thời gian notebook ngoài inference.

## CVAT và bài nộp người

Dựng CVAT Community trên CPU theo hướng dẫn chính thức trong `docs/references.md`. Tạo taxonomy trùng bốn lớp trong protocol. Tạo task manual trống và task assisted chứa đúng snapshot AI. Dùng tài khoản riêng để annotator không truy cập ground truth.

```bash
annotabench export-cvat --annotations artifacts/cloud/ai_prelabel.json --output artifacts/prelabels_cvat.zip
```

Với MVP, thao tác tạo task, import và export trong CVAT thực hiện qua giao diện CVAT. Cần thử round-trip trên pilot vì phiên bản CVAT và cấu trúc tên ảnh có thể khác. Script import so khớp tên ảnh chính xác, chuẩn hóa ID và từ chối ảnh thiếu. Nếu chia task theo người, export từng task dưới định dạng COCO, giải nén và truyền tất cả JSON vào `--exports`. Chỉ xác nhận hoàn thành sau khi kiểm tra mọi ảnh trong task đã được nộp, kể cả ảnh không có hộp.

```bash
annotabench import-cvat --reference artifacts/data/final.reference.json --exports artifacts/submissions/manual_A1.json artifacts/submissions/manual_A2.json artifacts/submissions/manual_A3.json artifacts/submissions/manual_A4.json --output artifacts/manual.json --confirm-complete
annotabench import-cvat --reference artifacts/data/final.reference.json --exports artifacts/submissions/assisted_A1.json artifacts/submissions/assisted_A2.json artifacts/submissions/assisted_A3.json artifacts/submissions/assisted_A4.json --output artifacts/ai_assisted.json --confirm-complete
```

## Thời gian, evaluation và dashboard

Dùng mục Ghi thời gian trong portal theo block gán nhãn. Annotator ghi mã, workflow và block, dùng tạm dừng khi nghỉ và hoàn tất để tải CSV. Timer lưu trạng thái cục bộ mỗi giây và khôi phục ở trạng thái tạm dừng. Đối chiếu CSV với assignment và nhật ký CVAT trước khi tổng hợp. Gộp CSV có header một lần bằng công cụ sau.

```bash
python tools/merge_timings.py artifacts/timings/session1.csv artifacts/timings/session2.csv --output artifacts/timings.csv
```

Sau audit, ghi nhận kết quả audit trong biên bản và đổi `reference_audit_confirmed` trong `configs/benchmark.json` thành `true`. Nhập đơn giá thực hoặc giả định có giải thích. Để `null` nếu chưa biết, dashboard sẽ hiển thị `N/A`.

```bash
annotabench evaluate --reference artifacts/data/final.reference.json --manual artifacts/manual.json --ai-prelabel artifacts/cloud/ai_prelabel.json --ai-assisted artifacts/ai_assisted.json --config configs/benchmark.json --timings artifacts/timings.csv --inference-metadata artifacts/cloud/ai_prelabel.json.metadata.json --output artifacts/runs
uvicorn annotabench.api:app --host 127.0.0.1 --port 8000
```

Run được định danh bằng hash đầu vào, config, metadata và phiên bản evaluator. Kết quả được ghi qua thư mục tạm rồi đổi tên để tránh đọc file dở dang. API chỉ công bố run đã hoàn tất. Có thể xuất JSON từ dashboard. CSV thời gian và metadata inference là tùy chọn với CLI, các giá trị chưa cung cấp sẽ giữ `null`. Khi nghiệm thu benchmark thật phải cung cấp đầy đủ hai nguồn này.

## Lưu trữ và giới hạn vận hành

- Portal dùng cục bộ, bind `127.0.0.1`. Trang xem lỗi có nhãn tham chiếu nên chỉ mở cho người gán nhãn sau khi khóa bài nộp.
- `artifacts/` bị loại khỏi Git. Lưu riêng dataset, tham chiếu, bài nộp, timing, config đã khóa và run cuối. Giữ bản gốc CVAT export để truy vết.
- GPU cloud phụ thuộc tài nguyên tài khoản. Notebook có đường dẫn riêng cho Kaggle input và Colab upload, đồng thời hỗ trợ chạy CPU.
- F1 dùng toàn bộ hộp. COCO AP dùng maxDets=100 theo lớp và ảnh. AP chỉ đánh giá bộ hộp đã được xuất ở ngưỡng đã khóa.
- Bản này chưa có xác thực nhiều người dùng hoặc quản lý CVAT qua REST. Để triển khai công khai cần thiết kế quyền truy cập cho ảnh, tham chiếu và bài nộp.

## Các file quan trọng

`docs/protocol.md` chứa phương pháp và công thức. `docs/annotation-guide.md` chứa hướng dẫn annotator. `docs/acceptance.md` chứa điều kiện nghiệm thu. `docs/references.md` chứa nguồn chính thức. Tài liệu Word và PowerPoint đi kèm là bộ trình bày thiết kế và trạng thái bàn giao.

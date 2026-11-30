# Biên bản kiểm chứng M49 AnnotaBench

## Lịch sử bàn giao · 27/11/2026 (17 test ban đầu)

Đã chạy 17 test bằng pytest trên CPU, tất cả thành công. Các test bao phủ IoU, duplicate boxes, tối đa số cặp matching, nhầm lớp, COCO AP hoàn hảo và predictions rỗng, correction union, validation bbox/NaN/taxonomy/ảnh thiếu, remap CVAT, phân công 48 ảnh, tái lập run và API, chuẩn bị BDD JSON bằng CLI và ràng buộc hash snapshot/metadata. Hai cảnh báo deprecation xuất phát từ plugin pytest/anyio và TestClient của dependency hiện có trong môi trường.

Đã kiểm tra cú pháp các cell code notebook. Chưa chạy trên Colab/Kaggle thật. Chưa có checkpoint, dataset BDD100K hoặc người tham gia để thực hiện thí nghiệm. CVAT import/export được kiểm tra ở mức COCO JSON, vòng UI CVAT thật cần xác nhận trong pilot.

Đã mở liên kết notebook Colab bằng trình duyệt cloud, gặp trang đăng nhập Google. Việc thực thi cloud cần người dùng đăng nhập tại trang Google và cung cấp gói ảnh đã chuẩn bị. Đã build Python wheel thành công để kiểm tra cấu trúc đóng gói, wheel kiểm tra không nằm trong bộ source bàn giao.

File Word đã chuyển PDF để kiểm tra bố cục, gồm 12 trang. PowerPoint gồm 18 slide, đã chuyển PDF và kiểm tra hình ảnh cùng giới hạn tọa độ shape. Các bản PDF chỉ là file kiểm tra trong workspace.

Preview đã khởi động ứng dụng nhưng relay browser port 4173 không sẵn sàng. Giao diện chưa được xác minh trực quan bằng trình duyệt. API /, /runs, /metrics, /images và xử lý ID không hợp lệ đã được kiểm tra qua TestClient.

Các số trong fixture là đầu vào kiểm thử phần mềm. Không dùng chúng làm kết quả thực nghiệm hoặc minh chứng hiệu quả AI.

## Cập nhật kiểm chứng hệ thống · 30/11/2026

Các bằng chứng dưới đây bổ sung cho lịch sử bàn giao; `docs/pytest-result.txt` giữ nguyên kết quả 17 test ban đầu theo F-16. Không dùng trạng thái MVP cũ để mô tả năng lực phần mềm hiện tại, cũng không diễn giải kiểm thử phần mềm thành kết quả benchmark người.

### Suite tự động

Lệnh `.venv\Scripts\python.exe -m pytest -q` trên Python 3.12 + Pillow 13.0.0 + Node đạt **383 passed, 0 failed, 0 skipped, 1 warning**. Cảnh báo `StarletteDeprecationWarning` thuộc TestClient Starlette trong hệ FastAPI/httpx. Node cần để thực thi test JavaScript Timer/Dashboard thay vì skip.

Suite hiện kiểm tra các cổng kỹ thuật C-02a–f và Wave 2–3: RBAC/CSRF/cookie và CVAT Gateway, revision/audit đúng hash tham chiếu, Timer và khóa timing, early `task_snapshots`, khóa Final mở rộng, hai ngưỡng `cvat_seed_conf`, adapter KITTI 2D, `evaluate-prelabel`, Dashboard TP/FP/FN/biểu đồ/CSV và công cụ hậu kiểm. AG-02 có hướng dẫn ở `docs/annotator-quickstart.md`; tài liệu hướng dẫn không phải bằng chứng đã tổ chức phiên annotator.

### CVAT thật trong sandbox cô lập

`artifacts/automation/validation/c02e-live-sandbox.json` ghi 2 ảnh: một ảnh có 3 hộp chạm sát bốn biên, một ảnh 0 bbox. Kết quả `raw_out_of_bounds_count = 0`, `max_bbox_delta_pixels = 0.0`, `strict_validate_passed = true`, `zero_box_image_preserved = true`, `sandbox_task_deleted = true`; task tạm đã được xóa. Bằng chứng này bổ sung `artifacts/automation/validation/roundtrip-result.json` trước đó, xác nhận luồng kỹ thuật cô lập, không phải nhãn hoặc thời gian người tham gia benchmark.

### Quét bí mật và đóng gói allowlist

Lệnh `.venv\Scripts\python.exe -m pytest tests/test_ops_tools.py -v` kiểm tra `build_delivery_zip()` trên repo thật cùng các tình huống chặn tên file, nội dung nhạy cảm, symlink, bảo toàn output khi lỗi và manifest checksum. File được chọn phải được quét trước khi tạo ZIP; gói có `SHA256SUMS.json` mới. README và toàn bộ `docs/` thuộc allowlist mặc định; `START_HERE.txt` phải thêm bằng `--include-file START_HERE.txt`, vẫn chịu cùng kiểm tra nội dung. Kiểm tra bổ sung trên gói tạm có file này xác nhận cả bốn tài liệu cập nhật đều được quét/đóng gói. Không sửa scanner hoặc nới ngoại lệ để tài liệu đi qua.

### Chưa kiểm chứng thực tế

- C-02b: đăng nhập và phân quyền từ máy khách Tailscale khác mạng.
- Hiển thị trực quan trên trình duyệt thật và mở CSV bằng Excel thật.
- `docker build` và chạy GitHub Actions từ xa; hiện chỉ có cấu hình trong repo.
- Tải và chuyển đổi bộ KITTI thật; test adapter dùng dữ liệu kiểm thử cô lập.
- Chuỗi H-01 → C-05: audit reference thực tế của A5, phiên gán nhãn Pilot/Final, timing người thật, thu bài và phân tích benchmark hoàn chỉnh.

Những việc trên cần bằng chứng vận hành riêng. AI không ký audit thay A5, không tự điền thời gian và không tính nhãn AI là công người; kết quả `synthetic_fixture` chỉ phục vụ kiểm tra phần mềm.

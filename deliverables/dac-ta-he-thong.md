# Đặc tả hệ thống M49 · AnnotaBench

Người phụ trách chất lượng cần chọn quy trình gán nhãn ảnh giao thông dựa trên độ chính xác và thời gian thực hiện. Mỗi ảnh phải được đối chiếu với cùng một phiên bản nhãn chuẩn (Ground Truth) để so sánh công bằng giữa vẽ tay (`manual`), dự đoán tự động (`ai_prelabel`) và bản AI có người sửa (`ai_assisted`).

| Ca sử dụng | Thao tác | Điều kiện nghiệm thu |
| --- | --- | --- |
| **T1 · Chuẩn bị** | `A5` chuẩn hóa `BDD100K` hoặc `KITTI 2D`, kiểm tra ảnh và duyệt nhãn chuẩn theo phiên bản | Ảnh không có hộp (0 bbox) vẫn thuộc mẫu. Ghi nhận SHA-256 phiên bản nhãn. Thay đổi bản tham chiếu phải duyệt audit lại trước khi đánh giá thật. |
| **T2 · Thu bài** | `A1–A4` thực hiện khối CVAT được phân công theo thứ tự đối trọng (`Bước 1 → Bước 2`) | Người gán chỉ xem công việc của mình. Giữ riêng dự đoán AI ban đầu. Không cho người gán xem nhãn chuẩn hoặc dashboard đối chiếu ở chế độ làm việc nhóm. |
| **T3 · Soi lỗi** | `A5` chọn lần đánh giá (`run_id`) và từng ảnh để đối chiếu hai quy trình song song | Phân biệt rõ hộp đúng (`TP`), dư (`FP`), thiếu (`FN`) tại `IoU >= 0.50`. Hiển thị 5 hành động sửa nhãn HITL (`accepted`, `resized`, `relabeled`, `deleted`, `added`) và tách riêng công thêm mới. |
| **T4 · Chi phí** | `A5` điều chỉnh đơn giá người, đơn giá máy và số ảnh mục tiêu trên bộ giả lập ROI | Tính theo thời gian thao tác chủ động (`active_seconds`) và thời gian suy luận tương ứng. Nếu thiếu thời gian suy luận, chỉ dự toán phần vẽ tay. |
| **T5 · Truy vết** | `A5` xuất kết quả (`JSON`, `CSV`), đối chiếu `run_id` theo SHA-256 và bảng thời gian ClickHouse | Có đầy đủ `JSON`, `CSV` và thông tin nguồn gốc (`provenance`). Khóa cập nhật thời gian (`409 Conflict`) sau khi split đã đánh giá (`evaluated`). |

Năm lớp chuẩn là `car`, `heavy_vehicle`, `pedestrian`, `two_wheeler` và `traffic_light`, chia theo 4 tầng điều kiện cảnh: `day_clear` (ngày quang), `night_clear` (đêm quang), `adverse_weather` (thời tiết xấu) và `dense_occluded` (cảnh đông hoặc che khuất). Mọi kết luận chỉ có giá trị trong phạm vi bộ ảnh, người tham gia và checkpoint mô hình đã khóa trước Final.

**Phạm vi demo & xem cục bộ** — Chế độ `--demo` cho phép xem nhanh **T3** và **T4** trên dữ liệu kiểm thử tổng hợp (`synthetic_fixture`), chỉ chạy trên loopback và chặn thao tác ghi. Chế độ `--local-review` chỉ đọc cho phép mở xem các run `real` có sẵn trong `artifacts/runs/` trên máy cục bộ mà không cần kết nối CVAT. Việc đăng nhập nhóm, duyệt tham chiếu, thu bài và xuất kết quả thật là các bước vận hành riêng; không dùng số liệu `--demo` để xác nhận hiệu suất của đội.

[Thiết kế hệ thống](thiet-ke-he-thong.md) · [Kiểm thử & bằng chứng](tai-lieu-kiem-thu.md) · [Quy trình thực nghiệm](../docs/protocol.md) · [Nghiệm thu chi tiết](../docs/acceptance.md)

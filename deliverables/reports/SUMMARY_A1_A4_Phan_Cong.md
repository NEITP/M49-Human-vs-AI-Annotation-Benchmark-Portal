# Phân công M49 — A1 đến A4

> **Lưu trữ lịch sử (giai đoạn v1.0):** Tài liệu này lưu lại kết quả phân công và đóng gói giai đoạn **v1.0** (mô hình 4 lớp / Timer web cũ), không phản ánh phiên bản hiện hành của M49 (taxonomy 5 lớp × 4 tầng, đồng bộ thời gian tự động qua ClickHouse telemetry CVAT, giao diện Cobalt/Dusk). Xem tài liệu hiện hành tại [`deliverables/README.md`](../README.md).

Seed=17; 12 ảnh Pilot + 48 ảnh Final. Mỗi ảnh được hai người khác nhau thực hiện ở hai workflow; mỗi người có 30 ảnh riêng trong gói của mình. Chỉ gửi từng ZIP cho đúng vai. Final chờ A5 duyệt Pilot và khóa Final trước khi cấp snapshot/làm bài.

Phân bố dưới đây đếm ảnh giao cho mỗi người, tách Pilot và Final. `dawn-dusk` tương ứng metadata BDD100K `dawn/dusk`.

| Vai | Thứ tự Bước 1 → 2 | Pilot manual / AI-assisted | Final manual / AI-assisted | Pilot daytime / dawn-dusk / night | Final daytime / dawn-dusk / night | ZIP | Bytes | SHA-256 |
|---|---|---|---|---|---|---|---:|---|
| A1 | manual → ai_assisted | 3 / 3 | 12 / 12 | 3 / 2 / 1 | 8 / 8 / 8 | A1_Manual_vs_AIAssisted.zip | 1847731 | ebb772faecbfa4a08903728ab353e56299a135282f728a3da4b279a2d4e58be1 |
| A2 | ai_assisted → manual | 3 / 3 | 12 / 12 | 2 / 2 / 2 | 8 / 9 / 7 | A2_Manual_vs_AIAssisted.zip | 1853764 | 73c1625dbaaa524020b67e5bc38ba992a7a1e1ec7142bf69b41fd27a12269826 |
| A3 | manual → ai_assisted | 3 / 3 | 12 / 12 | 2 / 2 / 2 | 8 / 9 / 7 | A3_Manual_vs_AIAssisted.zip | 1811897 | f6e3eeb093f7456bac300ac9c26d1b684080faef28938e6c5fde669033e31136 |
| A4 | ai_assisted → manual | 3 / 3 | 12 / 12 | 1 / 2 / 3 | 8 / 6 / 10 | A4_Manual_vs_AIAssisted.zip | 1652523 | e7c4f67cea432f8bc85046188cc733866be6e11201f95e29a75b891253f8f821 |

Kiểm chứng tự động: 870 kiểm tra đạt, 0 thất bại; kiểm tra ZIP thực tế và ZIP prelabel lồng nhau, validate(require_scores=True), checksum/dimensions, assignment, thứ tự block, đủ ảnh/không trùng, hợp 12/48 ảnh, allowlist và 0 tên tệp bị cấm. Không kèm nhãn tham chiếu hoặc số hộp GT.

Giới hạn: chưa import thử các gói này lên CVAT, chưa kiểm chứng phiên người dùng/Timer; không xác nhận A5 đã audit hoặc khóa Final. Các gói không thay thế quy trình CVAT + Timer trên Portal.

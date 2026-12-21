# Hướng dẫn gán nhãn & taxonomy chuẩn (5 lớp · 4 tầng)

Gán bounding box sát phần vật thể nhìn thấy trong ảnh, theo taxonomy 5 lớp thống nhất và quy tắc hộp của bộ detection đã chọn. File này được khóa SHA-256 trong `final-lock.json`; A5 cần đối chiếu hướng dẫn dataset và chốt chính sách hộp visible/amodal bằng ảnh ví dụ pilot **trước khi khóa Final**.

## 1. Taxonomy 5 lớp chuẩn (`ID 1..5`)

Thứ tự và ID lớp phải khớp tuyệt đối giữa file tham chiếu, CVAT, Nuclio prelabel và cả 3 workflow (`src/annotabench/data.py`):

| ID | Tên lớp chuẩn | Ánh xạ từ BDD100K | Ánh xạ từ COCO / YOLO | Ánh xạ từ KITTI 2D (`prepare-kitti`) |
| --- | --- | --- | --- | --- |
| `1` | `car` | `car` | `car` | `Car` *(và `Van` nếu `--van-policy car`)* |
| `2` | `heavy_vehicle` | `truck`, `bus`, `train` | `truck`, `bus`, `train` | `Truck` *(và `Van` nếu `--van-policy heavy_vehicle`)* |
| `3` | `pedestrian` | `pedestrian`, `person` | `person` | `Pedestrian` |
| `4` | `two_wheeler` | `rider`, `bicycle`, `motorcycle`, `motor` | `bicycle`, `motorcycle` | `Cyclist` |
| `5` | `traffic_light` | `traffic light`, `traffic_light` | `traffic light` | **Không có trong KITTI** *(phải nêu rõ giới hạn khi báo cáo)* |

- **Khác biệt `rider` / `person`:** Trong BDD100K có lớp `rider`, được hợp nhất vào `two_wheeler`; trong COCO không có `rider` riêng nên YOLO prelabel `person` có thể gắn thêm box lên người điều khiển xe hai bánh. Snapshot AI cần được annotator rà soát, xóa hoặc sửa đúng theo quy ước đã chốt ở Pilot.
- **Nhãn bị loại ở KITTI:** `Tram`, `Person_sitting`, `Misc` bị loại; `Van` mặc định bị loại (`--van-policy exclude`); vùng `DontCare` chỉ được đếm trong metadata (hoặc loại cả ảnh bằng `--skip-dontcare-images`).

## 2. Phân tầng 4 điều kiện cảnh (`STRATA`)

Hệ thống phân mỗi ảnh vào đúng 1 trong 4 tầng (`classify_stratum` trong `src/annotabench/data.py`) để bảo đảm cân bằng mẫu và báo cáo chất lượng theo tầng:

1. `dense_occluded`: Ảnh có từ **15 annotation trở lên** và có từ **6 annotation bị che khuất (`occluded=true`) trở lên**.
2. `adverse_weather`: Thời tiết `rainy`, `snowy` hoặc `foggy` (khi chưa rơi vào `dense_occluded`).
3. `night_clear`: Thời điểm `night` (khi không mưa/tuyết/sương mù và chưa rơi vào `dense_occluded`).
4. `day_clear`: Các cảnh ban ngày / mặc định còn lại.

## 3. Quy tắc gán nhãn trên ảnh & quy trình làm bài

- **Biên ảnh & hình học hợp lệ:** Mọi bounding box phải nằm hoàn toàn trong kích thước ảnh (`x >= 0`, `y >= 0`, `width > 0`, `height > 0`, `x + width <= width_ảnh`, `y + height <= height_ảnh`), không dùng hộp `crowd`/`iscrowd`. Dùng cùng chính sách visible/amodal cho **Manual**, **AI-assisted** và **Reference**.
- **Ca khó & che khuất:** Rà soát toàn ảnh gồm vật thể nhỏ, bị che khuất và sát biên; không tự đặt ngưỡng kích thước riêng theo từng annotator. Với loại xe khó phân biệt hoặc ca biên mơ hồ, ghi lại mã ảnh/job và báo A5 quyết định trong Pilot.
- **Thao tác theo workflow:**
  - **Manual:** mở task trống và vẽ toàn bộ hộp đạt chuẩn.
  - **AI-assisted:** kiểm tra toàn bộ hộp AI đã seed (hoặc đã lọc theo `cvat_seed_conf`), giữ nguyên hộp đạt chuẩn (`accepted`), sửa kích thước (`resized`), đổi lớp (`relabeled`), xóa hộp thừa (`deleted`) và bổ sung vật thể bị sót (`added`).
- **Ghi nhận thời gian & ảnh trống:** Thời gian thao tác được lấy tự động từ log sự kiện CVAT (ClickHouse); lưu và rời job khi nghỉ để không tính thời gian chờ dưới ngưỡng idle cutoff vào phiên thao tác. Ảnh đã review nhưng không có đối tượng (0 bbox) vẫn phải kiểm tra đủ và hoàn tất job.
- **Chống rò rỉ trong Final:** Trước Final, mọi thành viên làm bài Pilot riêng và A5 thống nhất quy tắc chung. Khi bước vào Final, không trao đổi nhãn từng ảnh giữa các annotator, không xem nhãn tham chiếu hoặc dashboard đối chiếu cho tới khi khóa bài nộp.

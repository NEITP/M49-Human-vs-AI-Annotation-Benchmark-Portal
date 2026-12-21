# YOLO COCO → BDD5 cho CVAT (`yolo-coco-bdd5`)

**Mục tiêu:** Khắc phục điểm mù lớp `traffic_light` và `two_wheeler` của cấu hình YOLO-KITTI cũ khi gán nhãn tự động 5 lớp BDD5 trên CVAT.

## Chức năng & ánh xạ lớp

Hàm Nuclio (`main.py`, `function.yaml`) sử dụng YOLO pretrained trên COCO để nhận diện đủ 5 lớp chuẩn BDD5 dùng trong M49 (`id` `0..4` khớp `metadata.annotations.spec` và `spec.labels` trong `function.yaml`):

| ID | Nhãn BDD5 (`rectangle`) | Nhãn COCO đầu vào (`COCO_TO_BDD5`) |
| --- | --- | --- |
| `0` | `car` | `car` |
| `1` | `heavy_vehicle` | `truck`, `bus`, `train` |
| `2` | `pedestrian` | `person` |
| `3` | `two_wheeler` | `bicycle`, `motorcycle` |
| `4` | `traffic_light` | `traffic light` |

Các lớp COCO ngoài bảng trên (như `dog`, `bench`, ...) bị bỏ qua khi trả kết quả.

## Biến môi trường & cấu hình (`function.yaml`)

- **Runtime & tài nguyên:** `python:3.11`, `baseImage: ultralytics/ultralytics:8.3.203-cpu`, `handler: main:handler`, `eventTimeout: 30s`, giới hạn bộ nhớ `4Gi`, `maxWorkers: 1`, `maxRequestBodySize: 33554432`.
- **`YOLO_WEIGHTS`:** mặc định `/opt/models/yolo11n.pt`; có thể đổi sang `yolo26n.pt`, `yolo26s.pt` hoặc `yolo26m.pt` nếu môi trường triển khai cung cấp trọng số tương ứng.
- **`YOLO_DEVICE`:** mặc định `cpu`.
- **`TORCH_THREADS` & `OMP_NUM_THREADS`:** mặc định `"4"`.
- **Ngưỡng confidence (`threshold`):** truyền trong JSON request body, mặc định `0.22`.

- **`YOLO_WEIGHTS_SHA256`** bắt buộc khớp checkpoint. Bản mặc định ghim digest image, tải [YOLO11n v8.3.0](https://github.com/ultralytics/assets/releases/tag/v8.3.0) khi build và kiểm tra SHA-256 cả lúc build lẫn lúc khởi động. Khi thay model, cung cấp tệp và cập nhật checksum tương ứng.

## Triển khai

Chạy từ thư mục `nuclio-yolo-coco-bdd5/`:

```sh
nuctl deploy yolo-coco-bdd5 --project-name cvat --path . --file function.yaml
```

## Đầu vào / đầu ra HTTP

- **Đầu vào (`POST` JSON):**
  - `image`: chuỗi ảnh mã hóa base64 (bắt buộc).
  - `threshold`: ngưỡng confidence dạng số thực (tùy chọn, mặc định `0.22`).
- **Đầu ra (`200 OK`, `application/json`):** danh sách object gồm `confidence` (chuỗi làm tròn 4 chữ số thập phân), `label` (thuộc 5 lớp BDD5), `points` (`[x1, y1, x2, y2]`) và `type: "rectangle"`.

## Kiểm chứng & giới hạn

- **Đã kiểm chứng:** hợp đồng ánh xạ 5 lớp, lọc bỏ lớp ngoài bảng, định dạng phản hồi `context.Response` và metadata discovery cho CVAT đã được kiểm tra bằng unit test mô phỏng model trong [`../tests/test_downstream_nuclio.py`](../tests/test_downstream_nuclio.py).
- **Chưa kiểm chứng:** chưa triển khai và đo tốc độ/chất lượng thực tế trên cụm Nuclio gắn CVAT đang vận hành.
- **Lưu ý gán nhãn:** lớp `person` của COCO có thể bắt cả người điều khiển xe hai bánh; khi dùng trong quy trình `ai_assisted`, annotator phải rà soát, xóa hoặc sửa theo [`../docs/annotation-guide.md`](../docs/annotation-guide.md).

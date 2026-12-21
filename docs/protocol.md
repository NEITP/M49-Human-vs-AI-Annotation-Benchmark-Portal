# Protocol đề xuất v0.2 — Phương pháp benchmark M49

## 1. Căn cứ đề tài và quyết định kỹ thuật

Bài toán M49 yêu cầu thiết kế và kiểm chứng định lượng **3 quy trình gán nhãn** (`manual`, `ai_prelabel`, `ai_assisted`) trên dữ liệu giao thông đô thị (`BDD100K` và adapter `KITTI 2D`), đo đồng thời **chất lượng** (`Precision`, `Recall`, `F1@0.50`, `Matched IoU`, `COCO mAP@[.50:.95]`), **công sức sửa nhãn**, **thời gian** và **chi phí**.

Thiết kế hệ thống chuẩn hóa trên **5 lớp thống nhất** (`car`, `heavy_vehicle`, `pedestrian`, `two_wheeler`, `traffic_light`) và **4 tầng dữ liệu** (`day_clear`, `night_clear`, `adverse_weather`, `dense_occluded`). Ngăn xếp kỹ thuật gồm **CVAT** (kèm handler Nuclio [`nuclio-yolo-coco-bdd5`](../nuclio-yolo-coco-bdd5/)), **Portal FastAPI** giao diện buildless (**Hallmark Cobalt / Dusk**) và kho run JSON theo SHA-256. Inference có thể chạy trên CPU cục bộ hoặc GPU cloud qua [`notebooks/Inference_Colab_Kaggle.ipynb`](../notebooks/Inference_Colab_Kaggle.ipynb); cấu hình mặc định trong `configs/automation.json` dùng `yolo11n.pt`, còn runner downstream mặc định `yolo26n.pt` (có thể chọn `yolo26s.pt`, mọi model và threshold đều phải khóa trước Final).

## 2. Câu hỏi nghiên cứu

1. Sự khác biệt về `Precision`, `Recall`, `F1@0.50`, `Matched IoU`, `COCO AP`, thời gian chủ động và chi phí giữa `manual`, `ai_prelabel` và `ai_assisted` trên cùng tập ảnh và từng tầng điều kiện (`day_clear`, `night_clear`, `adverse_weather`, `dense_occluded`) là bao nhiêu?
2. Trong quy trình `ai_assisted`, con người thực hiện 5 nhóm thao tác ròng (`accepted`, `resized`, `relabeled`, `deleted`, `added`) theo phân bố nào, và có hiện tượng **neo lệch biên (Anchoring Bias)** khi chỉnh sửa trên hộp AI so với vẽ tay hay không?
3. Chất lượng bộ nhãn đầu ra của 3 quy trình khi huấn luyện downstream detector (`YOLO26n/s`) trên tập validation độc lập khác nhau như thế nào?

Mọi kết luận chỉ được phát biểu trong phạm vi dữ liệu, checkpoint và nhóm annotator đã quan sát; không suy từ kiểm thử kỹ thuật hay fixture tổng hợp sang hiệu năng người thật.

## 3. Lấy mẫu và phân công đối trọng

- **Lấy mẫu:** Kế hoạch mặc định gồm **12 ảnh Pilot** và **48 ảnh Final** (`prepare` lấy mẫu có seed và luân phiên qua các stratum hiện có từ nguồn ảnh thật). Cần ghi nhận số ảnh, số instance theo từng lớp/stratum và kiểm tra tách `scene_id`/video giữa Pilot và Final (khi metadata thiếu, cần gán `scene_id` thủ công trước khi khóa).
- **Phân công (`assignments`):** Bốn annotator `A1–A4` và một người quản lý tham chiếu `A5`. 48 ảnh được chia vào **12 cặp có thứ tự** `(manual_annotator, assisted_annotator)`, mỗi cặp 4 ảnh (`len(images) % 12 == 0`). Mỗi người thực hiện 12 ảnh `manual` và 12 ảnh `ai_assisted`, mỗi ảnh chỉ gặp một lần với từng người, và hai người gán cùng một ảnh ở hai quy trình khác nhau.
- **Thứ tự đối trọng (`block_order`):** `A1`/`A3` thực hiện `manual → ai_assisted`; `A2`/`A4` thực hiện `ai_assisted → manual` để giảm sai lệch do học quen tay.
- **Pilot vs Final:** Pilot dùng để thống nhất taxonomy/quy tắc visible-amodal, kiểm tra đồng bộ ClickHouse telemetry CVAT, đối chiếu ngưỡng `cvat_seed_conf` qua `analyze_pilot.py` và rà quy trình. Sau khi khóa Final (`final-lock.json`), không đổi model, ngưỡng, phân công hoặc manifest ảnh.

## 4. Nhãn tham chiếu và tránh rò rỉ

- Dùng nhãn nguồn đã chuẩn hóa làm điểm khởi đầu; `A5` kiểm tra trực quan qua `/reference.html`, sửa nhãn (nếu cần) qua phiên bản có lưu vết (`revise_reference.py`) và ký audit đúng SHA-256 của bản đang đánh giá.
- `A1–A4` bị chặn hoàn toàn khỏi `/reference.html`, `/automation/reference/*` và dashboard đối chiếu trong suốt quá trình gán nhãn.
- Không dùng tập Final để tinh chỉnh confidence, NMS IoU hay chọn checkpoint. Kiểm tra nguồn pretraining của checkpoint và ghi rõ mức độ chắc chắn về nguy cơ trùng dữ liệu nguồn (`BDD100K` / `KITTI`).

## 5. Định nghĩa ba quy trình & tùy chọn hai ngưỡng

- **`manual`:** Annotator gán từ task trống hoàn toàn trên CVAT.
- **`ai_prelabel`:** Snapshot dự đoán AI thô giữ nguyên confidence từ checkpoint/cấu hình đã khóa (không chỉnh tay).
- **`ai_assisted`:** Annotator nhận task đã seed từ chính snapshot AI (hoặc bản lọc tại `cvat_seed_conf`), rà soát toàn bộ ảnh kể cả ảnh 0 bbox và chỉnh sửa đạt chuẩn `annotation-guide.md`.
- **Chế độ hai ngưỡng (`conf` vs `cvat_seed_conf`):** Có thể đặt `conf` thấp (vd. `0.05`) để giữ đầy đủ hộp cho đường cong COCO AP ở `ai_prelabel`, đồng thời đặt `cvat_seed_conf` cao hơn (`conf <= cvat_seed_conf <= 1`) làm điểm vận hành seed cho CVAT (`ai_prelabel_seed.json`) và làm baseline tính correction (`ai_prelabel_operating` trong `result.json`).

## 6. Quality, Matching, AP & IAA

- **IoU & Matching 1–1 (`F1@0.50`):** IoU tính theo diện tích giao/hợp trên bbox `[x, y, width, height]` liên tục (không cộng 1 px). Ghép cặp 1–1 từng ảnh, cùng lớp, ngưỡng `IoU >= 0.50` bằng `scipy.optimize.linear_sum_assignment` với trọng số ưu tiên tối đa hóa số cặp `TP` trước, sau đó mới tối ưu tổng IoU. Hộp dự đoán dư hoặc trùng (duplicate) tính `FP`; hộp tham chiếu bị sót tính `FN`; nhầm lớp tạo `FP` ở lớp dự đoán và `FN` ở lớp thật.
- **Chỉ số tổng hợp:** `Precision = TP/(TP+FP)`, `Recall = TP/(TP+FN)`, `F1 = 2TP/(2TP+FP+FN)`, `Matched IoU = tổng IoU trên TP / TP` (mẫu số bằng 0 trả `N/A`). Tổng hợp micro toàn tập, theo từng lớp (`per_class`), theo thời điểm (`by_timeofday`) và theo 4 tầng (`by_stratum`).
- **COCO AP:** Dùng `pycocotools` (`COCOeval`, `maxDets=100`, 101 điểm recall) cho `AP50` và `mAP@[.50:.95]`. `ai_prelabel` dùng `score` của model; `manual` và `ai_assisted` gán hằng số `1.0`. Do điểm bằng nhau phụ thuộc thứ tự sắp xếp, chạy trên `tie_seeds` (mặc định `[17, 23, 31]`) để báo cáo `map_tie_sensitivity` (`min` / `max`). Không suy diễn confidence người từ IoU tham chiếu.
- **Inter-Annotator Agreement (`inter_annotator_agreement`):** Chỉ báo cáo `status="measured"` cùng `mean_iou`, `pair_count`, `overlap_images` khi có tập `calibration_submissions` có ảnh giao nhau thực tế giữa từ 2 annotator trở lên; nếu thiết kế 1 ảnh/người hoặc chưa có calibration overlap thì ghi nhận trung thực `status="not_measured"`.

## 7. Correction ròng & Anchoring Bias Index

- **Ghép 2 pha đo correction ròng (`correction()`):**
  - *Pha 1:* Khóa 1–1 các hộp không đổi giữa baseline AI và `ai_assisted` (cùng lớp, lệch cả 4 cạnh `<= geometry_pixels`, mặc định `1.0` px, `IoU >= 0.50`).
  - *Pha 2:* Trên phần còn lại, ghép 1–1 không ràng buộc lớp với `IoU >= 0.50`.
- **5 hành động HITL ròng:**
  - `accepted`: khớp pha 1 (không đổi lớp và hình học trong ngưỡng `1.0` px).
  - `resized`: khớp cùng lớp nhưng chênh ít nhất 1 cạnh `> geometry_pixels`.
  - `relabeled`: khớp khác lớp (cũng thống kê riêng `relabeled_and_resized` nếu vừa đổi lớp vừa đổi kích thước).
  - `deleted`: hộp AI ban đầu không ghép được với hộp sau.
  - `added`: hộp mới ở `ai_assisted` không ghép được với hộp AI ban đầu.
- **Tỷ lệ chuẩn:** `Correction rate = (deleted + resized + relabeled) / initial_boxes`; `Addition rate = added / final_boxes`. Các hành động theo từng hộp ảnh trên API `/runs/{run_id}/images/{image_id}` ánh xạ theo ID hộp `ai_assisted`; hộp `deleted` không còn trong ảnh sau nên chỉ hiển thị ở thống kê tổng hợp correction. Đây là biến đổi ròng giữa hai snapshot, không phản ánh các thao tác undo trung gian.
- **Anchoring Bias Index (`anchoring_bias()`):** Đo chênh lệch tỷ lệ các cặp TP khớp lỏng trong dải `0.55 <= IoU < 0.80` giữa hai quy trình có người: `index = assisted_loose_ratio - manual_loose_ratio`. Giá trị dương gợi ý xu hướng người làm giữ sát hộp AI sẵn có thay vì chỉnh khít biên như khi vẽ tay từ đầu.

## 8. Timing, ClickHouse Telemetry, Chi phí & Bất định

- **Timing từ ClickHouse CVAT & Inference timing:** Thời gian thao tác của con người được trích xuất trực tiếp từ chuỗi sự kiện ClickHouse CVAT (`/api/events/export`) qua `sync_cvat_telemetry()`, cộng dồn các khoảng giữa hai sự kiện liên tiếp không vượt quá `idle_cutoff_sec` (tham số hữu hạn trong `(0, 600]`, mặc định `60` giây) làm `active_seconds`, và tổng khoảng từ sự kiện đầu tới sự kiện cuối của mỗi job làm `wall_seconds` (`0 < active_seconds <= wall_seconds`, chỉ chốt vào `timings.csv` khi mọi job của block đã `completed` và bị khóa sau `evaluated`). Số liệu ClickHouse phản ánh dấu vết tương tác trong trình biên tập CVAT, không thay cho quan sát kỷ luật thao tác khi người dùng để trang job mở liên tục dưới ngưỡng `idle_cutoff_sec`. Inference đo bằng `time.perf_counter()` quanh từng ảnh có đồng bộ CUDA (`torch.cuda.synchronize()`), loại ảnh warm-up đầu tiên khỏi timed pass.
- **Chi phí & ROI Simulator:** `Cost = (human_active_seconds * human_hourly_rate + inference_seconds * machine_hourly_rate) / 3600` (mặc định đơn vị `VND`; khi chưa khai báo đơn giá, giữ `N/A`). Trên tab **Chi phí**, bộ giả lập quy mô (1.000–100.000 ảnh) nội suy từ tốc độ thực đo và đơn giá cấu hình; mọi giả định chi phí cơ hội hoặc đơn giá cần ghi rõ nguồn.
- **Khoảng tin cậy (`paired_bootstrap`):** Bootstrap ghép cặp theo `scene_id` (hoặc từng ảnh nếu chưa gắn `scene_id`), mặc định `1000` lần lặp, `seed = 17`, lấy percentile 95% CI cho hiệu số `micro-F1 (ai_assisted − manual)`. Với 4 annotator và cỡ mẫu nhỏ, khoảng tin cậy phản ánh bất định theo ảnh trong mẫu, chưa đại diện quần thể annotator rộng hơn.

## 9. Đánh giá Downstream YOLO (`downstream.py`)

- Lệnh `downstream-export` và `downstream-train` cho phép huấn luyện và đánh giá các bộ nhãn (`manual`, `ai_prelabel`, `ai_assisted`) trên **cùng tập validation độc lập** với nhiều seed (mặc định `17,23,31`), trọng số khởi điểm `yolo26n.pt` hoặc `yolo26s.pt` cùng ngân sách `epochs`/`imgsz`.
- Trước khi train, runner xác nhận các workflow có cùng ID ảnh, tên tệp, kích thước và kiểm tra checksum đã khai báo trên cùng kho ảnh. Code tự động chặn rò rỉ trực tiếp nếu phát hiện trùng `file_name` hoặc `sha256` ảnh giữa tập train và tập val; tuy nhiên nhóm vẫn phải tự bảo đảm tách biệt theo **scene/video** và kiểm tra nguồn checkpoint trước khi kết luận lợi ích downstream.

## 10. Điều kiện kết luận & tái lập

Nếu có dữ liệu calibration, hash của các bài calibration tham gia tính `run_id` để kết quả IAA thay đổi theo đúng đầu vào. Mỗi run hợp lệ lưu trọn vẹn trong thư mục 64 ký tự hex (`run_id`) gồm `result.json`, `reference.json`, `manual.json`, `ai_prelabel.json`, `ai_assisted.json` cùng hash mã nguồn evaluator, phiên bản thư viện (`numpy`, `scipy`, `pycocotools`), `manifest`, `timings` và audit trail. Chỉ dùng kết quả `data_kind = "real"` cho báo cáo nghiên cứu; mọi số liệu `synthetic_fixture` chỉ phục vụ kiểm thử phần mềm.

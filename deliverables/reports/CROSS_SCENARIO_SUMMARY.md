# So sánh AI-prelabel qua các tình huống BDD100K

> **Lưu trữ lịch sử (giai đoạn v1.0):** Tài liệu này lưu lại báo cáo đánh giá AI-only giai đoạn **v1.0** (mô hình 4 lớp `car`/`truck`/`bus`/`pedestrian` và quy trình Timer web cũ), không phản ánh phiên bản hiện hành của M49 (taxonomy 5 lớp × 4 tầng + ClickHouse telemetry CVAT). Xem tài liệu hiện hành tại [`deliverables/README.md`](../README.md).

YOLO11n thật trên CPU, Python 3.15; conf=0.05, NMS IoU=0.7, imgsz=640, seed=17. Tất cả tham chiếu là nhãn nguồn legacy 2018 chưa được A5 audit: `reference_audit_confirmed = false`. Đây là kết quả AI-only, không đại diện công người, thời gian sửa nhãn hoặc hiệu quả AI-assisted.

| Tập | Ảnh | GT | car/truck/bus/pedestrian | CPU s/ảnh | P @.05 | R @.05 | F1 @.05 | AP50 | mAP .50:.95 | cvat_seed_conf* | Giảm hộp* | F1 đỉnh* | R người <32px @.05 (TP/GT) |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 01_Clear_Daytime | 30 | 423 | 344/21/6/52 | 0.0827 | 0.3722 | 0.4681 | 0.4147 | 0.2497 | 0.1403 | 0.15 | 0.4944 | 0.4769 | 0.0000 (0/4) |
| 02_DawnDusk_Backlight | 30 | 441 | 383/13/4/41 | 0.0659 | 0.3629 | 0.5374 | 0.4333 | 0.2970 | 0.1748 | 0.25 | 0.6524 | 0.5299 | 0.0000 (0/7) |
| 03_Overcast_Daytime | 30 | 405 | 325/14/6/60 | 0.0973 | 0.4070 | 0.6321 | 0.4952 | 0.3559 | 0.2142 | 0.25 | 0.6025 | 0.5740 | 0.0000 (0/10) |
| 04_Clear_Night | 30 | 283 | 272/3/0/8 | 0.0696 | 0.2729 | 0.4523 | 0.3404 | 0.2730 | 0.1828 | 0.15 | 0.6226 | 0.3957 | N/A (0/0) |
| 05_Rainy_Daytime | 30 | 366 | 295/16/8/47 | 0.0767 | 0.3450 | 0.5656 | 0.4286 | 0.3945 | 0.2566 | 0.25 | 0.6433 | 0.5759 | 0.0000 (0/3) |
| 06_Snowy_Adverse | 30 | 356 | 287/21/3/45 | 0.0731 | 0.3358 | 0.6320 | 0.4386 | 0.5049 | 0.3657 | 0.2 | 0.6284 | 0.5851 | 0.0000 (0/8) |
| 07_Rainy_Night_DeA282 | 282 | 2687 | 2382/71/21/213 | 0.0716 | 0.2413 | 0.4693 | 0.3187 | 0.2719 | 0.1782 | 0.15 | 0.6579 | 0.3991 | 0.0222 (1/45) |

*Ngưỡng tốt nhất chỉ trên lưới .05,.10,.15,.20,.25,.30,.35,.40,.50. Đây là chọn hậu nghiệm trên chính tập đánh giá, có thiên lệch lạc quan; không đổi cấu hình final M49 và không coi là ngưỡng đã xác nhận trên holdout. AP dùng snapshot đầy đủ @.05, human=False, maxDets=100; không dùng snapshot đã chọn ngưỡng.

CPU s/ảnh là thời gian perf_counter bao quanh predict từng ảnh, gồm decode, preprocessing, inference và postprocessing; loại warm-up một ảnh mỗi tập, không gồm model load, tải dữ liệu và đánh giá. Một lượt đo trên cùng máy không chứng minh khác biệt thời gian có ý nghĩa thống kê.

Người nhỏ được định nghĩa bằng chiều cao bbox <32 pixel trên ảnh gốc. Ghép toàn bộ GT với prediction cùng lớp tại IoU≥0.5 trước khi đếm TP trong phân nhóm; N/A nếu không có GT. JSON kèm cả recall tại ngưỡng đỉnh.

## Độ nhạy thứ tự tie của COCO AP

| Tập | AP50 min–max (17/23/31) | mAP min–max (17/23/31) |
|---|---|---|
| 01_Clear_Daytime | 0.2497–0.2497 | 0.1403–0.1403 |
| 02_DawnDusk_Backlight | 0.2970–0.2970 | 0.1748–0.1748 |
| 03_Overcast_Daytime | 0.3559–0.3559 | 0.2142–0.2142 |
| 04_Clear_Night | 0.2730–0.2730 | 0.1828–0.1828 |
| 05_Rainy_Daytime | 0.3945–0.3945 | 0.2566–0.2566 |
| 06_Snowy_Adverse | 0.5049–0.5049 | 0.3657–0.3657 |
| 07_Rainy_Night_DeA282 | 0.2719–0.2719 | 0.1782–0.1782 |

## Giới hạn khoa học

Lấy mẫu có chủ đích theo attributes với seed=2026, loại ảnh M49 và DeA trước; đây không phải mẫu đại diện toàn bộ BDD100K. Các tập khác cả nội dung, mật độ và phân bố lớp nên không thể quy chênh lệch F1 riêng cho thời tiết. Nhãn dawn/dusk không xác nhận ngược sáng bằng quan sát. Tên ảnh và SHA-256 rời nhau không chứng minh độc lập video/cảnh; nhiều ảnh DeA có thể cùng video. Không có human semantic QA, A5 audit hay kiểm tra bỏ sót nhãn. Bỏ bbox crowd và suy biến; loại ảnh có bbox ngoài biên thay vì clip hay nới validate. Chỉ chấm bốn lớp, person→pedestrian có sai khác taxonomy với COCO. Không xác minh BDD100K có nằm trong pretraining hay không.

## Đối chiếu tính toàn vẹn

462 ảnh; 0 trùng tên và 0 trùng SHA-256 giữa mọi tập và với 60 ảnh M49. Mọi reference/prelabel qua validate; mọi JPEG decode được, SHA-256 và CRC32 khớp index nguồn. Mọi ZIP qua testzip. SHA256SUMS bao phủ tất cả tệp trong mỗi tập trừ chính nó. Nhãn nguồn nguyên byte nằm tại source_labels/ để tái kiểm tra chuyển đổi.

| ZIP | SHA-256 |
|---|---|
| 01_Clear_Daytime.zip | `0e89545b6658d5c22f758e611ed1087dd0ccefd7940309ece5f4a6af2e686a88` |
| 02_DawnDusk_Backlight.zip | `481b07e4d46ba13ce7943c6c94fd3f935b433d7d4f12cf3c58be487a37439594` |
| 03_Overcast_Daytime.zip | `db269ec6066fd474986d89a8229f93623dcd087bc8a7ea44c1ee01b3e21c22c0` |
| 04_Clear_Night.zip | `9a42a945a62d36f9ba08a4f584d76256713a907769cfa3205f1e2055ba98a165` |
| 05_Rainy_Daytime.zip | `a43d5afa81158003c78a85bca13bd140707395ced2029620d8724b733e161028` |
| 06_Snowy_Adverse.zip | `da07b8b75137872f8a17777281f7f1fc6de984b0f9583c5126cff7fc9abdab78` |
| 07_Rainy_Night_DeA282.zip | `1036fe499f2bdffa7f6dc171ee639a986559272aba766dfe94aac6ec5153ef44` |

## Bốn nguồn công khai đa miền nên mở rộng

| Bộ dữ liệu / nguồn | Tình huống & cách dùng | Giấy phép / giới hạn |
|---|---|---|
| [KITTI 2D](https://www.cvlibs.net/datasets/kitti/eval_object.php?obj_benchmark=2d) | Đường phố Karlsruhe, đô thị/nông thôn/cao tốc; dùng adapter `prepare-kitti` hiện có. Cần ghi rõ taxonomy và ignore regions khi so với MVP. | [CC BY-NC-SA 3.0](https://www.cvlibs.net/datasets/kitti/); dùng split training có nhãn cho nghiên cứu sinh viên. |
| [DAWN, Mendeley v3](https://data.mendeley.com/datasets/766ygrbt8y/3) | Sương mù, tuyết, mưa lớn, bão cát; kiểm tra nguồn và split nếu lấy bản Kaggle. | [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0) theo [metadata DOI chính thức](https://api.datacite.org/dois/10.17632/766ygrbt8y.3). Khác CC BY-NC 4.0 nêu trong task; không mặc định giấy phép bản Kaggle thay cho bản gốc. |
| [ACDC](https://acdc.vision.ee.ethz.ch/) | Sương mù, đêm, mưa, tuyết; nhãn semantic cần adapter bbox hoặc nhãn detection phù hợp, không so trực tiếp semantic với detection. | [Non-Commercial Research](https://acdc.vision.ee.ethz.ch/license); lấy trực tiếp từ ETH, không phân phối lại dữ liệu hay ảnh đã sửa; được chia sẻ abstract derivatives không khôi phục được dữ liệu. |
| [nuImages](https://www.nuscenes.org/nuimages) | Boston/Singapore, góc phố, ban đêm; bbox 2D có thuộc tính, cần mapping taxonomy. | [nuScenes Terms](https://www.nuscenes.org/terms-of-use); [nguồn chính thức](https://www.nuscenes.org/) xác nhận miễn phí phi thương mại. Không gọi giấy phép dữ liệu là BSD-style: giấy phép devkit và dữ liệu khác nhau; điều khoản đầy đủ cần xem trước tải. |

Giấy phép BDD100K đi kèm từng tập lấy nguyên byte từ gói DeA; [điều khoản nguồn](https://github.com/bdd100k/bdd100k/blob/master/doc/source/license.rst). Các nguồn ngoài BDD100K ở bảng mới là đề xuất, chưa tải hay đánh giá.


## Đối chiếu kết quả trong mẫu

Ở conf=0.05, 03_Overcast_Daytime đạt F1 cao nhất (0.4952); 07_Rainy_Night_DeA282 thấp nhất (0.3187). Đây là thứ hạng mô tả của mẫu, không phải kiểm định nhân quả tác động thời tiết.
- 01_Clear_Daytime: TP/FP/FN=198/334/225; người nhỏ TP/GT=0/4; ngưỡng hậu nghiệm 0.15 đưa F1 lên 0.4769.
- 02_DawnDusk_Backlight: TP/FP/FN=237/416/204; người nhỏ TP/GT=0/7; ngưỡng hậu nghiệm 0.25 đưa F1 lên 0.5299.
- 03_Overcast_Daytime: TP/FP/FN=256/373/149; người nhỏ TP/GT=0/10; ngưỡng hậu nghiệm 0.25 đưa F1 lên 0.5740.
- 04_Clear_Night: TP/FP/FN=128/341/155; người nhỏ TP/GT=0/0; ngưỡng hậu nghiệm 0.15 đưa F1 lên 0.3957.
- 05_Rainy_Daytime: TP/FP/FN=207/393/159; người nhỏ TP/GT=0/3; ngưỡng hậu nghiệm 0.25 đưa F1 lên 0.5759.
- 06_Snowy_Adverse: TP/FP/FN=225/445/131; người nhỏ TP/GT=0/8; ngưỡng hậu nghiệm 0.20 đưa F1 lên 0.5851.
- 07_Rainy_Night_DeA282: TP/FP/FN=1261/3965/1426; người nhỏ TP/GT=1/45; ngưỡng hậu nghiệm 0.15 đưa F1 lên 0.3991.

Mẫu 30 ảnh mỗi nhóm đầu có độ bất định cao; tập mưa đêm lớn hơn và được thu theo quy trình DeA trước đó. Cần holdout độc lập, phân tầng mật độ/lớp và bootstrap trước khi đưa ra kết luận khái quát.

## Lấy mẫu và nguồn

Quét 700 nhãn val từ danh sách tên được sắp xếp rồi shuffle bằng random.Random(2026), dừng khi đủ sáu nhóm. Loại trừ 60 tên M49 và toàn bộ 282 ảnh DeA trước khi tuyển nhóm mới. Trong 700 nhãn không có foggy, vì vậy không tạo tập 08 tùy chọn. Không có ảnh ứng viên phù hợp nào bị validate từ chối. HTTP Range bắt buộc trả 206 và Content-Range đúng offset; kiểm tra ZIP local header, tên member, giải nén, kích thước và CRC32 trước khi sử dụng. Với JPEG kiểm tra decode và SHA-256; cả 282 JPEG DeA cũng đối chiếu CRC32 với index ảnh BDD100K.

Bốn ảnh loại khỏi DeA: b44a7e5f-89b66e95.jpg, bcf8b229-8bcd6901.jpg, be66a004-91dbe123.jpg, c77ed723-8715d065.jpg. Không chỉnh sửa byte JPEG. source_labels/ giữ nguyên JSON legacy; reference.json chuyển frames[0].objects thành annotations bốn lớp, giữ attributes ảnh/hộp và bỏ hộp suy biến/crowd. Không tự xác nhận audit.

# Checklist nghiệm thu và trạng thái

| Hạng mục | Điều kiện | Trạng thái bàn giao |
|---|---|---|
| Data | Prepare BDD JSON, manifest checksum, taxonomy bốn lớp | Có mã, chờ bộ BDD100K thật |
| Assignments | 12 ordered pairs, một ảnh/người, số lượng cân bằng | Đã kiểm thử trên 48 ID ảnh tổng hợp |
| Inference | Model hash, manifest hash, timings, confidence | Có CLI và notebook, chờ chạy cloud thật |
| CVAT | Import/export COCO, bảo toàn ảnh và tọa độ | Đã kiểm thử chuẩn hóa JSON, chờ round-trip CVAT thật |
| Evaluation | One-to-one matching, empty/duplicate/class errors, COCO AP | Đã kiểm thử CPU |
| Correction | Union denominator, addition rate, N/A | Đã kiểm thử CPU |
| Timing/cost | Timer CSV, audit sessions, đơn giá có nguồn | Có công cụ, chờ phiên gán nhãn người |
| Portal | API, metric table, viewer, timer, JSON export | API đã kiểm thử, kiểm tra giao diện trình duyệt tùy môi trường |
| Reproducibility | Hash run, atomic outputs, package/environment versions | Đã kiểm thử chạy lại cùng đầu vào |
| Report | Word/PPT có phương pháp, nguồn và trạng thái thực nghiệm | Có trong bộ bàn giao |

Mốc tuần 1 khóa taxonomy, schema, pilot và thiết lập CVAT. Tuần 2 hoàn tất pipeline trên lô nhỏ và kiểm tra thời gian. Tuần 3 hoàn tất pilot, khóa final và tổ chức thu bài. Tuần 4 chạy benchmark cuối, audit, phân tích và bảo vệ. Mã nguồn hỗ trợ các bước này, thí nghiệm với người tham gia cần lịch làm việc thực tế của nhóm.

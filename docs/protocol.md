# Protocol đề xuất v0.1

## Căn cứ đề tài và quyết định kỹ thuật

Nguồn yêu cầu là PROJECT_CONTEXT.md, tóm tắt CSV ngày 26/11/2026. Chưa có CSV gốc để đối chiếu. Yêu cầu được ghi gồm ba workflow trên cùng benchmark, BDD100K/KITTI, portal quality/speed/correction rate và IoU/mAP/time/cost. Việc chọn một dataset BDD100K cần xác nhận theo cách hiểu của giảng viên. Stack chưa được đề tài quy định.

Thiết kế MVP dùng BDD100K detection, bốn lớp car/truck/bus/pedestrian, YOLO11n pretrained, CVAT và portal FastAPI. Inference chạy Colab hoặc Kaggle. Máy cá nhân CPU chạy phần còn lại. Chọn YOLO11n như một baseline cụ thể dễ chạy, hiệu quả của checkpoint cần được đo. Giao diện buildless và kho run JSON giúp giảm phụ thuộc triển khai cho nhóm. Model, thresholds và cỡ mẫu đều cần khóa sau pilot.

## Câu hỏi nghiên cứu

Đo sự khác biệt F1, matched IoU, AP, công sức và chi phí của manual, AI-prelabel và AI-assisted trên cùng tập ảnh. Kiểm tra dạng lỗi nào cần con người sửa nhiều và trợ giúp AI có thay đổi chất lượng/thời gian trong mẫu đã chọn hay không. Giữ mọi kết luận trong phạm vi dữ liệu và annotator đã quan sát.

## Lấy mẫu và phân công

Kế hoạch gồm 12 ảnh pilot và 48 ảnh final. prepare lấy mẫu có seed và luân phiên nhóm timeofday từ các file ảnh thực có trên máy. Đây là phân bố lấy mẫu chủ đích. Ghi lại số ảnh và instance theo nhóm, cùng tỷ lệ này so với tập nguồn. Kiểm tra nhóm cảnh/video để tách pilot/final, gán scene_id cho ảnh liên quan. Một ảnh đại diện mỗi video giúp hạn chế phụ thuộc. Script chuẩn bị chưa tự nhận diện video trùng khi metadata thiếu.

Bốn annotator A1–A4 và một người quản lý tham chiếu A5. Chia 48 ảnh vào 12 cặp có thứ tự (manual_annotator, assisted_annotator), mỗi cặp 4 ảnh. Mỗi người làm 12 manual và 12 assisted, mỗi ảnh xuất hiện một lần với mỗi người. Hai người gán cùng một ảnh dùng workflow khác nhau. A1/A3 bắt đầu manual, A2/A4 bắt đầu assisted. Cần xáo trộn thứ tự trong block và kiểm tra cân bằng điều kiện, mật độ nhãn cùng số lượng instance giữa người trước khi khóa assignment.

Pilot dùng ảnh riêng để tập thao tác, kiểm tra ánh xạ person/pedestrian, đo tải công việc, kiểm tra timer và import/export. Có thể điều chỉnh ngưỡng ở pilot. Sau khóa final, chỉ sửa lỗi phần mềm có ghi nhận, chạy lại toàn bộ evaluator nếu thay đổi logic. Nếu giảm mẫu, giảm theo block cân bằng trước khi final bắt đầu.

## Nhãn tham chiếu và tránh rò rỉ

Dùng nhãn BDD100K làm tham chiếu khởi đầu. A5 kiểm tra taxonomy và hộp bất hợp lệ trên toàn mẫu, audit thủ công 12 ảnh pilot và ảnh final trải đều điều kiện trong ngân sách. Ghi rõ số ảnh và instance thực sự được audit trong biên bản, mức đồng thuận và các sửa đổi. Các trường hợp mơ hồ cần thống nhất quy tắc trước khi nộp bài. Không cung cấp nhãn tham chiếu hoặc dashboard đối chiếu cho annotator trước submission lock. Nếu A5 không có chuyên môn xác minh đủ, mô tả rõ giới hạn chất lượng tham chiếu.

Không dùng final để chọn checkpoint, confidence, NMS hoặc taxonomy. Kiểm tra nguồn checkpoint và dữ liệu huấn luyện được công bố. Ghi lại mức độ chắc chắn về việc BDD100K xuất hiện trong pretraining. Mã định danh annotator là pseudonym, chỉ tổng hợp thông tin cần cho phân tích kinh nghiệm.

## Định nghĩa ba workflow

manual bắt đầu từ task trống. ai_prelabel là snapshot không sửa, xuất từ cùng checkpoint và cấu hình cho toàn mẫu. ai_assisted bắt đầu từ chính snapshot đó, người rà soát toàn ảnh và sửa tới tiêu chuẩn hướng dẫn. Hai workflow AI có cùng input prelabel. Ghi confidence và NMS của snapshot, AP phụ thuộc bộ hộp sau lọc này.

## Quality và matching

IoU = diện tích giao / diện tích hợp, trên bbox liên tục theo pixel ảnh gốc. COCO bbox dùng [x, y, width, height]. Không cộng 1 pixel vào chiều rộng/cao. F1@0.50 ghép 1–1 trong từng ảnh, cùng lớp, ngưỡng IoU >= 0.50. Tối ưu số cặp hợp lệ trước, sau đó tối ưu tổng IoU bằng linear assignment. Một hộp dự đoán chỉ khớp một hộp tham chiếu. Duplicate trở thành FP. Nhầm lớp dẫn tới FP lớp dự đoán và FN lớp thật.

TP là số cặp, FP là hộp dự đoán dư, FN là hộp tham chiếu bỏ sót. Precision=TP/(TP+FP), recall=TP/(TP+FN), F1=2TP/(2TP+FP+FN). Mẫu số bằng 0 hiển thị N/A. Matched IoU là trung bình IoU trên TP, luôn đọc cùng recall. Tổng hợp micro trên toàn tập và báo cáo từng lớp. by_timeofday dựa vào metadata ảnh. Phân tích kích thước, che khuất và nhầm lớp chuyên sâu cần bổ sung phân tầng cùng cỡ mẫu nếu dùng trong báo cáo cuối.

## AP và score của nhãn người

Dùng pycocotools COCOeval với AP50 và mAP@[.50:.95], 101 điểm recall, maxDets=100 mỗi lớp/ảnh. Quy tắc COCO AP sử dụng matching và sắp theo score của COCOeval, độc lập với matching F1 đã định nghĩa. AI giữ confidence từ inference. manual và ai_assisted dùng score 1.0. Khi có tie, thứ tự hộp tác động AP. Ghi seed mặc định 17 và chạy 23,31 để báo cáo khoảng min/max trên ba thứ tự cố định. Đây là kiểm tra độ nhạy giới hạn. Đưa F1 và precision/recall lên phần so sánh chính, dùng AP để đáp ứng yêu cầu và bổ trợ diễn giải. Không suy score người từ IoU tham chiếu.

## Correction và timing

Khóa 1–1 các hộp không đổi giữa snapshot AI trước/sau (cùng lớp, lệch cạnh <= 1 pixel, IoU >= 0.50) trước khi ghép hình học 1–1 các hộp còn lại không ràng buộc lớp, IoU >= 0.50. Chênh một trong bốn cạnh vượt 1 pixel được tính đổi hình học. Ghi riêng số thêm, xóa, đổi lớp và đổi hình học. Correction rate=(số xóa+số hộp được ghép có đổi lớp hoặc hình học)/số hộp AI ban đầu. Một hộp có hai loại sửa tính một lần trong tử số chung. Addition rate=số thêm/số hộp cuối. Thay đổi lớn có thể thành một lần xóa và thêm. Đây là thay đổi ròng, thiếu thông tin về những thao tác đã hoàn tác.

Đo active time theo block, gồm xem ảnh, sửa, review và xác nhận. Pause khi nghỉ hoặc làm công việc khác. Wall time chạy từ start tới submit. Timer xuất CSV có session_id. Người phụ trách audit đối chiếu assignment và log CVAT, tránh nộp trùng hoặc thiếu. CSV tổng hợp chưa tự kiểm chứng người thật hay tự động xác minh block ảnh, cần lưu bảng đối chiếu trong hồ sơ run.

Inference đo perf_counter quanh dự đoán từng ảnh có synchronize CUDA, bao gồm đọc ảnh và pipeline predict. Warm-up một ảnh đầu loại khỏi timed pass và ghi rõ. Metadata có timings theo ảnh, thời gian các stage của Ultralytics, thiết bị, config, hash model và manifest. Model load, warm-up, upload/download và môi trường cài đặt được ghi riêng khi báo cáo thời gian toàn quy trình.

## Cost và uncertainty

Cost workflow=(human_active_seconds*human_hourly_rate+inference_seconds*machine_hourly_rate)/3600. Ghi đơn vị tiền và nguồn đơn giá. Với dịch vụ miễn phí, chi phí thanh toán có thể bằng 0 theo tài khoản thực tế. Chi phí cơ hội là một giả định riêng nếu nhóm muốn phân tích, ghi rõ trong config và thuyết minh. Thời gian audit, thiết lập và vận chuyển file cần ghi riêng, công thức hiện tại đo phần công việc gán nhãn cùng inference. Khi cộng tổng chi phí thực hiện thí nghiệm, lượt AI dùng chung được tính một lần.

Evaluator cung cấp bootstrap ghép cặp theo ảnh, hoặc scene_id nếu đã khai báo, cho chênh lệch micro-F1 assisted−manual. Mặc định 1000 lần, percentile CI 95%, seed 17. Đây là bất định theo ảnh trong mẫu. Với bốn annotator và ít ảnh, kết luận về quần thể annotator và các nhóm hiếm còn hạn chế. Báo cáo thời gian từng người, số block và mô tả kinh nghiệm để người đọc đánh giá yếu tố con người.

## Tính tái lập và điều kiện kết luận

Lưu manifest, ảnh checksum, reference đã audit, checkpoint hash, config, submissions thô, timing, phiên bản môi trường và kết quả JSON. Final cần đủ ba bộ nhãn trên cùng ảnh, timing cả hai human workflow và metadata inference. Báo cáo AP cùng tie sensitivity, correction cùng mẫu số và thời gian theo thành phần. Chỉ điền bảng thực nghiệm từ run dữ liệu thực. Fixture tổng hợp phải có nhãn rõ và đặt ngoài kết quả nghiên cứu.

# Biên bản kiểm tra bàn giao · 27/11/2026

Đã chạy 17 test bằng pytest trên CPU, tất cả thành công. Các test bao phủ IoU, duplicate boxes, tối đa số cặp matching, nhầm lớp, COCO AP hoàn hảo và predictions rỗng, correction union, validation bbox/NaN/taxonomy/ảnh thiếu, remap CVAT, phân công 48 ảnh, tái lập run và API, chuẩn bị BDD JSON bằng CLI và ràng buộc hash snapshot/metadata. Hai cảnh báo deprecation xuất phát từ plugin pytest/anyio và TestClient của dependency hiện có trong môi trường.

Đã kiểm tra cú pháp các cell code notebook. Chưa chạy trên Colab/Kaggle thật. Chưa có checkpoint, dataset BDD100K hoặc người tham gia để thực hiện thí nghiệm. CVAT import/export được kiểm tra ở mức COCO JSON, vòng UI CVAT thật cần xác nhận trong pilot.

Đã mở liên kết notebook Colab bằng trình duyệt cloud, gặp trang đăng nhập Google. Việc thực thi cloud cần người dùng đăng nhập tại trang Google và cung cấp gói ảnh đã chuẩn bị. Đã build Python wheel thành công để kiểm tra cấu trúc đóng gói, wheel kiểm tra không nằm trong bộ source bàn giao.

File Word đã chuyển PDF để kiểm tra bố cục, gồm 12 trang. PowerPoint gồm 18 slide, đã chuyển PDF và kiểm tra hình ảnh cùng giới hạn tọa độ shape. Các bản PDF chỉ là file kiểm tra trong workspace.

Preview đã khởi động ứng dụng nhưng relay browser port 4173 không sẵn sàng. Giao diện chưa được xác minh trực quan bằng trình duyệt. API /, /runs, /metrics, /images và xử lý ID không hợp lệ đã được kiểm tra qua TestClient.

Các số trong fixture là đầu vào kiểm thử phần mềm. Không dùng chúng làm kết quả thực nghiệm hoặc minh chứng hiệu quả AI.

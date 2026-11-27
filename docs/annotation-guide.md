# Hướng dẫn gán nhãn cần duyệt ở pilot

Gán bounding box sát phần vật thể nhìn thấy trong ảnh, theo taxonomy và quy tắc hộp của bộ detection BDD100K đã chọn. A5 cần đối chiếu hướng dẫn dataset và chốt chính sách hộp visible/amodal bằng ảnh ví dụ pilot trước khi khóa final. Các hộp bị cắt ở biên ảnh phải nằm trong kích thước ảnh. Dùng cùng chính sách cho manual, assisted và reference.

- car gồm ô tô con theo taxonomy BDD100K. truck và bus giữ riêng. Với loại xe khó phân biệt, ghi lại mã ảnh và nhờ A5 quyết định ở pilot.
- pedestrian là người đi bộ/đứng thuộc lớp tương ứng của BDD100K. rider được loại khỏi phạm vi bốn lớp. YOLO person bao phủ rộng hơn pedestrian, vì vậy snapshot AI có thể chứa người lái xe cần xóa hoặc sửa theo hướng dẫn đã khóa.
- Rà soát toàn ảnh, gồm vật thể nhỏ, bị che khuất và sát biên. Không dùng ngưỡng kích thước tự chọn cho từng người. Trường hợp quá mơ hồ xử lý theo quy tắc chung được ghi trong biên bản pilot.
- Manual mở task trống. Assisted kiểm tra mọi hộp AI và tìm cả vật thể AI bỏ sót. Giữ nguyên hộp đạt tiêu chuẩn, thêm/xóa/đổi lớp/sửa geometry khi cần.
- Bắt đầu timer trước khi mở block, pause khi nghỉ và kết thúc sau khi nộp block. Đặt cùng mã block trong timer và bảng assignment. Ảnh đã review mà không có vật thể cũng cần đánh dấu hoàn thành.

Trước final, mọi người làm bài pilot riêng và A5 xử lý bất đồng bằng chính sách chung. Sau khi bắt đầu final, tránh trao đổi nhãn từng ảnh giữa annotator. Các vướng mắc hoặc sự cố phải được ghi lại để quyết định loại/chạy lại block nhất quán.

# Tự động hóa CVAT và benchmark M49

Cập nhật C-02a (28/11/2026): audit được ghi trước thu bài và gắn phiên bản reference; sửa nhãn bằng `tools/revise_reference.py` giữ task/bài người, yêu cầu audit mới. Hướng dẫn chi tiết và đường nâng cấp state cũ ở `docs/planning/C02A_IMPLEMENTATION.md`; phần mô tả reference bất biến/tạo lại thí nghiệm dưới đây là hành vi trước C-02a.

Pipeline dùng CVAT REST API, giữ snapshot AI, tạo task riêng theo annotator và workflow. Không tự đánh dấu job hoàn tất, tạo thời gian giả hoặc coi nhãn AI là bài làm của người.

## Môi trường và khởi động

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test,inference]"
powershell -ExecutionPolicy Bypass -File tools/start_workflow.ps1
```

Mở `http://127.0.0.1:8000/workflow.html`. Script khởi động portal và hai watcher chạy nền: pilot xử lý ngay, final chờ khóa cấu hình. Watcher kiểm tra mỗi 30 giây, ghi log và trạng thái ở `artifacts/automation/<split>/`. Khi đánh giá xong một split, watcher của split đó kết thúc.

Nếu máy khởi động lại, chạy lại script trên. Có thể đổi cổng bằng `-Port 8001`. Để dừng watcher, tạo file `artifacts/automation/pilot/STOP` hoặc `artifacts/automation/final/STOP`; xóa file đó và chạy lại script khi muốn tiếp tục.

## Đăng nhập

Đăng nhập CVAT trong tab Orca, rồi kết nối phiên đăng nhập:

```powershell
.\.venv\Scripts\python.exe tools/connect_cvat.py --page <browserPageId>
```

Hoặc cung cấp biến môi trường `CVAT_TOKEN`. Session chỉ lưu trong `artifacts/automation/.cvat-session.json`, thuộc thư mục bị Git bỏ qua. Không gửi file này trong báo cáo hoặc đính kèm source. Khi CVAT hết phiên, đăng nhập và chạy lại bước kết nối; watcher tự thử lại. Không cần đổi mật khẩu hay tạo tài khoản quản trị.

## Quy trình

1. `plan`: kiểm tra assignment và chia 8 task cho mỗi split, A1–A4 × manual/assisted. A1–A4 là mã nghiên cứu, không phải tài khoản CVAT được tự tạo. Việc phân quyền tài khoản nhóm cần cấu hình riêng trước khi thu bài nhiều người.
2. `infer`: tải YOLO11n, chạy CPU theo `configs/automation.json`, ghi model hash, manifest hash, prediction hash và thời gian thật. Các lần sau tái sử dụng đúng snapshot. Thay checkpoint hoặc cấu hình không ghi đè thí nghiệm đang có.
3. `sync`: tạo task mới có tiền tố M49, upload đúng ảnh, ánh xạ tên ảnh/frame/label theo dữ liệu CVAT thực tế. Manual để trống; assisted nạp snapshot AI một lần. Không upload tham chiếu lên CVAT. Chạy lại không ghi đè bài đã chỉnh sửa.
4. Người gán nhãn mở timer từ đúng block trên trang workflow, rồi mở CVAT. Tạm dừng khi nghỉ. Kết thúc timer để lưu session trực tiếp lên máy chủ, tự gộp CSV và tải bản sao. Hoàn tất job CVAT sau khi thực sự review mọi ảnh. Chỉ dùng một tab timer hoạt động tại một thời điểm; kết thúc phiên cũ trước khi đổi block.
5. `collect`: chờ tất cả job của split có `state=completed`, export COCO ZIP thật từ CVAT, giữ bản thô và chuẩn hóa về ID của reference. Việc kiểm chứng hình thức hoàn tất không thay thế audit hoạt động thực tế của annotator.
6. Người phụ trách kiểm tra nhãn tham chiếu và xác nhận audit trên trang workflow khi bài đã được thu. Ghi tên và phạm vi audit thực tế. Nhãn tham chiếu hiện là bản BDD100K 2018, cần audit; không tự xác nhận chất lượng. Nếu cần sửa reference sau khi đã tạo task, hãy lưu bản cũ và lập thí nghiệm mới, vì reference là một phần định danh thí nghiệm.
7. `evaluate`: chỉ chạy khi đủ bài người, audit gắn đúng hash tham chiếu và timing cho tất cả block. Tính quality/correction/time/cost và xuất run cho dashboard. Đơn giá chưa biết giữ N/A.
8. Sau khi xem kết quả pilot, người phụ trách xác nhận khóa cấu hình final trên trang workflow. Khóa chứa cấu hình inference và hash checkpoint. Watcher final tự tiếp tục inference và tạo 8 task final, rồi đi qua các bước thu bài/audit/đánh giá tương tự.

## Chạy riêng từng bước

```powershell
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step plan
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step infer
powershell -ExecutionPolicy Bypass -File tools/automate.ps1 -Split pilot -Step all
```

Nếu watcher đang chạy, dùng trạng thái/log để theo dõi thay vì chạy thêm lệnh thay đổi cùng split đồng thời. Thư mục này không có Git repository; các file nguồn mới cần được đưa vào bản quản lý phiên bản khi nhóm tạo repository.

## Bằng chứng vận hành

`artifacts/automation/validation/roundtrip-result.json` ghi kiểm tra export COCO thật từ CVAT. Đây là kiểm tra kỹ thuật, không phải bài nộp hay kết quả nghiên cứu. CVAT làm tròn tọa độ trong COCO export; kiểm tra round-trip cho phép sai số nhỏ hơn 0,02 pixel, thấp hơn ngưỡng chỉnh geometry 1 pixel của evaluator.

`artifacts/automation/environment-local.txt` lưu phiên bản package thực tế. Các gói cloud cũ được tạo trước khi thêm bộ điều phối; inference cloud vẫn dùng notebook và schema cũ tương thích. Cấu hình mặc định tự động hóa hiện chạy inference trên CPU tại máy này.

# C-02b — Codex xử lý review Antigravity

Ngày: 28/11/2026. Trạng thái: đã triển khai các bản vá P1 và kiểm thử hồi quy; **chưa đóng C-02b** vì còn review bản vá và kiểm thử thiết bị/mạng ngoài.

**Đối chiếu review vòng hai:** Antigravity xác nhận các nhóm vá trước đạt, tìm thêm lỗi tích hợp `timer.html` chưa nạp `timer-identity.js` (file HTML cũ không có thẻ `</body>` nên thao tác chèn trước thẻ đó đã không có tác dụng). Codex đã xác nhận và sửa trực tiếp HTML: nạp auth → timer → timer-identity đúng thứ tự; input annotator để trống/khóa và nút Start khóa mặc định. Test mới dùng tài khoản worker lấy trang HTML qua API, parse thứ tự script/thuộc tính và GET từng script để chắc chắn role có quyền tải. Kiểm tra HTTPS thật của cả bốn worker cũng kiểm tra script này trong HTML được phục vụ.

Kết quả sau sửa: **61 passed, 1 warning dependency**; HTTPS smoke của bốn worker chạy lại đạt. Các phát hiện P1 hiện biết đã có bản vá và bằng chứng lead; **nghiệm thu đầu cuối vẫn chờ máy/mạng ngoài**. Báo cáo Antigravity giữ lại phát hiện tại thời điểm review, không được hiểu là bản vá HTML mới chưa thực hiện.

## Đối chiếu và bản vá

| Phát hiện | Kết quả lead / xử lý | Bằng chứng |
|---|---|---|
| Khởi động tái sử dụng portal khác cấu hình | Đồng bộ cờ proxy và URL; ghi cấu hình private-access cục bộ; start_workflow tự gọi start_private_access khi đã bật private mode. Khi reuse, kiểm tra scheme qua forwarded header và public CVAT origin; không khớp thì dừng rõ ràng | Đã thấy script từ chối tiến trình cũ không có health/config mới. Sau restart đúng tiến trình project, chạy workflow → private rồi private lại thành công; HTTPS đăng nhập lại thành công |
| Cookie cùng hostname khác port | Gateway lọc cookie `m49_*` khỏi upstream, không chấp nhận Set-Cookie m49 từ CVAT và thêm Secure cho cookie CVAT trả về | Mock upstream kiểm tra không nhận portal secret, Secure cho từng cookie; kiểm tra thật HTTPS native CVAT login và cookie |
| Origin/Referer bị thay khi không có nguồn hợp lệ; signup qua gateway | Ghi qua gateway phải có Origin đúng hoặc, khi Origin vắng, Referer đúng origin + `/`. Chặn `/api/auth/register` và biến thể slash | Test request thiếu nguồn, null/foreign Origin, Referer ngoại lai; không gọi upstream khi bị chặn. Same-origin Referer được kiểm tra trước rewrite |
| Thiếu mapping trở thành assignee None | Preflight toàn plan trước mọi lời gọi CVAT. File enrollment đã tồn tại nhưng rỗng hoặc thiếu/nhân đôi role đều bị chặn; chế độ chưa cấu hình giữ tương thích các fixture cũ | Test mapping rỗng/thiếu A2 xác nhận không gọi CVAT và không ghi state |
| Timer mặc định A1, thiếu logout, chuyển trang khi hết phiên | Timer lấy role worker từ identity; chọn block được giao; chặn phiên lưu của người khác; có nút logout. Trước mỗi lệnh ghi lấy lại CSRF hiện tại; hết phiên giữ trang và hiển thị link đăng nhập tab mới | Node VM kiểm tra A2 mở timer trống thành A2/block đúng, chặn phiên A1; kiểm tra write khi hết phiên không gửi POST và không chuyển khỏi timer |

Lưu ý điều chỉnh kết luận review: Uvicorn đang cài có `proxy_headers=True` mặc định, nên chỉ thiếu cờ CLI không đủ chứng minh mọi POST luôn 403. Mismatch biến môi trường URL và việc reuse cấu hình không kiểm tra là thiếu sót đã xử lý; không ghi nhận đã tái hiện toàn bộ kịch bản lỗi như khẳng định ban đầu của worker.

## Gia cố phụ trợ

- Cookie logout dùng thuộc tính tương ứng cookie đăng nhập.
- Metadata bổ sung trong enrollment không tự thu hồi phiên khi ID/role không đổi.
- Công cụ provision tạo file tạm được đặt ACL Windows chỉ owner trước khi ghi mật khẩu; thay file chính giữ ACL này. Không chạy lại provision hoặc reset mật khẩu thật trong lượt sửa này.
- Endpoint bảo vệ vẫn là phía server, không dựa vào disable input/ẩn nút.

## Kiểm chứng

- `artifacts/automation/validation/pytest-c02b.log`: **61 passed, 1 warning dependency** sau bản vá HTML tích hợp.
- `artifacts/automation/validation/c02b-https-access.json`: bốn worker đăng nhập portal và CVAT HTTPS, tải ảnh đúng task, bị chặn reference/audit/final-lock/timing giả danh. Chạy lại sau restart các tiến trình project; không tạo timing/annotation.
- Không xóa task, sửa bbox, ký audit, mời thành viên hoặc thay đổi dữ liệu thí nghiệm trong đợt này.

## Chưa nghiệm thu

- [x] Antigravity kiểm tra bản vá độc lập; Codex xử lý và kiểm chứng phát hiện tích hợp HTML còn lại.
- [ ] Thành viên ở máy/mạng khác xác nhận vào tailnet, đăng nhập cả hai trang, thấy đúng task, mở được ảnh/UI CVAT và bị chặn tài nguyên ngoài quyền.
- [ ] Codex ghi quyết định cuối sau hai bước trên.

Các kiểm tra cookie/Origin là mock và smoke trên máy chủ; không được diễn giải thành đã thử trên máy thành viên từ xa. C-02c…f và cổng sẵn sàng pilot vẫn chưa hoàn tất.

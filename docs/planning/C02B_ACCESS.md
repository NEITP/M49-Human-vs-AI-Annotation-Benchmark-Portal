# C-02b — Truy cập riêng cho nhóm 5 người

Ngày triển khai: 28/11/2026. Người dùng xác nhận mỗi người dùng máy riêng, khác mạng; chọn Tailscale và đã đồng ý bật Serve. Phần máy chủ đã triển khai; chờ review độc lập và thử từ thiết bị/mạng ngoài trước nghiệm thu đầu cuối.

Cập nhật sau hai vòng review: xem `C02B_LEAD_FIXES.md`. Đã vá các nhóm P1 và lỗi nạp script identity trong HTML timer, có 61 test đạt và smoke HTTPS chạy lại. C-02b còn chờ thử thiết bị/mạng ngoài và quyết định nghiệm thu đầu cuối.

## Địa chỉ sử dụng

- Portal: <portal-url>/login.html
- CVAT: <cvat-url>/tasks

Hai địa chỉ chỉ phục vụ trong mạng Tailscale riêng qua Serve. Không cấu hình Funnel, không mở port-forward trên router. Máy chủ ứng dụng và gateway lắng nghe loopback `127.0.0.1`.

## Tài khoản và quyền

| Người | Tài khoản CVAT/portal | Quyền |
|---|---|---|
| A1 | m49_a1 | Hai task pilot của A1; final theo assignment |
| A2 | m49_a2 | Hai task pilot của A2; final theo assignment |
| A3 | m49_a3 | Hai task pilot của A3; final theo assignment |
| A4 | m49_a4 | Hai task pilot của A4; final theo assignment |
| A5 | <a5-admin-account> (tài khoản quản lý hiện có) | Quản lý nhóm, reference, audit, kết quả và khóa final |

A1–A4 chỉ thuộc global group `worker`, không `is_staff`/`is_superuser`. Đã gán assignee trên task và job pilot. Automation tự gán tài khoản tương ứng khi tạo/sync task final. Tên người thật và việc phân A1–A4 cần người phụ trách chốt trước thu bài.

Mật khẩu ban đầu do máy sinh, giữ trong `artifacts/automation/.team-credentials.json` (Git ignored; ACL chỉ tài khoản Windows hiện tại). Chỉ A5 đọc file và giao riêng từng mật khẩu qua kênh riêng của nhóm. Không gửi cả file cho annotator, không đưa vào zip bàn giao/chat công khai. Không reset mật khẩu tài khoản `<a5-admin-account>`. Email `.invalid` là placeholder cục bộ; không dùng email-reset cho các tài khoản này.

Đăng nhập portal và CVAT bằng cùng tài khoản nhưng hai phiên độc lập. Mật khẩu được CVAT kiểm tra ở backend; portal không lưu mật khẩu. Phiên portal là cookie HttpOnly, SameSite Strict, Secure khi HTTPS, hạn 4 giờ; session giữ trong bộ nhớ server và mất sau restart. Có CSRF token cho lệnh ghi và kiểm tra Origin. Đổi/xóa mapping `access.json` thu hồi phiên portal; không cấp vai trò theo dữ liệu từ client.

## Phân tách reference/audit

- `/timer.html` là trang timer riêng, không có viewer reference. Workflow annotator chỉ trả task của chính người đăng nhập, không trả hash reference, cấu hình AI hoặc trạng thái task người khác.
- `/reference.html?split=pilot` (hoặc `final`) và các API `/automation/reference/...` chỉ A5. Trang hiển thị ảnh và bbox tham chiếu trước thu bài; không tự sửa hoặc ký audit.
- `/runs*`, trang benchmark, API docs, audit và khóa final đều bị kiểm tra vai trò ở server. Ẩn nút trên UI không phải lớp bảo vệ chính.
- Lưu timing cho người khác bị từ chối. Audit và final-lock ghi username/ID từ phiên đã xác thực, không tin tên reviewer tự nhập.

## Kết nối bốn máy từ xa

1. A5 mở Tailscale Admin → Users, mời bốn thành viên bằng quyền thành viên thường, hoặc dùng chia sẻ thiết bị <tailnet-host> cho các tài khoản đã có tailnet riêng. Không dùng chung tài khoản Google/Tailscale của A5.
2. Mỗi người cài Tailscale trên máy riêng, đăng nhập tài khoản của chính mình, chấp nhận lời mời/chia sẻ và bật kết nối.
3. Mở hai URL HTTPS ở trên, đăng nhập bằng `m49_aN` và mật khẩu được giao riêng. CVAT và portal có thể yêu cầu đăng nhập riêng từng trang.
4. Kiểm tra trên máy ngoài: thấy đúng hai task pilot của mình; mở task A khác bị từ chối; `/reference.html`, `/automation/reference/pilot`, `/runs` và thao tác audit/final-lock không được phép.
5. A5 đăng nhập `<a5-admin-account>`, xác nhận xem reference được. Không chia sẻ phiên/tài khoản này cho annotator.

Tài liệu Tailscale: https://tailscale.com/docs/how-to/quickstart và https://tailscale.com/docs/features/tailscale-serve . Chủ tailnet tự quản lý thành viên, thiết bị và access policy; mã ứng dụng không thay thế kiểm soát mạng. Hạn mức/gói phải kiểm tra trong tài khoản thực tế.

## Khởi động lại

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/start_private_access.ps1
```

Script lấy DNSName của máy đang đăng nhập Tailscale, đặt URL CVAT công khai riêng trong biến môi trường của tiến trình, chạy portal 8000 và gateway 18080 trên loopback, cấu hình Serve 443/8443. Nếu tiến trình đang chạy và hostname thay đổi, cần dừng đúng tiến trình thuộc project rồi chạy lại để nạp URL mới; script không tự dừng tiến trình không rõ chủ.

Để khởi động thêm hai watcher khi đã sẵn sàng tiếp tục pipeline, chạy `tools/start_workflow.ps1`; script nhận cấu hình private đã lưu và dùng cùng đường khởi động. Dùng `tools/start_workflow.ps1 -NoWatchers` nếu chỉ muốn dựng portal/gateway để kiểm tra quyền. Script sẽ từ chối tái sử dụng portal không khớp URL/proxy. Phiên portal trong RAM mất khi restart; annotator phải đăng nhập lại. Không khởi động thu pilot chỉ để thử script.

Gateway cần vì Traefik CVAT hiện chỉ route Host localhost. Gateway cố định upstream `127.0.0.1:8080`, từ chối Origin khác URL HTTPS đã cấu hình trước khi đổi header nội bộ, chuyển tiếp cookie/token cho CVAT tự xác thực/phân quyền và xử lý liên kết API. Không dùng gateway như proxy tổng quát. Chưa nghiệm thu tính năng CVAT ngoài luồng annotation HTTP của M49 (ví dụ WebSocket).

Cookie portal không được chuyển sang CVAT; cookie CVAT trả về được thêm Secure. Gateway không phục vụ tự đăng ký tài khoản; request ghi không có Origin phải có Referer cùng origin trước khi header được đổi cho upstream localhost. Provision tài khoản vẫn do A5 dùng công cụ cục bộ. Quy tắc này không thay thế chính sách truy cập mạng và quản trị CVAT backend.

## Bằng chứng và trạng thái nghiệm thu

- `validation/c02b-cvat-access.json`: 4 worker × 8 task; 8 own reads được phép, 24 cross reads và 24 cross-task PATCH rỗng bị từ chối. Không sửa bbox hoặc state job.
- `validation/c02b-https-access.json`: đăng nhập thật cả 4 worker qua HTTPS portal/CVAT, đúng task, viewer/audit/final-lock/timing giả danh bị chặn, logout thu hồi phiên. Không tạo timing hoặc bài giả.
- `validation/pytest-c02b.log`: log bộ test hiện hành; bổ sung kiểm thử auth, role, CSRF, revoke, reference và gateway.
- Các bằng chứng HTTPS trên chạy từ máy chủ qua URL Serve; **chưa thay thế thử nghiệm từ máy/mạng của một thành viên khác**.

Checklist còn cần người phụ trách xác nhận:

- [ ] Gắn tên thật cho A1–A4 và giao riêng thông tin đăng nhập.
- [ ] Bốn máy đã vào tailnet/nhận chia sẻ thiết bị.
- [ ] Ít nhất một người thử từ mạng ngoài; sau đó cả bốn xác nhận quyền đúng.
- [ ] Antigravity review độc lập, Codex nghiệm thu C-02b.

C-02c…f vẫn là các đầu việc riêng; chưa mở thu pilot chỉ vì đã có URL truy cập.

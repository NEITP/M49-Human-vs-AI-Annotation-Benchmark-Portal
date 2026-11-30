# M49 · Hướng dẫn nhanh gán nhãn

Chỉ dùng địa chỉ `<portal-url>` và `<cvat-url>` do A5 gửi riêng. Quy tắc nhãn: [annotation-guide.md](annotation-guide.md).

## Phần 1 — Tờ thao tác cho annotator A1–A4 (1 trang)

**Bước 0 — Kết nối & đăng nhập.** Bật Tailscale; mở `<portal-url>` bằng trình duyệt/profile riêng. Tại **“Đăng nhập M49”**, dùng tài khoản CVAT riêng A5 cấp. Portal và CVAT là **hai phiên riêng**: lần đầu mở `<cvat-url>`, đăng nhập lại đúng tài khoản. Cookie Portal dùng `SameSite=Strict`: link từ ứng dụng chat có thể đưa về đăng nhập; hãy bookmark `<portal-url>/workflow.html` hoặc mở trực tiếp trong trình duyệt. Không đổi tài khoản trên cùng profile khi còn timer chưa lưu.

**Bước 1 — Chọn block trên Workflow (`/workflow.html`).** Làm **“Bước 1”**, hoàn tất và nộp xong mới mở **“Bước 2”**: A1/A3 làm **Manual → AI-assisted**; A2/A4 làm **AI-assisted → Manual**. Chọn đúng split Pilot/Final được A5 cho mở. Không mở đồng thời hai block hay hai tab timer.

**Bước 2 — Chạy Timer (`/timer.html`).** Tại dòng block, bấm **“Mở timer”**; kiểm tra **Annotator** (khóa theo tài khoản), **Workflow**, **Block**. Bấm **“Bắt đầu”** ngay trước khi mở job CVAT. Chỉ giữ **một tab timer**: tab thứ hai bị chặn bởi khóa có hạn 10 giây, báo **“Một tab timer khác đang giữ khóa…”**. Nghỉ/làm việc khác: **“Tạm dừng”**; quay lại: **“Tiếp tục”**. Nếu quên dừng, máy ngủ hoặc đồng hồ nhảy quá **5 phút**, timer tự tạm dừng và loại khoảng gián đoạn; kiểm tra đồng hồ trước khi tiếp tục.

**Bước 3 — Gán nhãn trên CVAT.** Quay lại dòng block trên Workflow, bấm **“Mở CVAT”**, mở job được giao. Chỉ gán `car`, `truck`, `bus`, `pedestrian`. **Manual:** vẽ từ ảnh trống. **AI-assisted:** kiểm tra mọi hộp AI; giữ hộp đúng, sửa hộp lệch, đổi lớp sai, xóa hộp thừa (kể cả `rider` bị YOLO gán nhầm `person`), thêm vật thể bỏ sót. Review **mọi ảnh**, kể cả ảnh **0 bbox**; hộp nằm trong kích thước ảnh, theo [quy tắc nhãn](annotation-guide.md). Ghi mã ảnh + mô tả ca mơ hồ để A5 chốt biên bản pilot; vào final không trao đổi đáp án từng ảnh với annotator khác.

**Bước 4 — Lưu, nộp CVAT, kết thúc Timer.** Lưu CVAT (**Save / Ctrl+S**), rồi đánh dấu hoàn thành (**State = completed / Finish the job**, tùy phiên bản CVAT). **Không sửa lại job đã `completed`**: watcher chụp snapshot sớm `task_snapshots` khi quan sát task đã hoàn thành; sửa bài đã nộp sẽ bị từ chối/cảnh báo khi thu bài. Về timer, bấm **“Hoàn tất và tải CSV”**; chờ đúng thông báo **“Đã lưu session trên máy chủ, tự gộp CSV và tải bản sao. Có thể đóng tab này.”** Giữ file `timing-<session_id>.csv` để đối chiếu.


| Sự cố                                                               | Cách xử lý ngay                                                                                                                                                                                                                               |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Hết phiên khi hoàn tất: “Phiên đã hết hạn. Dữ liệu timer được giữ.” | **Không đóng timer**. Bấm **“Đăng nhập trong tab mới, rồi thử lưu lại”**, đăng nhập đúng tài khoản, về timer bấm **“Hoàn tất và tải CSV”** lại. Gửi lại cùng `session_id` không tạo dòng trùng; **“Tiếp tục”** bị khóa khi phiên đã kết thúc. |
| Mất mạng/máy chủ tạm ngắt khi lưu                                   | CSV đã được tải về; phiên đã kết thúc được giữ. Có mạng thì bấm **“Hoàn tất và tải CSV”** lại hoặc gửi `timing-*.csv` cho A5; không tự sửa số thời gian.                                                                                      |
| Lỡ mở hai tab timer                                                 | Đóng tab dư, tiếp tục ở tab đang giữ khóa.                                                                                                                                                                                                    |
| URL block mới nhưng cảnh báo “khác block trên URL”                  | Đang khôi phục phiên cũ: hoàn tất/lưu phiên cũ trước, rồi mở block mới từ Workflow.                                                                                                                                                           |
| Tải lại trang/máy tắt đột ngột                                      | Mở lại đúng trang timer; phiên tự khôi phục ở trạng thái tạm dừng. Kiểm tra đồng hồ rồi bấm **“Tiếp tục”**; nếu đã xong bấm **“Hoàn tất và tải CSV”**. Phiên đã kết thúc chưa gửi chỉ được gửi lại.                                           |


## Phần 2 — Checklist vận hành & nghiệm thu cho A5

### Trước khi mở Pilot — H-01

- [ ] Kiểm tra Tailscale, Portal, CVAT Gateway và watcher đang chạy. Đăng nhập **A5** tại `/workflow.html`: không có **“Cảnh báo watcher”** ở split chưa đánh giá. Split đã `evaluated` không hiện cảnh báo này; không dùng việc thiếu cảnh báo để suy ra watcher còn chạy.
- [ ] Thử ít nhất **một tài khoản annotator trên máy khách từ xa** (C-02b): vào được Workflow, timer và job CVAT của mình; bị từ chối `/`, `/runs`, `/reference.html`, `/automation/reference/pilot`. Mỗi split đã chuẩn bị chỉ thấy đúng **hai block của mình**, theo **Bước 1 → Bước 2**. A1/A3: Manual trước; A2/A4: AI-assisted trước. Ghi kết quả thật và sự cố, không suy từ kiểm tra trên máy chủ.
- [ ] Chốt danh tính thật A1–A5 và lịch làm bài trong hồ sơ riêng; cấp tài khoản riêng, xác nhận đăng nhập Portal/CVAT độc lập. Thống nhất [annotation-guide.md](annotation-guide.md), taxonomy, ca khó và chính sách hộp ở pilot. Không cho A1–A4 xem reference/dashboard đối chiếu; không đổi prelabel snapshot trong pilot.

### Trong & sau Pilot — H-02, C-03

- [ ] Theo dõi từng split trên `/workflow.html` (tự cập nhật mỗi 30 giây), trạng thái watcher và **“Các block còn thiếu timing”** khi đang chờ CSV. Đối chiếu đủ 8 block người làm với assignment, job đã nộp và timing thật; xử lý CSV dự phòng, kiểm tra `session_id`, không tự điền thời gian. Timing bị khóa khi split đã `evaluated`; chuyển sự cố cho người vận hành, không ghi đè.
- [ ] Bấm **“Xem reference (A5)”** → `/reference.html?split=pilot`; dùng mục **“Ảnh”** kiểm tra trực quan ảnh/nhãn nguồn, đối chiếu **Reference SHA256** và các ảnh 0 bbox. Trang chỉ xem, không tự sửa hay ký audit.
- [ ] Cần sửa reference: người vận hành được phép dùng `tools/revise_reference.py` để giữ bản cũ, tạo phiên bản và yêu cầu audit mới; không sửa tay phá lưu trữ, không ghi đè bài người. Trên Workflow, A5 tự điền form **“Xác nhận audit tham chiếu”**: **“Tên người phụ trách”**, **“Phạm vi và ghi chú audit”** (bắt buộc: số ảnh thực sự đã xem, phạm vi và quyết định ca khó); tích **“Tôi đã thực hiện audit được mô tả ở trên.”**, bấm **“Ghi nhận audit”**. Chỉ ký phần đã thực sự làm; audit gắn hash hiện tại, AI không ký thay.

### Khóa Final — C-04

- [ ] Chỉ khóa khi pilot có `status = evaluated` (**“Đã đánh giá”**), kết quả dùng đúng phiên bản reference hiện tại đã audit. Nếu reference pilot đổi, audit và đánh giá lại trước khi khóa.
- [ ] Nếu quyết định đổi model/ngưỡng/config từ pilot, người vận hành cập nhật `configs/automation.json`, `configs/benchmark.json` **trước khi bấm “Khóa final”**; kiểm tra weights, assignment, guideline đã chốt và manifest final đều sẵn sàng. Form hiển thị cấu hình inference; A5 cần kiểm tra các đầu vào còn lại riêng.
- [ ] Trong **“Duyệt pilot và khóa cấu hình final”**, điền **“Tên người phụ trách”**; ô `notes` có gợi ý **“Ghi chú duyệt pilot, quyết định model/ngưỡng/guideline (tùy chọn)”** để ghi quyết định. Tích **“Tôi đã xem pilot và đồng ý khóa cấu hình final.”**, bấm **“Khóa final”**; chờ **“Đã ghi nhận. Pipeline sẽ tự tiếp tục ở lượt kiểm tra kế tiếp.”**
- [ ] Lưu `final-lock.json`: khóa inference/đường dẫn weights từ `configs/automation.json` và hash nội dung weights, `configs/benchmark.json`, `assignments.json`, `docs/annotation-guide.md`, manifest ảnh final. Giữ nguyên cấu hình sau khóa; đây là các giá trị/hash được kiểm tra, không phải khóa quyền ghi của hệ điều hành. Riêng `annotations` trong `final.reference.json` vẫn được sửa có phiên bản qua `revise_reference.py` và phải audit lại; không đổi manifest ảnh, không sửa bài người.

### Thu Final & lưu bằng chứng — H-03, AG-04, C-05

- [ ] Không chọn lại cấu hình theo kết quả final. Theo dõi watcher, snapshot sớm `task_snapshots`, mọi job `completed`, đủ timing và audit reference final hiện tại; điều tra cảnh báo sửa bài sau nộp trước khi tiếp tục.
- [ ] Lưu manifest/checksum, reference và lịch sử audit, cấu hình/khóa final, hash model, prelabel snapshot/metadata inference, submissions thô, timing, biên bản ca khó/sự cố và kết quả run để đối chiếu. Giữ nhãn AI tách khỏi công của người; không coi kiểm tra kỹ thuật là audit của A5.
- [ ] Rà gói bàn giao: **không chia sẻ `.cvat-session.json`, `.team-credentials.json`, cookie/token**, tên máy tailnet, IP riêng, tài khoản quản trị hoặc đường dẫn cá nhân. Hồ sơ danh tính thật giữ riêng; bản gửi nhóm chỉ dùng mã A1–A5 và URL do A5 cung cấp riêng.
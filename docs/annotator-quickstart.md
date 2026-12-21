# M49 · Hướng dẫn nhanh gán nhãn

Chỉ dùng địa chỉ `<portal-url>` và `<cvat-url>` do A5 gửi riêng. Quy tắc nhãn chi tiết xem tại [annotation-guide.md](annotation-guide.md).

## Phần 1 — Tờ thao tác cho annotator A1–A4 (1 trang)

**Bước 0 — Kết nối & đăng nhập.** Bật Tailscale; mở `<portal-url>` bằng trình duyệt/profile riêng. Tại **“Đăng nhập M49”**, dùng tài khoản CVAT riêng A5 cấp. Portal và CVAT là **hai phiên riêng**: lần đầu mở `<cvat-url>`, đăng nhập lại đúng tài khoản. Cookie Portal dùng `SameSite=Strict`: link từ ứng dụng chat có thể đưa về đăng nhập; hãy bookmark `<portal-url>/workflow.html` hoặc mở trực tiếp trong trình duyệt.

**Bước 1 — Chọn block trên Workflow (`/workflow.html`).** Làm **“Bước 1”**, hoàn tất và nộp xong mới mở **“Bước 2”**: A1/A3 làm **Manual → AI-assisted**; A2/A4 làm **AI-assisted → Manual**. Chọn đúng split Pilot/Final được A5 cho mở. Không mở đồng thời hai block.

**Bước 2 — Gán nhãn trên CVAT (đo thời gian tự động).** Tại dòng block trên Workflow, bấm **“Mở CVAT”** và mở job được giao. Không cần mở timer thủ công trên Portal: hệ thống tự tính thời gian thao tác (`active_seconds` và `wall_seconds`) trực tiếp từ log sự kiện CVAT (ClickHouse), tự động loại bỏ các khoảng nghỉ dài quá ngưỡng `idle_cutoff_sec`. Chỉ gán đúng **5 lớp chuẩn**: `car`, `heavy_vehicle` (`truck`/`bus`/`train`), `pedestrian`, `two_wheeler` (xe đạp/xe máy/người lái theo chính sách pilot), `traffic_light`.
- **Manual:** vẽ từ ảnh trống.
- **AI-assisted:** kiểm tra mọi hộp AI; giữ hộp đúng, sửa hộp lệch, đổi lớp sai, xóa hộp thừa (kể cả hộp `person` của YOLO gán nhầm cho người đi xe hai bánh khi quy ước chốt gộp/loại ở pilot), thêm vật thể bỏ sót.
- Review **mọi ảnh**, kể cả ảnh **0 bbox**; mọi hộp nằm trong kích thước ảnh theo [annotation-guide.md](annotation-guide.md). Ghi mã ảnh + mô tả ca mơ hồ để A5 chốt biên bản pilot; vào Final không trao đổi đáp án từng ảnh với annotator khác.

**Bước 3 — Lưu và nộp job trên CVAT.** Lưu CVAT (**Save / Ctrl+S**), rồi đánh dấu hoàn thành (**State = completed / Finish the job**, tùy phiên bản CVAT). **Không sửa lại job đã `completed`**: watcher chụp snapshot sớm `task_snapshots` khi quan sát task đã hoàn thành; sửa bài đã nộp sẽ bị từ chối/cảnh báo khi thu bài. Sau khi A5/watcher đồng bộ log ClickHouse, block trên `/workflow.html` chuyển sang **“✓ Đã ghi timing”**.

| Sự cố | Cách xử lý ngay |
| --- | --- |
| Hết phiên khi thao tác trên Portal: “Phiên đã hết hạn. Dữ liệu hiện tại được giữ.” | Bấm **“Đăng nhập trong tab mới, rồi thử lưu lại”**, đăng nhập đúng tài khoản rồi thử lại thao tác trên `/workflow.html`. |
| Nghỉ giữa chừng khi đang gán nhãn trên CVAT | Lưu CVAT (**Ctrl+S**) và đóng/rời job; khoảng nghỉ dài quá `idle_cutoff_sec` sẽ tự được bỏ qua khi đồng bộ ClickHouse telemetry. |
| Đã `completed` trên CVAT nhưng chưa hiện “✓ Đã ghi timing” | Báo A5 bấm **“Đồng bộ log ClickHouse (A5)”** trên `/workflow.html` (hoặc chạy `--step telemetry` / `--step all`). |
| Tải lại trang hoặc tắt trình duyệt đột ngột | Mở lại `<portal-url>/workflow.html` và CVAT; tiến độ nhãn đã lưu (`Ctrl+S`) và log sự kiện CVAT trên server vẫn được giữ nguyên. |

## Phần 2 — Checklist vận hành & nghiệm thu cho A5

### Trước khi mở Pilot — H-01

- [ ] Kiểm tra Tailscale, Portal, CVAT Gateway và watcher đang chạy. Đăng nhập **A5** tại `/workflow.html`: không có **“Cảnh báo watcher”** ở split chưa đánh giá. Split đã `evaluated` không hiện cảnh báo này; không dùng việc thiếu cảnh báo để suy ra watcher còn chạy.
- [ ] Thử ít nhất **một tài khoản annotator trên máy khách từ xa** (C-02b): vào được Workflow và job CVAT của mình; bị từ chối `/`, `/runs`, `/reference.html`, `/automation/reference/pilot`, `/automation/telemetry/pilot/sync`. Mỗi split đã chuẩn bị chỉ thấy đúng **hai block của mình**, theo **Bước 1 → Bước 2**. A1/A3: Manual trước; A2/A4: AI-assisted trước. Ghi kết quả thật và sự cố, không suy từ kiểm tra trên máy chủ.
- [ ] Chốt danh tính thật A1–A5 và lịch làm bài trong hồ sơ riêng; cấp tài khoản riêng, xác nhận đăng nhập Portal/CVAT độc lập. Thống nhất [annotation-guide.md](annotation-guide.md), taxonomy 5 lớp, ca khó và chính sách hộp ở pilot. Không cho A1–A4 xem reference/dashboard đối chiếu; không đổi prelabel snapshot trong pilot.

### Trong & sau Pilot — H-02, C-03

- [ ] Theo dõi từng split trên `/workflow.html` (tự cập nhật mỗi 30 giây), trạng thái watcher và **“Các block còn thiếu timing”** khi đang chờ đồng bộ ClickHouse (`timings.csv`). Kiểm tra đủ 8 block người làm với assignment và job đã nộp; đồng bộ timing bị khóa (`409`) khi split đã `evaluated`.
- [ ] Mở mục **“Thời gian thao tác từ ClickHouse CVAT (A5)”** trên `/workflow.html` và bấm **“Đồng bộ log ClickHouse (A5)”** (`idle_cutoff_sec = 60` giây mặc định) để xem bảng `Block` / `Active CVAT (s)` / `Wall (s)` / `Khoảng nghỉ bỏ qua` / `Trạng thái Job` và ghi `timings.csv` cho mọi block đã `completed` có `active_seconds > 0` (`--step all` cũng tự đồng bộ bước này trước khi đánh giá). `A1–A4` không nhìn thấy bảng này.
- [ ] Bấm **“Xem reference (A5)”** → `/reference.html?split=pilot`; dùng mục **“Ảnh”** kiểm tra trực quan ảnh/nhãn nguồn, đối chiếu **Reference SHA256** và các ảnh 0 bbox. Trang chỉ xem, không tự sửa hay ký audit.
- [ ] Cần sửa reference: người vận hành được phép dùng `tools/revise_reference.py` để giữ bản cũ, tạo phiên bản và yêu cầu audit mới; không sửa tay phá lưu trữ, không ghi đè bài người. Trên Workflow, A5 tự điền form **“Xác nhận audit tham chiếu”**: **“Tên người phụ trách”**, **“Phạm vi và ghi chú audit”** (bắt buộc: số ảnh thực sự đã xem, phạm vi và quyết định ca khó); tích **“Tôi đã thực hiện audit được mô tả ở trên.”**, bấm **“Ghi nhận audit”**. Chỉ ký phần đã thực sự làm; audit gắn hash hiện tại, AI không ký thay.

### Khóa Final — C-04

- [ ] Chỉ khóa khi pilot có `status = evaluated` (**“Đã đánh giá”**), kết quả dùng đúng phiên bản reference hiện tại đã audit. Nếu reference pilot đổi, audit và đánh giá lại trước khi khóa.
- [ ] Nếu quyết định đổi model/ngưỡng/config (bao gồm `inference.cvat_seed_conf`) từ pilot, người vận hành cập nhật `configs/automation.json`, `configs/benchmark.json` **trước khi bấm “Khóa final”**; kiểm tra weights, assignment, guideline đã chốt và manifest final đều sẵn sàng. Form hiển thị cấu hình inference; A5 cần kiểm tra các đầu vào còn lại riêng.
- [ ] Trong **“Duyệt pilot và khóa cấu hình final”**, điền **“Tên người phụ trách”**; ô `notes` có gợi ý **“Ghi chú duyệt pilot, quyết định model/ngưỡng/guideline (tùy chọn)”** để ghi quyết định. Tích **“Tôi đã xem pilot và đồng ý khóa cấu hình final.”**, bấm **“Khóa final”**; chờ **“Đã ghi nhận. Pipeline sẽ tự tiếp tục ở lượt kiểm tra kế tiếp.”**
- [ ] Lưu `final-lock.json`: khóa inference/đường dẫn weights từ `configs/automation.json` và hash nội dung weights, `configs/benchmark.json`, `assignments.json`, `docs/annotation-guide.md`, manifest ảnh final. Giữ nguyên cấu hình sau khóa; đây là các giá trị/hash được kiểm tra, không phải khóa quyền ghi của hệ điều hành. Riêng `annotations` trong `final.reference.json` vẫn được sửa có phiên bản qua `revise_reference.py` và phải audit lại; không đổi manifest ảnh, không sửa bài người.

### Thu Final & lưu bằng chứng — H-03, AG-04, C-05

- [ ] Không chọn lại cấu hình theo kết quả final. Theo dõi watcher, snapshot sớm `task_snapshots`, mọi job `completed`, đồng bộ ClickHouse lấy `timings.csv`, và audit reference final hiện tại; điều tra cảnh báo sửa bài sau nộp trước khi tiếp tục.
- [ ] Lưu manifest/checksum, reference và lịch sử audit, cấu hình/khóa final, hash model, prelabel snapshot/metadata inference, submissions thô, timing, biên bản ca khó/sự cố và kết quả run để đối chiếu. Giữ nhãn AI tách khỏi công của người; không coi kiểm tra kỹ thuật là audit của A5.
- [ ] Rà gói bàn giao: **không chia sẻ `.cvat-session.json`, `.team-credentials.json`, cookie/token**, tên máy tailnet, IP riêng, tài khoản quản trị hoặc đường dẫn cá nhân. Hồ sơ danh tính thật giữ riêng; bản gửi nhóm chỉ dùng mã A1–A5 và URL do A5 cung cấp riêng.

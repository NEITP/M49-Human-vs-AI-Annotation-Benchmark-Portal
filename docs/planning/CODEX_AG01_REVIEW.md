# Codex lead — Đối chiếu và nghiệm thu AG-01

Ngày kiểm tra: 27/11/2026, khoảng 23:47–23:49 UTC+7.

**Kết luận cuối:** Đã đối chiếu bản hiệu chỉnh với 10 yêu cầu và **nghiệm thu sản phẩm review, đóng AG-01 ngày 27/11/2026**. Các kết luận được dùng làm đầu vào C-02; **chưa nghiệm thu trạng thái sẵn sàng thu pilot**. Chấp nhận báo cáo không đồng nghĩa các lỗi đã được vá hoặc thí nghiệm đã hoàn thành.

## Bằng chứng lead đã kiểm tra

- Đọc báo cáo AG-01 và đối chiếu `automation.py`, `api.py`, `data.py`, `app.js`, watcher và các test liên quan.
- Tái hiện F-01 trong thư mục tạm: thay nhãn tham chiếu làm `synchronize()` từ chối binding cũ. Bản cũ được giữ nguyên. Đây là cơ chế bảo vệ cố ý nhưng luồng sửa/audit reference chưa được hỗ trợ thuận tiện, không phải bằng chứng mất dữ liệu hay bắt buộc phải xóa bài người.
- Tái hiện F-04 trong fixture: có CSV thiếu block, đã có audit, mô phỏng thu bài hoàn tất → `ValueError` thoát và status vẫn `waiting_for_reference_audit`. Đây là lỗi điều phối/trạng thái đã xác nhận.
- Tái hiện validator từ chối bbox tổng cạnh phải vượt biên 0,009 pixel. Chưa tái hiện CVAT xuất bbox như vậy từ hộp hợp lệ sát biên. Vì vậy F-03 là rủi ro P1 cần kiểm thử trước thu bài, không xác nhận P0 thực tế chỉ từ max delta 0,0088 pixel.
- Chạy lại bộ test hiện có: **25 passed, 1 warning**. Lưu log mới ở `artifacts/automation/validation/pytest-ag01-lead.log`; báo cáo máy đọc ở `ag01-lead-verification.json`. Test đạt không loại trừ các nhánh chưa được test.
- Kiểm tra HTTP chỉ đọc: `http://localhost:8080/api/server/about` trả 200; `http://127.0.0.1:8000/health` bị từ chối kết nối. Không thấy PID watcher 12408/14056 còn chạy ở thời điểm kiểm tra. Log cũ không đủ kết luận CVAT liên tục mất kết nối đến hiện tại.
- Không sửa source vận hành, task CVAT, bài người, config benchmark hoặc reference trong đợt review này; không tự khởi động lại dịch vụ.

## Quyết định đối với phát hiện

| Nhóm | Quyết định lead | Điều kiện trước khi thu bài |
|---|---|---|
| F-01 + F-09 | Chấp nhận thiếu luồng reference/audit có phiên bản | Hỗ trợ audit trước thu bài và revision tham chiếu có dấu vết; giữ snapshot/bài người; audit luôn gắn đúng phiên bản |
| F-02 + F-06 | Chấp nhận là cổng bắt buộc của vận hành nhóm | Chốt mô hình truy cập và tài khoản; kiểm tra quyền thực tế; tách/bảo vệ reference và quyền audit/khóa final. Chưa khẳng định có rò rỉ dữ liệu đã xảy ra |
| F-03 | Hạ từ P0 chưa chứng minh xuống P1 rủi ro tương thích | Test hộp sát biên trên sandbox; nếu chuẩn hóa rounding phải có giới hạn, log và giữ bản thô; không nới validator tùy ý |
| F-04 | Chấp nhận lỗi P0 trong luồng thu bài | Thiếu timing phải hiển thị danh sách block còn thiếu và tiếp tục được, không crash giữ status cũ |
| F-05 | Chấp nhận lỗi logic timer và thiếu khóa trạng thái | Chặn trộn block/người; không resume bản ghi đã finish; xử lý nhiều tab; khóa snapshot timing khi nghiệm thu |
| F-07 | Chấp nhận thiếu health/heartbeat; cập nhật quan sát hiện tại | Hiện CVAT truy cập được nhưng portal/watchers không sẵn sàng; phải kiểm tra lại trước phiên thu bài |
| F-08 + F-10 | Chấp nhận rủi ro vận hành, chưa khẳng định đã có lỗi Windows | Poll nhẹ, ghi an toàn, log có giới hạn; snapshot từng task hoàn tất; đo số request/ghi thay vì coi ước lượng là số đã đo |
| F-11 | Chấp nhận thiếu phạm vi final lock và kiểm tra weights | Khóa evaluator/assignment/manifest/guideline cùng model; thiếu file trả lỗi rõ; giữ kiểm tra origin để bảo vệ credential |
| F-12 | Chấp nhận lệch tải kiểm tra, sửa diễn giải về chất lượng AI | Confidence thấp hoặc nhiều hộp hơn reference chưa chứng minh hộp rác/FP. Chỉ kết luận sau audit và matching; không sửa snapshot giữa phiên pilot |
| F-13 | Chấp nhận thiếu chỉ dẫn thứ tự block | A1/A3 manual trước; A2/A4 assisted trước; kiểm thử URL theo cấu hình triển khai thực tế |
| F-14 | Chấp nhận yêu cầu xác minh độc lập ảnh | Cùng tiền tố tên không đủ kết luận cùng video/camera/cảnh; chỉ gán `scene_id` khi có căn cứ |
| F-15 | Chấp nhận bổ sung báo cáo theo người/block | Có bảng thời gian và số block từng người; per-class AP chỉ bổ sung nếu cần phạm vi báo cáo |
| F-16 | Chấp nhận cần làm rõ provenance; đã bổ sung log test mới | Giữ log bàn giao 17 test là lịch sử; phân biệt file hash với canonical JSON hash; gói bàn giao theo allowlist |

## Điều chỉnh kế hoạch cần áp dụng

1. Giữ hạn nội bộ 11/12 và dự phòng 12/12. Thu pilot chỉ bắt đầu khi cổng sẵn sàng được nghiệm thu, không chạy theo ngày mà bỏ kiểm tra.
2. Ngày 28/11 ưu tiên chốt yêu cầu gốc, danh tính/lịch bốn annotator và mô hình truy cập. Codex xử lý thiết kế/sửa lỗi máy; không dồn nhiệm vụ code lên quỹ 1–2 giờ/ngày của A5.
3. AG-02 chỉ hoàn tất hướng dẫn sau khi UI/luồng C-02 ổn định; có thể chốt sáng 30/11 trước phiên pilot đầu tiên, không bắt A5 duyệt tất cả vào 29/11.
4. A5 audit final theo lô từ 03–06/12 nếu phạm vi đã được duyệt; ghi đúng phần đã xem.
5. AG-04 có hai mốc: preflight đầu vào trước evaluator; hoàn thiện provenance/run ID sau evaluator. Không bắt C-05 chờ bản bằng chứng đã chứa chính run ID của C-05.
6. Thêm checkpoint tối 30/11, 04/12 và 05/12. Đây là mục tiêu theo dõi, không phải số liệu đã hoàn thành.

## C-02 — Backlog nghiệm thu trước pilot

- [x] C-02a: versioning reference/audit, không mất bài người khi sửa nhãn nguồn hợp lệ.
- [ ] C-02b: mô hình truy cập 5 người, tài khoản/quyền, reference/audit chỉ người phụ trách.
- [ ] C-02c: missing timing state; timer restore, khác block và nhiều tab; khóa timing sau nghiệm thu.
- [ ] C-02d: health dịch vụ, heartbeat, chỉ dẫn block_order và snapshot theo task.
- [ ] C-02e: sandbox round-trip cho bbox sát biên và test export/collection hoàn chỉnh.
- [ ] C-02f: phạm vi khóa final và chứng cứ regression được lưu.

Backlog trên là đề xuất sửa cụ thể, chưa phải các lỗi đã được vá. AG-01 đã hoàn tất vòng hiệu chỉnh và được lead nghiệm thu. C-02 chưa tự động chuyển thành hoàn tất và pilot chưa được mở nghiệm thu cho nhóm.

## Nghiệm thu bản hiệu chỉnh

- [x] Reference binding được diễn giải là cơ chế bảo vệ, không khẳng định mất bài hoặc buộc xóa state.
- [x] F-04 và kết quả fixture được ghi đúng là lead thực hiện.
- [x] F-03 chuyển sang rủi ro P1, cần sandbox CVAT trước khi kết luận lỗi biên thực tế.
- [x] F-02/F-06 là cổng sẵn sàng nhóm; không khẳng định đã có truy cập chéo/rò rỉ.
- [x] F-07 phân biệt log cũ, quan sát HTTP của lead và nguyên nhân chưa biết.
- [x] F-12 không dùng confidence thấp hoặc số hộp để suy ra FP khi chưa audit/matching.
- [x] F-14 không gán scene_id chỉ vì cùng tiền tố tên.
- [x] F-16 phân biệt bằng chứng lịch sử 17 test, log mới 25 test và hai định nghĩa hash.
- [x] Ước lượng poll/log và rủi ro Windows được ghi là chưa đo; giữ bảo vệ origin.
- [x] Lịch và các cổng pilot/final phản ánh góp ý lead.

Ghi chú: phản biện AG-04/C-05 phản ánh bản kế hoạch trước chỉnh sửa; CSV/JSON hiện đã bỏ phụ thuộc vào bản bằng chứng hoàn thiện sau chính run C-05.

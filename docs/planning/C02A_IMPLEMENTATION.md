# C-02a — Reference có phiên bản

Ngày triển khai: 28/11/2026. Codex thực hiện; Antigravity đã review độc lập và nêu hai điều kiện P1. Codex đã vá và kiểm thử hồi quy, nghiệm thu phạm vi C-02a với **32 test đạt**. Chưa nghiệm thu toàn bộ C-02/pilot.

- Task và collection ràng buộc theo manifest ảnh/taxonomy; state còn khóa assignment, server và snapshot AI. Sửa nhãn tham chiếu không tạo lại task hoặc ghi đè bài người.
- State cũ chỉ được migrate khi hash reference gốc, prelabel và server đều khớp. Có backup `.legacy.json`, lưu reference gốc và giữ tên/ID task cũ. Nếu reference đã bị sửa trước migration, phải khôi phục đúng bản gốc để nâng cấp, không xóa state/bài người.
- Bản reference được lưu theo canonical JSON hash trong `artifacts/automation/<split>/references/`. Sửa bằng công cụ dưới đây tạo bản gốc, bản mới và biên bản reviewer/notes/parent hash. Không đổi manifest ảnh, metadata hoặc taxonomy trong revision này.

```powershell
.\.venv\Scripts\python.exe tools/revise_reference.py --split pilot --candidate artifacts/labels/pilot.corrected.json --reviewer A5 --notes "Mo ta cac nhan da sua"
```

File candidate là bản COCO reference đầy đủ do người audit sửa; không phải bài annotator. Dùng công cụ revision trước khi chạy lại automation, thay vì ghi đè trực tiếp reference đang hoạt động.

- Audit có thể ghi trước thu bài, yêu cầu client gửi hash reference vừa review để tránh xác nhận nhầm phiên bản. Audit theo hash được lưu riêng; không ghi đè audit cũ. Bản mới bắt buộc audit lại trước evaluate; kết quả run cũ giữ nguyên.
- Nguồn audit chuẩn là `references/{reference_hash}.audit.json`; con trỏ `reference_audit.json` chỉ phục vụ tương thích khi hash khớp. Hoàn tác về đúng nội dung đã audit dùng lại audit của chính nội dung đó; mỗi lần chuyển phiên bản có event riêng trong `references/revisions/`, kể cả chuyển lặp lại v1 → v2 → v1.
- Khóa final yêu cầu audit hợp lệ và `provenance.reference` của run pilot khớp reference pilot hiện tại. Sau khi sửa reference phải evaluate lại; nếu watcher đã kết thúc sau run cũ, cần chạy lại lệnh evaluate/watcher theo hướng dẫn, không giả định nó vẫn hoạt động.
- Draft form audit được giữ trong bộ nhớ tab qua các lượt poll, tách riêng theo endpoint và hash reference. Chưa bảo đảm draft qua đóng/reload tab.
- Trang workflow hiển thị form audit khi bản hiện tại chưa có audit khớp hash. Đây chưa phải phân quyền A5; việc khóa quyền thuộc C-02b, phải hoàn tất trước khi mở cho nhóm.
- Chưa tự sửa bất kỳ bbox nguồn thật hoặc ký audit thay A5. Đã migrate state pilot cục bộ, giữ 8 ID task và prelabel, không ghi lên CVAT.

Kiểm thử mới: revision giữ task/bài; audit trước thu bài, chống ghi đè và hash cũ; legacy migration/backup; manifest thay đổi bị từ chối; collection sau revision vẫn dùng bài cũ và phát hiện file bị chỉnh. Bằng chứng migration: `artifacts/automation/validation/c02a-migration.json`.

Sau review: thêm test hoàn tác lặp lại qua các bản đã audit; final lock từ chối reference chưa đánh giá lại; collection legacy có binding và archive gốc, từ chối assignment bị đổi. Log đầy đủ: `artifacts/automation/validation/pytest-c02a.log` (32 passed, 1 warning dependency).

Hai định nghĩa hash: state/collection `manifest_sha256` là hash của `{images,categories}`; metadata inference cũ dùng cùng tên trường cho hash riêng `images`. Chúng không so chéo trực tiếp; giữ tương thích snapshot hiện có và phải chú thích khi lập sổ bằng chứng.

Các hạng mục C-02b…f (phân quyền, timer, health, sandbox biên ảnh, mở rộng phạm vi final lock) vẫn chưa hoàn tất. Không ghi lên CVAT hay sửa bbox/reference thật trong đợt vá này.

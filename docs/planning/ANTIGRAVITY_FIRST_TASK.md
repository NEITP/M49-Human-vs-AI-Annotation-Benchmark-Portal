# AG-01 — Review độc lập kỹ thuật và kế hoạch M49

Bạn là Antigravity, nhân viên dưới sự điều phối của Codex lead. Người dùng có Antigravity Pro và yêu cầu hai công cụ cùng làm job M49. Nhóm có 5 người thật; người dùng dành 1–2 giờ/ngày. Hạn hoàn thành trước 13/12/2026; kế hoạch nội bộ bàn giao 11/12, dự phòng 12/12.

## Nhiệm vụ ngay bây giờ

Đọc `docs/planning/M49_PLAN_REVIEW.md`, `docs/protocol.md`, `docs/automation.md`, `src/annotabench/automation.py`, `src/annotabench/api.py`, các script watcher/start workflow và test liên quan. Đọc các file trạng thái/validation không chứa bí mật nếu cần để đối chiếu.

Viết báo cáo review vào đúng **`docs/planning/ANTIGRAVITY_REVIEW.md`**. Đây là đầu việc review, không phải triển khai ticket tiếp theo.

## Câu hỏi cần trả lời

1. Lịch có hợp lý với 12 pilot, 48 final, 4 annotator + 1 người phụ trách reference và 1–2 giờ/ngày của chủ nhiệm không? Không giả định cả nhóm đã có lịch.
2. Có lỗi cản vận hành, thu bài, lưu timing, khôi phục hoặc export/evaluate không? Chỉ ra file và đoạn logic.
3. Có điểm yếu ở audit/correction của reference, khóa final, idempotency và bảo vệ bài người không?
4. Có rủi ro rò rỉ reference/phân quyền không, khi A1–A4 hiện mới là pseudonym và task tạo bởi cùng một tài khoản?
5. Bằng chứng 25 test đạt và round-trip COCO chứng minh được gì, còn thiếu phép thử nào? Không ghi đã chạy test nếu chỉ đọc log.
6. Đề xuất 3–5 việc P0/P1, mỗi việc có tiêu chí đạt và thời điểm cần làm trước thu pilot/final.

## Quyền và giới hạn

- Workspace: `C:/Users/dinhq/Documents/M49_Full_Delivery/m49`.
- Chỉ được sửa/tạo `docs/planning/ANTIGRAVITY_REVIEW.md`.
- Không sửa source/config/reference/submissions; không tác động CVAT hoặc các tiến trình đang chạy; không đánh dấu job complete; không tạo timing hay kết quả benchmark giả.
- Không đọc, in hoặc sao chép `artifacts/automation/.cvat-session.json`, cookie/token, biến môi trường bí mật hoặc hồ sơ tài khoản.
- Không liên hệ người khác, không mở worker khác, không chạy ticket AG-02 trở đi.
- Có thể đọc test/code/log không chứa bí mật; không cần chạy lại test chỉ để xác nhận log cũ. Nếu thực sự cần một phép thử, nêu lý do và giữ nó trong báo cáo đề xuất, không đụng dữ liệu thật.

## Đầu ra

Báo cáo tiếng Việt gồm: kết luận; bảng phát hiện mức độ P0/P1/P2 với đường dẫn/bằng chứng; các giả định chưa kiểm chứng; đề xuất điều chỉnh lịch/checklist; danh sách file đã đọc. Nêu rõ các giới hạn và phân biệt quan sát với suy luận. Khi xong, báo về Codex bằng cơ chế worker_done của Orca; Codex là người nghiệm thu, không tự ghi ticket đã được lead chấp nhận.

Placement: this machine (local), the M49 workspace and CVAT are on this machine.

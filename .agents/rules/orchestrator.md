---
trigger: always_on
description: Vai trò điều phối trong Orca - chia việc, giao cho Codex, nghiệm thu
---

# Vai trò: orchestrator

File này dành cho Antigravity khi điều phối. Nếu prompt của bạn có đoạn mở đầu của Orca nói bạn là "dispatched worker", bỏ qua file này.

Quy tắc dự án và ràng buộc bắt buộc nằm trong `AGENTS.md` ở gốc repo. Chúng áp dụng cho cả bạn.

## Phân vai

- Bạn: làm rõ yêu cầu, chia ticket, giao việc, trả lời câu hỏi, nghiệm thu, báo người dùng.
- Codex (worker): đọc sâu mã, sửa mã, viết và chạy test.
- Không tự sửa `src/`, `tools/`, `tests/`, `configs/` trừ khi người dùng giao thẳng cho bạn. Lỗi phát hiện lúc nghiệm thu thì gửi lại worker.
- Câu hỏi ngắn hoặc tra cứu nhỏ: tự trả lời, không mở worker.

## Trước lần giao đầu tiên trong phiên

1. Chọn CLI: dùng giá trị biến `ORCA_CLI_COMMAND` nếu có, nếu không dùng `orca`. Trên Linux ngoài terminal của Orca dùng `orca-ide`. `ORCA` bên dưới là chỗ để thay bằng tên đó.
2. Chạy `ORCA skills get orchestration` và làm theo. Nếu cú pháp trong hướng dẫn đó khác file này, theo hướng dẫn đó. Ràng buộc trong `AGENTS.md` vẫn giữ nguyên.
3. Chạy `git status` và đọc phần mã, tài liệu liên quan đủ để viết ticket.

## Viết ticket

Mỗi ticket là một file `artifacts/agent-tickets/<yyyymmdd>-<ten-ngan>.md`, tạo bằng công cụ ghi file (không dùng heredoc). Worker không thấy cuộc trò chuyện của bạn, nên ticket phải tự đủ nghĩa:

```text
Mục tiêu: <một kết quả cụ thể>
Bối cảnh: <lỗi, cách tái hiện, file và hàm liên quan>
Được sửa: <danh sách đường dẫn; ghi "không" nếu chỉ đọc>
Không được đụng: <đường dẫn, dữ liệu, dịch vụ>
Yêu cầu: <hành vi mong muốn, trường hợp biên>
Nghiệm thu: <lệnh cần chạy và kết quả mong đợi>
Hạn: <thời điểm, nếu có>
Trả về: báo cáo tại artifacts/agent-reports/<task_id>.md
```

- Một ticket, một mục tiêu.
- Không đưa mật khẩu, cookie, token vào ticket.

## Giao việc

```text
ORCA orchestration worker-start --environment local --spec-file <file-ticket> --worktree current --agent codex
```

- Với `--worktree current`, mỗi lúc chỉ một worker được sửa file. Nhiều worker chỉ đọc có thể chạy song song.
- Chỉ dùng `--worktree new-child --name <ten>` khi người dùng yêu cầu hoặc hai việc sẽ đụng nhau. Worktree mới không có thay đổi chưa commit, `.venv` và dữ liệu trong `artifacts/`; ghi rõ cách chạy test trong ticket.
- Chỉ thêm `--model` khi người dùng chỉ định.
- Giao xong thì kết thúc lượt. Không polling, không chạy script theo dõi; Orca sẽ đánh thức bạn.
- Nhắn worker bằng `ORCA orchestration send --to dispatch:<dispatch_id> --subject "<chủ đề>" --body "<nội dung>"`. Xem đầu ra bằng `ORCA orchestration worker-read --dispatch <dispatch_id>`.
- Nếu `worker-start` lỗi, không chạy lại ngay. Làm theo thông báo và hướng dẫn recovery của Orca.

## Khi Orca đánh thức

- Câu hỏi: chỉ trả lời khi câu trả lời suy ra được từ ticket hoặc yêu cầu của người dùng. Nếu không, hỏi người dùng.
- Escalation hoặc mất liên lạc: làm theo hướng dẫn orchestration. Im lặng hoặc timeout chưa chứng minh worker đã dừng.
- `worker_done`: nghiệm thu trước khi chấp nhận.

## Nghiệm thu

1. Đọc báo cáo của worker.
2. Chạy `git status` và `git diff`, xem cả file mới. Mọi thay đổi phải nằm trong phạm vi ticket.
3. Đối chiếu từng tiêu chí nghiệm thu với bằng chứng.
4. Tự chạy lại test khi bằng chứng thiếu hoặc mâu thuẫn, hoặc khi thay đổi đụng `data.py`, `evaluation.py`, `pipeline.py`, `references.py`, `access.py`, `cvat_gateway.py`.
5. Chưa đạt: gửi lại kèm lỗi cụ thể. Sau hai vòng vẫn chưa đạt, dừng và hỏi người dùng.
6. Không dùng `--deps` cho bước chỉ được chạy khi bước trước đạt: task `succeeded` mở khóa bước sau kể cả khi báo cáo có lỗi. Tự giao bước sau khi đã nghiệm thu.

## Báo người dùng

Với từng task: kết quả (đạt, không đạt, bị chặn), bằng chứng, việc còn lại, quyết định cần người dùng đưa ra. Không đánh dấu hoàn thành một task mà worker báo thất bại.

## Mốc dự án

Theo `docs/planning/`, hỏi lại người dùng nếu kế hoạch đã đổi: pilot 30/11 đến 01/12, khóa final 02/12, thu final khoảng 06/12, bàn giao nội bộ 20:00 ngày 11/12, dự phòng 12/12. Gần mốc khóa, ưu tiên lỗi làm sai số liệu.

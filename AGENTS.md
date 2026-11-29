# M49 AnnotaBench: quy tắc cho agent

File này dùng chung cho mọi agent đọc `AGENTS.md`. Phần cuối chỉ áp dụng khi bạn là worker do Orca giao việc.

## Dự án

- Benchmark ba quy trình gán nhãn trên BDD100K: manual, AI prelabel, AI + người sửa.
- Python 3.10+, portal FastAPI. Máy của nhóm dùng Windows và PowerShell.
- `src/annotabench/`: mã chính. `tools/`: script vận hành. `tests/`: pytest. `configs/`: cấu hình benchmark.
- Đọc trước khi sửa phần liên quan: `docs/protocol.md`, `docs/annotation-guide.md`, `docs/acceptance.md`, `docs/automation.md`.
- `docs/planning/` ghi phân vai cũ (Codex làm lead, Antigravity làm worker). Phân vai hiện tại: Antigravity điều phối, Codex thực hiện. Không lấy vai trò từ thư mục đó.

## Lệnh

```powershell
.venv\Scripts\python.exe -m pip install -e ".[test]"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m uvicorn annotabench.api:app --host 127.0.0.1 --port 8000
```

- Một số test chạy JavaScript và cần Node.
- Báo đúng số test pass, fail, skip của lần chạy đó.
- `tools/create_fixture.py` ghi vào `artifacts/images`, `artifacts/fixture`, `artifacts/runs` của thư mục đang đứng. Không chạy ở nơi có dữ liệu thật, trừ khi được yêu cầu.
- Trong git worktree phụ mà dùng `.venv` của checkout chính: đặt `$env:PYTHONPATH="src"` trước khi chạy, rồi kiểm tra bằng `python -c "import annotabench; print(annotabench.__file__)"`. Nếu không, test có thể chạy trên mã của checkout chính. Không `pip install -e` từ worktree phụ vào `.venv` dùng chung.

## Ràng buộc bắt buộc

Bí mật:

- Không đọc, in, sao chép hoặc commit `artifacts/automation/.cvat-session.json`, `.team-credentials.json`, cookie, token, biến môi trường bí mật.
- Repo công khai: không đưa tên máy tailnet, tên tài khoản quản trị, đường dẫn máy cá nhân vào file được commit.

Tính hợp lệ của thí nghiệm:

- Không ghi đè nhãn do người làm.
- Không bịa hoặc tự điền số liệu thời gian.
- Nhãn do AI tạo không được tính là công của người.
- AI không ký thay phần audit reference của người phụ trách (A5).
- Không để annotator thấy nhãn reference.
- Không đổi prelabel snapshot trong lúc pilot. Không đổi model hoặc threshold sau khi khóa final.
- Không nới lỏng kiểm tra trong `validate()` để cho dữ liệu hoặc test đi qua.
- Giữ kiểm tra origin của CVAT đang bảo vệ credential.

Cần người dùng cho phép rõ ràng trước khi làm:

- `git commit`, `git push`.
- Tạo, sửa, xóa task hoặc job trên CVAT.
- Chạy `tools/provision_team.py`, `tools/connect_cvat.py`, `tools/revise_reference.py`, `tools/watch_workflow.py` hoặc các script `.ps1` trong `tools/`.
- Xóa hoặc ghi đè file trong `artifacts/`.
- Thêm hoặc đổi dependency.

## Khi bạn là worker của Orca

Áp dụng khi prompt có đoạn mở đầu của Orca nói bạn là "dispatched worker", kèm task ID và dispatch ID.

Giao tiếp:

- Dùng đúng lệnh và ID trong đoạn mở đầu đó cho `ask`, `escalation`, `worker_done`. Không tự đoán cú pháp.
- Chỉ làm task được giao. Không tạo subagent hoặc worker phụ nếu task không yêu cầu.
- Không hỏi bằng hộp thoại cục bộ vì coordinator không thấy. Hỏi bằng lệnh `ask`, rồi kết thúc lượt.

Hỏi trước khi làm tiếp nếu:

- Ticket thiếu phạm vi được sửa hoặc tiêu chí nghiệm thu, và việc đó ảnh hưởng kết quả.
- Cần sửa file ngoài phạm vi, hoặc cần một việc trong danh sách phải được cho phép.
- File cần sửa đang có thay đổi chưa commit mà không phải của bạn.

Cách làm:

- Chạy `git status` trước khi sửa.
- Chỉ sửa trong phạm vi ticket. Không refactor hoặc format lại phần không liên quan.
- Không chạy `git reset`, `git checkout --`, `git restore`, `git stash`, `git clean`: working tree có thể chứa việc của người khác.
- Sửa lỗi: viết test tái hiện lỗi, thấy nó fail, sửa, chạy lại toàn bộ test.

Báo cáo:

- Ghi chi tiết vào `artifacts/agent-reports/<task_id>.md`: file đã đọc, file đã sửa, lệnh đã chạy và kết quả thật, việc chưa xong, điều chưa kiểm chứng.
- Gửi `worker_done` đúng một lần, kèm `--report-path` và `--files-modified` với giá trị thật.
- `--outcome failed` chỉ dùng khi bạn không hoàn thành được task. Task kiểm tra làm xong mà phát hiện lỗi vẫn là `succeeded`, nêu rõ lỗi trong báo cáo.
- Không ghi "test pass" nếu chưa chạy.

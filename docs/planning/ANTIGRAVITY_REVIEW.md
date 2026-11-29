# AG-01 — Báo cáo review độc lập kỹ thuật và kế hoạch M49

- **Người thực hiện:** Antigravity (worker dưới điều phối của Codex lead)
- **Thời điểm lập bản đầu:** 27/11/2026 (UTC+7)
- **Thời điểm hiệu chỉnh:** 27/11/2026 (UTC+7), sau phản hồi đối chiếu của Codex lead (`docs/planning/CODEX_AG01_REVIEW.md`)
- **Trạng thái:** Bản hiệu chỉnh đã được **Codex lead nghiệm thu và đóng AG-01 ngày 27/11/2026**. Chỉ nghiệm thu sản phẩm review; **chưa mở thu pilot, chưa xác nhận C-02 đã sửa xong**. Quyết định lead nằm trong `docs/planning/CODEX_AG01_REVIEW.md`.
- **Ghi chú lead khi nghiệm thu:** Nhận xét về phụ thuộc AG-04/C-05 là đối chiếu bản kế hoạch trước chỉnh sửa; bảng ticket hiện đã tách điều kiện preflight khỏi hoàn thiện bằng chứng sau run. Quan sát dịch vụ trong báo cáo là tại thời điểm kiểm tra, không phải giám sát liên tục.
- **Phạm vi & giới hạn kiểm tra:** Antigravity chỉ đọc mã nguồn, cấu hình, tài liệu kế hoạch, bài kiểm thử và các file trạng thái/validation không chứa bí mật trong workspace `<workspace-root>`. **Không** đọc/sao chép `artifacts/automation/.cvat-session.json`, cookie/token hay biến môi trường bí mật; **không** tự chạy `pytest`, không tự truy vấn/tác động tới CVAT hay tiến trình nền; **không** chỉnh sửa mã nguồn, cấu hình, dữ liệu hay khởi động lại dịch vụ. Mọi kết quả tái hiện fixture, chạy `pytest` (25 passed) và kiểm tra HTTP chỉ đọc trong bản hiệu chỉnh này được trích dẫn rõ là **kết quả do Codex lead thực hiện** theo `docs/planning/CODEX_AG01_REVIEW.md`, `artifacts/automation/validation/ag01-lead-verification.json` và `artifacts/automation/validation/pytest-ag01-lead.log`.

> **Ghi chú hiệu chỉnh (Revision Note — 27/11/2026):**
> Bản báo cáo này cập nhật 10 điểm theo đối chiếu của Codex lead: (1) F-01 làm rõ cơ chế binding là bảo vệ fail-closed cố ý giữ nguyên state cũ (không gây mất dữ liệu/không đòi xóa bài người), trọng tâm là thiếu luồng revision/audit reference có phiên bản; (2) F-04 bổ sung trích dẫn tái hiện fixture do Codex lead chạy; (3) F-03 hạ từ P0 xuống P1 rủi ro tương thích chờ kiểm thử hộp sát biên thật trên sandbox và không nới lỏng `validate()` âm thầm; (4) F-02/F-06 định vị là cổng sẵn sàng đa người bắt buộc, khẳng định chưa có rò rỉ dữ liệu thực tế được xác minh; (5) F-07 tách rõ lịch sử log 26/11, quan sát HTTP hiện tại của lead ngày 27/11 (CVAT 200, portal từ chối kết nối, không còn PID watcher cũ) và nguyên nhân chưa xác định; (6) F-12 sửa diễn giải về số hộp/`conf=0.05` là tải rà soát, không kết luận FP/hộp rác khi chưa audit/matching và giữ nguyên snapshot trong phiên pilot; (7) F-14 khẳng định trùng tiền tố tên file không chứng minh cùng camera/video/cảnh và không tự động gom `scene_id` theo tiền tố; (8) F-16 cập nhật log lead-run `25 passed, 1 warning`, giữ nguyên log bàn giao 17 test là lịch sử và phân biệt hai định nghĩa hash; (9) F-08/F-13 gắn nhãn rõ các ước lượng tải/rủi ro chưa đo trực tiếp và giữ cơ chế bảo vệ origin cho credential; (10) cập nhật làm rõ lịch trình (cổng sẵn sàng trước pilot, AG-02 chốt sau khi UI C-02 ổn định có thể sáng 30/11, AG-04 tách preflight trước C-05 và hoàn thiện sau C-05, mốc theo dõi 30/11–04/12–05/12, giữ hạn nội bộ 11/12 và dự phòng 12/12).

---

## 1. Kết luận tổng quan

**Kết luận ngắn:** Nền tảng thuật toán cốt lõi (matching 1–1, F1/IoU, correction rate union, COCO AP tie sensitivity, paired bootstrap, hash provenance) được thiết kế chặt chẽ và thận trọng về mặt khoa học. Tuy nhiên, **hệ thống chưa đạt cổng sẵn sàng để mở thu bài pilot với 4 annotator thật** khi chưa hoàn tất các hạng mục **P0** (lỗi luồng điều phối/timing, thiếu luồng revision/audit reference có phiên bản, và cổng sẵn sàng đa người/bảo vệ giao diện tham chiếu). Việc thu pilot chỉ nên bắt đầu sau khi cổng sẵn sàng được nghiệm thu, không chạy theo ngày mà bỏ qua kiểm tra.

Bốn nhóm việc chặn trước khi mở thu pilot (thuộc backlog `C-02` và chuẩn bị `H-01`):

1. **Thiếu luồng sửa/audit nhãn tham chiếu có phiên bản (F-01 + F-09, P0):** Cơ chế binding hiện tại trong `synchronize()` và `collection.json` là chốt bảo vệ *fail-closed* cố ý theo `digest(reference)` (gồm cả `annotations`) để giữ nguyên thí nghiệm cũ. Vì 8 task pilot `#35–#42` đã gắn bản BDD100K 2018 chưa audit, hiện chưa có luồng được hỗ trợ để A5 sửa nhãn nguồn hợp lệ và gắn biên bản audit có phiên bản mà vẫn giữ nguyên bài người/state hiện có.
2. **Cổng sẵn sàng vận hành đa người & cô lập giao diện tham chiếu (F-02 + F-06, P0):** Hiện chưa ghi nhận rò rỉ dữ liệu thực tế nào, nhưng cấu hình hiện trạng (8 task pilot tạo bởi 1 tài khoản `<a5-admin-account>`, portal lắng nghe `127.0.0.1:8000`, CVAT dùng `localhost:8080`, trang Timer `/` dùng chung trang với Viewer hiển thị nhãn tham chiếu và không xác thực vai trò cho audit/final-lock) chưa đạt điều kiện mở cho 4 annotator thật làm việc độc lập theo thiết kế crossover.
3. **Lỗi điều phối khi thiếu timing block & lỗi logic Timer (F-04 + F-05, P0):**
   - Lỗi F-04 đã được Codex lead tái hiện trên fixture cô lập: khi `timings.csv` đã có một phần block, `automation.py` văng `ValueError` trước khi ghi `status.json`, để lại trạng thái cũ `waiting_for_reference_audit`.
   - Timer (`app.js`) còn lỗi khi khôi phục phiên cũ trong `localStorage` đè lên query params block mới, cho phép bấm Tiếp tục sau khi đã tạo `finishedRecord` (khi reload sau lỗi gửi API), chưa xử lý mở 2 tab song song; và `/automation/timings` chưa khóa sau khi split đã nghiệm thu/đánh giá.
4. **Rủi ro lịch trình & sức khỏe dịch vụ (F-07, P1; kèm nút thắt 28–29/11):** Quan sát hiện tại của Codex lead (27/11 ~23:47 UTC+7) cho thấy CVAT phản hồi HTTP 200 nhưng portal cổng 8000 và hai watcher cũ không chạy, trong khi UI chưa có cơ chế health/heartbeat. Về lịch, cần tách việc kỹ thuật (`C-02`) khỏi quỹ 1–2 giờ/ngày của A5, chỉ chốt hướng dẫn `AG-02` sau khi UI ổn định (có thể sáng 30/11), và giữ nguyên hạn nội bộ 11/12 + dự phòng 12/12.

---

## 2. Trả lời chi tiết 6 câu hỏi review

### Câu hỏi 1: Đánh giá tính hợp lý của lịch (12 pilot, 48 final, 4 annotator + 1 A5, 1–2 giờ/ngày)

**Quan sát trực tiếp từ tài liệu kế hoạch (`docs/planning/M49_PLAN_REVIEW.md`, `docs/planning/M49_TASKS.csv`, `artifacts/DATA_SOURCE.json`):**
- Thời điểm hiện tại là cuối ngày 27/11/2026; mốc bàn giao nội bộ là **20:00 ngày 11/12** (còn 14 ngày), ngày đệm dự phòng là **18:00 ngày 12/12**, hạn cứng trước 13/12.
- Pilot: 12 ảnh (150 bbox reference nguồn 2018; 255 bbox AI prelabel ở `conf=0.05`), 4 annotator × (3 manual + 3 assisted) = 24 lượt ảnh trong kế hoạch 30/11–01/12.
- Final: 48 ảnh (606 bbox reference nguồn 2018), 4 annotator × (12 manual + 12 assisted) = 96 lượt ảnh trong kế hoạch 04/12–06/12.
- Quỹ thời gian đã xác nhận chỉ có **1–2 giờ/ngày** của chủ nhiệm (đề xuất làm A5). Lịch của 4 thành viên còn lại **chưa được chốt**.

**Suy luận & đánh giá điểm nghẽn:**
- **Mức độ khả thi tổng thể:** Khả thi về mặt tổng khối lượng ảnh (30 lượt ảnh/annotator trong 2 tuần) và mốc nội bộ 11/12 + đệm 12/12 là hợp lý, **nhưng cần điều chỉnh các nút thắt phụ thuộc** và áp dụng nguyên tắc **cổng sẵn sàng trước khi thu pilot** (không chạy theo ngày nếu chưa đạt nghiệm thu sẵn sàng):
  1. **Nút thắt 28–29/11 với quỹ 1–2 giờ/ngày của chủ nhiệm:** Kế hoạch ban đầu dồn `C-01`, `AG-01`, `C-02`, `AG-02`, `H-01` vào 48 giờ. Cần phân tách rõ: ngày 28/11 chủ nhiệm tập trung quỹ 1–2 giờ vào `C-01` (đối chiếu yêu cầu gốc), chốt danh tính/lịch 4 annotator và mô hình truy cập; Codex đảm nhận toàn bộ thiết kế/vá lỗi kỹ thuật `C-02` (không dồn nhiệm vụ code lên A5). `AG-02` chỉ hoàn tất sau khi UI/luồng `C-02` ổn định (có thể chốt sáng 30/11 trước phiên pilot đầu tiên) để không ép A5 duyệt tất cả trong ngày 29/11.
  2. **Rủi ro chưa có lịch 4 annotator ở cửa sổ Pilot (30/11–01/12) và Final (04/12–06/12):**
     - Nếu 4 người phải làm **tuần tự trên 1 máy cục bộ**, cửa sổ 2–3 ngày rất chật nếu lệch lịch cá nhân; cần chốt mô hình truy cập ngay ngày 28/11.
     - Ở pilot hiện tại, snapshot `ai_prelabel.json` (`conf=0.05`) có **255 hộp** trên 12 ảnh, phân bố tải rà soát lệch giữa các annotator (riêng `ai_assisted_A4` có **103 hộp / 3 ảnh**, gấp gần 3 lần `ai_assisted_A3` có 35 hộp). Điều này có thể làm thời lượng phiên pilot của A4 cao hơn mặt bằng chung; cần đo thời gian thực ở pilot và **không** chỉnh sửa snapshot trong khi phiên pilot đang diễn ra.
     - Vì `collect()` yêu cầu đủ 8/8 block `completed` mới khóa tập hợp, trễ 1 annotator sẽ kéo lùi cổng `C-03`/`C-04` (02/12).
  3. **Tải của A5 ở cổng 02/12 (`C-03` + `C-04`) và giai đoạn audit Final (03–06/12):**
     - Ngày 02/12 gộp phân tích pilot (`C-03`) và duyệt khóa final (`C-04`) vào quỹ 1–2 giờ của chủ nhiệm; cần dữ liệu pilot đầy đủ từ tối 01/12.
     - Audit 48 ảnh final (606 bbox nguồn 2018): nên chia lô từ **03/12 đến 06/12** (sau khi phạm vi audit được duyệt ở `C-04`) thay vì dồn vào 06/12, và ghi chính xác phần thực sự đã xem.
  4. **Vòng phụ thuộc `AG-04` ↔ `C-05` ngày 07/12:** `M49_TASKS.csv` đặt `C-05` phụ thuộc `AG-04`, trong khi sổ bằng chứng cuối cần chứa `run_id` của chính `C-05`. Cần tách `AG-04` làm 2 mốc: preflight kiểm tra đủ đầu vào **trước `C-05`**, và hoàn thiện provenance/run ID **sau `C-05`**.
  5. **Rủi ro phạm vi từ `C-01`:** Nếu đối chiếu CSV đề tài gốc ngày 28/11 cho thấy giảng viên bắt buộc thêm **KITTI**, lịch hiện tại sẽ không đủ và cần cập nhật lại phạm vi ngay trong 28/11.

---

### Câu hỏi 2: Lỗi cản vận hành, thu bài, lưu timing, khôi phục và export/evaluate

Các mục dưới đây phân biệt rõ **quan sát trực tiếp** (từ mã nguồn/file trạng thái), **tái hiện do Codex lead chạy** (`ag01-lead-verification.json`, `CODEX_AG01_REVIEW.md`), và **ước lượng / suy luận rủi ro**:

1. **Thiếu luồng revision/audit cho `reference.json` sau khi đã `sync` — F-01 (`src/annotabench/automation.py:98,103,133-135,203,327-328`):**
   - **Quan sát mã nguồn:** `task_plan()` đưa `signature = digest(reference)[:10]` vào tên task CVAT (`M49-{split}-{signature}-...`); `synchronize()` kiểm tra `state.get("binding", binding) != binding` với `binding["reference"] = digest(reference)` (hash gồm cả `annotations`); `collect()` (L203) tiếp tục đối chiếu `collection["reference_sha256"] != digest(reference)`. `artifacts/automation/pilot/state.json:73` hiện đang khóa `binding.reference = "1c3752157faac07dfe4fb51e7792e4854995402a96ad75f725de1ce4698fa957"` (bản 2018 chưa audit) cho 8 task `#35–#42`.
   - **Tái hiện do Codex lead chạy (`ag01-lead-verification.json`):** Đã tái hiện trong thư mục tạm — thay nhãn tham chiếu khiến `synchronize()` từ chối binding cũ với thông báo `"Reference/prelabel/server changed; preserve existing experiment and use a new state folder"` và **giữ nguyên state cũ (`preserved_existing_state: true`)**.
   - **Đánh giá:** Đây là cơ chế bảo vệ *fail-closed* cố ý, **không gây mất dữ liệu** và không đồng nghĩa phải xóa task hay bài người. Tuy nhiên, hệ thống hiện **thiếu một luồng được hỗ trợ** để A5 chỉnh sửa/version hóa nhãn tham chiếu khi audit và đánh giá lại trên cùng tập ảnh/bài người đã thu mà vẫn giữ nguyên bảo vệ provenance *fail-closed*.

2. **`timings.csv` mới có một phần block làm crash bước điều phối và giữ nguyên trạng thái cũ — F-04 (`src/annotabench/automation.py:345-355`):**
   - **Quan sát mã nguồn:** Khi ít nhất 1 block đã lưu timing, `timings.csv` đã tồn tại nên nhánh `elif not timings.is_file()` bị bỏ qua; luồng đi vào `measured_timings(timings, plan)` (L353) và ném `ValueError("Missing measured timing for blocks: ...")` trước khi chạm tới `atomic_json(root / "status.json", status)` (L355).
   - **Tái hiện do Codex lead chạy (`ag01-lead-verification.json`, `CODEX_AG01_REVIEW.md`):** Đã xác nhận lỗi trên fixture cô lập (CSV thiếu 3 block, đã có audit, mô phỏng thu bài xong) → chương trình thoát với `ValueError` và `status.json` kẹt lại ở `stale_status: "waiting_for_reference_audit"`. Trên UI `workflow.html`, form audit cũ vẫn hiện ra và không báo danh sách block đang thiếu timing.

3. **Lỗi logic khôi phục, trộn block và thiếu khóa trạng thái của Timer — F-05 (`src/annotabench/static/app.js:28-34`, `src/annotabench/api.py:54-89`):**
   - **Trộn block/người từ `localStorage` (`app.js:32-33`):** Khi mở link block mới (`/?annotator=A2&workflow=manual&block=pilot_A2_manual#timer`), nếu `localStorage['annotabench-timer']` vẫn còn phiên cũ chưa hoàn tất, nhánh `if (!timer)` bị bỏ qua và phiên cũ được khôi phục với ô input `disabled` → dễ ghi nhầm giờ sang block/người cũ.
   - **Resume bản ghi đã finish sau reload (`app.js:31-32`):** Nếu `POST /automation/timings` lỗi (sau khi `timer.finishedRecord` đã được tạo và lưu vào `localStorage`) và người dùng reload trang, đoạn khôi phục (L32) bật lại nút `"Tạm dừng/Tiếp tục"` (`pause.disabled = false`). Nếu người dùng chạy tiếp rồi bấm Hoàn tất lại, điều kiện `if (!timer.finishedRecord)` là `False` nên thời gian chạy thêm bị bỏ qua âm thầm.
   - **Nhiều tab song song (`app.js:34`):** Không có cơ chế phát hiện/khóa khi mở 2 tab timer cùng lúc; mỗi tab đều ghi đè cùng khóa `localStorage['annotabench-timer']` mỗi giây.
   - **API timing chưa khóa theo trạng thái split (`api.py:54-89`):** `POST /automation/timings` không kiểm tra `status.json`, vẫn cho thêm session mới vào `timings.csv` kể cả sau khi split đã `evaluated`/nghiệm thu, và chưa có cơ chế xử lý session bấm nhầm có dấu vết.

4. **Rủi ro tương thích dung sai biên bbox giữa `validate()` và CVAT COCO export — F-03, P1 (`src/annotabench/data.py:58,95`):**
   - **Quan sát mã nguồn & dữ liệu:** `validate()` từ chối bbox nếu `x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > image["width"] + 1e-3 or y + height > image["height"] + 1e-3`. Dữ liệu hiện có gồm 11 hộp ở `pilot.reference.json`, 13 hộp ở `final.reference.json` và 4 hộp ở `pilot/ai_prelabel.json` nằm trong `< 0.05 px` sát biên (có hộp `x = 0.0`, `x + w = 1280.0`). `artifacts/automation/validation/roundtrip-result.json:7` ghi nhận `max_bbox_delta_pixels: 0.008801`.
   - **Tái hiện do Codex lead chạy (`ag01-lead-verification.json`, `CODEX_AG01_REVIEW.md`):** Đã tái hiện `validate()` từ chối một hộp **tổng hợp (synthetic)** vượt biên phải `0.009 px` (`strict_validator_reproduced: true`), nhưng **chưa có bằng chứng CVAT thật tạo ra bbox vượt biên từ hộp hợp lệ sát biên** (`real_cvat_out_of_bounds_not_proven: true`). `max_bbox_delta_pixels: 0.0088 px` chỉ là độ lệch làm tròn chung, không chứng minh tràn biên.
   - **Đánh giá:** Xếp mức **P1 rủi ro tương thích** cần kiểm thử trên task sandbox CVAT thật trước thu bài; **không** tự ý nới lỏng ngưỡng `validate()` toàn cục. Nếu kiểm thử sandbox phát hiện tràn biên do làm tròn, chỉ chuẩn hóa có giới hạn chặt, ghi log rõ và giữ nguyên export thô.

5. **Thiếu cơ chế health/heartbeat cho dịch vụ & watcher + rủi ro tải poll/ghi file — F-07 & F-08 (`artifacts/automation/pilot/watcher.json`, `watch.log`, `src/annotabench/api.py:38-51`, `tools/watch_workflow.py:44-58`, `src/annotabench/automation.py:154-185,272,293,332`):**
   - **Phân tách rõ lịch sử log, quan sát hiện tại và nguyên nhân chưa biết (F-07):**
     - *Lịch sử log đã ghi nhận:* `pilot/watcher.json` ghi `pid: 12408`, `last_check: "2026-11-26T18:44:38.988249+00:00"`, `returncode: 1`; `pilot/watch.log` ghi 21 lỗi `ConnectionRefusedError [WinError 10061]` liên tiếp tới `localhost:8080/api/users/self` trong khoảng `18:25–18:44 UTC` ngày 26/11 (dung lượng 95,5 KB sau 33 lượt chạy).
     - *Quan sát hiện tại do Codex lead kiểm tra chỉ đọc (~23:47 UTC+7 ngày 27/11, `CODEX_AG01_REVIEW.md`):* `http://localhost:8080/api/server/about` trả **HTTP 200** (CVAT truy cập được tại thời điểm kiểm tra); `http://127.0.0.1:8000/health` bị từ chối kết nối (portal không chạy); không thấy PID watcher `12408`/`14056` còn chạy.
     - *Nguyên nhân chưa xác định:* Log cũ **không** chứng minh CVAT liên tục mất kết nối đến hiện tại và chưa đủ cơ sở kết luận nguyên nhân portal/watcher dừng. Không tự khởi động lại dịch vụ trong bước review; cần kiểm tra trạng thái dịch vụ trước phiên thu bài.
     - *Khoảng trống thiết kế đã xác nhận:* `api.py:38-51` không đọc `watcher.json` và không kiểm tra sức khỏe CVAT/watcher, nên khi dịch vụ lỗi, `status.json` vẫn giữ trạng thái cũ trên `workflow.html`.
   - **Rủi ro tải poll, ghi không atomic và phình log (F-08 — ước lượng từ đọc mã, chưa đo trực tiếp):**
     - *Quan sát mã nguồn:* Mỗi chu kỳ 30 giây, `watch_workflow.py:47` gọi lại toàn bộ `--step all`, thực thi `write_json(root / "plan.json")` (L293) và ghi `worklist.csv` (L332) không atomic, gọi `file_hash(weights)` (L272), lặp `synchronize()` qua 8 task (gọi nhiều `GET` và `atomic_json(state_path)` lặp lại), và nối tiếp vào `watch.log` không giới hạn dung lượng (L44).
     - *Ước lượng & suy luận rủi ro (chưa đo trực tiếp trên hệ thống chạy thật, chưa ghi nhận lỗi Windows thực tế):* Ước tính sơ bộ theo luồng mã nguồn khoảng ~42 request HTTP/chu kỳ và tới ~24 lần `atomic_json(state.json)`/chu kỳ (8 task × 3 lần ghi); nếu ngoại suy tuyến tính từ 95,5 KB trong 19 phút sang 10 ngày chạy liên tục, `watch.log` có nguy cơ tăng tới hàng chục MB (~80–100 MB), và việc thay thế file `state.json` dày đặc song song với FastAPI đọc có rủi ro phát sinh khóa file `PermissionError` trên Windows. Cần đo thực tế số request/lần ghi sau khi tối ưu poll nhẹ và thêm giới hạn/xoay vòng log.

6. **Thiếu kiểm tra tồn tại file weights khi khóa final & đường dẫn tương đối (`src/annotabench/api.py:48,117-118`) — F-11:**
   - `lock_final()` đọc `"configs/automation.json"` theo đường dẫn tương đối (phụ thuộc CWD) và gọi `file_hash(config["weights"])`. Nếu sau pilot nhóm đổi cấu hình sang một checkpoint mới chưa tải sẵn về `artifacts/models/`, endpoint này sẽ văng `FileNotFoundError` (HTTP 500) thay vì báo lỗi 422 rõ ràng.

7. **Khớp URL/origin khi cấu hình mạng đa người & thiếu hiển thị `block_order` — F-13 (`src/annotabench/automation.py:38-41,66-74,223`, `src/annotabench/static/workflow.js:25-29`):**
   - `CVAT.request()` kiểm tra `url.startswith(self.url + "/")` để **bảo vệ credential không bị gửi sang origin khác** — cơ chế bảo vệ này **cần được giữ nguyên**. Tuy nhiên, nếu triển khai truy cập mạng LAN/host khác `localhost:8080` mà `self.url` không đồng nhất với host CVAT trả về trong `page["next"]` hoặc `ready["result_url"]`, `list()` hoặc tải export sẽ bị từ chối. Cần đồng nhất cấu hình URL/origin chuẩn và kiểm thử theo đúng cấu hình triển khai thực tế, không tắt lớp bảo vệ origin.
   - `workflow.js:25-29` liệt kê toàn bộ task `manual` trước `ai_assisted`, không đọc hay hiển thị `block_order` (`A1/A3: manual → ai_assisted`, `A2/A4: ai_assisted → manual`) từ `assignments.json`.

8. **Thiếu phân rã theo từng annotator/block trong `result.json` — F-15 (`src/annotabench/pipeline.py:112-128,166-187`, `src/annotabench/evaluation.py:88-119`):**
   - `read_timings()` chỉ tổng hợp `active_seconds` theo workflow, bỏ qua `annotator`, `block` và `wall_seconds`; `coco_ap()` chỉ xuất `map_50_95`/`ap50` tổng. Cần bổ sung bảng thời gian và số block từng người để đáp ứng `docs/protocol.md:53` (per-class AP chỉ bổ sung nếu phạm vi báo cáo cần).

---

### Câu hỏi 3: Điểm yếu ở audit/correction reference, khóa final, idempotency và bảo vệ bài người

| Nhóm cơ chế | Điểm đã làm tốt (quan sát) | Điểm yếu / lỗ hổng cần xử lý |
|---|---|---|
| **Audit & correction của reference** | `evaluate_run()` chặn chạy `real` khi `reference_audit_confirmed` là `false` (`pipeline.py:143`); yêu cầu `reference_sha256` trong `reference_audit.json` khớp `digest(reference)` (`automation.py:343`); `synchronize()` giữ nguyên state cũ theo cơ chế *fail-closed* khi phát hiện reference đổi (được lead tái hiện trong `ag01-lead-verification.json`). | (1) **Mâu thuẫn thời điểm audit:** `M49_PLAN_REVIEW.md` yêu cầu A5 audit nhãn nguồn trước thu pilot (`H-01`), nhưng `api.py:98` trả 409 nếu ghi audit trước khi đủ bài (`waiting_for_reference_audit`).<br>(2) **Thiếu luồng revision có phiên bản:** Chưa có đường đi được hỗ trợ để tạo phiên bản reference đã audit (có biên bản diff) và đánh giá lại trên bài người đã thu mà vẫn giữ nguyên ràng buộc provenance *fail-closed*.<br>(3) `POST /automation/audit/{split}` (`api.py:106`) ghi đè `reference_audit.json` nếu gọi lại (không trả 409 như `final-lock`), chưa có trường cấu trúc cho số ảnh/bbox đã xem. |
| **Khóa Final (`final-lock.json`)** | Chặn khóa trước khi pilot `evaluated` (`api.py:113`); chặn ghi đè `final-lock.json` (`api.py:123-124`); kiểm tra khớp `inference` và `checkpoint_sha256` trước khi chạy final (`automation.py:298-303`). | (1) Chưa khóa `configs/benchmark.json` (ngưỡng correction IoU, `geometry_pixels`, `tie_seeds`, `bootstrap_samples`, đơn giá), manifest `final.reference.json`, `assignments.json` và phiên bản `docs/annotation-guide.md`.<br>(2) Chưa có ô `notes` lưu giải trình thay đổi so với pilot (`workflow.js:10`, `api.py:118-120`).<br>(3) Thiếu kiểm tra tồn tại file weights (dễ HTTP 500) và thiếu bảo vệ vai trò A5 trên endpoint. |
| **Idempotency** | `synchronize()` tìm task theo tên duy nhất; từ chối seed lại khi `saved["seeded"]` là `true`, khi task đã có shape/track/tag, hoặc khi job khác `"new"` (`automation.py:172-182`). `record_timing()` idempotent theo `session_id` (`api.py:78-79`). | (1) Nếu crash xảy ra **sau** `PUT /annotations/` (L178) nhưng **trước** `atomic_json(state_path)` (L182), lần chạy lại sẽ dừng an toàn nhưng chưa có hướng dẫn khôi phục rõ ràng.<br>(2) `collect()` ghi trực tiếp từng `.zip`/`.json` vào `submissions/` trước khi tạo `collection.json` (L235-241); mọi file `.json`/`.zip` lạ trong thư mục sẽ bị tính vào `file_hashes`.<br>(3) `plan.json` và `worklist.csv` ghi đè không atomic. |
| **Bảo vệ bài người** | Không tự đánh dấu `completed`; không thay bài người bằng AI; kiểm tra `annotation_snapshots` trước & sau khi export (`automation.py:218,224`) và kiểm tra sau khóa (`automation.py:208-209`). | (1) **Khoảng trống trước khi đủ 8/8 block:** Bài người hoàn thành sớm chưa có bản snapshot bảo vệ cục bộ cho tới khi job thứ 8 chuyển `completed`.<br>(2) `collect()` chỉ kiểm tra `job["state"] == "completed"`, chưa đối chiếu người sửa cuối hay kiểm tra bất thường (như bấm `completed` mà chưa chỉnh/xem ảnh). |

---

### Câu hỏi 4: Rủi ro rò rỉ reference và phân quyền (A1–A4 là pseudonym, cùng 1 tài khoản tạo task)

**Quan sát trực tiếp — chưa có rò rỉ dữ liệu nào được xác minh:**
- Mã nguồn `task_plan()` và `synchronize()` **không** upload `reference["annotations"]` lên CVAT; `artifacts/automation/pilot/plan.json` không chứa bbox tham chiếu; `artifacts/automation/validation/tasks-result.json` xác nhận 4 task manual `#35–#38` có `0` hộp và 4 task assisted `#39–#42` có 255 hộp AI.
- `tools/make_cloud_bundle.py:18` xuất `manifest.json` với `"annotations": []`.
- Việc 8 task pilot hiện được tạo bởi cùng một tài khoản (`cvat_user: "<a5-admin-account>"` trong `artifacts/automation/pilot/status.json:6`) **không** phải bằng chứng rằng các người dùng xác thực riêng biệt đã truy cập vào bài của nhau. **Báo cáo không ghi nhận bất kỳ vụ rò rỉ nhãn tham chiếu hay bài làm nào đã xảy ra.**

**Các cổng sẵn sàng đa người bắt buộc cần hoàn tất trước khi mở thu bài (F-02, F-06):**
1. **Phân tách tài khoản & quyền CVAT trước thu bài (P0 — cổng sẵn sàng đa người):**
   - Trong thiết kế crossover, cùng một ảnh xuất hiện ở `manual` của người này và `ai_assisted` của người khác (vd `bde6a41e-1935bf93.jpg` ở `manual_A1` task #35 và `ai_assisted_A2` task #40).
   - Trước khi mời 4 người thật tham gia, bắt buộc tạo 4 tài khoản CVAT `worker` riêng, gán đúng `assignee` theo từng task/job, và kiểm thử quyền thực tế để đảm bảo mỗi annotator chỉ truy cập được đúng block của mình.
2. **Chốt mô hình truy cập mạng/máy cho 5 người thật (P0 — cổng sẵn sàng đa người):**
   - Portal hiện bind `127.0.0.1:8000` (`tools/start_workflow.ps1:18`) và link CVAT dùng `http://localhost:8080` (`workflow.html:3`). Cần chốt trước 29/11 cách 4 annotator truy cập (mạng LAN/tunnel hay chia ca trên máy cục bộ với browser profile tách biệt theo từng người), đồng thời giữ nguyên cơ chế kiểm tra origin để bảo vệ credential.
3. **Cô lập giao diện Reference Viewer và quyền A5 trên Portal (P0 — cổng sẵn sàng đa người):**
   - Link `"Mở timer"` trên `workflow.html` trỏ tới `/?annotator=...#timer` — cùng trang `index.html` có sẵn mục `#viewer` với checkbox `<input id="gt" type="checkbox" checked>` (L6). Các endpoint `/runs`, `/runs/{run_id}/images/{id}`, `/automation/audit/{split}`, `/automation/final-lock` chưa có kiểm soát truy cập theo vai trò.
   - Cần tách/ẩn chức năng xem nhãn tham chiếu khỏi đường dẫn Timer trong giai đoạn thu bài, và giới hạn quyền gọi audit/final-lock cho riêng người phụ trách (A5).
4. **Bảo vệ tệp tham chiếu & bí mật phiên trên đĩa (P1):**
   - `artifacts/data/*.reference.json` và `artifacts/automation/.cvat-session.json` nằm trong workspace hiện **không có Git repository** (`docs/automation.md:46`). Nếu dùng chung máy cần tách quyền thư mục tham chiếu cho A5; khi đóng gói bàn giao `C-07` phải dùng danh sách allowlist để chắc chắn không đưa `.cvat-session.json` vào gói nộp.

---

### Câu hỏi 5: Bằng chứng 25 test đạt và round-trip COCO chứng minh được gì, còn thiếu phép thử nào?

*(Lưu ý minh bạch: Antigravity không tự chạy `pytest` trong AG-01; kết quả 25 test mới nhất được trích dẫn trực tiếp từ log do Codex lead chạy ngày 27/11/2026.)*

#### 5.1. Đối chiếu bằng chứng kiểm thử hiện có (Quan sát trực tiếp)
- **Mã nguồn test:** `tests/test_benchmark.py` có **17** test case và `tests/test_automation.py` có **8** test case → tổng **25** test case.
- **Log chạy mới do Codex lead thực hiện (`artifacts/automation/validation/pytest-ag01-lead.log`, ghi nhận trong `ag01-lead-verification.json`):** **`25 passed, 1 warning in 1.89s`** trên `.venv` cục bộ (`exit_code: 0`, cảnh báo deprecation từ `starlette.testclient`/`httpx`).
- **Log bàn giao ban đầu (`docs/pytest-result.txt`):** Ghi `17 passed, 2 warnings in 0.90s` từ đợt bàn giao đầu (trước khi thêm `test_automation.py`). Cần **giữ nguyên file này như bằng chứng lịch sử bàn giao** và lưu song song các log regression mới (`pytest-ag01-lead.log`, sau này là log C-02) trong sổ bằng chứng `AG-04`.
- **Phân biệt hai định nghĩa hash trong provenance (F-16):** `DATA_SOURCE.json:36` ghi SHA256 theo byte tệp (`file_hash`: `790876...`), còn `state.json:73` ghi SHA256 theo JSON chuẩn hóa đã sắp khóa (`digest`: `1c3752...`). Đây là **hai định nghĩa hash khác nhau**, không phải bằng chứng hỏng hay mâu thuẫn dữ liệu; cần gắn nhãn rõ `file_sha256` và `canonical_json_sha256` trong `AG-04`.

#### 5.2. Những gì bằng chứng hiện tại ĐÃ chứng minh
- **25 unit/integration test (log lead-run, trên fixture nhỏ và `FakeCVAT` mock):**
  - Đúng đắn công thức IoU, ghép 1–1 tối đa số cặp, xử lý duplicate/nhầm lớp, COCO AP với tập rỗng/hoàn hảo, mẫu số union của correction rate, validate lỗi cấu trúc (thiếu ảnh, trùng ID, bbox sai, NaN, sai taxonomy).
  - Cân bằng cặp 48 ảnh trong `assignments()`, tái lập `run_id` theo hash, ràng buộc hash metadata inference, chặn trùng `session_id` trong `read_timings()`.
  - Với `FakeCVAT`: `task_plan` không chứa nhãn tham chiếu; `cvat_shapes` dùng thứ tự frame/label ID của server; `synchronize()` không ghi đè chỉnh sửa sau khi đã `seeded` và từ chối seed nếu có sẵn shape; `collect()` không coi job `"new"` là bài hoàn thành; API timing idempotent và từ chối `active > wall`; API audit và final-lock chặn bypass khi pilot chưa xong; `measured_timings()` yêu cầu đủ các block được giao.
- **Round-trip COCO thật (`artifacts/automation/validation/roundtrip-result.json`, `validate_roundtrip.py`):**
  - Chứng minh **duy nhất 1 task** (`task_id=39`, `ai_assisted_A1`, 3 ảnh, 62 hộp AI chưa qua chỉnh sửa người, `human_submission=false`) xuất được COCO 1.0 ZIP từ CVAT cục bộ, đọc đúng 1 file `/instances_*.json`, ánh xạ lại về ID reference thành công với `max_bbox_delta_pixels: 0.008801 < 0.02`.

#### 5.3. Những phép thử quan trọng CÒN THIẾU *(25 test đạt không loại trừ các nhánh chưa được test)*
1. **Nhánh `collect()` hoàn chỉnh khi job `completed`:** `tests/test_automation.py` chưa test luồng export ZIP → `import_coco()` → lưu `manual.json`/`ai_assisted.json` → ghi `collection.json` → phát hiện chỉnh sửa trong khi export hoặc sau khóa (`annotation_snapshots`, `file_hashes`).
2. **Round-trip hộp sát biên thật trên CVAT sandbox & ảnh 0 bbox:** Chưa kiểm thử hộp hợp lệ vẽ chạm mép ảnh (`x=0`, `x+w=width`, `y=0`, `y+h=height`) trên CVAT thật để xác minh CVAT có xuất vượt biên hay không, và chưa test ảnh trống 0 bbox (cả `manual` lẫn `ai_assisted`).
3. **Luồng revision/audit reference có phiên bản** (sửa nhãn nguồn hợp lệ mà vẫn giữ bài người và giữ cơ chế *fail-closed* buộc audit khớp hash mới).
4. **Luồng điều phối khi `timings.csv` thiếu 1 phần block** (xác nhận cập nhật `status="waiting_for_measured_timings"` kèm danh sách block thiếu) và **khóa `POST /automation/timings` sau khi nghiệm thu/đánh giá**.
5. **Khóa Final (`lock_final`) với phạm vi mở rộng** (`benchmark.json`, manifest, `assignments.json`, `guideline`, `notes`) và kiểm thử trường hợp file weights mới chưa tồn tại.
6. **Health/heartbeat của watcher & phục hồi phiên CVAT** (mất kết nối, hết hạn cookie HTTP 401/403, hiển thị cảnh báo lên `/automation/status` và `workflow.html`).
7. **Kiểm thử trình duyệt thật cho UI Timer & Workflow (`app.js`, `workflow.js`):** reload sau lỗi gửi timing, mở link block mới khi còn `localStorage` cũ, mở 2 tab timer song song (`docs/validation.md:11` ghi nhận UI chưa được kiểm chứng trực quan bằng trình duyệt).
8. **Kiểm thử phân quyền thực tế trên CVAT sandbox** với 2 tài khoản `worker` tách biệt trước khi thu pilot.

---

### Câu hỏi 6: Đề xuất 5 việc P0/P1 ưu tiên (tiêu chí đạt & thời điểm làm)

| STT | Mức | Việc cần làm | Thời điểm bắt buộc | Tiêu chí đạt (Acceptance Criteria) |
|---|---|---|---|---|
| **1** | **P0** | **Thiết kế luồng revision & audit reference có phiên bản, giữ bảo vệ provenance *fail-closed* (`C-02a`)** | Trước cổng sẵn sàng Pilot (trong `C-02`, hoàn thành trước thu pilot) | Hỗ trợ audit trước thu bài và tạo phiên bản sửa nhãn tham chiếu có biên bản diff mà không làm mất/buộc xóa state hay bài người đã thu. Vẫn giữ bảo vệ *fail-closed*: mọi phiên bản reference đổi đều bị chặn đánh giá cho tới khi có `reference_audit.json` khớp đúng `reference_sha256` mới và provenance ghi đầy đủ lịch sử phiên bản. Có test tự động xác minh. |
| **2** | **P0** | **Hoàn tất cổng sẵn sàng đa người: mô hình truy cập 5 người, phân quyền CVAT riêng (A1–A4) và bảo vệ Reference/Audit trên Portal (`C-02b`, `H-01`)** | Trước cổng sẵn sàng Pilot (chốt mô hình 28/11, hoàn tất trước thu pilot) | Chốt mô hình truy cập (LAN/tunnel hoặc chia ca máy với profile trình duyệt riêng) đồng thời **giữ nguyên cơ chế kiểm tra origin bảo vệ credential**. Tạo 4 tài khoản CVAT `worker` riêng, gán `assignee` đúng block, có bằng chứng test phân quyền trên task sandbox (worker A không xem/sửa được task của worker B). Tách/ẩn Viewer nhãn tham chiếu khỏi luồng Timer trong lúc thu bài; bảo vệ endpoint audit và khóa final chỉ dành cho người phụ trách (A5). |
| **3** | **P0** | **Sửa lỗi thiếu block timing (`F-04`) và làm cứng Timer + khóa timing (`F-05`) (`C-02c`)** | Trước cổng sẵn sàng Pilot (trong `C-02`, trước khi chốt `AG-02`) | Khi `timings.csv` thiếu block, pipeline ghi `status="waiting_for_measured_timings"` kèm danh sách `missing_blocks` (không crash giữ nguyên trạng thái cũ). `app.js` chặn trộn block/người từ `localStorage`, vô hiệu hóa nút Tiếp tục trên `finishedRecord`, và xử lý mở nhiều tab. `api.py` khóa `POST /automation/timings` sau khi nghiệm thu/đánh giá split. Có test API và kiểm thử trình duyệt thật. |
| **4** | **P1** | **Bổ sung health/heartbeat dịch vụ, chỉ dẫn `block_order`, snapshot từng task hoàn tất và kiểm thử sandbox bbox sát biên (`C-02d`, `C-02e`)** | Health, `block_order`, sandbox edge-box test: trước Pilot; tối ưu poll & snapshot từng task: hoàn thiện trước Final (ưu tiên trước Pilot nếu kịp) | `/automation/status` và `workflow.html` hiển thị sức khỏe CVAT/portal và heartbeat watcher; hiển thị rõ thứ tự `block_order` (`A1/A3: manual→assisted`, `A2/A4: assisted→manual`). Thực hiện test sandbox trên CVAT thật với hộp vẽ sát biên ảnh và ảnh 0 bbox; nếu cần xử lý rounding khi import thì giới hạn chặt, ghi log, giữ bản export thô và **không** nới lỏng `validate()` tùy ý. Bổ sung test nhánh `collect()` hoàn chỉnh; tối ưu poll nhẹ (đo số request/ghi thực tế), ghi atomic và giới hạn dung lượng `watch.log`; chụp snapshot từng task ngay khi job `completed`. |
| **5** | **P1** | **Mở rộng phạm vi khóa Final (`C-02f` / `C-04`), kiểm tra độc lập ảnh Final và bổ sung thống kê theo annotator** | Sau Pilot, trước khóa Final (`C-03`/`C-04`, hạn **02/12**) | `final-lock.json` khóa cùng lúc cấu hình inference, checkpoint hash, `configs/benchmark.json`, manifest `final.reference.json`, `assignments.json`, phiên bản guideline và `notes` giải trình thay đổi so với pilot; báo lỗi 422 rõ ràng nếu file weights chưa tồn tại. Giữ nguyên snapshot pilot trong phiên pilot; chỉ đánh giá lại ngưỡng `conf` ở `C-03` sau khi đã có audit và matching. Kiểm tra có căn cứ 2 ảnh chung tiền tố `bb8dba97-*` (chỉ gán `scene_id` nếu có bằng chứng cùng cảnh/video, không gom tự động theo tiền tố). Có bảng thời gian và số block từng annotator đúng `docs/protocol.md:53`. |

---

## 3. Bảng tổng hợp phát hiện theo mức độ (P0 / P1 / P2)

*(Phân biệt rõ **Quan sát / Tái hiện** với **Suy luận / Rủi ro**; ghi rõ các mục do Codex lead tái hiện.)*

| ID | Mức | Vấn đề | Đường dẫn & Bằng chứng (Quan sát / Lead verification) | Hệ quả / Rủi ro (Suy luận) | Cách kiểm chứng |
|---|---|---|---|---|---|
| **F-01** | **P0** | Thiếu luồng revision/audit reference có phiên bản (chốt binding hiện tại chặn sửa `reference.json` sau `sync`) | `src/annotabench/automation.py:98,103,133-135,203,327-328`; `artifacts/automation/pilot/state.json:73`. **Lead tái hiện trên thư mục tạm** (`ag01-lead-verification.json`): `synchronize()` từ chối binding mới và **giữ nguyên state cũ** (`preserved_existing_state: true`). | Không gây mất dữ liệu, nhưng A5 chưa có luồng được hỗ trợ để sửa nhãn nguồn 2018 hợp lệ và audit có phiên bản trên cùng thí nghiệm mà vẫn bảo toàn bài người và chốt provenance *fail-closed*. | Unit test tạo revision reference mới có biên bản diff, giữ nguyên bài người/state, và xác nhận evaluator chặn chạy cho tới khi audit khớp hash bản mới. |
| **F-02** | **P0** | Cổng sẵn sàng đa người: 8 task pilot cùng 1 tài khoản tạo, portal/CVAT chỉ `localhost`, chưa phân quyền A1–A4 | `artifacts/automation/pilot/status.json:6` (`cvat_user: "<a5-admin-account>"`); `tools/start_workflow.ps1:18` (`127.0.0.1`); `src/annotabench/static/workflow.html:3` (`localhost:8080`). *(Chưa ghi nhận truy cập chéo hay rò rỉ thực tế đã xảy ra.)* | Nếu mở thu bài nhiều người khi chưa tách tài khoản `worker` và chốt mô hình truy cập, annotator có thể thấy task/bài của nhau (phá vỡ crossover) hoặc không truy cập được từ máy riêng. | Tạo tài khoản `worker` riêng trên CVAT sandbox, kiểm thử quyền thực tế (worker A không xem/sửa được task worker B) và kiểm thử truy cập theo mô hình mạng đã chốt. |
| **F-04** | **P0** | Thiếu 1 phần block trong `timings.csv` làm crash bước điều phối và để lại `status.json` cũ | `src/annotabench/automation.py:345-355`. **Lead tái hiện trên fixture cô lập** (`ag01-lead-verification.json`): thoát `ValueError("Missing measured timing for blocks: ...")` và giữ nguyên `stale_status: "waiting_for_reference_audit"`. | UI `workflow.html` kẹt ở form audit cũ dù đã audit xong và không báo block nào đang thiếu timing. | Unit test khi `timings.csv` có một phần block: xác nhận không crash ẩn trạng thái và `status.json` ghi `waiting_for_measured_timings` kèm danh sách `missing_blocks`. |
| **F-05** | **P0** | Lỗi logic Timer (`localStorage` trộn block/người, resume trên `finishedRecord`, mở 2 tab) & API timing chưa khóa | `src/annotabench/static/app.js:28-34` (L31 `finishedRecord`, L32 bật lại `pause`, L33 bỏ qua query params); `src/annotabench/api.py:54-89`. | Nguy cơ ghi nhầm giờ giữa block/người khi dùng chung trình duyệt, bỏ qua âm thầm thời gian chạy thêm sau lỗi mạng, hoặc thay đổi `timings.csv` sau khi đã nghiệm thu split. | Test API (409 sau khóa/nghiệm thu) và test trực tiếp trên trình duyệt: reload sau lỗi POST, mở URL block khác khi còn phiên cũ, mở 2 tab. |
| **F-06** | **P0** | Cổng sẵn sàng đa người: trang Timer dùng chung trang với Reference Viewer & API audit/final-lock chưa tách quyền | `src/annotabench/static/index.html:6-7` (`#viewer` với `gt` checked mặc định, `#timer` cùng trang); `src/annotabench/api.py:92-126,145-161`. *(Chưa có rò rỉ reference thực tế được xác minh.)* | Nếu mở cho 4 annotator mà không tách/bảo vệ, annotator có thể thấy nhãn tham chiếu (nếu tồn tại run) hoặc vô tình thao tác audit/khóa final thay A5. | Kiểm thử chế độ thu bài: ẩn/từ chối xem reference trên đường dẫn Timer và bảo vệ endpoint audit/final-lock chỉ cho A5. |
| **F-03** | **P1** | Rủi ro tương thích biên bbox: `validate()` chặn chặt `0`/`1e-3 px` trong khi CVAT có làm tròn tọa độ COCO | `src/annotabench/data.py:58,95`; `roundtrip-result.json:7` (`max_bbox_delta_pixels: 0.008801`); `pilot.reference.json` (11 hộp) & `final.reference.json` (13 hộp) sát biên `<0.05 px`. **Lead tái hiện trên fixture** (`ag01-lead-verification.json`): validator từ chối hộp tổng hợp tràn `0.009 px`, nhưng **chưa chứng minh CVAT thật xuất vượt biên từ hộp hợp lệ** (`real_cvat_out_of_bounds_not_proven: true`). | Rủi ro tiềm ẩn gây lỗi bước `collect()` nếu CVAT thật xuất tọa độ lệch nhỏ ra ngoài biên ảnh từ hộp vẽ sát mép; cần xác minh trên sandbox thay vì suy diễn chắc chắn từ max delta chung. | Vẽ hộp sát 4 mép ảnh trên task sandbox CVAT thật rồi export COCO qua `import_coco()`. Nếu cần xử lý rounding thì giới hạn chặt, ghi log, giữ export thô; **không** nới `validate()` toàn cục. |
| **F-07** | **P1** | Thiếu hiển thị health/heartbeat dịch vụ trên UI; trạng thái portal/watcher hiện không sẵn sàng | *Lịch sử:* `pilot/watch.log` & `watcher.json` ghi 21 lỗi `WinError 10061` lúc `2026-11-26T18:25–18:44Z`, `returncode: 1`. *Quan sát hiện tại do lead kiểm tra chỉ đọc (~23:47 UTC+7 27/11):* CVAT `/api/server/about` **HTTP 200**, portal cổng 8000 từ chối kết nối, không thấy PID watcher `12408`/`14056`. *Nguyên nhân dừng chưa xác định.* `api.py:38-51` không đọc `watcher.json`. | Log cũ không chứng minh CVAT liên tục tắt, nhưng portal và watcher hiện chưa chạy và UI không có cơ chế phát hiện dịch vụ/watcher ngừng hoạt động. | Bổ sung health/heartbeat vào `/automation/status` và cảnh báo trên `workflow.html`; kiểm tra lại toàn bộ dịch vụ trước phiên thu bài. |
| **F-08** | **P1** | Tần suất poll 30s chạy lại toàn bộ `--step all`, ghi file không atomic & log không giới hạn | `tools/watch_workflow.py:44,47`; `src/annotabench/automation.py:154-185,272,293,332`; `pilot/watch.log` đạt 95,5 KB sau 33 lượt (~19 phút). *(Chưa đo trực tiếp tải runtime và chưa ghi nhận lỗi khóa file Windows thực tế.)* | *Ước lượng rủi ro từ đọc mã (chưa đo trực tiếp):* mỗi chu kỳ ước tính phát sinh nhiều request CVAT (~42), hash lại weights, ghi non-atomic `plan.json`/`worklist.csv` và nhiều lần ghi `state.json` (~24) → rủi ro tranh chấp file Windows với FastAPI và ngoại suy log tăng hàng chục MB nếu chạy nhiều ngày. | Tối ưu poll nhẹ khi task đã synced, đo số request/lần ghi thực tế thay vì dựa vào ước lượng, chuyển ghi atomic và giới hạn/xoay vòng `watch.log`. |
| **F-09** | **P1** | Mâu thuẫn thời điểm audit giữa kế hoạch (`H-01` trước thu bài) và `api.py:98` (chỉ cho ghi sau thu đủ bài) + cho phép ghi đè `reference_audit.json` | `docs/planning/M49_PLAN_REVIEW.md:57,77`; `src/annotabench/api.py:98,106`. | A5 không ghi nhận được biên bản audit trước khi mở thu bài trên UI, và bản audit đã ghi có thể bị ghi đè nếu gọi lại endpoint trước chu kỳ watcher kế tiếp. | Thiết kế cùng `C-02a`: hỗ trợ ghi audit gắn phiên bản reference trước/sau thu bài và chống ghi đè âm thầm. |
| **F-10** | **P1** | Bài người hoàn thành sớm chưa có bản snapshot bảo vệ cục bộ cho tới khi đủ 8/8 block | `src/annotabench/automation.py:195-198`. | Trong khoảng thời gian giữa người xong đầu tiên và người xong cuối cùng, bài hoàn thành sớm chưa được sao lưu cục bộ để phát hiện/khôi phục nếu bị tác động ngoài ý muốn. | Bổ sung snapshot từng task ngay khi job chuyển `completed` (vẫn chỉ `evaluate` khi đủ 8/8). |
| **F-11** | **P1** | `final-lock.json` chưa khóa đủ cấu hình/manifest/guideline, thiếu `notes`, dễ HTTP 500 nếu thiếu file weights | `src/annotabench/api.py:48,117-125`; `src/annotabench/static/workflow.js:10`. | Khó truy vết đầy đủ bối cảnh khóa final (`C-04`), có thể lệch cấu hình evaluator/assignment sau khi khóa, hoặc lỗi HTTP 500 nếu đổi sang checkpoint chưa tải. | Khóa thêm `benchmark.json`, manifest, `assignments.json`, guideline và `notes`; kiểm tra file weights trả 422 rõ ràng; loại bỏ phụ thuộc CWD tương đối. |
| **F-12** | **P1** | Lệch tải rà soát ở pilot với `conf=0.05` (255 hộp AI / 12 ảnh; 66,7% dưới `0.25`; A4 có 103 hộp vs A3 có 35 hộp) | `artifacts/automation/pilot/ai_prelabel.json` (84 hộp `<0.1`, 86 hộp `0.1–0.25`, 47 hộp `>=0.5`; task #42 có 103 hộp vs task #41 có 35 hộp); `pilot.reference.json` (chưa audit, 150 hộp). | Chứng minh **chênh lệch khối lượng rà soát** giữa các annotator ở pilot — **không** chứng minh hộp AI là FP hay hộp rác khi chưa có nhãn tham chiếu đã audit và matching. | **Giữ nguyên snapshot trong phiên pilot**; chỉ đánh giá chất lượng và phân bố confidence sau khi có audit và matching ở `C-03` để chốt `conf` cho Final. |
| **F-13** | **P1** | `workflow.html` không hiển thị `block_order`; cấu hình URL/origin cần đồng nhất khi triển khai mạng | `src/annotabench/static/workflow.js:25-29`; `artifacts/data/pilot.assignments.json:77-94`; `src/annotabench/automation.py:39-41,66-74,223`. | A2 và A4 dễ làm `manual` trước `ai_assisted` trái thứ tự crossover; đổi host truy cập không khớp `self.url` sẽ bị chốt origin từ chối khi pagination/export. | Hiển thị rõ thứ tự Bước 1 → Bước 2 theo `block_order`; kiểm thử URL theo đúng cấu hình triển khai thực tế và **giữ nguyên bảo vệ origin cho credential**. |
| **F-14** | **P2** | Cặp ảnh chung tiền tố `bb8dba97-*` trong `final` và chưa gán `scene_id` trong cả 2 split + phân bố cục bộ lớp hiếm | `artifacts/data/assignments.json:118,155` (`bb8dba97-2560a871.jpg` dawn/dusk city street và `bb8dba97-c7ec77a3.jpg` daytime highway); `has scene_id: 0`; final `bus`: A3 manual=0 vs A3 assisted=6. | Trùng tiền tố tên file **không** đủ chứng minh cùng camera/video/cảnh; cần xác minh độc lập ảnh có căn cứ trước khi chốt bootstrap/assignment final. | Kiểm tra trực quan/metadata 2 ảnh `bb8dba97-*` trước khóa final; **không tự động gom `scene_id` theo tiền tố**, chỉ gán khi có căn cứ. |
| **F-15** | **P2** | `result.json` chưa tách thời gian/chất lượng theo từng annotator/block và chưa có per-class AP | `src/annotabench/pipeline.py:112-128,166-187`; `src/annotabench/evaluation.py:88-119`; đối chiếu `docs/protocol.md:53`. | Chưa có sẵn bảng thời gian và số block từng người trong `result.json` cho bước viết báo cáo `AG-05`. | Bổ sung bảng thời gian và số block theo từng annotator (`A1–A4`); chỉ bổ sung per-class AP nếu phạm vi báo cáo yêu cầu. |
| **F-16** | **P2** | Cần làm rõ provenance của log kiểm thử lịch sử vs hiện tại, phân biệt hai định nghĩa hash và đóng gói allowlist | `docs/pytest-result.txt` (log lịch sử 17 test); **log lead-run mới** `artifacts/automation/validation/pytest-ag01-lead.log` (**25 passed, 1 warning**); `DATA_SOURCE.json:36` (`file_hash`) vs `state.json:73` (`digest`); không có Git repo (`docs/automation.md:46`). | Log 17 test và hai định nghĩa hash khác nhau không phải bằng chứng hỏng, nhưng dễ gây hiểu nhầm khi lập `AG-04` nếu không chú thích rõ; không có Git repo làm tăng rủi ro đóng gói nhầm `.cvat-session.json`. | Giữ nguyên `docs/pytest-result.txt` làm lịch sử, gắn kèm log lead-run & log regression mới vào `AG-04`; chú thích rõ `file_sha256` vs `canonical_json_sha256`; đóng gói `C-07` theo allowlist. |

---

## 4. Các giả định chưa kiểm chứng (Unverified Assumptions)

Những giả định sau vẫn **chưa có bằng chứng xác minh** tại thời điểm hiệu chỉnh báo cáo:

1. **Yêu cầu gốc của đề tài (CSV gốc ngày 26/11):** Chưa có file CSV gốc trong workspace; chưa xác nhận giảng viên có chấp nhận chỉ dùng BDD100K (không thêm KITTI) và phạm vi 4 lớp / 60 ảnh hay không (`docs/protocol.md:5`, `docs/planning/M49_PLAN_REVIEW.md:17`).
2. **Sự sẵn sàng, lịch và mô hình truy cập của 4 annotator thật:** Chưa gắn tên thật cho A1–A4, chưa có khung giờ cam kết trong 30/11–01/12 và 04/12–06/12, và chưa chốt họ sẽ làm từ xa (LAN/tunnel) hay chia ca trên máy cục bộ.
3. **Nguyên nhân portal và watcher dừng & trạng thái phiên cookie CVAT hiện tại:** Quan sát của Codex lead (~23:47 UTC+7 ngày 27/11) cho thấy CVAT trả HTTP 200 nhưng portal cổng 8000 và hai watcher cũ không chạy; nguyên nhân dừng và việc phiên cookie CVAT hiện còn hiệu lực hay không chưa được kiểm tra trực tiếp trong đợt review chỉ đọc này.
4. **Hành vi CVAT thật với hộp vẽ sát biên ảnh:** Chưa có bằng chứng thực nghiệm trên CVAT sandbox rằng hộp hợp lệ sát biên ảnh bị xuất vượt biên bởi COCO export (`ag01-lead-verification.json`: `real_cvat_out_of_bounds_not_proven: true`).
5. **Chất lượng thực tế của nhãn BDD100K 2018 và tải audit thật của A5:** 150 bbox pilot và 606 bbox final chưa được kiểm tra bằng mắt (`artifacts/README_DATA.txt:29`); chưa biết tỷ lệ cần sửa và thời lượng audit thực tế của A5.
6. **Tính độc lập của ảnh và nguồn dữ liệu huấn luyện YOLO11n:** Chưa có bằng chứng xác nhận 2 ảnh chung tiền tố `bb8dba97-*` trong final có liên quan cảnh/video hay không; chưa có tài liệu kiểm tra mức độ tiếp xúc của checkpoint `yolo11n.pt` với BDD100K (`docs/protocol.md:25`).
7. **Khả năng chạy Colab/Kaggle, đơn giá chi phí và kiểm thử trình duyệt thật:** `M49_Inference_Colab_Kaggle.ipynb` chưa chạy trên Colab/Kaggle thật (`docs/validation.md:5`); đơn giá giờ công/máy trong `configs/benchmark.json` đang là `null` (`N/A`); giao diện web chưa được xác minh trực quan trên trình duyệt (`docs/validation.md:11`).

---

## 5. Đề xuất điều chỉnh lịch và checklist

### 5.1. Điều chỉnh lịch (giữ nguyên hạn nội bộ 11/12 và dự phòng 12/12)

1. **Áp dụng cổng sẵn sàng trước khi thu Pilot:** Giữ hạn nội bộ **20:00 ngày 11/12** và dự phòng **18:00 ngày 12/12**. Thu pilot **chỉ bắt đầu khi cổng sẵn sàng (`C-02` + `H-01`) được nghiệm thu**, không chạy theo ngày mà bỏ qua bước kiểm tra.
2. **Phân tách tải ngày 28–29/11, bảo vệ quỹ 1–2 giờ/ngày của chủ nhiệm (A5):**
   - **28/11:** Chủ nhiệm ưu tiên quỹ 1–2 giờ cho `C-01` (đối chiếu yêu cầu gốc), chốt danh tính/lịch 4 annotator và mô hình truy cập. Codex phụ trách toàn bộ thiết kế và sửa lỗi kỹ thuật `C-02` (không dồn việc code lên A5).
   - **29/11 – sáng 30/11:** Codex hoàn tất backlog `C-02` và kiểm thử; `AG-02` chỉ hoàn tất hướng dẫn thao tác **sau khi UI/luồng `C-02` ổn định** (có thể chốt **sáng 30/11** trước phiên pilot đầu tiên, không ép A5 duyệt mọi thứ trong ngày 29/11). A5 ưu tiên audit 12 ảnh pilot (150 bbox) và chốt guideline ví dụ.
3. **Bổ sung các mốc theo dõi tiến độ (monitoring targets, không phải số liệu đã hoàn thành):**
   - Đặt checkpoint vào **tối 30/11** (giữa đợt Pilot), **tối 04/12** và **tối 05/12** (giữa đợt Final) để phát hiện sớm nguy cơ trễ block và điều phối kịp thời.
4. **Chia lô A5 audit Final từ 03/12 đến 06/12:**
   - Sau khi phạm vi audit final được duyệt ở cổng `C-04` (02/12), A5 thực hiện audit theo lô trải đều từ **03/12 đến 06/12** phù hợp quỹ 1–2 giờ/ngày, ghi chính xác số ảnh/bbox thực sự đã xem.
5. **Tách `AG-04` thành 2 mốc trước và sau `C-05` ngày 07/12:**
   - **AG-04 (preflight trước `C-05`):** Kiểm tra đủ đầu vào (8 block bài nộp, timing, biên bản audit, checksum nguồn) để mở cổng cho `C-05` chạy evaluator final.
   - **AG-04 (hoàn thiện sau `C-05`):** Bổ sung provenance và `run_id` đã duyệt của `C-05` vào sổ bằng chứng, tránh vòng phụ thuộc ngược bắt `C-05` chờ bản bằng chứng chứa chính `run_id` của mình.

### 5.2. Bổ sung vào Checklist hoàn thành (`M49_PLAN_REVIEW.md` mục 7)

**Bổ sung mục "Trước khi thu dữ liệu" (Cổng sẵn sàng Pilot):**
- [ ] Đã khởi động/kiểm tra lại toàn bộ dịch vụ (CVAT, portal cổng 8000, 2 watcher); `workflow.html` hiển thị trạng thái health dịch vụ và heartbeat watcher.
- [ ] Đã chốt mô hình truy cập 5 người (giữ nguyên kiểm tra origin bảo vệ credential); đã tạo 4 tài khoản CVAT `worker` riêng và kiểm thử quyền thực tế trên task sandbox.
- [ ] Đã tách/bảo vệ giao diện Reference Viewer khỏi luồng Timer và giới hạn quyền audit/khóa final cho A5.
- [ ] Đã hoàn thiện luồng revision/audit reference có phiên bản (giữ bảo vệ provenance *fail-closed* và giữ nguyên bài người/state).
- [ ] Đã sửa lỗi thiếu block timing (`waiting_for_measured_timings` kèm `missing_blocks`), lỗi Timer `app.js` (khác block, reload `finishedRecord`, nhiều tab) và khóa `POST /automation/timings` sau nghiệm thu.
- [ ] Đã chạy kiểm thử sandbox trên CVAT thật cho hộp sát biên ảnh & ảnh 0 bbox, cùng test nhánh `collect()` hoàn chỉnh; không nới `validate()` toàn cục.
- [ ] `workflow.html` hiển thị rõ thứ tự `block_order` (A1/A3: manual→assisted; A2/A4: assisted→manual); `AG-02` đã được chốt khớp UI sau khi `C-02` ổn định.

**Bổ sung mục "Pilot và final":**
- [ ] Giữ nguyên snapshot AI trong suốt phiên pilot; ở `C-03`/`C-04` chỉ đánh giá chất lượng và ngưỡng `conf`/`nms_iou` sau khi có nhãn tham chiếu đã audit và matching.
- [ ] `final-lock.json` khóa đủ cấu hình inference, checkpoint hash, `configs/benchmark.json`, manifest, `assignments.json`, phiên bản guideline và `notes` giải trình thay đổi.
- [ ] Đã kiểm tra có căn cứ 2 ảnh chung tiền tố `bb8dba97-*` trong final (chỉ gán `scene_id` khi có bằng chứng cùng cảnh/video, không gom tự động theo tiền tố).
- [ ] Đã bật snapshot cục bộ từng task ngay khi job chuyển `completed` và lưu bảng đối chiếu checkpoint tối 30/11, 04/12, 05/12.

**Bổ sung mục "Kết quả và bàn giao":**
- [ ] Giữ nguyên `docs/pytest-result.txt` làm bằng chứng lịch sử bàn giao 17 test; lưu kèm `artifacts/automation/validation/pytest-ag01-lead.log` và log regression sau `C-02` vào sổ bằng chứng `AG-04`.
- [ ] Phân biệt rõ `file_sha256` và `canonical_json_sha256` trong sổ bằng chứng `AG-04`.
- [ ] Báo cáo có bảng thời gian và số block theo từng annotator (`A1–A4`) đúng `docs/protocol.md:53`.
- [ ] Gói bàn giao `C-07` đóng gói theo allowlist và xác nhận không chứa `artifacts/automation/.cvat-session.json` hay cookie/token.

---

## 6. Danh sách file đã đọc

*(Không đọc `artifacts/automation/.cvat-session.json` hoặc bất kỳ file bí mật/credential nào.)*

- **Tài liệu kế hoạch, quy trình & đối chiếu lead:**
  - `docs/planning/M49_PLAN_REVIEW.md`
  - `docs/planning/ANTIGRAVITY_FIRST_TASK.md`
  - `docs/planning/CODEX_AG01_REVIEW.md` *(đọc ở lượt hiệu chỉnh)*
  - `docs/planning/M49_TASKS.csv`
  - `docs/planning/M49_TASKS.json`
  - `docs/planning/M49_REVIEW_SCHEDULE.ics`
  - `docs/protocol.md`
  - `docs/automation.md`
  - `docs/annotation-guide.md`
  - `docs/acceptance.md`
  - `docs/validation.md`
  - `docs/references.md`
  - `docs/pytest-result.txt`
  - `docs/environment-tested.json`
  - `README.md`
  - `pyproject.toml`
- **Mã nguồn lõi & giao diện:**
  - `src/annotabench/automation.py`
  - `src/annotabench/api.py`
  - `src/annotabench/data.py`
  - `src/annotabench/pipeline.py`
  - `src/annotabench/evaluation.py`
  - `src/annotabench/cli.py`
  - `src/annotabench/static/workflow.html`
  - `src/annotabench/static/workflow.js`
  - `src/annotabench/static/index.html`
  - `src/annotabench/static/app.js`
- **Script công cụ & kiểm thử:**
  - `tools/start_workflow.ps1`
  - `tools/watch_workflow.py`
  - `tools/automate.ps1`
  - `tools/connect_cvat.py`
  - `tools/merge_timings.py`
  - `tools/serve.py`
  - `tools/make_cloud_bundle.py`
  - `tools/create_fixture.py`
  - `tests/test_automation.py`
  - `tests/test_benchmark.py`
- **Cấu hình, dữ liệu & trạng thái/validation không chứa bí mật:**
  - `configs/automation.json`
  - `configs/benchmark.json`
  - `artifacts/DATA_SOURCE.json`
  - `artifacts/README_DATA.txt`
  - `artifacts/labels/conversion_log.json`
  - `artifacts/data/pilot.assignments.json`
  - `artifacts/data/assignments.json`
  - `artifacts/data/pilot.reference.json` *(đọc thống kê cấu trúc/phân bố bằng script chỉ đọc)*
  - `artifacts/data/final.reference.json` *(đọc thống kê cấu trúc/phân bố bằng script chỉ đọc)*
  - `artifacts/automation/environment-local.txt`
  - `artifacts/automation/portal.log`
  - `artifacts/automation/portal-error.log`
  - `artifacts/automation/validate_roundtrip.py`
  - `artifacts/automation/validation/readiness.json`
  - `artifacts/automation/validation/roundtrip-result.json`
  - `artifacts/automation/validation/tasks-result.json`
  - `artifacts/automation/validation/ag01-lead-verification.json` *(đọc ở lượt hiệu chỉnh)*
  - `artifacts/automation/validation/pytest-ag01-lead.log` *(đọc ở lượt hiệu chỉnh)*
  - `artifacts/automation/pilot/status.json`
  - `artifacts/automation/pilot/state.json`
  - `artifacts/automation/pilot/watcher.json`
  - `artifacts/automation/pilot/worklist.csv`
  - `artifacts/automation/pilot/plan.json` *(đọc một phần đầu)*
  - `artifacts/automation/pilot/ai_prelabel.json` *(đọc thống kê phân bố score/bbox bằng script chỉ đọc)*
  - `artifacts/automation/pilot/ai_prelabel.json.metadata.json`
  - `artifacts/automation/pilot/watch.log` *(đọc đầu/cuối và tổng hợp đếm lỗi)*
  - `artifacts/automation/final/status.json`
  - `artifacts/automation/final/watcher.json`

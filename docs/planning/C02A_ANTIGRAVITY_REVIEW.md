# C-02a — Báo cáo review độc lập của Antigravity

- **Người thực hiện:** Antigravity (worker dưới điều phối của Codex lead)
- **Thời điểm lập:** 28/11/2026 (UTC+7)
- **Phạm vi kiểm tra (chỉ đọc):** `src/annotabench/references.py`, `src/annotabench/automation.py`, `src/annotabench/api.py`, `src/annotabench/static/workflow.js`, `tools/revise_reference.py`, `tests/test_references.py`, `tests/test_automation.py`, `docs/planning/C02A_IMPLEMENTATION.md`, cùng các artifact trạng thái cục bộ không chứa bí mật (`artifacts/automation/validation/c02a-migration.json`, `artifacts/automation/pilot/state.json`, `artifacts/automation/pilot/state.json.legacy.json`, danh sách thư mục `artifacts/automation/pilot/references/`).
- **Giới hạn tuân thủ:** Không chỉnh sửa mã nguồn/cấu hình/dữ liệu/dịch vụ/CVAT; không đọc `.cvat-session.json` hay thông tin xác thực; không tự chạy lại `pytest` (kết quả 29 test được ghi nhận theo báo cáo của Codex lead trong `C02A_IMPLEMENTATION.md` và `c02a-migration.json`); không mở worker khác và không triển khai ticket tiếp theo.
- **Trạng thái:** Bản review gửi Codex lead xem xét và quyết định nghiệm thu C-02a.

---

## 1. Khuyến nghị nghiệm thu (Acceptance Recommendation)

**Khuyến nghị: Chấp nhận có điều kiện (Conditional Accept) cho phạm vi C-02a.**

- **Phần đạt tốt:** Thiết kế cốt lõi của C-02a đáp ứng đúng mục tiêu gỡ F-01/F-09 trong khi vẫn giữ nguyên tắc bảo vệ provenance *fail-closed*. Quá trình migrate cục bộ `pilot` trên đĩa đã bảo toàn trọn vẹn 8 task ID (`#35–#42`), 8 tên task legacy, `seeded: true`, `initial_prelabel_sha256`, `initial_shapes`, tạo backup `state.json.legacy.json`, lưu archive bản reference gốc `1c3752157f...`, và không ghi lên CVAT.
- **Điều kiện vá trước khi đóng toàn bộ C-02 / mở thu pilot:**
  1. **Vá lỗi P1 #1 (Deadlock hoàn tác về bản gốc `v1` đã audit):** Đồng bộ nguồn chân lý audit giữa `reference_audit.json` và `references/{hash}.audit.json` (hoặc chặn `revise_reference()` quay về bất kỳ hash nào đã có trong `references/`).
  2. **Vá lỗi P1 #2 (Khóa `final-lock` không kiểm tra reference pilot hiện tại khớp `pilot_run`):** Chặn `POST /automation/final-lock` khi `pilot.reference.json` đã đổi sau lần `evaluate` cuối (có thể xử lý ngay hoặc gộp chắc chắn trong `C-02f`).
- **Lưu ý phạm vi:** Chấp nhận C-02a **không** đồng nghĩa hoàn tất toàn bộ `C-02` hay mở cổng sẵn sàng pilot (vẫn cần `C-02b` phân quyền/truy cập, `C-02c` timing/timer, `C-02d` health/block_order/snapshot, `C-02e` sandbox edge-box & test collect, `C-02f` phạm vi final-lock).

---

## 2. Đối chiếu 5 tiêu chí kiểm tra trọng tâm

| Hạng mục kiểm tra | Kết quả đối chiếu (Quan sát trực tiếp) | Nhận định |
|---|---|---|
| **1. Legacy migration** | `migrate_state()` (`automation.py:199-215`) chỉ chạy khi khớp chính xác `old == {reference, prelabel, server}`; lưu backup `.legacy.json`, archive bản gốc vào `references/{hash}.json`, tái tạo tên task legacy `M49-pilot-1c3752157f-*`, chuyển `binding` sang schema mới. Kiểm tra trực tiếp đĩa: `pilot/state.json` giữ đủ 8 ID `35..42`, `seeded`, `initial_shapes` (`62,55,35,103`), `prelabel`; `state.json.legacy.json` (2.387 bytes) khớp bản cũ; `references/1c3752157f...json` (62.101 bytes) tồn tại; `c02a-migration.json` ghi `cvat_writes: false`. | **Đạt** (fail-closed tốt khi reference/prelabel/server lệch; chỉ có lưu ý nhỏ về ghi non-atomic cho file backup và phụ thuộc định dạng tên `split` không chứa `-`). |
| **2. Stable assignment / manifest binding** | `manifest_hash()` (`references.py:7-8`) băm `images` + `categories` (độc lập với `annotations` và `info`). `experiment_binding()` (`automation.py:193-196`) khóa `manifest_sha256`, `assignment_sha256`, `prelabel`, `server`. Sửa `annotations` không đổi `task_plan()` và không làm gãy `synchronize()`; sửa `images`/`metadata`/`categories` bị từ chối ở cả `revise_reference()` (`references.py:30-31`) và `synchronize()` (`automation.py:136-137`). | **Đạt với 2 lưu ý P2:** (a) `task_plan()` băm cả `seed`/`block_order` trong `assignment`, còn `experiment_binding()` chỉ băm `plan`; (b) tên khóa `"manifest_sha256"` khác định nghĩa với `ai_prelabel.json.metadata.json` (`digest(reference["images"])`). |
| **3. Cached collection preservation** | `collect()` (`automation.py:218-250`) kiểm tra `experiment_binding()` (L220) và kiểm tra `collection["manifest_sha256"] == manifest_hash(reference)` (L240), kèm nhánh tương thích legacy `collection.json` bằng cách đối chiếu file gốc trong `references/{old}.json` (L234-239). Vì `import_coco()` chỉ dùng `images` và `categories`, bài đã xuất `manual.json`/`ai_assisted.json` được bảo toàn nguyên vẹn qua revision, đồng thời vẫn kiểm tra `annotation_snapshots` và `file_hashes`. | **Đạt thiết kế, thiếu test nhánh:** `test_references.py:71-85` truyền `state` không có `"binding"` nên chưa test L220-221 và chưa test nhánh legacy `collection.json` (L234-239). |
| **4. Audit versioning & stale-hash rejection** | `POST /automation/audit/{split}` (`api.py:98-121`) cho phép ghi audit trước thu bài, buộc client gửi `reference_sha256` khớp bản hiện tại (trả 409 nếu hash cũ/lệch), lưu bất biến `references/{hash}.audit.json` (trả 409 nếu ghi đè audit cùng phiên bản), và `automation.py:382` buộc `reference_audit.json` khớp `digest(reference)` hiện tại trước khi `evaluate`. `workflow.js:14,30` truyền `group.reference_sha256` khi submit. | **Có 2 lỗi P1 cần vá:** (1) Deadlock nếu hoàn tác về bản gốc `v1` đã từng audit (`v1 → v2 → v1`); (2) sau khi pilot `evaluated`, sửa reference không chặn `POST /automation/final-lock` dùng run pilot cũ. |
| **5. Độ phủ kiểm thử & chứng cứ** | Tổng đếm mã nguồn: 17 (`test_benchmark.py`) + 8 (`test_automation.py`) + 4 (`test_references.py`) = **29 test** (khớp số Codex ghi ở `C02A_IMPLEMENTATION.md:3` và `c02a-migration.json:7`). | **Cần bổ sung test & log:** Thiếu test nhánh `state["binding"]` trong `collect()`, legacy `collection.json`, revert `v1`, stale `final-lock`; `test_audit_and_final_lock_cannot_bypass_unfinished_pilot` bị lệch ý nghĩa tên test; chưa lưu log stdout thô cho lần chạy 29 test. |

---

## 3. Các phát hiện đã xác nhận (Confirmed Findings)

Tất cả các phát hiện dưới đây được xác nhận trực tiếp từ phân tích đường chạy mã nguồn và đối chiếu file hiện có:

### [P1-1] Deadlock khi hoàn tác về bản reference gốc `v1` đã từng audit (`v1 → v2 → v1`)
- **Đường dẫn:** `src/annotabench/references.py:32-45`, `src/annotabench/api.py:52-53,113-120`, `src/annotabench/automation.py:380-383`.
- **Phân tích đường chạy:**
  1. Bản gốc `v1` được audit → tạo `references/{v1}.audit.json` và `reference_audit.json` (`reference_sha256 = v1`). Lưu ý: `v1` **không** có file `references/{v1}.revision.json` vì không được tạo qua `revise_reference()`.
  2. A5 chạy `revise_reference.py` từ `v1 → v2`, rồi audit `v2` → tạo `references/{v2}.audit.json` và ghi đè `reference_audit.json` (`reference_sha256 = v2`).
  3. Nếu A5 muốn hoàn tác từ `v2 → v1` bằng `revise_reference.py`: chốt `if log.exists()` (`references.py:40`) kiểm tra `references/{v1}.revision.json` → **không tồn tại**, nên `revise_reference()` **cho phép** thay `pilot.reference.json` về `v1` trong khi `reference_audit.json` vẫn giữ `v2`.
  4. Lúc này `automation.py:382` và `api.py:53` so `reference_audit.json` (`v2 != v1`) → chuyển sang `waiting_for_reference_audit` và UI hiện form audit cho `v1`.
  5. Khi A5 bấm gửi form audit cho `v1`, `api.py:114-115` kiểm tra `references/{v1}.audit.json` → **đã tồn tại**, trả HTTP `409 "This reference version already has an immutable audit"`.
- **Hệ quả:** Hệ thống rơi vào trạng thái kẹt giữa `automation.py`/`api.py` (đòi audit lại `v1`) và `confirm_reference_audit()` (từ chối audit lại `v1`), không thể `evaluate` nếu không chỉnh tay `reference_audit.json` trên đĩa.
- **Đề xuất xử lý:** Thống nhất một nguồn chân lý: (a) chặn `revise_reference()` kích hoạt lại bất kỳ hash nào đã tồn tại trong `references/{key}.json` (không chỉ kiểm tra `.revision.json`), hoặc (b) để `automation.py:380-383` và `api.py:52-53` tra cứu trực tiếp `references/{digest(reference)}.audit.json` thay vì phụ thuộc vào con trỏ `reference_audit.json`.

### [P1-2] `final-lock` không kiểm tra reference pilot hiện tại có khớp bản đã đánh giá trong `pilot_run` không
- **Đường dẫn:** `src/annotabench/api.py:124-140`, `src/annotabench/static/workflow.js:30-34`.
- **Phân tích đường chạy:**
  - Khi pilot đã hoàn tất `evaluate` với `v1`, `pilot/status.json` mang `"status": "evaluated"` và `"run": "<run_v1>"`, đồng thời `watch_workflow.py:52` đã kết thúc vòng lặp.
  - Nếu A5 tiếp tục sửa `pilot.reference.json` sang `v2` (chưa audit), `GET /automation/status` trả `status="evaluated"` kèm `audit_current=False`.
  - Trên giao diện, `workflow.js:30-33` hiển thị **đồng thời** form Audit cho `v2` và form Khóa Final; `POST /automation/final-lock` (`api.py:127`) chỉ kiểm tra `status == "evaluated"`, không đối chiếu xem `pilot.reference.json` hiện tại đã được audit và có khớp `reference_sha256` của `pilot_run` hay không.
  - Thêm vào đó, nếu A5 audit `v2` sau khi watcher pilot đã thoát, thông báo UI *"Pipeline sẽ tự tiếp tục ở lượt kiểm tra kế tiếp"* (`workflow.js:14`) không xảy ra tự động cho tới khi chạy lại watcher/evaluate thủ công.
- **Đề xuất xử lý:** Trong `lock_final()` (có thể gộp `C-02f`), đối chiếu `pilot_run/result.json` → `provenance.reference == digest(current_pilot_reference)` và `audit_current == True` (trả 409 nếu reference pilot đã đổi mà chưa đánh giá lại); trên `workflow.js`, chỉ hiện form Khóa Final khi `status === 'evaluated' && group.audit_current`.

### [P2-1] Trùng tên khóa `"manifest_sha256"` với hai định nghĩa hash khác nhau trong provenance
- **Đường dẫn:** `src/annotabench/pipeline.py:105` & `src/annotabench/automation.py:307` (`digest(reference["images"])`) so với `src/annotabench/references.py:7-8` & `src/annotabench/automation.py:195,277` (`digest(dict(images=reference["images"], categories=reference["categories"]))`).
- **Quan sát trực tiếp trên pilot:** `pilot/ai_prelabel.json.metadata.json:3` ghi `"manifest_sha256": "e26827ed..."`, còn `pilot/state.json:81` ghi `"manifest_sha256": "157bacaa..."`.
- **Hệ quả:** Không gây lỗi runtime (vì `revise_reference()` cấm sửa cả `images` lẫn `categories`), nhưng dễ gây hiểu nhầm là hash lệch khi đối chiếu sổ bằng chứng `AG-04`. Cần ghi rõ hai định nghĩa này trong sổ bằng chứng (hoặc chuẩn hóa tên khóa ở metadata mới, giữ tương thích ngược với metadata cũ).

### [P2-2] Các khoảng trống kiểm thử tự động & log chạy 29 test
- **Đường dẫn:** `tests/test_references.py:71-85`, `tests/test_automation.py:120-129`, `artifacts/automation/validation/c02a-migration.json`.
- **Chi tiết:**
  1. `test_cached_collection_survives_reference_revision_but_rejects_tampering` truyền `state = dict(tasks=...)` **không có `"binding"`**, nên nhánh bảo vệ mới `if state.get("binding")` tại `automation.py:220-221` chưa được test chạy qua.
  2. Chưa có test cho nhánh legacy `collection.json` (không có `manifest_sha256`, xác minh qua `references/{old}.json`, `automation.py:234-239`).
  3. `test_audit_and_final_lock_cannot_bypass_unfinished_pilot` (`tests/test_automation.py:120-129`) vẫn trả 409 ở L127 nhưng **không còn kiểm tra việc chặn audit trước thu bài** (nay đã cho phép); nó trả 409 chỉ vì `tmp_path` chưa có file `pilot.reference.json` (`api.py:104-105`). Tên test hiện dễ gây hiểu nhầm hành vi thực tế.
  4. Chưa lưu log stdout thô của lần chạy 29 test vào `artifacts/automation/validation/` (mới ghi số tĩnh `"tests_passed": 29` trong `c02a-migration.json`).

### [P2-3] Form audit trên `workflow.js` bị xóa trắng nội dung đang gõ khi poll 30 giây cập nhật trạng thái
- **Đường dẫn:** `src/annotabench/static/workflow.js:17-39` (đặc biệt L20-21 và L30).
- **Phân tích:** Trước C-02a, form audit chỉ xuất hiện khi mọi task đã xong (trạng thái đứng yên). Sau C-02a, form audit xuất hiện **ngay cả khi nhóm đang thu bài**. Mỗi khi `setInterval(load, 30000)` nhận `data` khác `previous` (ví dụ có 1 job đổi trạng thái), `root.replaceChildren()` (L21) sẽ dựng lại toàn bộ DOM và xóa mất nội dung A5 đang gõ dở trong ô `reviewer`/`notes`. Ngoài ra, form audit chưa hiển thị `reference_sha256` rút gọn để A5 đối chiếu trực quan mình đang ký xác nhận phiên bản nào.

### [P2-4] Chi tiết đồng nhất nhỏ & độ an toàn ghi tệp
- **Khác biệt băm `assignment`:** `task_plan()` (`automation.py:99`) băm toàn bộ `assignment` (gồm `seed`, `block_order`), còn `experiment_binding()` (`automation.py:194-195`) chỉ băm `plan` (không gồm `block_order`/`seed`). Nếu sửa `block_order`, `experiment_binding()` không báo lỗi nhưng `plan.json` đổi signature tên task (task đã lưu vẫn giữ tên cũ nhờ L141).
- **Phụ thuộc ngầm đường dẫn `ai_prelabel.json` trong `collect()`:** `automation.py:220` đọc cứng `Path(output).parent / "ai_prelabel.json"` khi `state.get("binding")` tồn tại, tạo ghép chặt với bố cục thư mục khi gọi `collect()` độc lập trong test hoặc CLI tùy biến.
- **Ghi file không atomic / thiếu lock:** `archive_reference()` (`references.py:20-22`, nếu crash giữa `json.dump` để lại file hỏng trên đĩa), `write_json(log, record)` (`references.py:42`), `write_json(backup, state)` (`automation.py:208`), và `write_json(version_audit, audit)` (`api.py:119`, không có `threading.Lock` và không dùng chế độ tạo độc quyền `"x"`).
- **Trả HTTP 500 thay vì 422/409 nếu `reference.json` trên đĩa lỗi schema:** `api.py:108-112` không bắt `ValueError` từ `archive_reference()` → `validate()`.

---

## 4. Các rủi ro vận hành (Risks — không phải lỗi thiết kế C-02a)

1. **Chỉnh sửa trực tiếp `pilot.reference.json` ngoài `tools/revise_reference.py`:** Nếu ai đó ghi đè trực tiếp file reference thay vì chạy công cụ revision, cơ chế *fail-closed* vẫn an toàn (evaluator vẫn chặn cho tới khi có audit khớp hash mới), nhưng sẽ mất biên bản liên kết `parent_reference_sha256`, `reviewer`, `notes` trong `.revision.json`. Cần đưa quy tắc bắt buộc dùng `tools/revise_reference.py` vào checklist A5 (`AG-02`).
2. **Chưa có phân quyền A5 trên endpoint/form audit:** `C02A_IMPLEMENTATION.md:16` đã nêu rõ đây là phần thuộc `C-02b`. Cần giữ đúng cam kết **không mở portal cho 4 annotator** trước khi `C-02b` khóa quyền audit/final-lock và tách giao diện tham chiếu.
3. **Không tự sinh thống kê diff bbox trong `.revision.json`:** `revise_reference()` lưu đủ hai file JSON gốc/mới bất biến và `notes` giải trình, chưa tự tính số bbox thêm/xóa/đổi lớp vào file `.revision.json`. Rủi ro thấp vì có thể đối chiếu lại chính xác bất cứ lúc nào từ thư mục `references/`.
4. **Cách gọi `tools/revise_reference.py`:** Script không tự thêm `src/` vào `sys.path` (khác với `tools/watch_workflow.py` và `tools/connect_cvat.py`), nên cần luôn chạy bằng `.\.venv\Scripts\python.exe` (nơi `annotabench` đã cài editable) và từ thư mục gốc workspace.

---

## 5. Danh sách file đã đọc

*(Không đọc `.cvat-session.json` hoặc bất kỳ bí mật/credential nào.)*

- `docs/planning/C02A_IMPLEMENTATION.md`
- `src/annotabench/references.py`
- `src/annotabench/automation.py`
- `src/annotabench/api.py`
- `src/annotabench/static/workflow.js`
- `tools/revise_reference.py`
- `tests/test_references.py`
- `tests/test_automation.py`
- `artifacts/automation/validation/c02a-migration.json`
- `artifacts/automation/pilot/state.json`
- `artifacts/automation/pilot/state.json.legacy.json`
- Danh sách file trong `artifacts/automation/validation/`, `artifacts/automation/pilot/`, `artifacts/automation/pilot/references/`

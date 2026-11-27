# C-02b — Báo cáo review độc lập của Antigravity (cập nhật sau bản vá P1)

- **Người thực hiện:** Antigravity (worker dưới điều phối của Codex lead)
- **Đợt review 1:** 28/11/2026 (bản 50 test, trước vá P1)
- **Đợt review 2 (hiện tại):** 28/11/2026, sau bản vá P1 của Codex lead (`docs/planning/C02B_LEAD_FIXES.md`)
- **Phạm vi kiểm tra (chỉ đọc):** `docs/planning/C02B_LEAD_FIXES.md`, `docs/planning/C02B_ACCESS.md`, `src/annotabench/access.py`, `src/annotabench/api.py`, `src/annotabench/cvat_gateway.py`, `src/annotabench/automation.py`, các file tĩnh (`login.html`, `login.js`, `auth.js`, `timer.html`, `timer.js`, `timer-identity.js`, `reference.html`, `reference.js`, `workflow.html`, `workflow.js`, `index.html`), `tools/provision_team.py`, `tools/start_private_access.ps1`, `tools/start_workflow.ps1`, `tests/test_access.py`, `tests/test_access_hardening.py`, `tests/test_cvat_gateway.py`, `tests/conftest.py`, `tests/timer_identity_check.js`, `tests/auth_expiry_check.js`, và các file bằng chứng không chứa bí mật (`artifacts/automation/validation/pytest-c02b.log`, `c02b-cvat-access.json`, `c02b-https-access.json`).
- **Giới hạn tuân thủ:** Không đọc `.team-credentials.json`, `.cvat-session.json`, cookie/token hay biến môi trường bí mật; không chạy script kiểm chứng trực tiếp; không sửa mã nguồn/cấu hình/dữ liệu/dịch vụ/CVAT/Tailscale/tài khoản; không gửi lời mời; không mở worker khác và không triển khai ticket tiếp theo.
- **Trạng thái:** **Chưa nghiệm thu hoàn tất C-02b** — 4/5 nhóm P1 đã vá đạt ở mức mã nguồn, phát hiện **1 lỗi P1 mới còn sót ở `timer.html`** (chưa nhúng `<script src="/timer-identity.js"></script>`), và **kiểm thử thiết bị/mạng ngoài vẫn đang chờ**.

> **Ghi chú điều chỉnh từ đợt review 1:**
> Ở đợt review 1, mục P1-1 đã khẳng định chắc chắn rằng việc `start_workflow.ps1` thiếu cờ CLI `--proxy-headers` sẽ làm mọi `POST` trả về 403. Đối chiếu lại cấu hình thực tế: `uvicorn` đang cài (`0.54.0`) có mặc định `proxy_headers=True` (và `forwarded_allow_ips="127.0.0.1"`), nên **riêng việc thiếu cờ CLI không đủ chứng minh mọi POST luôn 403**. Điểm thiếu sót thực sự đã được xác nhận và xử lý là lệch biến môi trường `ANNOTABENCH_CVAT_PUBLIC` và việc tái sử dụng tiến trình portal cũ mà không kiểm tra cấu hình proxy/URL thực tế.

---

## 1. Kết luận & khuyến nghị nghiệm thu

**Khuyến nghị: Chưa nghiệm thu đóng C-02b (Hold — chờ vá 1 lỗi P1 ở `timer.html` và hoàn tất bài thử thiết bị/mạng ngoài).**

- **Đánh giá đợt vá P1 của Codex lead:** Các bản vá phía máy chủ (`cvat_gateway.py`, `automation.py`, `access.py`, `api.py`, `start_private_access.ps1`, `start_workflow.ps1`, `provision_team.py`, `auth.js`) đều đúng trọng tâm, *fail-closed* rõ ràng và không phát sinh lỗ hổng vượt quyền P0.
- **1 lỗi P1 mới xác nhận cần vá trước khi mở thử máy ngoài:** File `src/annotabench/static/timer-identity.js` đã được viết và kiểm thử bằng Node VM (`tests/timer_identity_check.js`), nhưng **thẻ `<script src="/timer-identity.js"></script>` chỉ được thêm vào `index.html` (trang A5) mà bị quên ở `src/annotabench/static/timer.html` (trang timer của annotator)**. Vì vậy với 4 annotator thật trên trình duyệt, `timer-identity.js` hiện **chưa được thực thi**.
- **Cổng nghiệm thu bắt buộc vẫn đang chờ:** Thử nghiệm thực tế từ thiết bị và mạng ngoài của ít nhất một thành viên khác qua Tailscale. C-02b **không** được đánh dấu nghiệm thu hoàn tất trước khi hoàn thành bước này, và toàn bộ `C-02c`–`C-02f` vẫn chưa mở thu pilot.

---

## 2. Phân biệt bằng chứng lịch sử và bằng chứng hiện tại

| Giai đoạn | Bằng chứng (do Codex lead chạy, Antigravity chỉ đọc) | Phạm vi & giới hạn |
|---|---|---|
| **Lịch sử (đợt 1, trước vá P1)** | - `artifacts/automation/validation/c02b-cvat-access.json`: 4 worker × 8 task CVAT thật (8 own reads cho phép, 24 cross reads và 24 cross PATCH rỗng bị từ chối; `annotations_changed: false`).<br>- Bộ test đợt 1: `50 passed, 1 warning`.<br>- Smoke HTTPS đợt 1 trên máy chủ (4 worker đăng nhập, thấy đúng 2 task, chặn reference/audit/final-lock/impersonated timing). | Ma trận quyền CVAT gốc chưa bị thay đổi trong đợt vá P1 (không sửa task/user/password thật). |
| **Hiện tại (đợt 2, sau vá P1 — 28/11)** | - `artifacts/automation/validation/pytest-c02b.log`: **60 passed, 1 warning in 3.22s** (bổ sung 10 test trong `tests/test_access_hardening.py` + 2 kịch bản Node VM `tests/timer_identity_check.js` và `tests/auth_expiry_check.js`).<br>- `artifacts/automation/validation/c02b-https-access.json` & `C02B_LEAD_FIXES.md`: Codex chạy lại smoke HTTPS thật sau khi restart đúng tiến trình project — 4 worker đăng nhập Portal/CVAT HTTPS, tải ảnh đúng task của mình, bị chặn reference/audit/final-lock/timing giả danh; `timings_created: false`, không tạo annotation/timing. | Các test cookie/Origin/signup/missing-role/timer-identity/expired-write là unit/mock/Node VM; smoke HTTPS chạy từ **chính máy chủ** qua Tailscale Serve (`measurement_scope: "same host through private HTTPS Serve; remote peer test pending"`). |
| **Chưa có bằng chứng (đang chờ)** | - Chưa có kết quả từ **thiết bị & mạng ngoài** của thành viên khác (vào tailnet, đăng nhập Portal `:443` và CVAT `:8443`, mở ảnh & UI annotation CVAT thật, xác nhận từ chối chéo). | Bắt buộc phải có trước khi nghiệm thu đóng C-02b. |

---

## 3. Đối chiếu trạng thái từng bản vá P1 & hạng mục kiểm tra

| Mục | Nội dung kiểm tra | Trạng thái sau vá | Bằng chứng & ghi chú chi tiết |
|---|---|---|---|
| **P1-1 (Khởi động & kiểm tra cấu hình)** | Kiểm tra cấu hình khi reuse và cả 2 thứ tự chạy `start_private_access.ps1` ↔ `start_workflow.ps1` | **Đã vá phần lõi** *(còn 2 điểm P2)* | `start_private_access.ps1:13,21-26` lưu `private-access.json`, gửi `X-Forwarded-Proto: https` tới `/health` (`api.py:87-90`) và từ chối reuse âm thầm nếu `request_scheme != 'https'` hoặc `cvat_public_origin` không khớp. `start_workflow.ps1:9-12,23,26` tự gọi `start_private_access.ps1` khi đã có `private-access.json`, thêm `--proxy-headers --forwarded-allow-ips 127.0.0.1` và cờ `-NoWatchers`. `C02B_ACCESS.md:55` đã bổ sung hướng dẫn chạy kèm watcher. *(Lưu ý P2: race cold-boot khi `start_workflow.ps1` probe `/health` ngay sau `Start-Process` của `start_private_access.ps1`, và chưa kiểm tra lại `cvat_public_origin` của `cvat-gateway` đang chạy nếu đổi hostname.)* |
| **P1-2 (Tách cookie & cờ `Secure`)** | Lọc `m49_*` khỏi `Cookie` lên CVAT, chặn `Set-Cookie` `m49_*` từ CVAT, gắn `Secure` cho cookie CVAT | **Đã vá đạt** *(còn 1 lưu ý P2)* | `cvat_gateway.py:49-55,74-80` dùng `SimpleCookie` lọc mọi cookie `m49_*` trước khi forward lên CVAT, loại bỏ mọi `Set-Cookie` `m49_*` từ upstream, và gán `morsel["secure"] = True` cho cookie CVAT trả về. Kiểm chứng trong `test_access_hardening.py:30-39`. *(Lưu ý P2: độ nhạy của `SimpleCookie.load()` nếu trình duyệt có cookie tên không chuẩn RFC hoặc khác hoa/thường `M49_`.)* |
| **P1-3 (Gateway Origin/Referer & chặn signup)** | Kiểm tra `Origin` hoặc `Referer` cùng origin khi thiếu `Origin`; chặn `/api/auth/register` | **Đã vá đạt** *(còn 1 lưu ý P2)* | `cvat_gateway.py:39-45` chặn `/api/auth/register` (kể cả dấu `/` cuối) trả 403; mọi lệnh ghi bắt buộc `Origin == origin` hoặc (khi không có `Origin`) `Referer.startswith(origin + "/")` trước khi viết lại header cho localhost. Kiểm chứng trong `test_access_hardening.py:23-27,40-48`. *(Lưu ý P2: biến thể đường dẫn `//api/auth/register` có 2 dấu `/` đầu chưa được chuẩn hóa trước khi so sánh.)* |
| **P1-4 (Preflight mapping trong `synchronize()`)** | Kiểm tra toàn `plan` trước mọi lời gọi CVAT, bao gồm file enrollment rỗng | **Đã vá đạt** | `access.py:21-22` thêm `enrollment_configured()`; `automation.py:133-138` chạy preflight toàn bộ `plan` trước khi đọc/ghi `state.json` hay gọi CVAT: nếu `access.json` tồn tại nhưng rỗng (`{}`) hoặc thiếu/trùng role đều ném `ValueError`. Giữ tương thích fixture chưa cấu hình (`conftest.py:9`). Kiểm chứng trong `test_access_hardening.py:51-61`. |
| **P1-5 (Timer identity, logout & hết phiên khi ghi)** | Nhận diện worker trên timer, nút đăng xuất, không redirect mất trang khi write hết phiên | **Vá một phần — CÒN 1 LỖI P1** | **`auth.js:1-4` đạt tốt:** thêm nút `Đăng xuất · <username>` (cảnh báo nếu còn `annotabench-timer`), chuẩn hóa `cvat_url`, kiểm tra `/auth/me` lấy CSRF mới trước mỗi lệnh ghi, và khi phiên hết hạn chỉ hiện thông báo + link đăng nhập tab mới (không gửi POST, không chuyển trang) — kiểm chứng ở `tests/auth_expiry_check.js`.<br>**Lỗi P1 còn sót:** `src/annotabench/static/timer.html:1` **chưa có `<script src="/timer-identity.js"></script>`** (chỉ `index.html:7` mới có!). Do `tests/timer_identity_check.js` chạy `timer-identity.js` trực tiếp trong Node VM mà không kiểm tra HTML, lỗi thiếu thẻ script trên trang annotator không bị test bắt. |
| **Phụ trợ (`provision_team.py`, `access.py`, `api.py`)** | `save_credentials()` ACL Windows, kiểm tra trường `access.py`, thuộc tính `delete_cookie` | **Đã vá đạt** *(còn 2 điểm P2)* | `provision_team.py:14-24` trên Windows tạo file `.tmp` rỗng (`exist_ok=False`), gọi `icacls /inheritance:r /grant:r <USERDOMAIN\USERNAME>:(F)` **trước** khi ghi JSON mật khẩu rồi `replace()` nguyên tử. `access.py:65` so sánh riêng `id`/`role` (không hỏng khi thêm metadata). `api.py:74` truyền đủ `httponly/samesite/secure` cho `delete_cookie`. |

---

## 4. Các lỗi đã xác nhận còn tồn tại (Confirmed Bugs)

### [P1 — MỚI PHÁT HIỆN] `src/annotabench/static/timer.html` chưa nhúng `<script src="/timer-identity.js"></script>`
- **Đường dẫn:** `src/annotabench/static/timer.html:1` đối chiếu `src/annotabench/static/index.html:7`, `src/annotabench/api.py:42`, `tests/timer_identity_check.js:2`.
- **Quan sát trực tiếp:**
  - `src/annotabench/static/index.html:7` (trang quản trị A5, worker bị chặn 403) có: `<script src="/auth.js"></script><script src="/app.js"></script><script src="/timer-identity.js"></script>`.
  - `src/annotabench/static/timer.html:1` (trang Timer thực tế của annotator A1–A4) vẫn chỉ có: `<script src="/auth.js"></script><script src="/timer.js"></script></html>`.
- **Hệ quả:** Mặc dù `api.py:42` đã cho phép worker tải `/timer-identity.js` và `tests/timer_identity_check.js` đã test mã JS trong Node VM, trên trình duyệt thật khi annotator mở `/timer.html` thì `timer-identity.js` **không hề chạy**: ô `annotator` vẫn mặc định `A1` nếu không có query params, không khóa theo `user.role`, và không chặn phiên `localStorage` lưu sót của tài khoản khác.
- **Khắc phục đề xuất:** Thêm `<script src="/timer-identity.js"></script>` vào cuối `src/annotabench/static/timer.html` (ngay sau `/timer.js`), bổ sung 1 assertion trong test xác minh `timer.html` có nhúng `/timer-identity.js`, và lưu ý `timer.js:9` sau khi lưu thành công sẽ bật lại `annotator.disabled = false` (nên giữ `annotator.disabled = true` cho worker).

### [P2] Các điểm cứng hóa nhỏ & khoảng trống kiểm thử còn lại
1. **Race cold-boot giữa `start_workflow.ps1` và `start_private_access.ps1` (`tools/start_workflow.ps1:9-24`, `tools/start_private_access.ps1:29`):** Khi khởi động lại máy (đã có `private-access.json`) và chạy `start_workflow.ps1`, dòng 11 gọi `start_private_access.ps1` (khởi chạy portal bằng `Start-Process` không đợi cổng 8000 sẵn sàng). Ngay lập tức dòng 15 của `start_workflow.ps1` gọi `/health`; nếu uvicorn chưa kịp mở cổng (~1–2 giây), dòng 23 sẽ gọi `Start-Process` lần hai với cùng file redirect `portal.log`/`portal-error.log` và có thể lỗi khóa file log. Nên thêm vòng chờ ngắn tới `/health` sau khi `Start-Process` trong `start_private_access.ps1`.
2. **Chưa kiểm tra cấu hình `cvat-gateway` khi reuse (`tools/start_private_access.ps1:21-27`):** Script đã kiểm tra `/health` của portal nhưng chưa kiểm tra xem `cvat-gateway` đang lắng nghe trên cổng `18080` có trùng `ANNOTABENCH_CVAT_PUBLIC` hiện tại hay không nếu hostname Tailscale đổi (hiện dựa vào nhắc nhở thủ công trong `C02B_ACCESS.md:53`).
3. **Biên nhỏ trong `cvat_gateway.py`:**
   - `L39`: `request.url.path.rstrip("/") == "/api/auth/register"` chưa chuẩn hóa trường hợp nhiều dấu `/` ở đầu (`//api/auth/register`) hoặc chữ hoa/thường (nên chuẩn hóa đường dẫn nhẹ trước khi so sánh).
   - `L49-53,75`: `SimpleCookie.load()` có thể bỏ qua phần sau hoặc ném `CookieError` nếu trình duyệt gửi một cookie lạ có ký tự ngoài chuẩn RFC trên cùng hostname; và `name.startswith("m49_")` phân biệt hoa/thường (`name.lower().startswith("m49_")` an toàn hơn).
4. **Biên nhỏ trong `tools/provision_team.py:14-24` (`save_credentials`):**
   - Trên Windows: nên bọc `try/except` xóa file `temporary` rỗng nếu `icacls` lỗi hoặc `USERDOMAIN` thiếu/khác định dạng trên tài khoản AzureAD/Microsoft (dù hiện script chưa cần chạy lại và không ảnh hưởng mật khẩu thật đang có).
   - Trên non-Windows (`L15-17`): `atomic_json()` ghi trước `path.chmod(0o600)` tạo cửa sổ ngắn theo umask mặc định (không ảnh hưởng máy chủ Windows hiện tại).
5. **Chi tiết nhỏ còn lại từ đợt 1 (`api.py`, `access.py`, `test_access.py`):**
   - `api.py:67` (`/auth/me`) vẫn chưa `.rstrip("/")` cho `cvat_url` (dù `auth.js:3` đã tự `.replace(/\/$/,'')`).
   - `api.py:191,214` vẫn bắt nhập `payload["reviewer"]` rồi bỏ qua để ghi `request.state.actor["username"]`.
   - `access.py:28-32,61` & `api.py:73`: rate limit đăng nhập vẫn khóa theo IP (`request.client.host`), thao tác đọc/xóa `SESSIONS` chưa đồng bộ qua `LOCK`.
   - `test_access.py` vẫn chưa có test riêng cho rate-limit 429, từ chối worker có `is_staff`/`is_superuser`/nhóm khác `{"worker"}`, và lệch `user["id"]`.

---

## 5. Các rủi ro vận hành chưa kiểm chứng thực tế (Risks)

1. **Chưa thử nghiệm từ thiết bị & mạng ngoài của thành viên khác (rủi ro nghiệm thu chính):** Mọi kết quả HTTPS trong `c02b-https-access.json` vẫn mới chạy trên chính máy chủ qua Tailscale Serve. Chưa có bằng chứng thực tế từ máy thành viên ngoài về lời mời/chia sẻ Tailscale, đăng nhập 2 phiên độc lập, tải ảnh/UI annotation CVAT thật qua `cvat_gateway.py`, và kiểm tra quyền từ xa.
2. **Hiệu năng & tương thích `cvat_gateway.py` trên mạng từ xa:** Gateway tạo mới `httpx.AsyncClient` cho mỗi request, buffer toàn bộ body/response (`timeout=120`), đặt `Cache-Control: no-store` cho mọi tài nguyên tĩnh/chunk ảnh CVAT, và chưa hỗ trợ WebSocket (`C02B_ACCESS.md:57`). Cần kiểm tra tốc độ và độ ổn định mở job CVAT thực tế trong buổi thử máy ngoài đầu tiên.
3. **Phiên Portal lưu RAM (TTL 4 giờ) & `SameSite=Strict` khi bấm link từ chat ngoài:** Khởi động lại portal hoặc hết 4 giờ sẽ yêu cầu đăng nhập lại (nhưng `auth.js` nay đã bảo toàn trang timer và không redirect mất phiên đang lưu). Khi bấm link `/workflow.html` từ Zalo/Messenger/Email, `SameSite=Strict` sẽ dẫn về `/login.html` ở điều hướng cross-site đầu tiên — cần ghi chú rõ trong `AG-02`.
4. **Kiểm soát Tailscale và quản trị CVAT ngoài mã ứng dụng:** Việc mời đúng 4 thành viên bằng tài khoản riêng, không dùng chung tài khoản A5, bảo vệ file `.team-credentials.json` và duy trì máy chủ bật khi nhóm làm việc là trách nhiệm vận hành của A5 (`C02B_ACCESS.md:45,59`).

---

## 6. Điều kiện nghiệm thu để đóng C-02b

1. **[Bắt buộc — Vá lỗi P1 còn sót]:**
   - [ ] Thêm `<script src="/timer-identity.js"></script>` vào `src/annotabench/static/timer.html` (giữ `annotator.disabled = true` cho worker sau khi hoàn tất phiên) và bổ sung test xác minh `timer.html` nhúng script này, chạy lại pytest lưu log mới.
2. **[Bắt buộc — Thử nghiệm thiết bị/mạng ngoài]:**
   - [ ] Ít nhất một thành viên trên máy/mạng ngoài vào tailnet bằng tài khoản riêng, đăng nhập cả Portal (`:443`) và CVAT (`:8443`), xác nhận thấy đúng 2 task của mình, mở được ảnh và giao diện CVAT ổn định (không sửa bbox/state job), mở `/timer.html` thấy đúng mã annotator của mình, và bị chặn task người khác, `/reference.html`, `/automation/reference/pilot`, `/runs`, audit/final-lock và timing giả danh.
3. **[Ranh giới kế hoạch]:**
   - [ ] Sau khi đạt mục (1) và (2), Codex lead ghi quyết định đóng C-02b. **Không** mở thu pilot trước khi hoàn tất `C-02c`–`C-02f`, `AG-02` và `H-01`.

---

## 7. Danh sách file đã đọc

*(Không đọc `.team-credentials.json`, `.cvat-session.json`, cookie/token hay biến môi trường bí mật.)*

- `docs/planning/C02B_LEAD_FIXES.md`, `docs/planning/C02B_ACCESS.md`
- `src/annotabench/access.py`, `api.py`, `cvat_gateway.py`, `automation.py`
- `src/annotabench/static/login.html`, `login.js`, `auth.js`, `timer.html`, `timer.js`, `timer-identity.js`, `reference.html`, `reference.js`, `workflow.html`, `workflow.js`, `index.html`
- `tools/provision_team.py`, `tools/start_private_access.ps1`, `tools/start_workflow.ps1`
- `tests/test_access.py`, `tests/test_access_hardening.py`, `tests/test_cvat_gateway.py`, `tests/conftest.py`, `tests/timer_identity_check.js`, `tests/auth_expiry_check.js`
- `artifacts/automation/validation/pytest-c02b.log`, `c02b-cvat-access.json`, `c02b-https-access.json`

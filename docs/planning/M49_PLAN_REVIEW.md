# M49 — Kế hoạch phân công để duyệt

Ngày lập: 27/11/2026. Hạn yêu cầu: hoàn thành trước 13/12/2026, giờ Việt Nam (UTC+7).

**Hạn bàn giao nội bộ: 20:00 ngày 11/12. Ngày 12/12 dành cho xử lý phát sinh; hạn cuối dự phòng: 18:00 ngày 12/12.** Không lên kế hoạch làm việc bắt buộc vào 13/12.

Trạng thái tài liệu: bản đề xuất để người dùng duyệt. Các mốc dưới đây là kế hoạch, không phải cam kết đã hoàn thành. Việc có subscription không tự xác nhận quyền chạy nền, quota hay khả năng tài khoản của hai sản phẩm.

**Cập nhật sau review AG-01:** xem `CODEX_AG01_REVIEW.md`. **AG-01 đã được lead nghiệm thu ngày 27/11; C-02 còn là backlog chưa hoàn tất.** Chưa nghiệm thu sẵn sàng thu pilot. Phải hoàn tất cổng C-02 trước khi nhóm bắt đầu; AG-02 chốt theo UI sau sửa, có thể sáng 30/11. AG-04 chia preflight đầu vào trước C-05 và chốt bằng chứng/run ID sau C-05. Mốc nội bộ 11/12 và dự phòng 12/12 giữ nguyên.

## 1. Những điều đã xác nhận

- Người dùng cho biết có Codex Business và Antigravity Pro, chọn Codex làm lead, Antigravity làm nhân viên cho job này.
- Nhóm có **5 người thật**. Người dùng có thể dành **1–2 giờ/ngày**. Thời gian của bốn thành viên còn lại cần được chốt với nhóm.
- Dữ liệu đã có: 60 ảnh BDD100K validation, gồm 12 pilot và 48 final; nhãn nguồn là bản detection 2018, chưa được xác nhận audit hoàn tất.
- Pilot đã có 8 task CVAT #35–#42. Bốn task manual trống; bốn task assisted chứa 255 bbox YOLO11n CPU. Tất cả đang chờ bài người trong trạng thái đã đọc.
- Pipeline, timer và watcher đã được triển khai. Có kết quả 25 test đạt và một lần kiểm tra export COCO thật. Đây là bằng chứng kỹ thuật, chưa phải kết quả benchmark với người.
- Final đang chờ duyệt pilot/khóa cấu hình. Chưa có số liệu chứng minh AI nhanh hơn, tốt hơn hoặc rẻ hơn manual.
- Tài liệu gốc còn cần đối chiếu CSV yêu cầu đề tài: BDD100K là lựa chọn hiện tại; yêu cầu KITTI, phạm vi lớp và mẫu phải được xác nhận sớm.

## 2. Ai quyết định, ai thực hiện?

| Vai trò | Công việc cụ thể | Không tự thay thế |
|---|---|---|
| **Codex — lead** | Chia ticket; quản lý tiến độ; quyết định phương án kỹ thuật; sửa và tích hợp source; quản lý snapshot/config; review sản phẩm Antigravity; chạy nghiệm thu; duyệt số liệu và gói bàn giao | Không tự ký thay người audit; không tạo thời gian gán nhãn giả; không coi AI là annotator người |
| **Antigravity — nhân viên** | Kiểm tra độc lập; lập danh sách lỗi có bằng chứng; soạn hướng dẫn; kiểm tra traceability; dựng bảng/kịch bản báo cáo và slide từ dữ liệu thật; sửa đúng phạm vi ticket sau khi lead giao | Không tự sửa scope, model, ngưỡng final; không chỉnh credential hay job CVAT; không tự công bố hoặc ghi đè dữ liệu |
| **Bạn — chủ nhiệm, đề xuất A5** | Chốt yêu cầu; phân mã người; audit tham chiếu; giải quyết ca mơ hồ; xem pilot; duyệt khóa final; duyệt bản cuối | Không cần tự làm toàn bộ code hoặc thay bốn annotator |
| **Bốn người còn lại — A1–A4** | Gán nhãn manual và assisted độc lập; dùng timer đúng block; ghi ca khó; kiểm tra mọi ảnh; hoàn tất và nộp đúng job | Không xem reference trước khóa bài; không trao đổi đáp án từng ảnh khi final đang diễn ra |

Đề xuất bạn là A5 để tập trung 1–2 giờ/ngày vào kiểm tra và quyết định. Nếu bạn muốn làm annotator, đổi một thành viên khác sang A5 trước khi thu pilot; giữ nguyên nguyên tắc bốn annotator + một người phụ trách tham chiếu. A1–A4 hiện là mã nghiên cứu, chưa phải bốn tài khoản CVAT riêng.

### Khối lượng người tham gia

| Người | Pilot | Final | Tổng |
|---|---|---|---|
| Mỗi A1–A4 | 3 ảnh manual + 3 ảnh assisted | 12 ảnh manual + 12 ảnh assisted | 15 manual + 15 assisted = 30 lượt ảnh/người |
| A5 | Audit 12 ảnh pilot, chốt guideline và ca khó | Kiểm tra cấu trúc toàn mẫu và audit trực quan theo phạm vi đã thống nhất; đề xuất xem đủ 48 ảnh final nếu pilot cho thấy phù hợp ngân sách | Ghi đúng số ảnh/bbox thực sự đã xem; không ký audit toàn bộ nếu chỉ xem mẫu |

60 ảnh nguồn tạo ra 120 lượt gán nhãn của bốn annotator qua hai workflow. Cùng một ảnh thuộc hai người khác nhau. Công sức thực tế phải đo ở pilot; chưa dùng ước tính làm kết quả.

## 3. Cách hai AI làm việc với nhau

1. Codex giao một ticket có mục tiêu, input, đường dẫn được sửa, deadline và điều kiện đạt.
2. Antigravity thực hiện, ghi rõ file đã đọc/sửa, lệnh kiểm tra và vấn đề chưa giải quyết. Mỗi lần chỉ có một ticket thay đổi trong cùng vùng file.
3. Codex review. Nếu thiếu bằng chứng hoặc có lỗi, trả về đúng ticket; không đánh dấu hoàn tất chỉ vì worker nói đã xong.
4. Codex tích hợp và cập nhật checklist. Các quyết định ảnh hưởng phạm vi, số người, quy tắc annotation và kết luận nghiên cứu do người phụ trách duyệt.
5. Các phần máy đã được tự động hóa tiếp tục qua watcher; lịch kế hoạch không đồng nghĩa hai AI tự hoạt động cả ngày khi ứng dụng/máy đã tắt.

Đầu việc đầu tiên cho Antigravity là **AG-01: kiểm tra độc lập tình trạng kỹ thuật và phản biện kế hoạch**, chỉ đọc source/trạng thái, chỉ ghi một báo cáo review. Không thay đổi task CVAT hay chương trình đang chạy.

## 4. Ticket và tiêu chí nghiệm thu

| ID | Chủ trì | Hạn | Đầu ra bắt buộc và điều kiện đạt |
|---|---|---|---|
| C-01 | Codex + bạn | 28/11 | Scope một trang; đối chiếu yêu cầu gốc, dataset, lớp, mẫu, 5 vai trò và deadline; liệt kê phần chưa xác minh |
| AG-01 | Antigravity | 28/11 | Báo cáo lỗi/rủi ro có đường dẫn, mức độ và cách kiểm chứng; nêu rõ đâu là quan sát, đâu là giả thuyết |
| C-02 | Codex | 29/11 | Xử lý lỗi cản thu bài; chốt luồng sửa/audit reference có phiên bản; kiểm tra bảo vệ bài người, quyền xem nhãn và khôi phục session |
| AG-02 | Antigravity | 29/11 | Hướng dẫn một trang cho annotator: mở đúng block, timer, pause, nộp job, sự cố; checklist A5; Codex kiểm tra khớp UI thực tế |
| H-01 | A5 + nhóm | 29/11 | Chốt danh tính A1–A5, tài khoản/quyền, guideline và taxonomy; kiểm tra nhãn nguồn trước thu bài; ghi phạm vi audit |
| H-02 | A1–A4 | 01/12 | Hoàn tất pilot, mỗi người đủ 3 manual + 3 assisted; đủ 8 block timing; lưu ca khó và sự cố thật |
| C-03 | Codex | 02/12 | Pilot export/evaluate; đủ 3 workflow cùng ảnh, metadata, audit và timing; phân tích tải, sai taxonomy và ảnh trống |
| C-04 | Codex + bạn | 02/12 | Người phụ trách duyệt pilot, chốt confidence/NMS/model/guideline và khóa final; nêu rõ thay đổi so với baseline |
| AG-03 | Antigravity | 03/12 | Báo cáo kiểm tra 8 task final, filename/frame/label/block order; kiểm tra kỹ thuật, không sửa nhãn người |
| H-03 | A1–A4 + A5 | 06/12 | Thu final: mỗi annotator 12 manual + 12 assisted, đủ 8 block timing; A5 audit theo biên bản; giữ export gốc |
| AG-04 | Antigravity | 07/12 | Sổ bằng chứng: nguồn ảnh/nhãn, checksum, phiên bản, snapshot, log, export; không chứa cookie/token; chỉ ra file còn thiếu |
| C-05 | Codex | 07/12 | Benchmark final chạy được; bảng quality/correction/time/cost, CI và giới hạn; không đổi ngưỡng theo kết quả final |
| AG-05 | Antigravity | 09/12 | Bản thảo phần kết quả và biểu đồ từ run đã duyệt; mọi số truy ngược được JSON; phần chưa có dữ liệu ghi chưa có |
| C-06 | Codex | 10/12 | Review khoa học và kỹ thuật; đối chiếu Word/PPT/source; kiểm tra N/A, tỷ lệ sửa, AP tie, phạm vi audit và kết luận |
| AG-06 | Antigravity | 10/12 | Bản thảo slide và kịch bản demo 5–7 phút, FAQ; phân biệt rõ demo kỹ thuật và benchmark thật; Codex nghiệm thu |
| C-07 | Codex + bạn | 11/12, 20:00 | Gói bàn giao có source, môi trường, báo cáo, slide, hướng dẫn, kết quả và bằng chứng; chạy demo, bạn duyệt |
| BUF-01 | Codex + nhóm | 12/12, 18:00 | Chỉ sửa lỗi chặn nộp, kiểm tra file và sao lưu; không thêm feature hoặc mở thí nghiệm mới |

## 5. Lịch từng ngày

| Ngày | Codex — lead | Antigravity — nhân viên | Bạn / nhóm người | Mốc cần đạt |
|---|---|---|---|---|
| 27/11 | Lập kế hoạch, khóa phạm vi review | Nhận AG-01 khi dispatch thành công | Bạn kiểm tra kế hoạch và phân vai | Có kế hoạch để duyệt |
| 28/11 | Chốt scope, phân ưu tiên lỗi | Hoàn tất AG-01 | Chốt danh tính và thời gian của 4 annotator | Không còn mơ hồ về đề tài và người |
| 29/11 | Sửa lỗi chặn; kiểm tra tài khoản/phân quyền | AG-02 hướng dẫn thao tác | A5 audit pilot, thống nhất guideline | Sẵn sàng thu pilot |
| 30/11 | Theo dõi pipeline và hỗ trợ sự cố | Kiểm tra log kỹ thuật, ghi issue | Nhóm bắt đầu pilot, đo thời gian thật | Pilot đã có bài và timing |
| 01/12 | Kiểm tra đủ ảnh/block | Rà danh sách bằng chứng pilot | Nhóm nộp hết pilot; A5 chốt ca khó | Đủ 8 block pilot |
| 02/12 | C-03 phân tích; C-04 khóa final | Chuẩn bị checklist final theo quyết định lead | Bạn xem kết quả và duyệt khóa final | Cổng chấp nhận pilot |
| 03/12 | Chạy inference và tạo task final | AG-03 kiểm tra task/frame/taxonomy | Nhóm thử mở đúng task và timer | Final sẵn sàng thu bài |
| 04/12 | Theo dõi lỗi cản công việc | Rà log và danh sách thiếu | A1–A4 làm final theo block; A5 audit độc lập | Có tiến độ final thực tế |
| 05/12 | Giải quyết issue; không đổi cấu hình | Bắt đầu AG-04 sổ bằng chứng | Tiếp tục gán nhãn/audit | Không bỏ sót block |
| 06/12 | Đóng đợt thu và kiểm tra completeness | Rà nộp thiếu, tên file và timing | Hoàn tất final, xác nhận review mọi ảnh | Khóa bài final |
| 07/12 | C-05 chạy evaluator final | Hoàn tất AG-04 | Bạn xác nhận biên bản audit/timing | Có run final hợp lệ |
| 08/12 | Duyệt bảng số liệu và cấu trúc báo cáo | AG-05 viết bản thảo kết quả | Bạn kiểm tra nhận xét và bối cảnh | Báo cáo có số liệu truy vết |
| 09/12 | Review AG-05, sửa diễn giải | Hoàn tất AG-05, chuẩn bị slide | Bạn góp ý bản thảo | Nội dung kết quả ổn định |
| 10/12 | C-06 nghiệm thu khoa học/kỹ thuật | AG-06 slide, demo, FAQ | Bạn thử trình bày và ghi điểm chưa rõ | Sẵn sàng tổng duyệt |
| 11/12 | C-07 đóng gói, chạy demo sạch | Kiểm tra chéo tài liệu/file bàn giao | Bạn duyệt bản cuối trước 20:00 | Bàn giao nội bộ |
| 12/12 | BUF-01 xử lý lỗi chặn nộp | Hỗ trợ kiểm chứng lỗi được giao | Kiểm tra nộp/lưu bản cuối trước 18:00 | Dự phòng, hoàn thành trước 13/12 |

Khung 1–2 giờ/ngày của bạn: 10–15 phút xem tiến độ; 40–75 phút audit/duyệt nội dung theo ngày; 10–20 phút xử lý quyết định/sự cố; phần còn lại dự phòng. Đây là phân bổ dự kiến, không phải số đo. Lịch annotator phải được nhóm xác nhận; dùng pilot để chốt thời lượng từng phiên.

## 6. Checklist duyệt kế hoạch

- [x] Nhóm có 5 người; người dùng có 1–2 giờ/ngày.
- [x] Codex là lead; Antigravity là nhân viên của job M49.
- [ ] Bạn đồng ý làm A5, hoặc đã chỉ định người khác làm A5.
- [ ] Đã gắn tên thật cho A1–A4 và có lịch của bốn thành viên.
- [ ] Đã đối chiếu yêu cầu gốc, nhất là BDD100K/KITTI và đầu ra bắt buộc.
- [ ] Bạn duyệt hạn nội bộ 11/12, ngày đệm 12/12 và phạm vi MVP hiện tại.

## 7. Checklist hoàn thành job

### Trước khi thu dữ liệu

- [ ] Mọi người có quyền vào đúng task; annotator không có quyền xem reference.
- [ ] Taxonomy, người đi bộ/rider, visible/amodal và ca mơ hồ đã chốt bằng ví dụ.
- [ ] A5 đã ghi biên bản audit pilot; thay đổi reference tạo phiên bản mới và không ghi đè thí nghiệm cũ.
- [ ] Từng người biết dùng timer, pause và complete job; ca mất mạng/session có cách khôi phục.

### Pilot và final

- [ ] Pilot đủ 12 ảnh và 8 block người; timing đúng người/workflow/block.
- [ ] Pilot được xem trước khi khóa final; ngưỡng không chọn bằng dữ liệu final.
- [ ] Final đủ 48 ảnh cho cả ba workflow; mỗi người đủ assignment.
- [ ] Ảnh không có bbox vẫn được review và xuất đầy đủ.
- [ ] Audit ghi đúng phạm vi thực tế; có ghi chú và người chịu trách nhiệm.
- [ ] Snapshot AI, submissions, reference và metadata gắn đúng hash.
- [ ] Giữ nguyên export CVAT gốc và collection snapshot; không ghi đè bài sau khóa.

### Kết quả và bàn giao

- [ ] Báo cáo Precision/Recall/F1/IoU/AP; nói rõ score hằng của nhãn người và AP tie sensitivity.
- [ ] Correction rate có mẫu số; không cộng trùng đổi lớp và đổi geometry.
- [ ] Có thời gian thực; chi phí chỉ tính khi có đơn giá có nguồn, nếu thiếu ghi N/A.
- [ ] Bất định được diễn giải trong phạm vi ảnh và bốn annotator; không suy rộng vượt mẫu.
- [ ] Biểu đồ, Word, PPT và dashboard dùng cùng run ID; không dùng fixture làm bằng chứng AI hiệu quả.
- [ ] Test phù hợp đạt; demo chạy được; bộ bàn giao không chứa session/token.
- [ ] Bản cuối được bạn duyệt và lưu sao lưu trước hạn.

## 8. Ý tưởng ưu tiên và những việc hoãn

**Làm trước deadline:** (1) một bảng bằng chứng gắn từng con số với run/file; (2) hướng dẫn thao tác một trang để giảm sai timing; (3) bảng lỗi theo lớp và timeofday để giải thích AI sai ở đâu; (4) demo theo một luồng ngắn từ ảnh → AI → sửa → metric, chỉ dùng dữ liệu được phép hiển thị; (5) kiểm tra khởi động lại máy/session để tránh mất một ngày thu bài.

**Chỉ làm nếu còn thời gian:** thêm đồ thị hoặc bộ lọc nhỏ giúp đọc kết quả, sau khi số liệu và báo cáo đã đạt.

**Hoãn khỏi đợt này:** đổi frontend framework, thử nhiều model lớn, thêm dataset thứ hai khi không bắt buộc, triển khai public, tạo hệ thống đa agent phức tạp. Nếu yêu cầu gốc bắt buộc một mục trong danh sách này, Codex phải cập nhật scope và lịch trước 29/11.

## 9. Rủi ro và phương án xử lý

| Rủi ro | Dấu hiệu kích hoạt | Xử lý / người chịu trách nhiệm |
|---|---|---|
| Nhóm không có lịch chung | Chưa chốt đủ 4 annotator trước 29/11 | Bạn chốt phiên từ xa, Codex chia block độc lập; không giả người tham gia |
| Pilot tốn hơn dự kiến | Chưa đủ bài vào cuối 01/12 hoặc thời lượng vượt ngân sách | Codex tính lại tải bằng thời gian thật; bạn quyết định scope trước khóa final; nếu giảm mẫu phải giữ block cân bằng và báo rõ |
| Nhãn 2018 lỗi hoặc khác chính sách | A5 phát hiện bbox/taxonomy cần sửa | Lưu version và biên bản; Codex xử lý reference/experiment binding trước vòng thu liên quan |
| Pilot thiếu bus | Pilot hiện không có bbox bus trong reference | AP/F1 lớp bus có thể N/A; không tuyên bố đã kiểm chứng bus từ pilot; bổ sung ví dụ hướng dẫn ngoài final nếu cần |
| Cookie/máy ngủ làm ngắt pipeline | Watcher báo xác thực/không truy cập được CVAT | Đăng nhập, kết nối lại session và khởi động lại; không tạo lại task để xử lý lỗi phiên |
| Hai AI sửa trùng file | Ticket overlap hoặc cùng sửa config | Codex giữ quyền tích hợp source; Antigravity chỉ sửa đường dẫn được giao |
| Kết quả không chứng minh AI tốt hơn | F1/thời gian/cost không cải thiện | Báo đúng kết quả và giới hạn; không thay ngưỡng final hoặc chọn số đẹp |
| Antigravity chưa thực sự nhận việc | Dispatch chưa có receipt sẵn sàng | Ghi chưa giao/chưa xác nhận, không báo đã làm; Codex giữ ticket và xử lý theo hướng dẫn Orca |

## 10. Tài liệu giao việc và lịch để kiểm tra

- `M49_TASKS.csv`: danh sách ticket, owner, deadline, phụ thuộc và đầu ra.
- `M49_REVIEW_SCHEDULE.ics`: lịch deadline bản nháp để nhập calendar nếu muốn; chưa ghi sự kiện vào tài khoản nào.
- `ANTIGRAVITY_FIRST_TASK.md`: brief AG-01, đủ phạm vi và điều kiện nghiệm thu.
- `ANTIGRAVITY_REVIEW.md`: worker đã hoàn tất, sửa theo phản hồi và được Codex nghiệm thu ngày 27/11; quyết định nghiệm thu được ghi riêng trong `CODEX_AG01_REVIEW.md`.

Codex cập nhật trạng thái dựa trên bằng chứng. Mỗi lần báo tiến độ gồm: đã hoàn thành, còn thiếu gì, đang chờ ai, và ảnh hưởng đến mốc tiếp theo.

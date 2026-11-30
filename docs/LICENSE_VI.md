# Bản dịch Tham khảo Tiếng Việt — Giấy phép `LICENSE`

> [!IMPORTANT]
> File [`LICENSE`](../LICENSE) (bản tiếng Anh ở thư mục gốc) là **bản có giá trị pháp lý chính thức** và được bài kiểm tra tự động `tests/test_p2_hygiene.py::test_ci_and_license` kiểm tra nguyên văn. Tuyệt đối **không xóa hoặc sửa đổi trực tiếp `LICENSE`** nếu chưa điều chỉnh quy trình phát hành; tài liệu này cung cấp bản dịch tiếng Việt phục vụ báo cáo và trình bày.

---

## 1. Giấy phép MIT (MIT License)

Bản quyền © 2026 **M49 AnnotaBench contributors**.

Theo đây, quyền được cấp miễn phí cho bất kỳ cá nhân hoặc tổ chức nào nhận được bản sao của phần mềm này và các tệp tài liệu đi kèm (gọi chung là **“Phần mềm”**), được phép sử dụng, sao chép, chỉnh sửa, hợp nhất, xuất bản, phân phối, cấp phép lại và/hoặc bán các bản sao của Phần mềm, cũng như cho phép những người được cung cấp Phần mềm thực hiện các quyền đó, với các điều kiện sau:

1. **Thông báo bản quyền & cấp phép:** Thông báo bản quyền nêu trên và nội dung thông báo cấp phép này phải được giữ nguyên trong mọi bản sao hoặc phần đáng kể của Phần mềm.
2. **Tuyên bố miễn trừ trách nhiệm:** PHẦN MỀM ĐƯỢC CUNG CẤP THEO NGUYÊN TRẠNG (“AS IS”), KHÔNG CÓ BẤT KỲ BẢO HÀNH NÀO DÙ RÕ RÀNG HAY NGẦM ĐỊNH, BAO GỒM NHƯNG KHÔNG GIỚI HẠN Ở CÁC BẢO HÀNH VỀ KHẢ NĂNG THƯƠNG MẠI, SỰ PHÙ HỢP CHO MỘT MỤC ĐÍCH CỤ THỂ VÀ VIỆC KHÔNG VI PHẠM QUYỀN SỞ HỮU. TRONG MỌI TRƯỜNG HỢP, TÁC GIẢ HOẶC CHỦ SỞ HỮU BẢN QUYỀN KHÔNG CHỊU TRÁCH NHIỆM ĐỐI VỚI BẤT KỲ KHIẾU NẠI, THIỆT HẠI HOẶC TRÁCH NHIỆM PHÁP LÝ NÀO PHÁT SINH TỪ HỢP ĐỒNG, HÀNH VI DÂN SỰ NGOÀI HỢP ĐỒNG HOẶC CÁC CƠ SỞ KHÁC LIÊN QUAN ĐẾN PHẦN MỀM HOẶC VIỆC SỬ DỤNG PHẦN MỀM.

---

## 2. Giấy phép Bên thứ ba & Điều khoản Dataset (*Third-Party Licenses & Dataset Terms*)

- **Phạm vi áp dụng MIT:** Giấy phép MIT ở mục 1 áp dụng cho toàn bộ mã nguồn thuộc dự án **M49 AnnotaBench**, bao gồm Portal web, động cơ đánh giá (`evaluation`), CLI và các công cụ vận hành (`tools`). Phần mềm và tập dữ liệu của bên thứ ba vẫn giữ nguyên giấy phép và điều khoản riêng; bản cấp phép MIT này không cấp phép lại cho các thành phần đó.
- **Gói tùy chọn `ultralytics` (`pip install -e ".[inference]"`):** Tuân theo giấy phép riêng **AGPL-3.0**. Phần mềm Ultralytics và trọng số model (weights) **không được đóng gói kèm trong repository này** và **không được phép đóng gói làm một phần của bản phân phối mã nguồn theo giấy phép MIT** của repository.
- **Dữ liệu `BDD100K` và `KITTI`:** Vẫn tuân theo giấy phép gốc và điều khoản sử dụng của tác giả từng tập dữ liệu. Các tập dữ liệu này **không được phân phối trong repository** và **không được tái phân phối như một phần của repository**.

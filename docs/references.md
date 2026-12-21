# Tài liệu tham khảo và thứ tự đọc

Các liên kết dưới đây là paper, repository tác giả và tài liệu kỹ thuật chính thức. Một số trang dùng JavaScript hoặc chuyển hướng, cần mở bằng trình duyệt. Nội dung thiết kế M49 là đề xuất triển khai của nhóm; mỗi nguồn chỉ hỗ trợ đúng phần được ghi bên cạnh.

1. **BDD100K (CVPR 2020 paper):** Nguồn dữ liệu giao thông đô thị, điều kiện thời tiết/thời gian và tác vụ detection. https://arxiv.org/abs/1805.04687
2. **BDD100K toolkit chính thức:** Cấu trúc nhãn, taxonomy và điều khoản sử dụng mã toolkit vs dataset. https://github.com/bdd100k/bdd100k
3. **KITTI 2D Object Detection benchmark:** Cấu trúc nhãn 15 trường, định nghĩa lớp (`Car`, `Van`, `Truck`, `Pedestrian`, `Cyclist`, `DontCare`) và điều khoản dữ liệu. https://www.cvlibs.net/datasets/kitti/eval_object.php?obj_benchmark=2d
4. **COCO detection evaluation:** Định nghĩa AP, ngưỡng IoU và tổng hợp mAP. https://cocodataset.org/#detection-eval
5. **COCOeval implementation (`pycocotools`):** Đối chiếu sắp xếp score, matching, `maxDets=100` và tính AP. https://github.com/cocodataset/cocoapi/blob/master/PythonAPI/pycocotools/cocoeval.py
6. **CVAT COCO format:** Cấu trúc ZIP/JSON import và export detection (`instances_default.json`). https://docs.cvat.ai/docs/dataset_management/formats/format-coco/
7. **CVAT Community installation:** Cài đặt CVAT qua Docker Compose. https://docs.cvat.ai/docs/administration/community/basics/installation/
8. **CVAT Automatic Annotation / Nuclio Serverless:** Triển khai hàm Nuclio (`nuctl deploy`) tích hợp detector tự động cho CVAT. https://docs.cvat.ai/docs/administration/advanced/installation_automatic_annotation/
9. **Ultralytics Predict:** Tham số `conf`, `iou`, `imgsz`, `device` và cấu trúc đầu ra bbox/confidence. https://docs.ultralytics.com/modes/predict/
10. **Ultralytics Results API:** Tọa độ `xyxy` theo pixel ảnh gốc và các thuộc tính stage tốc độ. https://docs.ultralytics.com/reference/engine/results/
11. **Google Colab FAQ:** Cách dùng tài nguyên GPU, thời hạn phiên và tính khả dụng. https://research.google.com/colaboratory/faq.html
12. **Kaggle Notebooks documentation:** Input dataset riêng tư, environment và GPU accelerator. https://www.kaggle.com/docs/notebooks
13. **SciPy `linear_sum_assignment`:** Tối ưu ghép cặp 1–1 trong matching F1 và correction hai pha. https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html
14. **FastAPI Testing:** Cách chạy kiểm thử API với `TestClient`. https://fastapi.tiangolo.com/tutorial/testing/

**Đọc theo vai trò:**
- **AI / CV & Downstream:** mục 1, 2, 3, 8, 9, 10, 11, 12.
- **Evaluation:** mục 4, 5, 13.
- **Data / CVAT:** mục 1, 2, 3, 6, 7, 8.
- **Backend / Frontend:** mục 14, schema `result.json`, API `/docs` và [`docs/protocol.md`](protocol.md).

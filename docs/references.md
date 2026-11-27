# Tài liệu tham khảo và thứ tự đọc

Các liên kết dưới đây là paper, repository tác giả và tài liệu chính thức. Đã tra cứu ngày 27/11/2026. Một số trang dùng JavaScript hoặc chuyển hướng, cần mở trình duyệt khi đọc. Nội dung thiết kế M49 là đề xuất của nhóm, từng nguồn chỉ hỗ trợ phần được ghi bên cạnh.

1. BDD100K, paper CVPR 2020. Đọc để hiểu nguồn dữ liệu, điều kiện ảnh và tác vụ detection. https://arxiv.org/abs/1805.04687
2. BDD100K toolkit của nhóm tác giả. Đọc cấu trúc nhãn, taxonomy, các đường dẫn dataset và giấy phép liên quan. Kiểm tra điều khoản dữ liệu tại nơi tải, vì giấy phép mã toolkit và dữ liệu là hai đối tượng riêng. https://github.com/bdd100k/bdd100k
3. COCO detection evaluation. Đọc định nghĩa AP, IoU thresholds và các mức tổng hợp. https://cocodataset.org/#detection-eval
4. COCOeval implementation chính thức. Dùng đối chiếu score sorting, matching, maxDets và AP. https://github.com/cocodataset/cocoapi/blob/master/PythonAPI/pycocotools/cocoeval.py
5. CVAT COCO format. Đọc cấu trúc ZIP/JSON import và export detection. https://docs.cvat.ai/docs/dataset_management/formats/format-coco/
6. CVAT Community installation. Dùng để cài CVAT qua Docker Compose trên máy CPU. https://docs.cvat.ai/docs/administration/community/basics/installation/
7. Ultralytics Predict. Đọc tham số conf, iou, imgsz, device và đầu ra bbox/confidence. https://docs.ultralytics.com/modes/predict/
8. Ultralytics Results API. Đối chiếu tọa độ xyxy theo pixel ảnh gốc và các trường dữ liệu. https://docs.ultralytics.com/reference/engine/results/
9. Google Colab FAQ. Đọc cách dùng tài nguyên, thời hạn phiên và tính khả dụng của GPU. https://research.google.com/colaboratory/faq.html
10. Kaggle Notebooks documentation. Đọc thêm input, environment và accelerator. https://www.kaggle.com/docs/notebooks
11. SciPy linear_sum_assignment. Đối chiếu tối ưu ghép 1–1 trong matching F1/correction của dự án. https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html
12. FastAPI testing. Đọc cách chạy kiểm thử API với TestClient. https://fastapi.tiangolo.com/tutorial/testing/

Đọc theo vai trò. AI/CV tập trung 1,2,7,8,9,10. Evaluation tập trung 3,4,11. Backend đọc 12 và source dự án. Data/CVAT đọc 1,2,5,6. Frontend đọc schema result.json, API /docs và protocol của dự án.

"""Đọc, ghi, băm và kiểm tra COCO theo hợp đồng năm lớp của benchmark."""
import hashlib
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath

# Taxonomy cố định: ID 1..5 phải nhất quán giữa reference, CVAT và cả ba workflow.
CLASSES = ["car", "heavy_vehicle", "pedestrian", "two_wheeler", "traffic_light"]
STRATA = ["day_clear", "night_clear", "adverse_weather", "dense_occluded"]
BDD_TO_UNIFIED = {"car": "car", "truck": "heavy_vehicle", "bus": "heavy_vehicle", "train": "heavy_vehicle", "pedestrian": "pedestrian", "person": "pedestrian", "rider": "two_wheeler", "bicycle": "two_wheeler", "motorcycle": "two_wheeler", "motor": "two_wheeler", "traffic light": "traffic_light", "traffic_light": "traffic_light"}
COCO_TO_UNIFIED = {"car": "car", "truck": "heavy_vehicle", "bus": "heavy_vehicle", "train": "heavy_vehicle", "person": "pedestrian", "bicycle": "two_wheeler", "motorcycle": "two_wheeler", "traffic light": "traffic_light"}
WORKFLOWS = ["manual", "ai_prelabel", "ai_assisted"]


def classify_stratum(attributes, annotations):
    attributes = attributes or {}
    if attributes.get("stratum") in STRATA:
        return attributes["stratum"]
    occluded_count = sum(1 for a in annotations if bool((a.get("attributes") or {}).get("occluded")))
    if len(annotations) >= 15 and occluded_count >= 6:
        return "dense_occluded"
    if str(attributes.get("weather") or "").lower() in {"rainy", "snowy", "foggy"}:
        return "adverse_weather"
    if str(attributes.get("timeofday") or "").lower() == "night":
        return "night_clear"
    return "day_clear"


# Đọc JSON UTF-8 để giữ nguyên dấu tiếng Việt.
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# Ghi JSON có dấu, từ chối NaN để dữ liệu có thể trao đổi và kiểm chứng.
def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


# Băm SHA-256 JSON sắp khóa để thứ tự khóa không làm đổi danh tính nội dung.
def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


# Băm SHA-256 theo khối, không nạp toàn bộ tệp lớn vào RAM.
def file_hash(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


# Kiểm tra chặt taxonomy, ảnh, ID, hình học và score; không tự sửa dữ liệu lỗi.
def validate(data, reference=None, require_scores=False):
    """Reject silent image loss, invalid geometry, taxonomy drift and duplicate IDs."""
    if not isinstance(data, dict) or any(
        not isinstance(data.get(key), list) or any(not isinstance(row, dict) for row in data[key])
        for key in ("categories", "images", "annotations")
    ):
        raise ValueError("COCO requires images, categories and annotations arrays of objects")
    if any(type(c.get("id")) is not int or not isinstance(c.get("name"), str) for c in data["categories"]):
        raise ValueError("Category IDs must be integers and names must be strings")
    categories = {c["id"]: c["name"] for c in data["categories"]}
    if len(categories) != len(data["categories"]) or categories != dict(enumerate(CLASSES, 1)):
        raise ValueError("Categories must use IDs 1..5 for car, heavy_vehicle, pedestrian, two_wheeler, traffic_light")
    for image in data["images"]:
        if type(image.get("id")) is not int or image["id"] < 0:
            raise ValueError("Image ID must be a nonnegative integer")
        filename = image.get("file_name")
        if not isinstance(filename, str) or not filename.strip() or "\x00" in filename:
            raise ValueError("file_name must be a nonempty relative path")
        # Check both path syntaxes regardless of the host OS (Windows development/Linux CI).
        paths = (PurePosixPath(filename), PureWindowsPath(filename))
        if any(path.anchor or ".." in path.parts or not path.name for path in paths):
            raise ValueError("file_name must be a relative path without traversal")
        for key in ("width", "height"):
            value = image.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError("Invalid image dimensions")
        if "attributes" in image and not isinstance(image["attributes"], dict):
            raise ValueError("Image attributes must be an object")
    images = {im["id"]: im for im in data["images"]}
    names = {im["file_name"] for im in data["images"]}
    if not images or len(images) != len(data["images"]) or len(names) != len(images):
        raise ValueError("Empty dataset, duplicate image ID or duplicate file_name")
    ids = set()
    for annotation in data["annotations"]:
        ann_id = annotation.get("id")
        # L1: pycocotools dùng 0 làm dấu không ghép; ID phải nguyên >=1, kể cả bool cũng bị loại.
        if isinstance(ann_id, bool) or not isinstance(ann_id, int) or ann_id <= 0:
            raise ValueError("Annotation ID must be a positive integer")
        if annotation["id"] in ids:
            raise ValueError("Duplicate annotation ID")
        ids.add(annotation["id"])
        if (type(annotation.get("image_id")) is not int or type(annotation.get("category_id")) is not int
                or annotation["image_id"] not in images or annotation["category_id"] not in categories):
            raise ValueError("Unknown image or category")
        if not isinstance(annotation.get("bbox"), (list, tuple)) or len(annotation["bbox"]) != 4:
            raise ValueError("bbox must contain four numeric coordinates")
        x, y, width, height = annotation["bbox"]
        image = images[annotation["image_id"]]
        if not all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) for v in (x, y, width, height)):
            raise ValueError("Non-finite coordinates")
        # Chỉ dung sai <=1e-3 px ở mép phải/dưới; x/y âm và bbox suy biến vẫn bị từ chối.
        if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > image["width"] + 1e-3 or y + height > image["height"] + 1e-3:
            raise ValueError("Invalid or out-of-bounds bbox")
        # Crowd/ignore làm khác quy tắc chấm điểm MVP nên phải loại hoặc audit từ nguồn.
        if annotation.get("iscrowd", 0) or annotation.get("ignore", 0):
            raise ValueError("MVP requires audited reference without crowd/ignore regions")
        if require_scores and "score" not in annotation:
            raise ValueError("AI annotations require confidence scores")
        if "score" in annotation and (isinstance(annotation["score"], bool) or not isinstance(annotation["score"], (int, float)) or not math.isfinite(annotation["score"]) or not 0 <= annotation["score"] <= 1):
            raise ValueError("Invalid confidence score")
    if reference is not None:
        expected = {im["id"]: (im["file_name"], im["width"], im["height"]) for im in reference["images"]}
        actual = {im["id"]: (im["file_name"], im["width"], im["height"]) for im in images.values()}
        if actual != expected:
            raise ValueError("Every workflow must explicitly contain exactly the reference images")
    return data


# Ánh xạ ID CVAT bằng tên ảnh/lớp chính xác; yêu cầu đủ cả ảnh không có bbox.
def import_coco(reference, exports):
    """Normalize CVAT-assigned category/image IDs using exact filenames and class names."""
    images = {im["file_name"]: im for im in reference["images"]}
    seen = set()
    annotations = []
    for data in exports:
        mapping = {}
        for image in data["images"]:
            name = image["file_name"]
            if name not in images or name in seen:
                raise ValueError(f"Unexpected or duplicate export image {name}")
            if (image["width"], image["height"]) != (images[name]["width"], images[name]["height"]):
                raise ValueError("Image dimensions changed")
            seen.add(name)
            mapping[image["id"]] = images[name]["id"]
        categories = {c["id"]: CLASSES.index(c["name"]) + 1 for c in data["categories"]}
        for annotation in data["annotations"]:
            normalized = dict(annotation, id=len(annotations) + 1, image_id=mapping[annotation["image_id"]], category_id=categories[annotation["category_id"]])
            annotations.append(normalized)
    if seen != set(images):
        raise ValueError(f"Missing {len(set(images) - seen)} completed images")
    return validate(dict(images=reference["images"], categories=reference["categories"], annotations=annotations), reference)

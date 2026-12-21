"""Nuclio handler mapping COCO detector classes to the BDD5 taxonomy."""
import base64
import hashlib
import json
import os

COCO_TO_BDD5 = {
    "car": "car", "truck": "heavy_vehicle", "bus": "heavy_vehicle",
    "train": "heavy_vehicle", "person": "pedestrian", "bicycle": "two_wheeler",
    "motorcycle": "two_wheeler", "traffic light": "traffic_light",
}


def init_context(context):
    os.environ["OMP_NUM_THREADS"] = os.getenv("OMP_NUM_THREADS", "4")
    try:
        import torch
        torch.set_num_threads(int(os.getenv("TORCH_THREADS", "4")))
    except ImportError:
        pass
    weights = os.getenv("YOLO_WEIGHTS", "/opt/models/yolo11n.pt")
    expected = os.environ["YOLO_WEIGHTS_SHA256"].strip().lower()
    checksum = hashlib.sha256()
    with open(weights, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    if checksum.hexdigest() != expected:
        raise ValueError("YOLO checkpoint SHA-256 mismatch")
    from ultralytics import YOLO
    context.user_data.model = YOLO(weights)
    context.user_data.device = os.getenv("YOLO_DEVICE", "cpu")


def _body(event):
    value = event.get("body", event) if isinstance(event, dict) else getattr(event, "body", event)
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    return json.loads(value) if isinstance(value, str) else value


def handler(context, event):
    from io import BytesIO
    from PIL import Image
    body = _body(event)
    raw = base64.b64decode(body["image"])
    image = Image.open(BytesIO(raw)).convert("RGB")
    threshold = float(body.get("threshold", 0.22))
    device = getattr(context.user_data, "device", os.getenv("YOLO_DEVICE", "cpu"))
    results = context.user_data.model.predict(source=image, conf=threshold, device=device, verbose=False)
    detections = []
    for result in results:
        names = result.names
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        for box in boxes:
            cls = int(box.cls.item() if hasattr(box.cls, "item") else box.cls)
            name = names[cls] if isinstance(names, (dict, list, tuple)) else str(cls)
            label = COCO_TO_BDD5.get(name)
            if label is None:
                continue
            conf = float(box.conf.item() if hasattr(box.conf, "item") else box.conf)
            coords = box.xyxy[0].tolist() if hasattr(box.xyxy[0], "tolist") else list(box.xyxy[0])
            detections.append({"confidence": str(round(conf, 4)), "label": label,
                               "points": [float(v) for v in coords], "type": "rectangle"})
    payload = json.dumps(detections, ensure_ascii=False)
    if hasattr(context, "Response"):
        return context.Response(body=payload, headers={}, content_type="application/json", status_code=200)
    return payload

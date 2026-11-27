import csv
import importlib.metadata
import json
import math
import platform
import random
import shutil
import tempfile
import time
from pathlib import Path

from PIL import Image

from .data import CLASSES, WORKFLOWS, digest, file_hash, read_json, validate, write_json
from .evaluation import coco_ap, correction, paired_bootstrap, quality


def prepare(labels_path, image_root, output, pilot_count=12, final_count=48, seed=17):
    """Convert original BDD detection JSON. Sample round-robin across time-of-day."""
    records = read_json(labels_path)
    rng = random.Random(seed)
    groups = {}
    for record in records:
        if not (Path(image_root) / record["name"]).is_file():
            continue
        groups.setdefault(record.get("attributes", {}).get("timeofday", "unspecified"), []).append(record)
    for group in groups.values():
        rng.shuffle(group)
    selected = []
    while len(selected) < pilot_count + final_count and any(groups.values()):
        for name in sorted(groups):
            if groups[name] and len(selected) < pilot_count + final_count:
                selected.append(groups[name].pop())
    if len(selected) != pilot_count + final_count:
        raise ValueError("Not enough readable images for requested splits")
    for split, records in [("pilot", selected[:pilot_count]), ("final", selected[pilot_count:])]:
        data = dict(info=dict(dataset="BDD100K", split=split, seed=seed, status="reference_requires_audit", category_aliases={"person":"pedestrian"}),
                    images=[], annotations=[], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)])
        for index, record in enumerate(records, 1):
            path = Path(image_root) / record["name"]
            with Image.open(path) as image:
                width, height = image.size
            data["images"].append(dict(id=index, file_name=record["name"], width=width, height=height,
                                       sha256=file_hash(path), attributes=record.get("attributes", {})))
            for label in record.get("labels", []):
                category = {"person":"pedestrian"}.get(label["category"],label["category"])
                if category not in CLASSES or "box2d" not in label:
                    continue
                box = label["box2d"]
                x1, y1, x2, y2 = box["x1"], box["y1"], box["x2"], box["y2"]
                data["annotations"].append(dict(id=len(data["annotations"])+1, image_id=index,
                    category_id=CLASSES.index(category)+1, bbox=[x1,y1,x2-x1,y2-y1],
                    area=(x2-x1)*(y2-y1), iscrowd=0, attributes=label.get("attributes", {})))
        validate(data)
        write_json(Path(output) / f"{split}.reference.json", data)


def assignments(reference, output, seed=17):
    """Complete ordered-pair blocks, ensuring each image is seen once per person."""
    images = reference["images"][:]
    if len(images) % 12:
        raise ValueError("Use a multiple of 12 images for balanced four-person assignments")
    rng = random.Random(seed)
    rng.shuffle(images)
    pairs = [(a,b) for a in range(1,5) for b in range(1,5) if a != b]
    rows = []
    for index, image in enumerate(images):
        manual, assisted = pairs[index % 12]
        rows.append(dict(image_id=image["id"], file_name=image["file_name"], manual=f"A{manual}", ai_assisted=f"A{assisted}"))
    write_json(output, dict(seed=seed, assignments=rows, block_order={f"A{i}": (["manual","ai_assisted"] if i % 2 else ["ai_assisted","manual"]) for i in range(1,5)}))


def infer(reference, image_root, weights, output, conf=0.05, nms_iou=0.7, imgsz=640, device="cpu", seed=17):
    import torch
    from ultralytics import YOLO

    if not Path(weights).is_file():
        raise ValueError("Download weights first so the exact checkpoint can be hashed")
    model = YOLO(weights)
    mapping = {"car":1, "truck":2, "bus":3, "person":4}
    model_classes = [i for i, name in model.names.items() if name in mapping]
    kwargs = dict(conf=conf, iou=nms_iou, imgsz=imgsz, device=device, verbose=False,
                  classes=model_classes, max_det=1000, seed=seed, deterministic=True)
    first_path = Path(image_root) / reference["images"][0]["file_name"]
    model.predict(str(first_path), **kwargs)  # warm-up excluded and disclosed
    result = dict(images=reference["images"], categories=reference["categories"], annotations=[])
    timings = []
    for image in reference["images"]:
        path = Path(image_root) / image["file_name"]
        if image.get("sha256") and file_hash(path) != image["sha256"]:
            raise ValueError("Image checksum differs from manifest")
        if torch.cuda.is_available() and device != "cpu":
            torch.cuda.synchronize()
        start = time.perf_counter()
        prediction = model.predict(str(path), **kwargs)[0]
        if torch.cuda.is_available() and device != "cpu":
            torch.cuda.synchronize()
        timings.append(dict(image_id=image["id"], elapsed_seconds=time.perf_counter()-start, stages_ms=prediction.speed))
        for box, score, category in zip(prediction.boxes.xyxy.cpu().tolist(), prediction.boxes.conf.cpu().tolist(), prediction.boxes.cls.cpu().tolist()):
            x1,y1,x2,y2 = box
            result["annotations"].append(dict(id=len(result["annotations"])+1, image_id=image["id"],
                category_id=mapping[model.names[int(category)]], bbox=[x1,y1,x2-x1,y2-y1], score=score, iscrowd=0))
    validate(result, reference, require_scores=True)
    write_json(output, result)
    write_json(str(output)+".metadata.json", dict(model_sha256=file_hash(weights), manifest_sha256=digest(reference["images"]),
        checkpoint=Path(weights).name, config=kwargs, warmup_excluded=True, image_decode_included=True,
        torch_version=torch.__version__, ultralytics_version=importlib.metadata.version("ultralytics"),
        device_name=torch.cuda.get_device_name() if torch.cuda.is_available() and device != "cpu" else platform.processor(),
        predictions_sha256=digest(result), timings=timings, inference_seconds=sum(t["elapsed_seconds"] for t in timings)))


def read_timings(path):
    totals = {name:0.0 for name in WORKFLOWS}
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = row["session_id"]
            if key in seen or row["workflow"] not in ("manual", "ai_assisted"):
                raise ValueError("Duplicate session or invalid human workflow")
            seen.add(key)
            duration = float(row["active_seconds"])
            wall = float(row["wall_seconds"])
            if not 0 <= duration <= wall < float("inf"):
                raise ValueError("Timing requires 0 <= active_seconds <= wall_seconds")
            totals[row["workflow"]] += duration
    if not all(totals[w] > 0 for w in ("manual", "ai_assisted")):
        raise ValueError("Both human workflows require measured timing")
    return totals


def evaluate_run(reference, predictions, output_root, config, timings=None, inference_metadata=None):
    validate(reference)
    if not config.get("tie_seeds", [17,23,31]) or config.get("bootstrap_samples",1000) < 1:
        raise ValueError("At least one tie seed and one bootstrap sample are required")
    for key in ["human_hourly_rate", "machine_hourly_rate", "geometry_pixels"]:
        value = config.get(key)
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError(f"Invalid {key}")
    if not 0 < config.get("correction_match_iou",0.5) <= 1:
        raise ValueError("correction_match_iou must be in (0,1]")
    if config.get("data_kind") not in ("synthetic_fixture", "real"):
        raise ValueError("Declare data_kind as real or synthetic_fixture")
    if config["data_kind"] == "real" and not config.get("reference_audit_confirmed"):
        raise ValueError("Audit reference labels before evaluating real benchmark")
    if set(predictions) != set(WORKFLOWS):
        raise ValueError("Exactly three workflows required")
    for name, prediction in predictions.items():
        validate(prediction, reference, require_scores=name == "ai_prelabel")
    if inference_metadata and inference_metadata["manifest_sha256"] != digest(reference["images"]):
        raise ValueError("Inference metadata manifest mismatch")
    if inference_metadata and inference_metadata.get("predictions_sha256") != digest(predictions["ai_prelabel"]):
        raise ValueError("Inference metadata does not match the prelabel snapshot")
    if inference_metadata and not 0 <= inference_metadata["inference_seconds"] < float("inf"):
        raise ValueError("Invalid inference duration")
    source_hash = digest({path.name:file_hash(path) for path in Path(__file__).parent.glob("*.py")})
    environment = {name:importlib.metadata.version(name) for name in ["numpy","scipy","pycocotools"]}
    identity = dict(reference=digest(reference), predictions={k:digest(v) for k,v in predictions.items()},
                    config=config, timings=timings, inference_metadata=inference_metadata, engine_version="0.1.0",
                    evaluator_source_sha256=source_hash, environment=environment)
    run_id = digest(identity)
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    destination = root / run_id
    if destination.exists():
        return destination
    metrics = {}
    for name, prediction in predictions.items():
        values = quality(reference, prediction)
        aps = [coco_ap(reference, prediction, human=name != "ai_prelabel", seed=s) for s in config.get("tie_seeds", [17,23,31])]
        values["coco_ap"] = aps[0]
        available = [ap["map_50_95"] for ap in aps if ap["map_50_95"] is not None]
        values["map_tie_sensitivity"] = dict(min=min(available) if available else None, max=max(available) if available else None, seeds=config.get("tie_seeds", [17,23,31]))
        human_seconds = timings[name] if timings else (0.0 if name == "ai_prelabel" else None)
        machine_seconds = inference_metadata["inference_seconds"] if inference_metadata and name != "manual" else (0.0 if name == "manual" else None)
        hourly_human = config.get("human_hourly_rate")
        hourly_machine = config.get("machine_hourly_rate")
        cost = None
        if all(v is not None for v in [human_seconds, machine_seconds, hourly_human, hourly_machine]):
            cost = (human_seconds*hourly_human + machine_seconds*hourly_machine)/3600
        values["resources"] = dict(human_active_seconds=human_seconds, inference_seconds=machine_seconds,
            sequential_seconds=human_seconds+machine_seconds if human_seconds is not None and machine_seconds is not None else None,
            cost=cost, currency=config.get("currency"), cost_basis="configured rates; independent workflow accounting")
        metrics[name] = values
    result = dict(run_id=run_id, data_kind=config["data_kind"], provenance=identity, metrics=metrics,
        correction=correction(predictions["ai_prelabel"], predictions["ai_assisted"], config.get("correction_match_iou",0.5),config.get("geometry_pixels",1.0)),
        paired_bootstrap=paired_bootstrap(reference, metrics["manual"]["per_image"], metrics["ai_assisted"]["per_image"], samples=config.get("bootstrap_samples",1000)),
        limitations=["Human constant-score AP depends on tied-score ordering", "COCO AP caps detections at 100 per image/category; F1 uses all submitted boxes", "Correction counts infer net edits from snapshots", "Timing CSV is self-reported and requires session audit", "Local portal exposes reference overlays after submission lock"])
    temporary = Path(tempfile.mkdtemp(prefix=".pending-",dir=root))
    try:
        write_json(temporary / "result.json", result)
        write_json(temporary / "reference.json", reference)
        for name, prediction in predictions.items():
            write_json(temporary / f"{name}.json", prediction)
        try:
            temporary.rename(destination)
        except OSError:
            if not (destination / "result.json").is_file():
                raise
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return destination

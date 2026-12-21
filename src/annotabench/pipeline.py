"""Chuẩn bị dữ liệu, phân công, suy luận và lưu kết quả đánh giá có provenance."""
import csv
from copy import deepcopy
import importlib.metadata
import math
import platform
import random
import shutil
import tempfile
import time
from pathlib import Path

from PIL import Image

from .data import BDD_TO_UNIFIED, CLASSES, COCO_TO_UNIFIED, STRATA, WORKFLOWS, classify_stratum, digest, file_hash, read_json, validate, write_json
from .evaluation import anchoring_bias, coco_ap, correction, inter_annotator_agreement, paired_bootstrap, quality


# Chuyển BDD100K, lấy mẫu luân phiên timeofday có seed; tham chiếu vẫn cần người audit.
def prepare(labels_path, image_root, output, pilot_count=12, final_count=48, seed=17):
    """Convert original BDD detection JSON. Sample round-robin across time-of-day."""
    records = read_json(labels_path)
    rng = random.Random(seed)
    groups = {}
    prepared = {}
    for record in records:
        if not (Path(image_root) / record["name"]).is_file():
            continue
        attrs = record.get("attributes", {}) or {}
        valid = []
        for label in record.get("labels", []):
            if bool((label.get("attributes") or {}).get("crowd")) or bool(label.get("iscrowd", 0)):
                continue
            category = BDD_TO_UNIFIED.get(str(label.get("category", "")).lower().strip())
            if category in CLASSES and "box2d" in label:
                valid.append(label)
        stratum = classify_stratum(attrs, valid)
        prepared[id(record)] = (valid, stratum)
        groups.setdefault(stratum, []).append(record)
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
        skipped_crowd = 0
        data = dict(info=dict(dataset="BDD100K", split=split, seed=seed, status="reference_requires_audit", category_aliases=dict(BDD_TO_UNIFIED), strata=list(STRATA)),
                    images=[], annotations=[], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)])
        for index, record in enumerate(records, 1):
            path = Path(image_root) / record["name"]
            valid_labels, stratum = prepared[id(record)]
            with Image.open(path) as image:
                width, height = image.size
            data["images"].append(dict(id=index, file_name=record["name"], width=width, height=height,
                                       sha256=file_hash(path), attributes=dict(record.get("attributes", {}) or {}, stratum=stratum, occlusion_ratio=(sum(bool((x.get("attributes") or {}).get("occluded")) for x in valid_labels)/len(valid_labels) if valid_labels else 0.0))))
            for label in record.get("labels", []):
                # L8: loại crowd trước khi tạo annotation, không xóa cờ rồi coi như hộp thường.
                if bool(label.get("attributes", {}).get("crowd")) or bool(label.get("iscrowd", 0)):
                    skipped_crowd += 1
                    continue
                category = BDD_TO_UNIFIED.get(str(label.get("category", "")).lower().strip())
                if category not in CLASSES or "box2d" not in label:
                    continue
                box = label["box2d"]
                x1, y1, x2, y2 = box["x1"], box["y1"], box["x2"], box["y2"]
                data["annotations"].append(dict(id=len(data["annotations"])+1, image_id=index,
                    category_id=CLASSES.index(category)+1, bbox=[x1,y1,x2-x1,y2-y1],
                    area=(x2-x1)*(y2-y1), iscrowd=0, attributes=label.get("attributes", {})))
        data["info"]["conversion_stats"] = dict(skipped_crowd_boxes=skipped_crowd)
        validate(data)
        write_json(Path(output) / f"{split}.reference.json", data)


# Chuyển KITTI 2D: van_policy quyết định ánh xạ Van; loại Tram, Person_sitting và Misc.
def prepare_kitti(labels_dir, image_root, output, pilot_count=12, final_count=48,
                  seed=17, van_policy="exclude", skip_dontcare_images=False):
    """Convert KITTI 2D labels to audited-later, five-category reference splits.

    Label counters describe each exported split; skipped_dontcare_images counts
    exclusions from the entire readable source pool before seeded sampling.
    """
    if van_policy not in ("exclude", "car", "heavy_vehicle"):
        raise ValueError("van_policy must be exclude, car, or heavy_vehicle")
    if pilot_count < 0 or final_count < 0 or pilot_count + final_count <= 0:
        raise ValueError("Split counts must be nonnegative and have a positive total")
    aliases = {"Car": "car", "Truck": "heavy_vehicle", "Pedestrian": "pedestrian", "Cyclist": "two_wheeler"}
    if van_policy != "exclude":
        aliases["Van"] = van_policy
    image_root = Path(image_root)
    image_paths = {}
    for path in sorted(image_root.iterdir()):
        if path.is_file() and path.suffix.lower() in (".png", ".jpg", ".jpeg"):
            image_paths.setdefault(path.stem, []).append(path)
    candidates = []
    skipped_dontcare_images = 0
    for label_path in sorted(Path(labels_dir).glob("*.txt")):
        stem = label_path.stem
        matches = image_paths.get(stem, [])
        if len(matches) > 1:
            raise ValueError(f"Ambiguous image files for stem: {stem}")
        if not matches:
            continue
        path = matches[0]
        try:
            with Image.open(path) as image:
                width, height = image.size
                image.load()
        except OSError:
            continue
        boxes, excluded = [], {}
        dontcare_count = clipped_boxes = 0
        for line_number, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), 1):
            parts = line.split()
            if not parts:
                continue
            try:
                if len(parts) < 15:
                    raise ValueError("Expected at least 15 fields")
                raw_type = parts[0]
                truncated, occluded = float(parts[1]), int(parts[2])
                numbers = [float(value) for value in parts[1:]]
                if not all(math.isfinite(value) for value in numbers):
                    raise ValueError("Non-finite KITTI value")
                x1, y1, x2, y2 = numbers[3:7]
                if x2 <= x1 or y2 <= y1:
                    raise ValueError("Degenerate KITTI bbox")
                cx1, cx2 = (min(max(x, 0.0), float(width)) for x in (x1, x2))
                cy1, cy2 = (min(max(y, 0.0), float(height)) for y in (y1, y2))
                cw, ch = cx2 - cx1, cy2 - cy1
                if cw <= 0 or ch <= 0:
                    raise ValueError("KITTI bbox lies entirely outside image")
            except ValueError as error:
                raise ValueError(f"Invalid KITTI label {label_path.name}:{line_number}: {error}") from error
            if raw_type == "DontCare":
                # Chỉ thống kê vùng DontCare, không mã hóa ignore; dự đoán tại đây có thể thành FP.
                dontcare_count += 1
                continue
            category = aliases.get(raw_type)
            if category is None:
                excluded[raw_type] = excluded.get(raw_type, 0) + 1
                continue
            was_clipped = (cx1, cy1, cx2, cy2) != (x1, y1, x2, y2)
            clipped_boxes += int(was_clipped)
            boxes.append(dict(category_id=CLASSES.index(category) + 1,
                bbox=[cx1, cy1, cw, ch], area=cw * ch, iscrowd=0,
                attributes=dict(kitti_type=raw_type, truncated=truncated,
                                occluded=occluded, clipped=was_clipped)))
        # Tùy chọn loại cả ảnh DontCare trước lấy mẫu; bộ đếm ảnh bỏ qua thuộc toàn nguồn đọc được.
        if skip_dontcare_images and dontcare_count:
            skipped_dontcare_images += 1
            continue
        candidates.append(dict(path=path, stem=stem, width=width, height=height,
            boxes=boxes, dontcare_count=dontcare_count, clipped_boxes=clipped_boxes,
            excluded_labels=excluded))
    if len(candidates) < pilot_count + final_count:
        raise ValueError("Not enough readable KITTI images for requested splits")
    random.Random(seed).shuffle(candidates)
    outputs = {}
    for split, records in (("pilot", candidates[:pilot_count]),
                           ("final", candidates[pilot_count:pilot_count + final_count])):
        if not records:
            continue
        stats = dict(dontcare_boxes=0, clipped_boxes=0, excluded_labels={},
                     skipped_dontcare_images=skipped_dontcare_images)
        data = dict(info=dict(dataset="KITTI", split=split, seed=seed,
            status="reference_requires_audit", category_aliases=dict(aliases),
            van_policy=van_policy, skip_dontcare_images=skip_dontcare_images,
            unsupported_classes=["traffic_light"], conversion_stats=stats,
            conversion_stats_scope="Label counts cover this split; skipped_dontcare_images covers the source pool",
            limitations=["KITTI has no native traffic_light class; Tram, Person_sitting and Misc are excluded",
                         "DontCare regions are counted only, never encoded as iscrowd or ignore; predictions there may count as false positives unless these images are skipped"]),
            images=[], annotations=[], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)])
        for index, record in enumerate(records, 1):
            data["images"].append(dict(id=index,
                file_name=record["path"].relative_to(image_root).as_posix(),
                width=record["width"], height=record["height"], sha256=file_hash(record["path"]),
                attributes=dict(kitti_stem=record["stem"], dontcare_count=record["dontcare_count"])))
            stats["dontcare_boxes"] += record["dontcare_count"]
            stats["clipped_boxes"] += record["clipped_boxes"]
            for raw_type, count in record["excluded_labels"].items():
                stats["excluded_labels"][raw_type] = stats["excluded_labels"].get(raw_type, 0) + count
            for box in record["boxes"]:
                data["annotations"].append(dict(box, id=len(data["annotations"]) + 1, image_id=index))
        validate(data)
        destination = Path(output) / f"{split}.reference.json"
        write_json(destination, data)
        outputs[split] = destination
    return outputs


# Chia đều qua 12 cặp có thứ tự; hai người khác nhau làm manual và assisted cho mỗi ảnh.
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
    # block_order đối trọng: A1/A3 manual trước, A2/A4 assisted trước để giảm ảnh hưởng thứ tự.
    write_json(output, dict(seed=seed, assignments=rows, block_order={f"A{i}": (["manual","ai_assisted"] if i % 2 else ["ai_assisted","manual"]) for i in range(1,5)}))


# Suy luận YOLO theo ảnh; lưu hash checkpoint/manifest và timing, loại warm-up khỏi timed pass.
def infer(reference, image_root, weights, output, conf=0.05, nms_iou=0.7, imgsz=640, device="cpu", seed=17):
    import torch
    from ultralytics import YOLO

    if not Path(weights).is_file():
        raise ValueError("Download weights first so the exact checkpoint can be hashed")
    model = YOLO(weights)
    mapping = {k: CLASSES.index(v) + 1 for k, v in COCO_TO_UNIFIED.items()}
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


# Trả tổng active time từ bảng phiên đã được timing_breakdown kiểm tra.
def read_timings(path):
    return timing_breakdown(path)["totals"]


# Tổng hợp active/wall time theo workflow, người và block; từ chối phiên trùng/thời lượng sai.
def _add_wall(previous, seconds):
    return None if previous is None or seconds is None else previous + seconds


def timing_breakdown(path):
    """Aggregate validated human timing sessions with optional participant/block IDs."""
    totals = {name:0.0 for name in WORKFLOWS}
    wall_totals = {name:0.0 for name in WORKFLOWS}
    by_annotator, by_block = {}, {}
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = row["session_id"]
            if key in seen or row["workflow"] not in ("manual", "ai_assisted"):
                raise ValueError("Duplicate session or invalid human workflow")
            seen.add(key)
            duration = float(row["active_seconds"])
            # Legacy imports only recorded active time. Do not invent elapsed time.
            unknown = row.get("wall_source") == "unavailable" and row["wall_seconds"] == ""
            wall = None if unknown else float(row["wall_seconds"])
            if not 0 <= duration < float("inf") or (wall is not None and not duration <= wall < float("inf")):
                raise ValueError("Timing requires 0 <= active_seconds <= wall_seconds")
            workflow = row["workflow"]
            totals[workflow] += duration
            wall_totals[workflow] = _add_wall(wall_totals[workflow], wall)
            annotator, block = (row.get("annotator") or "").strip(), (row.get("block") or "").strip()
            if annotator:
                item = by_annotator.setdefault(annotator, {}).setdefault(workflow,
                    dict(active_seconds=0.0, wall_seconds=0.0, sessions=0, blocks=[]))
                item["active_seconds"] += duration
                item["wall_seconds"] = _add_wall(item["wall_seconds"], wall)
                item["sessions"] += 1
                if block and block not in item["blocks"]:
                    item["blocks"].append(block)
                    item["blocks"].sort()
            if block:
                item = by_block.setdefault(block, dict(annotator=annotator, workflow=workflow,
                    active_seconds=0.0, wall_seconds=0.0, sessions=0))
                if (item["annotator"], item["workflow"]) != (annotator, workflow):
                    raise ValueError("Timing block has conflicting annotator or workflow")
                item["active_seconds"] += duration
                item["wall_seconds"] = _add_wall(item["wall_seconds"], wall)
                item["sessions"] += 1
    if not all(totals[w] > 0 for w in ("manual", "ai_assisted")):
        raise ValueError("Both human workflows require measured timing")
    return dict(totals=totals, wall_totals=wall_totals, session_count=len(seen),
                by_annotator=dict(sorted(by_annotator.items())), by_block=dict(sorted(by_block.items())))


# Tạo bản sao seed tại cvat_seed_conf; giữ bộ confidence thấp cho AP trong chế độ hai ngưỡng.
def filter_predictions(prediction, reference, min_conf):
    """Derive an operating snapshot without changing the full AP input."""
    if (isinstance(min_conf, bool) or not isinstance(min_conf, (int, float))
            or not 0 < min_conf <= 1 or not math.isfinite(min_conf)):
        raise ValueError("min_conf must be a finite number in (0,1]")
    validate(prediction, reference, require_scores=True)
    filtered = deepcopy(prediction)
    filtered["annotations"] = [a for a in filtered["annotations"] if a["score"] >= float(min_conf)]
    for index, annotation in enumerate(filtered["annotations"], 1):
        annotation["id"] = index
    filtered["info"] = dict(filtered.get("info") or {}, filtered_min_conf=float(min_conf))
    validate(filtered, reference, require_scores=True)
    return filtered


# Đánh giá riêng AI có score; không tuyên bố so sánh ba workflow hay công người.
def evaluate_prelabel(reference, prediction, output_path, config, inference_metadata=None, seed_conf=None):
    """Evaluate scored AI output alone; this is not a three-workflow Portal run."""
    validate(reference)
    validate(prediction, reference, require_scores=True)
    seeds = config.get("tie_seeds", [17, 23, 31])
    if not seeds:
        raise ValueError("At least one tie seed is required")
    if config.get("data_kind") not in ("synthetic_fixture", "real"):
        raise ValueError("Declare data_kind as real or synthetic_fixture")
    if config["data_kind"] == "real" and not config.get("reference_audit_confirmed"):
        raise ValueError("Audit reference labels before evaluating real benchmark")
    if inference_metadata is not None:
        if inference_metadata.get("manifest_sha256") != digest(reference["images"]):
            raise ValueError("Inference metadata manifest mismatch")
        if inference_metadata.get("predictions_sha256") != digest(prediction):
            raise ValueError("Inference metadata does not match the prelabel snapshot")
        seconds = inference_metadata.get("inference_seconds")
        if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
                or not 0 <= seconds < float("inf")):
            raise ValueError("Invalid inference duration")
    metrics = quality(reference, prediction)
    aps = [coco_ap(reference, prediction, human=False, seed=seed) for seed in seeds]
    metrics["coco_ap"] = aps[0]
    available = [ap["map_50_95"] for ap in aps if ap["map_50_95"] is not None]
    metrics["map_tie_sensitivity"] = dict(min=min(available) if available else None,
        max=max(available) if available else None, seeds=seeds)
    operating_point = None
    if seed_conf is not None:
        filtered = filter_predictions(prediction, reference, seed_conf)
        operating_point = dict(seed_conf=float(seed_conf), box_count=len(filtered["annotations"]),
                               metrics=quality(reference, filtered))
    info = reference.get("info", {})
    provenance = dict(reference=digest(reference), ai_prelabel=digest(prediction), config=deepcopy(config),
        inference_metadata=deepcopy(inference_metadata),
        evaluator_source_sha256=digest({path.name: file_hash(path) for path in Path(__file__).parent.glob("*.py")}),
        environment={name: importlib.metadata.version(name) for name in ["numpy", "scipy", "pycocotools"]})
    result = dict(mode="ai_prelabel_only", human_work_claimed=False, data_kind=config["data_kind"],
        dataset=info.get("dataset"), unsupported_classes=info.get("unsupported_classes", []),
        metrics=metrics, operating_point=operating_point, provenance=provenance,
        limitations=["AI-only evaluation; no human annotation, correction, timing or workflow comparison is claimed",
                     "Reference audit confirmation is caller-supplied and is not a human audit signature",
                     "COCO AP caps detections at 100 per image/category; F1 uses all submitted boxes",
                     "AP uses the scored input snapshot; operating-point metrics use the optional confidence filter",
                     "Tie sensitivity covers only the configured seeds"] + list(info.get("limitations", [])))
    output = Path(output_path)
    temporary = output.with_suffix(output.suffix + ".tmp")
    try:
        write_json(temporary, result)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return result


# Kiểm tra đủ ba workflow, tính chất lượng/sửa nhãn/chi phí và lưu run theo hash đầu vào.
def evaluate_run(reference, predictions, output_root, config, timings=None, inference_metadata=None, timing_details=None, prelabel_seed=None, calibration_submissions=None):
    if timings is not None and timing_details is not None and timing_details.get("totals") != timings:
        raise ValueError("Timing breakdown totals do not match timings")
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
    if prelabel_seed is not None:
        validate(prelabel_seed, reference, require_scores=True)
    if inference_metadata and inference_metadata["manifest_sha256"] != digest(reference["images"]):
        raise ValueError("Inference metadata manifest mismatch")
    if inference_metadata and inference_metadata.get("predictions_sha256") != digest(predictions["ai_prelabel"]):
        raise ValueError("Inference metadata does not match the prelabel snapshot")
    if inference_metadata and not 0 <= inference_metadata["inference_seconds"] < float("inf"):
        raise ValueError("Invalid inference duration")
    # Hash mã nguồn gồm cả comment/docstring: bổ sung tài liệu cũng làm đổi provenance và run ID mới.
    source_hash = digest({path.name:file_hash(path) for path in Path(__file__).parent.glob("*.py")})
    environment = {name:importlib.metadata.version(name) for name in ["numpy","scipy","pycocotools"]}
    identity = dict(reference=digest(reference), predictions={k:digest(v) for k,v in predictions.items()},
                    config=config, timings=timings, inference_metadata=inference_metadata, timing_details=timing_details, engine_version="0.1.0",
                    evaluator_source_sha256=source_hash, environment=environment)
    if prelabel_seed is not None:
        identity["prelabel_seed"] = digest(prelabel_seed)
    if calibration_submissions is not None:
        identity["calibration_sha256"] = digest(calibration_submissions)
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
        image_count, submitted_boxes = len(reference["images"]), len(prediction["annotations"])
        sequential_seconds = human_seconds+machine_seconds if human_seconds is not None and machine_seconds is not None else None
        values["resources"] = dict(human_active_seconds=human_seconds, inference_seconds=machine_seconds,
            sequential_seconds=sequential_seconds, image_count=image_count, submitted_boxes=submitted_boxes,
            human_seconds_per_image=human_seconds/image_count if human_seconds is not None and image_count else None,
            human_seconds_per_box=human_seconds/submitted_boxes if human_seconds is not None and submitted_boxes > 0 else None,
            throughput_boxes_per_hour=(submitted_boxes/human_seconds)*3600 if human_seconds is not None and human_seconds > 0 else None,
            throughput_images_per_hour=(image_count/human_seconds)*3600 if human_seconds is not None and human_seconds > 0 else None,
            sequential_seconds_per_image=sequential_seconds/image_count if sequential_seconds is not None and image_count else None,
            cost=cost, currency=config.get("currency"), cost_basis="configured rates; independent workflow accounting")
        metrics[name] = values
    result = dict(run_id=run_id, data_kind=config["data_kind"], provenance=identity, metrics=metrics, timing_breakdown=timing_details,
        correction=correction(prelabel_seed if prelabel_seed is not None else predictions["ai_prelabel"], predictions["ai_assisted"], config.get("correction_match_iou",0.5),config.get("geometry_pixels",1.0)),
        paired_bootstrap=paired_bootstrap(reference, metrics["manual"]["per_image"], metrics["ai_assisted"]["per_image"], samples=config.get("bootstrap_samples",1000)),
        anchoring_bias=anchoring_bias(reference, predictions["manual"], predictions["ai_assisted"]),
        inter_annotator_agreement=inter_annotator_agreement(reference, calibration_submissions or {}),
        limitations=["Human constant-score AP depends on tied-score ordering", "COCO AP caps detections at 100 per image/category; F1 uses all submitted boxes", "Correction counts infer net edits from snapshots", config.get("timing_source", "Timing CSV requires source and session audit"), "Local portal exposes reference overlays after submission lock"])
    result["ai_prelabel_operating"] = quality(reference, prelabel_seed) if prelabel_seed is not None else None
    if prelabel_seed is not None:
        result["correction"]["baseline"] = "cvat_seed_snapshot"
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

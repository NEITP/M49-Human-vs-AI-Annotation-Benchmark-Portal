"""Leakage-safe export and downstream YOLO benchmark runner."""
import json
import os
import statistics
import tempfile
from pathlib import Path

from annotabench.data import CLASSES, digest, file_hash, validate


def _validated(data):
    validate(data)
    return data


def _images(data):
    return {im["file_name"]: im for im in data["images"]}


def _check_overlap(train, val):
    ti, vi = _images(train), _images(val)
    if set(ti) & set(vi):
        raise ValueError("Train and held-out validation sets overlap")
    th = {im["sha256"] for im in ti.values() if im.get("sha256")}
    vh = {im["sha256"] for im in vi.values() if im.get("sha256")}
    if th & vh:
        raise ValueError("Train and held-out validation sets overlap")


def _safe_image(image, root):
    root = Path(root).resolve()
    src = (root / image["file_name"]).resolve()
    try:
        src.relative_to(root)
    except ValueError as exc:
        raise ValueError("Image path escapes image_root") from exc
    if not src.is_file():
        raise ValueError(f"Image file does not exist: {image['file_name']}")
    expected = image.get("sha256")
    if expected and file_hash(src) != expected:
        raise ValueError(f"Image checksum mismatch: {image['file_name']}")
    return src


def _export_split(data, root, image_dir, label_dir):
    id_to_image = {im["id"]: im for im in data["images"]}
    anns = {im_id: [] for im_id in id_to_image}
    for ann in data["annotations"]:
        anns[ann["image_id"]].append(ann)
    count = 0
    for im in data["images"]:
        src = _safe_image(im, root)
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        name = Path(im["file_name"]).name
        (image_dir / name).write_bytes(src.read_bytes())
        rows = []
        for ann in anns[im["id"]]:
            class_id = int(ann["category_id"]) - 1
            if not 0 <= class_id < len(CLASSES):
                raise ValueError("Category ID is outside active taxonomy")
            x, y, w, h = ann["bbox"]
            iw, ih = im["width"], im["height"]
            cx, cy = (x + w / 2) / iw, (y + h / 2) / ih
            nw, nh = w / iw, h / ih
            cx, cy, nw, nh = [min(1.0, max(0.0, v)) for v in (cx, cy, nw, nh)]
            rows.append(f"{class_id} {cx:.8f} {cy:.8f} {nw:.8f} {nh:.8f}")
        (label_dir / (Path(name).stem + ".txt")).write_text("\n".join(rows), encoding="utf-8")
        count += 1
    return count


def export_yolo_dataset(train_dataset, val_dataset, image_root, output_dir):
    _validated(train_dataset)
    _validated(val_dataset)
    if not train_dataset["images"] or not val_dataset["images"]:
        raise ValueError("Train and validation datasets must contain images")
    _check_overlap(train_dataset, val_dataset)
    out = Path(output_dir)
    # Preflight every source before writing: flattening paths must never overwrite images/labels.
    hashes = []
    for dataset in (train_dataset, val_dataset):
        names, stems, source_hashes = set(), set(), set()
        for image in dataset["images"]:
            name = Path(image["file_name"]).name.casefold()
            stem = Path(name).stem
            if name in names or stem in stems:
                raise ValueError("Duplicate output image name or label stem")
            names.add(name)
            stems.add(stem)
            source_hashes.add(file_hash(_safe_image(image, image_root)))
        hashes.append(source_hashes)
    if hashes[0] & hashes[1]:
        raise ValueError("Train and held-out validation image content overlap")
    if any((out / name).exists() for name in ("images", "labels", "data.yaml")):
        raise ValueError("Dataset output already exists; choose a fresh output directory")
    train_count = _export_split(train_dataset, image_root, out / "images/train", out / "labels/train")
    val_count = _export_split(val_dataset, image_root, out / "images/val", out / "labels/val")
    yaml_path = out / "data.yaml"
    yaml_path.write_text("path: " + json.dumps(str(out.resolve())) + "\ntrain: images/train\nval: images/val\nnames:\n" + "".join(f"  {i}: {json.dumps(name)}\n" for i, name in enumerate(CLASSES)), encoding="utf-8")
    return {"yaml_path": str(yaml_path), "train_sha256": digest(train_dataset),
            "val_sha256": digest(val_dataset), "train_images": train_count,
            "val_images": val_count, "classes": list(CLASSES)}


def _metric(result, key):
    box = getattr(result, "box", result)
    value = getattr(box, key, None)
    if value is None:
        value = getattr(box, "maps", None)
    if hasattr(value, "item"):
        value = value.item()
    return float(value)


def _stats(values):
    return {"mean": statistics.mean(values), "std": statistics.pstdev(values), "runs": values}


def run_downstream_benchmark(workflows_train, val_reference, image_root, output_dir,
                             weights="yolo26n.pt", epochs=40, imgsz=640,
                             seeds=(17, 23, 31), device="cpu"):
    if not workflows_train:
        raise ValueError("workflows_train must not be empty")
    _validated(val_reference)
    if not val_reference["images"]:
        raise ValueError("Held-out validation must contain images")
    if isinstance(epochs, bool) or epochs <= 0 or isinstance(imgsz, bool) or imgsz <= 0:
        raise ValueError("epochs and imgsz must be positive")
    seeds = tuple(seeds)
    if not seeds or any(isinstance(s, bool) or not isinstance(s, int) for s in seeds):
        raise ValueError("seeds must be nonempty integers")
    # Compare the same frames across arms, before creating output or training.
    first = next(iter(workflows_train.values()))
    for train in workflows_train.values():
        validate(train, first)
        _check_overlap(train, val_reference)
        for image in train["images"]:
            _safe_image(image, image_root)
    weights = Path(weights)
    if not weights.is_file():
        raise FileNotFoundError(f"Weights file does not exist: {weights}")
    try:
        from ultralytics import YOLO
    except Exception as exc:
        raise RuntimeError("Ultralytics is required for downstream training") from exc
    out = Path(output_dir)
    report = {"weights_sha256": file_hash(weights), "val_reference_sha256": digest(val_reference),
              "seeds": list(seeds), "configuration": {"weights": str(weights), "epochs": epochs,
              "imgsz": imgsz, "device": device}, "workflows": {}}
    for workflow, train in workflows_train.items():
        provenance = export_yolo_dataset(train, val_reference, image_root, out / workflow)
        runs50, runs95 = [], []
        for seed in seeds:
            model = YOLO(str(weights))
            model.train(data=provenance["yaml_path"], epochs=epochs, imgsz=imgsz,
                                  seed=seed, device=device, project=str(out / "runs" / workflow),
                                  name=f"seed-{seed}", exist_ok=True, verbose=False)
            metrics = model.val(data=provenance["yaml_path"], imgsz=imgsz, device=device, verbose=False)
            runs50.append(_metric(metrics, "map50"))
            runs95.append(_metric(metrics, "map"))
        report["workflows"][workflow] = {"provenance": provenance,
            "train_sha256": provenance["train_sha256"], "map50": _stats(runs50), "map50_95": _stats(runs95)}
    report_path = out / "downstream_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="downstream-", suffix=".tmp", dir=report_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, report_path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return report

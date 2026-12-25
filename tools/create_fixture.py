"""Deterministic synthetic geometry, never experimental evidence."""
# Tạo hình học tổng hợp mặc định trong artifacts/demo/ tách khỏi dữ liệu thật; không dùng làm bằng chứng thí nghiệm.
import argparse
import csv
from copy import deepcopy
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path

from PIL import Image, ImageDraw

from annotabench.data import CLASSES, digest
from annotabench.pipeline import evaluate_run, filter_predictions, read_timings, timing_breakdown


# Kiểm tra marker và mọi đích ghi trước khi tạo fixture, từ chối ghi đè nội dung khác.
def create_fixture(output_root="artifacts/demo", second_scenario=False):
    """Create an isolated preview; refuse to overwrite differing existing files."""
    root = Path(output_root)
    marker = root / ".annotabench-synthetic-demo"
    marker_content = b"SYNTHETIC SOFTWARE FIXTURE\n"
    if root.exists() and any(root.iterdir()) and (not marker.is_file() or marker.read_bytes() != marker_content):
        raise ValueError("Demo output must be empty or an existing synthetic fixture directory")
    reference = dict(info=dict(description="SYNTHETIC SOFTWARE FIXTURE", dataset="synthetic"),
                     images=[], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)],
                     annotations=[])
    # Three populated scenes and one reviewed empty scene, across all five unified classes.
    boxes = [(1, 1, [70, 150, 120, 70]), (1, 4, [400, 100, 35, 140]),
             (2, 2, [80, 120, 180, 110]), (2, 3, [330, 120, 200, 100]),
             (3, 1, [100, 160, 120, 70]), (3, 4, [450, 110, 35, 130]),
             (1, 5, [540, 20, 30, 50])]
    for index, (image_id, category_id, bbox) in enumerate(boxes, 1):
        reference["annotations"].append(dict(id=index, image_id=image_id,
                                               category_id=category_id, bbox=bbox, iscrowd=0))
    files = {Path(marker.name): marker_content}
    for image_id in range(1, 5):
        daytime = image_id <= 2
        name = f"synthetic-{image_id}.png"
        image = Image.new("RGB", (640, 360), (225, 234, 241) if daytime else (25, 35, 55))
        draw = ImageDraw.Draw(image)
        draw.text((20, 20), "SYNTHETIC SOFTWARE FIXTURE", fill=(150, 100, 80))
        for annotation in reference["annotations"]:
            if annotation["image_id"] == image_id:
                x, y, w, h = annotation["bbox"]
                draw.rectangle((x, y, x+w, y+h), fill=(95, 130, 155))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        files[Path("images") / name] = buffer.getvalue()
        reference["images"].append(dict(id=image_id, file_name=name, width=640, height=360,
            attributes=dict(timeofday="daytime" if daytime else "night", weather="rainy" if image_id == 3 else "clear", stratum=("day_clear" if image_id == 1 else "night_clear" if image_id == 2 else "adverse_weather" if image_id == 3 else "dense_occluded")),
            sha256=hashlib.sha256(buffer.getvalue()).hexdigest()))
    manual, prediction, assisted = (deepcopy(reference) for _ in range(3))
    manual["annotations"][0]["bbox"][0] += 4
    assisted["annotations"][0]["bbox"][0] += 30  # IoU 0.60: a loose assisted box for anchoring bias.
    prediction["annotations"].pop(next(i for i, a in enumerate(prediction["annotations"]) if a["category_id"] == 4))  # A two_wheeler is missed.
    for index, annotation in enumerate(prediction["annotations"], 1):
        annotation["id"] = index
        annotation["score"] = [0.95, 0.85, 0.75, 0.65, 0.70, 0.55, 0.45, 0.08][index-1]
    prediction["annotations"][0]["bbox"][0] += 8  # Geometry to correct.
    prediction["annotations"][2]["category_id"] = 1  # Car -> pedestrian correction.
    # Retain heavy_vehicle and pedestrian predictions so all five classes appear in the AI snapshot.
    prediction["annotations"].extend([
        dict(id=7, image_id=4, category_id=2, bbox=[80, 100, 100, 60], score=0.45, iscrowd=0),
        dict(id=8, image_id=4, category_id=3, bbox=[300, 100, 80, 50], score=0.08, iscrowd=0)])
    seed = filter_predictions(prediction, reference, 0.25)
    csv_buffer = StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=["session_id", "annotator", "workflow", "block", "active_seconds", "wall_seconds"])
    writer.writeheader()
    for annotator in range(1, 5):
        for workflow, seconds in (("manual", 100 + annotator * 10), ("ai_assisted", 50 + annotator * 5)):
            block = f"demo_A{annotator}_{workflow}"
            writer.writerow(dict(session_id=block, annotator=f"A{annotator}", workflow=workflow,
                                 block=block, active_seconds=seconds, wall_seconds=seconds + 20))
    files[Path("fixture/timings.csv")] = csv_buffer.getvalue().encode("utf-8")
    metadata = dict(manifest_sha256=digest(reference["images"]), predictions_sha256=digest(prediction),
                    inference_seconds=0.4, synthetic=True, description="SYNTHETIC timing; no inference was run")
    config = dict(data_kind="synthetic_fixture", tie_seeds=[17, 23, 31], bootstrap_samples=200,
                  cvat_seed_conf=0.25, human_hourly_rate=100000, machine_hourly_rate=10000, currency="VND")
    datasets = dict(reference=reference, manual=manual, ai_prelabel=prediction,
                    ai_prelabel_seed=seed, ai_assisted=assisted, inference_metadata=metadata, config=config)
    for name, data in datasets.items():
        files[Path("fixture") / f"{name}.json"] = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    # Preflight every destination before writing anything; preserve unrelated data.
    for relative, content in files.items():
        path = root / relative
        if path.exists() and (not path.is_file() or path.read_bytes() != content):
            raise ValueError(f"Refusing to overwrite existing fixture path: {relative}")
    for relative, content in files.items():
        path = root / relative
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    if not second_scenario:
        return evaluate_run(reference, dict(manual=manual, ai_prelabel=prediction, ai_assisted=assisted),
            root / "runs", config, read_timings(root / "fixture/timings.csv"), metadata,
            timing_details=timing_breakdown(root / "fixture/timings.csv"), prelabel_seed=seed)

    # Second synthetic scenario for multi-run comparison (tighter AI seed confidence + faster assisted pass).
    alt_assisted = deepcopy(reference)
    alt_assisted["annotations"][0]["bbox"][0] += 6  # tighter than baseline anchoring example
    alt_seed = filter_predictions(prediction, reference, 0.50)
    alt_csv = StringIO(newline="")
    alt_writer = csv.DictWriter(alt_csv, fieldnames=["session_id", "annotator", "workflow", "block", "active_seconds", "wall_seconds"])
    alt_writer.writeheader()
    for annotator in range(1, 5):
        for workflow, seconds in (("manual", 100 + annotator * 10), ("ai_assisted", 40 + annotator * 4)):
            block = f"demo_tuned_A{annotator}_{workflow}"
            alt_writer.writerow(dict(session_id=block, annotator=f"A{annotator}", workflow=workflow,
                                     block=block, active_seconds=seconds, wall_seconds=seconds + 15))
    alt_csv_path = root / "fixture/timings_tuned.csv"
    alt_csv_bytes = alt_csv.getvalue().encode("utf-8")
    if not alt_csv_path.exists():
        alt_csv_path.parent.mkdir(parents=True, exist_ok=True)
        alt_csv_path.write_bytes(alt_csv_bytes)
    alt_config = dict(config, cvat_seed_conf=0.50)
    return evaluate_run(reference, dict(manual=manual, ai_prelabel=prediction, ai_assisted=alt_assisted),
        root / "runs", alt_config, read_timings(alt_csv_path), metadata,
        timing_details=timing_breakdown(alt_csv_path), prelabel_seed=alt_seed)


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", default="artifacts/demo")
    parser.add_argument("--second-scenario", action="store_true")
    args = parser.parse_args()
    print(create_fixture(args.output_root, second_scenario=args.second_scenario))


if __name__ == "__main__":
    main()

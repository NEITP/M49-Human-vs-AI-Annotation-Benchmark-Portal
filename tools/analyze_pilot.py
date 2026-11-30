"""Offline pilot threshold diagnostics; never select thresholds on final by default."""
# Phân tích ngưỡng ngoại tuyến từ snapshot; mặc định chặn sweep Final để tránh chọn lại ngưỡng hậu nghiệm.
import argparse
import math
from pathlib import Path

from annotabench.data import CLASSES, digest, read_json, validate, write_json
from annotabench.evaluation import correction, quality
from annotabench.pipeline import filter_predictions


# Kiểm tra đầu vào và thống kê theo ngưỡng; --allow-posthoc-analysis chỉ mở phân tích hậu nghiệm Final có chủ đích.
def analyze_pilot(reference, prelabel, thresholds=(.05, .10, .15, .20, .25, .30, .35, .40, .50),
                  assisted=None, allow_posthoc_analysis=False):
    if reference.get("info", {}).get("split") == "final" and not allow_posthoc_analysis:
        raise ValueError("Refusing to sweep thresholds on final split without --allow-posthoc-analysis")
    validate(reference)
    validate(prelabel, reference, require_scores=True)
    if assisted is not None:
        validate(assisted, reference)
    thresholds = list(thresholds)
    if not thresholds or any(isinstance(t, bool) or not isinstance(t, (int, float))
                             or not math.isfinite(t) or not 0 < t <= 1 for t in thresholds):
        raise ValueError("Thresholds must be finite numbers in (0, 1]")
    full = len(prelabel["annotations"])
    occupied = {a["image_id"] for a in reference["annotations"]}
    report = dict(reference_sha256=digest(reference), prelabel_sha256=digest(prelabel),
                  split=reference.get("info", {}).get("split"), image_count=len(reference["images"]),
                  full_prelabel_boxes=full,
                  reference_class_counts={name: sum(a["category_id"] == i for a in reference["annotations"])
                                          for i, name in enumerate(CLASSES, 1)},
                  reference_zero_box_files=[im["file_name"] for im in reference["images"] if im["id"] not in occupied],
                  allow_posthoc_analysis=allow_posthoc_analysis, thresholds=[])
    for threshold in sorted(set(thresholds)):
        filtered = filter_predictions(prelabel, reference, threshold)
        metrics = quality(reference, filtered)
        count = len(filtered["annotations"])
        populated = {a["image_id"] for a in filtered["annotations"]}
        report["thresholds"].append(dict(threshold=threshold, box_count=count,
            box_reduction_vs_full=(full-count)/full if full else None,
            overall=metrics["overall"], per_class=metrics["per_class"],
            zero_box_images=sum(im["id"] not in populated for im in reference["images"])))
    if assisted is not None:
        report["baseline_correction"] = correction(prelabel, assisted)
    return report


# Chuyển báo cáo thành bảng Markdown, giữ N/A khi giá trị không xác định.
def render_pilot_markdown(report):
    lines = ["# Pilot threshold diagnostics", "", f"Split: {report['split']}",
             f"Reference canonical JSON SHA256: {report['reference_sha256']}",
             f"Prelabel canonical JSON SHA256: {report['prelabel_sha256']}", "",
             "| Threshold | Boxes | Reduction | Zero-box images | Precision | Recall | F1 |",
             "|---|---|---|---|---|---|---|"]
    for row in report["thresholds"]:
        values = [row[k] for k in ("threshold", "box_count", "box_reduction_vs_full", "zero_box_images")]
        values += [row["overall"][k] for k in ("precision", "recall", "f1")]
        lines.append("| " + " | ".join("N/A" if v is None else str(v) for v in values) + " |")
    lines += ["", "Reference class counts: " + str(report["reference_class_counts"]),
              "", "Selection and reference audit require the responsible human reviewer."]
    return "\n".join(lines) + "\n"


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "prelabel", "output-json", "output-md"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--assisted")
    parser.add_argument("--thresholds", default=".05,.10,.15,.20,.25,.30,.35,.40,.50")
    parser.add_argument("--allow-posthoc-analysis", action="store_true")
    args = parser.parse_args(argv)
    report = analyze_pilot(read_json(args.reference), read_json(args.prelabel),
        [float(t) for t in args.thresholds.split(",")],
        read_json(args.assisted) if args.assisted else None, args.allow_posthoc_analysis)
    write_json(args.output_json, report)
    Path(args.output_md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_md).write_text(render_pilot_markdown(report), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Diagnostics (confusion matrix, object scale, hardest frames), provenance integrity verification, and Markdown reporting."""
from pathlib import Path

from .data import CLASSES, WORKFLOWS, classify_stratum, digest, read_json
from .evaluation import iou, match

SCALE_BANDS = (
    ("small", 0.0, 32.0 * 32.0),
    ("medium", 32.0 * 32.0, 96.0 * 96.0),
    ("large", 96.0 * 96.0, float("inf")),
)


def _box_area(ann):
    area = ann.get("area")
    if isinstance(area, (int, float)) and area >= 0:
        return float(area)
    _, _, w, h = ann["bbox"]
    return max(0.0, float(w) * float(h))


def _scale_bucket(ann):
    area = _box_area(ann)
    for name, low, high in SCALE_BANDS:
        if low <= area < high:
            return name
    return "large"


def _summarize_counts(tp, fp, fn, iou_sum):
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    matched_iou = iou_sum / tp if tp else None
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        f1=f1,
        matched_iou=matched_iou,
    )


def compute_diagnostics(reference, predictions_by_workflow, iou_threshold=0.5, hardest_limit=10):
    """Compute cross-class confusion matrix, COCO object-scale breakdown, and hardest frames per workflow."""
    n_classes = len(CLASSES)
    images = reference.get("images", [])
    gt_by_image = {}
    for ann in reference.get("annotations", []):
        gt_by_image.setdefault(ann["image_id"], []).append(ann)

    confusion_matrix = {}
    top_confusions = {}
    by_scale = {}
    hardest_images = {}

    for workflow in WORKFLOWS:
        prediction = predictions_by_workflow.get(workflow) or {"annotations": []}
        pred_by_image = {}
        for ann in prediction.get("annotations", []):
            pred_by_image.setdefault(ann["image_id"], []).append(ann)

        matrix = [[0] * n_classes for _ in range(n_classes)]
        missed = [0] * n_classes
        extra = [0] * n_classes
        scale_acc = {name: dict(tp=0, fp=0, fn=0, iou_sum=0.0) for name, _, _ in SCALE_BANDS}
        image_rows = []

        for image in images:
            image_id = image["id"]
            truth = gt_by_image.get(image_id, [])
            proposed = pred_by_image.get(image_id, [])

            # 1. Class-agnostic matching at IoU >= threshold for 5x5 confusion matrix
            agnostic_pairs = match(truth, proposed, threshold=iou_threshold, same_class=False)
            matched_gt = set()
            matched_pred = set()
            for g_idx, p_idx, _ in agnostic_pairs:
                matched_gt.add(g_idx)
                matched_pred.add(p_idx)
                gt_c = truth[g_idx]["category_id"] - 1
                pr_c = proposed[p_idx]["category_id"] - 1
                if 0 <= gt_c < n_classes and 0 <= pr_c < n_classes:
                    matrix[gt_c][pr_c] += 1
            for g_idx, ann in enumerate(truth):
                if g_idx not in matched_gt:
                    c = ann["category_id"] - 1
                    if 0 <= c < n_classes:
                        missed[c] += 1
            for p_idx, ann in enumerate(proposed):
                if p_idx not in matched_pred:
                    c = ann["category_id"] - 1
                    if 0 <= c < n_classes:
                        extra[c] += 1

            # 2. Same-class matching for object-scale breakdown and per-image hardest ranking
            strict_pairs = match(truth, proposed, threshold=iou_threshold, same_class=True)
            s_gt = set()
            s_pred = set()
            img_iou_sum = 0.0
            for g_idx, p_idx, ov in strict_pairs:
                s_gt.add(g_idx)
                s_pred.add(p_idx)
                img_iou_sum += ov
                bucket = _scale_bucket(truth[g_idx])
                scale_acc[bucket]["tp"] += 1
                scale_acc[bucket]["iou_sum"] += ov
            for g_idx, ann in enumerate(truth):
                if g_idx not in s_gt:
                    scale_acc[_scale_bucket(ann)]["fn"] += 1
            for p_idx, ann in enumerate(proposed):
                if p_idx not in s_pred:
                    scale_acc[_scale_bucket(ann)]["fp"] += 1

            tp = len(strict_pairs)
            fp = len(proposed) - tp
            fn = len(truth) - tp
            denom = 2 * tp + fp + fn
            f1 = (2 * tp / denom) if denom > 0 else None
            attrs = image.get("attributes") or {}
            annotator = (attrs.get("annotators") or {}).get(workflow) if workflow != "ai_prelabel" else None
            image_rows.append(dict(
                image_id=image_id,
                file_name=image.get("file_name"),
                stratum=classify_stratum(attrs, truth),
                annotator=annotator,
                tp=tp,
                fp=fp,
                fn=fn,
                f1=f1,
                matched_iou=(img_iou_sum / tp) if tp > 0 else None,
            ))

        confusion_matrix[workflow] = dict(
            classes=list(CLASSES),
            matrix=matrix,
            missed=missed,
            extra=extra,
            iou_threshold=iou_threshold,
        )

        pairs_list = []
        for gi, gt_name in enumerate(CLASSES):
            for pi, pred_name in enumerate(CLASSES):
                if gi != pi and matrix[gi][pi] > 0:
                    pairs_list.append(dict(
                        true_class=gt_name,
                        predicted_class=pred_name,
                        count=matrix[gi][pi],
                    ))
        pairs_list.sort(key=lambda item: (-item["count"], item["true_class"], item["predicted_class"]))
        top_confusions[workflow] = pairs_list

        by_scale[workflow] = {
            name: _summarize_counts(vals["tp"], vals["fp"], vals["fn"], vals["iou_sum"])
            for name, vals in scale_acc.items()
        }

        image_rows.sort(key=lambda r: (
            1 if r["f1"] is None else 0,
            r["f1"] if r["f1"] is not None else 2.0,
            -r["fn"],
            -r["fp"],
            r["image_id"],
        ))
        hardest_images[workflow] = image_rows[:hardest_limit]

    return dict(
        classes=list(CLASSES),
        iou_threshold=iou_threshold,
        confusion_matrix=confusion_matrix,
        top_confusions=top_confusions,
        by_scale=by_scale,
        hardest_images=hardest_images,
    )


def verify_run_integrity(folder):
    """3-layer cryptographic provenance verification for a stored benchmark run directory."""
    run_dir = Path(folder)
    expected_files = ["result.json", "reference.json"] + [f"{wf}.json" for wf in WORKFLOWS]
    mismatches = []
    parsed = {}

    # Layer 1: All canonical files exist and parse cleanly as JSON objects
    for name in expected_files:
        path = run_dir / name
        if not path.is_file():
            mismatches.append(f"missing_file:{name}")
            continue
        try:
            data = read_json(path)
            if not isinstance(data, dict):
                raise ValueError("expected JSON object")
            parsed[name] = data
        except (OSError, ValueError, TypeError) as err:
            mismatches.append(f"unreadable_file:{name}:{err}")

    files_present = len(mismatches) == 0
    artifact_hashes_match = False
    run_id_matches = False
    result = parsed.get("result.json") or {}
    provenance = result.get("provenance") if isinstance(result.get("provenance"), dict) else None
    stored_run_id = result.get("run_id")

    # Layer 2: Canonical SHA-256 of reference and workflow JSON files match provenance
    if files_present and provenance is not None:
        hash_ok = True
        actual_ref_hash = digest(parsed["reference.json"])
        if actual_ref_hash != provenance.get("reference"):
            hash_ok = False
            mismatches.append("hash_mismatch:reference.json")
        pred_hashes = provenance.get("predictions") if isinstance(provenance.get("predictions"), dict) else {}
        for wf in WORKFLOWS:
            actual_wf_hash = digest(parsed[f"{wf}.json"])
            if actual_wf_hash != pred_hashes.get(wf):
                hash_ok = False
                mismatches.append(f"hash_mismatch:{wf}.json")
        artifact_hashes_match = hash_ok
    elif files_present:
        mismatches.append("missing_provenance")

    # Layer 3: Recomputed provenance digest matches stored run_id and folder name
    recomputed_run_id = None
    if provenance is not None:
        try:
            recomputed_run_id = digest(provenance)
        except (ValueError, TypeError):
            recomputed_run_id = None
        id_ok = (recomputed_run_id == stored_run_id) and (stored_run_id == run_dir.name)
        if recomputed_run_id != stored_run_id:
            mismatches.append("run_id_mismatch:result.json")
        if stored_run_id != run_dir.name:
            mismatches.append("run_id_mismatch:folder_name")
        run_id_matches = id_ok

    verified = files_present and artifact_hashes_match and run_id_matches
    return dict(
        verdict="VERIFIED" if verified else "MISMATCH",
        verified=verified,
        run_id=stored_run_id,
        recomputed_run_id=recomputed_run_id,
        folder_name=run_dir.name,
        layers=dict(
            files_present=files_present,
            artifact_hashes_match=artifact_hashes_match,
            run_id_matches=run_id_matches,
        ),
        mismatches=mismatches,
    )


def _fmt(val, digits=3):
    if val is None:
        return "N/A"
    try:
        return f"{float(val):.{digits}f}"
    except (ValueError, TypeError):
        return "N/A"


def render_run_report_markdown(result, diagnostics=None, integrity=None):
    """Render a Vietnamese/technical executive Markdown summary report for a single run."""
    run_id = result.get("run_id", "unknown")
    data_kind = result.get("data_kind", "unknown")
    provenance = result.get("provenance") or {}
    cfg = provenance.get("config") or {}
    metrics = result.get("metrics") or {}
    corr = result.get("correction") or {}
    ci = (result.get("paired_bootstrap") or {}).get("percentile_95")
    anch = (result.get("anchoring_bias") or {}).get("index")
    iaa = result.get("inter_annotator_agreement") or {}

    lines = [
        f"# Báo cáo Benchmark M49 — `{run_id[:12]}`",
        "",
        f"- **Run ID:** `{run_id}`",
        f"- **Loại dữ liệu (`data_kind`):** `{data_kind}`",
        f"- **Xác minh Provenance:** `{integrity['verdict'] if integrity else 'NOT_CHECKED'}`",
        f"- **Ngưỡng seed CVAT (`cvat_seed_conf`):** `{cfg.get('cvat_seed_conf', 'single-threshold')}`",
        "",
        "## 1. Bảng chỉ số tổng quan (Overall KPIs)",
        "",
        "| Workflow | Precision | Recall | F1@.50 | Matched IoU | mAP .50–.95 | Người (phút) | AI (giây) | Chi phí |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    labels = {"manual": "Manual", "ai_prelabel": "AI-prelabel", "ai_assisted": "AI-assisted"}
    for wf, label in labels.items():
        m = metrics.get(wf) or {}
        ov = m.get("overall") or {}
        r = m.get("resources") or {}
        human_min = (r["human_active_seconds"] / 60.0) if isinstance(r.get("human_active_seconds"), (int, float)) else None
        lines.append(
            f"| {label} | {_fmt(ov.get('precision'))} | {_fmt(ov.get('recall'))} | {_fmt(ov.get('f1'))} "
            f"| {_fmt(ov.get('matched_iou'))} | {_fmt((m.get('coco_ap') or {}).get('map_50_95'))} "
            f"| {_fmt(human_min)} | {_fmt(r.get('inference_seconds'))} | {_fmt(r.get('cost'), 0)} |"
        )

    lines.extend([
        "",
        "## 2. Chỉnh sửa HITL, Bất định & Độ tin cậy",
        "",
        f"- **Correction rate:** {_fmt(corr.get('correction_rate'))} ({corr.get('initial_boxes', 0)} hộp AI ban đầu)",
        f"- **Addition rate:** {_fmt(corr.get('addition_rate'))} ({corr.get('final_boxes', 0)} hộp cuối)",
        f"- **Paired Bootstrap 95% CI (AI-assisted − Manual ΔF1):** `{ci if ci is not None else 'N/A'}`",
        f"- **Anchoring Bias Index:** {_fmt(anch)}",
        f"- **Inter-Annotator Agreement:** `{iaa.get('status', 'not_measured')}` (mean IoU: {_fmt(iaa.get('mean_iou'))}, overlap: {iaa.get('overlap_images', 0)} ảnh)",
        "",
        "## 3. Phân rã theo lớp (F1@.50)",
        "",
        "| Lớp | Manual | AI-prelabel | AI-assisted |",
        "|---|---:|---:|---:|",
    ])
    for cname in CLASSES:
        vals = [_fmt(((metrics.get(wf) or {}).get("per_class") or {}).get(cname, {}).get("f1")) for wf in WORKFLOWS]
        lines.append(f"| `{cname}` | {vals[0]} | {vals[1]} | {vals[2]} |")

    if diagnostics and diagnostics.get("by_scale"):
        lines.extend([
            "",
            "## 4. Phân rã theo kích thước đối tượng (COCO Scale)",
            "",
            "| Kích thước | Manual F1 | AI-prelabel F1 | AI-assisted F1 |",
            "|---|---:|---:|---:|",
        ])
        for scale in ("small", "medium", "large"):
            vals = [_fmt(((diagnostics["by_scale"].get(wf) or {}).get(scale) or {}).get("f1")) for wf in WORKFLOWS]
            lines.append(f"| `{scale}` | {vals[0]} | {vals[1]} | {vals[2]} |")

    if diagnostics and diagnostics.get("top_confusions"):
        confs = diagnostics["top_confusions"].get("ai_prelabel") or []
        lines.extend(["", "## 5. Nhầm lẫn chéo lớp hàng đầu (AI-prelabel)", ""])
        if confs:
            lines.append("| Nhãn đúng | Dự đoán thành | Số lượng |")
            lines.append("|---|---|---:|")
            for item in confs[:10]:
                lines.append(f"| `{item['true_class']}` | `{item['predicted_class']}` | {item['count']} |")
        else:
            lines.append("Không phát hiện nhầm lẫn chéo lớp ở ngưỡng IoU 0.50.")

    lines.extend([
        "",
        "## 6. Provenance Hashes",
        "",
        "| Thành phần | SHA-256 |",
        "|---|---|",
        f"| Reference | `{provenance.get('reference', 'N/A')}` |",
    ])
    for wf, h in (provenance.get("predictions") or {}).items():
        lines.append(f"| Prediction (`{wf}`) | `{h}` |")

    limitations = result.get("limitations") or []
    if limitations:
        lines.extend(["", "## 7. Giới hạn & Lưu ý", ""])
        for note in limitations:
            lines.append(f"- {note}")

    return "\n".join(lines) + "\n"

"""Offline evidence ledger and results derived exclusively from recorded JSON."""
# Lập sổ bằng chứng từ danh sách file chỉ định; tách hash byte và JSON chuẩn hóa, không suy diễn số liệu thiếu.
import argparse
import json
import re
from pathlib import Path

from annotabench.data import digest, file_hash, read_json, write_json
from annotabench.references import current_audit


# Chặn symlink từng thành phần để không lần theo đường dẫn tới dữ liệu riêng tư.
def _safe_path(root, relative):
    path = root / relative
    # Reject symlinks in every component rather than following links to private data.
    if any(p.is_symlink() for p in [path, *path.parents] if p != root.parent):
        raise ValueError(f"Symlink not permitted: {relative}")
    return path


# Hash byte giữ nguyên trạng file; hash JSON bỏ khác biệt trình bày. Thiếu hồ sơ hoặc audit hiện hành thì chưa sẵn sàng.
def build_evidence_ledger(workspace, split="final", mode="preflight", run_dir=None):
    if split not in ("pilot", "final") or mode not in ("preflight", "final"):
        raise ValueError("Invalid split or mode")
    root = Path(workspace).resolve()
    base = f"artifacts/automation/{split}"
    assignments = "assignments.json" if split == "final" else "pilot.assignments.json"
    required = ["configs/benchmark.json", "configs/automation.json", "docs/annotation-guide.md",
        "docs/protocol.md", "docs/annotator-quickstart.md", f"artifacts/data/{split}.reference.json",
        f"artifacts/data/{assignments}"]
    required += [f"{base}/{name}" for name in ("plan.json", "state.json", "status.json", "ai_prelabel.json",
        "ai_prelabel.json.metadata.json", "reference_audit.json", "timings.csv", "submissions/collection.json",
        "submissions/manual.json", "submissions/ai_assisted.json")]
    if split == "final":
        required.append("artifacts/automation/final-lock.json")
    optional = [f"{base}/ai_prelabel_seed.json", f"{base}/watcher.json", f"{base}/telemetry.json",
                "artifacts/automation/validation/c02e-live-sandbox.json"]
    files, missing = [], []
    for relative in required + optional:
        path = _safe_path(root, relative)
        if not path.is_file():
            if relative in required:
                missing.append(relative)
            continue
        item = dict(path=relative, size_bytes=path.stat().st_size, file_sha256=file_hash(path))
        if path.suffix == ".json":
            try:
                item["canonical_json_sha256"] = digest(read_json(path))
            except (ValueError, UnicodeError):
                item["json_error"] = "Invalid JSON"
        files.append(item)
    ref_path = _safe_path(root, f"artifacts/data/{split}.reference.json")
    reference = read_json(ref_path) if ref_path.is_file() else None
    if reference is not None:
        key = digest(reference)
        _safe_path(root, f"{base}/references/{key}.audit.json")
    audit = bool(current_audit(root / base, reference)) if reference is not None else False
    ledger = dict(split=split, mode=mode, files=files, checks=dict(audit_current=audit,
                  missing_required=missing, ready_for_evaluation=not missing and audit))
    if mode == "final":
        if run_dir is None:
            raise ValueError("Final mode requires run_dir")
        run = Path(run_dir)
        if not run.is_absolute():
            run = root / run
        if not re.fullmatch(r"[a-fA-F0-9]{64}", run.name):
            raise ValueError("run_id directory must contain 64 hexadecimal characters")
        if run.is_symlink() or (run / "result.json").is_symlink():
            raise ValueError("Symlink not permitted in run")
        result = read_json(run / "result.json")
        if result.get("run_id") != run.name:
            raise ValueError("Result run_id does not match directory")
        ledger.update(run_id=run.name, data_kind=result.get("data_kind"),
            result_file_sha256=file_hash(run / "result.json"),
            provenance_reference_matches_current=(result.get("provenance", {}).get("reference") == digest(reference))
                if reference is not None else None)
    return ledger


# Định dạng giá trị Markdown, giữ N/A và escape ký tự phân cách bảng.
def _value(value):
    if value is None:
        return "N/A"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False).replace("null", "N/A").replace("|", "\\|")
    return str(value).replace("|", "\\|").replace("\n", " ")


# Dựng bảng Markdown từ tiêu đề và hàng dữ liệu đã ghi nhận.
def _table(headers, rows):
    return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + [
        "| " + " | ".join(_value(v) for v in row) + " |" for row in rows]


# Trình bày hash và cổng kiểm tra; đủ file không chứng nhận người đã làm thí nghiệm.
def render_evidence_markdown(ledger):
    lines = ["# Evidence ledger", "", f"Mode: {ledger['mode']}; split: {ledger['split']}", "",
        "F-16: file_sha256 hashes exact bytes; canonical_json_sha256 uses annotabench.data.digest on parsed JSON.", ""]
    lines += _table(["Path", "Bytes", "file_sha256", "canonical_json_sha256"],
        [[f[k] if k in f else None for k in ("path", "size_bytes", "file_sha256", "canonical_json_sha256")]
         for f in ledger["files"]])
    lines += ["", "## Checks", ""] + _table(["Check", "Value"], ledger["checks"].items())
    for key in ("run_id", "data_kind", "result_file_sha256", "provenance_reference_matches_current"):
        if key in ledger:
            lines += [f"{key}: {_value(ledger[key])}", ""]
    return "\n".join(lines) + "\n"


# Chỉ lấy quality, timing, correction và provenance từ result.json đã ghi nhận.
def render_results_markdown(result):
    lines = ["# Recorded benchmark results", "", f"run_id: {_value(result.get('run_id'))}",
             f"data_kind: {_value(result.get('data_kind'))}", "", "Source: result.json; all values below belong to this run_id.",
             "", "## Overall", ""]
    rows = []
    for workflow, metric in result.get("metrics", {}).items():
        overall, resources = metric.get("overall", {}), metric.get("resources", {})
        seconds = resources.get("human_active_seconds")
        rows.append([workflow] + [overall.get(k) for k in ("precision", "recall", "f1", "matched_iou")] +
            [metric.get("coco_ap", {}).get("map_50_95"), seconds / 60 if seconds is not None else None,
             resources.get("inference_seconds"), resources.get("human_seconds_per_image"),
             resources.get("human_seconds_per_box"), resources.get("cost"), resources.get("currency")])
    lines += _table(["Workflow", "Precision", "Recall", "F1", "IoU", "mAP", "Human minutes", "AI seconds",
                     "Human seconds/image", "Human seconds/box", "Cost", "Currency"], rows)
    for title, key in (("Per-class", "per_class"), ("Timeofday (by_timeofday)", "by_timeofday"), ("Stratum", "by_stratum")):
        lines += ["", "## " + title, ""]
        rows = [[workflow, group] + [values.get(k) for k in ("precision", "recall", "f1", "matched_iou", "tp", "fp", "fn")]
                for workflow, metric in result.get("metrics", {}).items() for group, values in metric.get(key, {}).items()]
        lines += _table(["Workflow", "Group", "Precision", "Recall", "F1", "IoU", "TP", "FP", "FN"], rows) if rows else ["Chưa có (N/A)"]
    lines += ["", "## Timing (timing_breakdown)", ""]
    timing = result.get("timing_breakdown") or {}
    for group in ("by_annotator", "by_block"):
        lines += ["", "### " + group, ""]
        rows = []
        for identity, details in timing.get(group, {}).items():
            items = details.items() if group == "by_annotator" else [(details.get("workflow"), details)]
            for workflow, values in items:
                rows.append([identity, workflow, values.get("active_seconds"), values.get("wall_seconds"),
                             values.get("sessions"), values.get("blocks") if group == "by_annotator" else values.get("annotator")])
        lines += _table(["ID", "Workflow", "Active seconds", "Wall seconds", "Sessions", "Blocks / annotator"], rows) if rows else ["Chưa có (N/A)"]
    lines += ["", "Timing totals: " + _value(timing.get("totals")), ""]
    for title, key in (("ai_prelabel_operating", "ai_prelabel_operating"),
                       ("Correction (denominators: initial_boxes, final_boxes)", "correction"),
                       ("anchoring_bias", "anchoring_bias"),
                       ("inter_annotator_agreement", "inter_annotator_agreement"),
                       ("paired_bootstrap", "paired_bootstrap")):
        lines += ["", "## " + title, ""]
        value = result.get(key)
        lines += _table(["Field", "Recorded value"], value.items()) if value else ["Chưa có (N/A)"]
    lines += ["", "## limitations", ""] + ["- " + _value(v) for v in result.get("limitations", [])]
    return "\n".join(lines) + "\n"


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preflight", "final"), default="preflight")
    parser.add_argument("--split", choices=("pilot", "final"), default="final")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--run-dir")
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-md", required=True)
    parser.add_argument("--results-md")
    args = parser.parse_args(argv)
    if args.results_md and args.mode != "final":
        parser.error("--results-md requires --mode final")
    ledger = build_evidence_ledger(args.workspace, args.split, args.mode, args.run_dir)
    write_json(args.output_json, ledger)
    Path(args.output_md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_md).write_text(render_evidence_markdown(ledger), encoding="utf-8")
    if args.results_md:
        run = Path(args.run_dir)
        if not run.is_absolute():
            run = Path(args.workspace) / run
        Path(args.results_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.results_md).write_text(render_results_markdown(read_json(run / "result.json")), encoding="utf-8")


if __name__ == "__main__":
    main()

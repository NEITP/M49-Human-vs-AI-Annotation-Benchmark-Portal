"""Import real 200/200 BDD100K benchmark data from legacy m49_portal.db into AnnotaBench."""
# Chuyển đổi dữ liệu thật từ m49_portal.db (nhánh main) sang định dạng chuẩn của AnnotaBench.
import argparse
import base64
import csv
import json
import math
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import uuid
import zlib
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from annotabench.data import CLASSES, STRATA, classify_stratum, digest, file_hash, read_json, validate, write_json
from annotabench.pipeline import evaluate_run, read_timings, timing_breakdown


MAIN_DATA_SUBPATH = "source-tool/m49-benchmark-portal/backend/data"


def _repo_root(workspace):
    ws = Path(workspace).resolve()
    for candidate in (ws, *ws.parents):
        if (candidate / ".git").exists():
            return candidate
    return ws


def _extract_main_data_from_git(git_ref, destination, workspace="."):
    repo = _repo_root(workspace)
    tar_path = Path(destination) / "main_data.tar"
    proc = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", git_ref, "--", MAIN_DATA_SUBPATH],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", errors="replace").strip() or "git archive failed")
    tar_path.write_bytes(proc.stdout)
    dest_resolved = Path(destination).resolve()
    with tarfile.open(tar_path, "r:") as archive:
        for member in archive.getmembers():
            if member.issym() or member.islnk():
                raise ValueError(f"Symlink or hardlink not permitted in archive: {member.name}")
            target = (dest_resolved / member.name).resolve()
            if not target.is_relative_to(dest_resolved):
                raise ValueError(f"Unsafe archive member path: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    tar_path.unlink(missing_ok=True)
    extracted = dest_resolved / MAIN_DATA_SUBPATH
    if not extracted.is_dir():
        raise FileNotFoundError(f"Missing {MAIN_DATA_SUBPATH} in git ref {git_ref}")
    return extracted


def _copy_verified_image(src_path, dst_path, expected_w, expected_h):
    if not src_path.is_file():
        raise FileNotFoundError(f"Missing image file: {src_path}")
    with Image.open(src_path) as image:
        actual_w, actual_h = image.size
    if (actual_w, actual_h) != (int(expected_w), int(expected_h)):
        raise ValueError(f"Dimension mismatch for {src_path.name}: expected {(expected_w, expected_h)}, got {(actual_w, actual_h)}")
    src_hash = file_hash(src_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if dst_path.is_file():
        if file_hash(dst_path) != src_hash:
            raise ValueError(f"Refusing to overwrite differing existing image: {dst_path.name}")
    else:
        shutil.copy2(src_path, dst_path)
    return src_hash


def _convert_boxes(raw_boxes, image_id, width, height, image_name, workflow_name,
                   require_score=False, start_id=1, clipped_log=None):
    converted = []
    next_id = start_id
    for box in raw_boxes:
        label = str(box.get("label") or "").strip()
        if label not in CLASSES:
            raise ValueError(f"Unsupported class '{label}' in {workflow_name} for {image_name}")
        coords = box.get("bbox")
        if not isinstance(coords, (list, tuple)) or len(coords) != 4:
            raise ValueError(f"Invalid bbox coordinates in {workflow_name} for {image_name}")
        x1, y1, x2, y2 = (float(v) for v in coords)
        if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
            raise ValueError(f"Non-finite bbox coordinates in {workflow_name} for {image_name}")
        cx1 = min(max(x1, 0.0), float(width))
        cy1 = min(max(y1, 0.0), float(height))
        cx2 = min(max(x2, 0.0), float(width))
        cy2 = min(max(y2, 0.0), float(height))
        bw = round(cx2 - cx1, 4)
        bh = round(cy2 - cy1, 4)
        bx = round(cx1, 4)
        by = round(cy1, 4)
        if bw <= 0 or bh <= 0:
            raise ValueError(f"Degenerate bbox in {workflow_name} for {image_name}: {coords}")
        attrs = {}
        for attr_key in ("occluded", "truncated"):
            if attr_key in box:
                attrs[attr_key] = bool(box[attr_key])
        if (cx1, cy1, cx2, cy2) != (x1, y1, x2, y2):
            attrs["clipped"] = True
            if clipped_log is not None:
                clipped_log.append(dict(
                    workflow=workflow_name,
                    image_name=image_name,
                    label=label,
                    original_xyxy=[x1, y1, x2, y2],
                    clipped_xywh=[bx, by, bw, bh],
                ))
        record = dict(
            id=next_id,
            image_id=image_id,
            category_id=CLASSES.index(label) + 1,
            bbox=[bx, by, bw, bh],
            area=round(bw * bh, 4),
            iscrowd=0,
            attributes=attrs,
        )
        if require_score:
            score = box.get("confidence", box.get("score"))
            if score is None or isinstance(score, bool) or not math.isfinite(float(score)) or not 0 <= float(score) <= 1:
                raise ValueError(f"Invalid confidence score in {workflow_name} for {image_name}")
            record["score"] = float(score)
        converted.append(record)
        next_id += 1
    return converted


def import_main_dataset(source_dir, output_dir, images_dir, workspace=".",
                        include_val=True, confirm_reference_audit=False,
                        human_hourly_rate=None, machine_hourly_rate=None,
                        source_label="origin/main", evaluate=False, runs_dir=None):
    """Convert main branch m49_portal.db & curated images into AnnotaBench JSON/CSV format."""
    if evaluate and not confirm_reference_audit:
        raise ValueError("Evaluation of real dataset requires --confirm-reference-audit")
    for rate_name, rate_val in (("human_hourly_rate", human_hourly_rate), ("machine_hourly_rate", machine_hourly_rate)):
        if rate_val is not None and (isinstance(rate_val, bool) or not math.isfinite(float(rate_val)) or float(rate_val) < 0):
            raise ValueError(f"Invalid {rate_name}: {rate_val}")

    src = Path(source_dir).resolve()
    out = Path(output_dir).resolve()
    img_dst = Path(images_dir).resolve()
    ws = Path(workspace).resolve()
    db_path = src / "m49_portal.db"
    curated_images_dir = src / "curated" / "images"
    gt_sealed_path = src / "gt_sealed.dat"

    if not db_path.is_file():
        raise FileNotFoundError(f"Missing database file: {db_path}")
    if not curated_images_dir.is_dir():
        raise FileNotFoundError(f"Missing curated images directory: {curated_images_dir}")

    gt_sealed = None
    if gt_sealed_path.is_file():
        gt_sealed = json.loads(zlib.decompress(base64.b64decode(gt_sealed_path.read_bytes())))

    categories = [dict(id=i, name=name) for i, name in enumerate(CLASSES, 1)]
    clipped_log = []

    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    try:
        golden_frames = con.execute(
            "SELECT * FROM image_frames WHERE split_role = 'golden_100' ORDER BY id"
        ).fetchall()
        if not golden_frames:
            raise ValueError("No golden_100 frames found in m49_portal.db")

        assignments = con.execute(
            "SELECT member_id, workflow, batch_id, active_time_sec FROM member_assignments "
            "WHERE workflow IN ('manual', 'ai_human') ORDER BY workflow, batch_id, member_id"
        ).fetchall()
        if not assignments:
            raise ValueError("No human member_assignments found in m49_portal.db")

        batch_annotator = {}
        for row in assignments:
            dst_wf = "ai_assisted" if row["workflow"] == "ai_human" else "manual"
            batch_annotator[(dst_wf, int(row["batch_id"]))] = f"A{int(row['member_id'])}"

        ann_rows = {}
        for wf in ("manual", "ai_prelabel", "ai_human"):
            rows = {
                r["frame_id"]: r
                for r in con.execute("SELECT * FROM frame_annotations WHERE workflow = ?", (wf,)).fetchall()
            }
            ann_rows[wf] = rows

        images_meta = []
        ref_anns = []
        wf_anns = {"manual": [], "ai_prelabel": [], "ai_assisted": []}
        inference_seconds = 0.0

        for idx, frame in enumerate(golden_frames, 1):
            name = frame["image_name"]
            w, h = int(frame["width"]), int(frame["height"])
            raw_gt = json.loads(frame["gt_json"] or "[]")
            if gt_sealed is not None and raw_gt != gt_sealed.get(name, []):
                raise ValueError(f"gt_json does not match gt_sealed.dat for {name}")
            for wf in ("manual", "ai_prelabel", "ai_human"):
                if frame["id"] not in ann_rows[wf]:
                    raise ValueError(f"Missing {wf} annotation row for golden frame {name}")

            sha = _copy_verified_image(curated_images_dir / name, img_dst / name, w, h)
            converted_gt = _convert_boxes(
                raw_gt, idx, w, h, name, "reference",
                require_score=False, start_id=len(ref_anns) + 1, clipped_log=clipped_log,
            )
            ref_anns.extend(converted_gt)

            stratum = frame["stratum"] if frame["stratum"] in STRATA else classify_stratum(
                dict(weather=frame["weather"], timeofday=frame["timeofday"]), converted_gt
            )
            batch_id = int(frame["batch_id"])
            annotators = {}
            for dst_wf in ("manual", "ai_assisted"):
                who = batch_annotator.get((dst_wf, batch_id))
                if who:
                    annotators[dst_wf] = who
            attrs = dict(
                timeofday=frame["timeofday"] or "daytime",
                weather=frame["weather"] or "clear",
                scene=frame["scene"] or "city street",
                stratum=stratum,
                occlusion_ratio=float(frame["occlusion_ratio"] or 0.0),
                batch_id=batch_id,
            )
            if annotators:
                attrs["annotators"] = annotators
            images_meta.append(dict(
                id=idx,
                file_name=name,
                width=w,
                height=h,
                sha256=sha,
                attributes=attrs,
            ))

            for src_wf, dst_wf in (("manual", "manual"), ("ai_prelabel", "ai_prelabel"), ("ai_human", "ai_assisted")):
                row = ann_rows[src_wf][frame["id"]]
                raw_boxes = json.loads(row["boxes_json"] or "[]")
                wf_anns[dst_wf].extend(_convert_boxes(
                    raw_boxes, idx, w, h, name, dst_wf,
                    require_score=(dst_wf == "ai_prelabel"),
                    start_id=len(wf_anns[dst_wf]) + 1,
                    clipped_log=clipped_log,
                ))
                if src_wf == "ai_prelabel":
                    inference_seconds += float(row["active_time_sec"] or 0.0)

        reference = dict(
            info=dict(
                dataset="BDD100K",
                split="final",
                source=source_label,
                status="reference_audited_from_main" if confirm_reference_audit else "reference_requires_audit",
                import_stats=dict(
                    golden_images=len(images_meta),
                    clipped_boxes=[c for c in clipped_log if c["workflow"] == "reference"],
                ),
            ),
            images=images_meta,
            categories=categories,
            annotations=ref_anns,
        )
        validate(reference)

        datasets = {"reference": reference}
        for dst_wf in ("manual", "ai_prelabel", "ai_assisted"):
            payload = dict(
                info=dict(
                    dataset="BDD100K",
                    workflow=dst_wf,
                    source=source_label,
                    import_stats=dict(
                        clipped_boxes=[c for c in clipped_log if c["workflow"] == dst_wf],
                    ),
                ),
                images=images_meta,
                categories=categories,
                annotations=wf_anns[dst_wf],
            )
            validate(payload, reference=reference, require_scores=(dst_wf == "ai_prelabel"))
            datasets[dst_wf] = payload

        val_reference = None
        if include_val:
            val_frames = con.execute(
                "SELECT * FROM image_frames WHERE split_role = 'pilot_val_200' ORDER BY id"
            ).fetchall()
            if not val_frames:
                raise ValueError("include_val=True requested but no pilot_val_200 frames exist")
            golden_names = {im["file_name"] for im in images_meta}
            golden_hashes = {im["sha256"] for im in images_meta}
            val_images = []
            val_anns = []
            for idx, frame in enumerate(val_frames, 1):
                name = frame["image_name"]
                if name in golden_names:
                    raise ValueError(f"Validation set overlaps golden image name: {name}")
                w, h = int(frame["width"]), int(frame["height"])
                raw_gt = json.loads(frame["gt_json"] or "[]")
                if gt_sealed is not None and raw_gt != gt_sealed.get(name, []):
                    raise ValueError(f"gt_json does not match gt_sealed.dat for val frame {name}")
                sha = _copy_verified_image(curated_images_dir / name, img_dst / name, w, h)
                if sha in golden_hashes:
                    raise ValueError(f"Validation set overlaps golden image SHA-256: {name}")
                converted_gt = _convert_boxes(
                    raw_gt, idx, w, h, name, "val_reference",
                    require_score=False, start_id=len(val_anns) + 1, clipped_log=clipped_log,
                )
                val_anns.extend(converted_gt)
                stratum = frame["stratum"] if frame["stratum"] in STRATA else classify_stratum(
                    dict(weather=frame["weather"], timeofday=frame["timeofday"]), converted_gt
                )
                val_images.append(dict(
                    id=idx,
                    file_name=name,
                    width=w,
                    height=h,
                    sha256=sha,
                    attributes=dict(
                        timeofday=frame["timeofday"] or "daytime",
                        weather=frame["weather"] or "clear",
                        scene=frame["scene"] or "city street",
                        stratum=stratum,
                        occlusion_ratio=float(frame["occlusion_ratio"] or 0.0),
                    ),
                ))
            val_reference = dict(
                info=dict(
                    dataset="BDD100K",
                    split="held_out_val",
                    source=source_label,
                    import_stats=dict(
                        val_images=len(val_images),
                        clipped_boxes=[c for c in clipped_log if c["workflow"] == "val_reference"],
                    ),
                ),
                images=val_images,
                categories=categories,
                annotations=val_anns,
            )
            validate(val_reference)

        timing_rows = []
        for row in assignments:
            member_id = int(row["member_id"])
            wf = "ai_assisted" if row["workflow"] == "ai_human" else "manual"
            batch_id = int(row["batch_id"])
            active = round(float(row["active_time_sec"] or 0.0), 2)
            if not math.isfinite(active) or active <= 0:
                raise ValueError(f"Invalid active_time_sec for A{member_id} {wf} batch {batch_id}")
            annotator = f"A{member_id}"
            block = f"main_{annotator}_{wf}_b{batch_id}"
            session_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"annotabench:main_200:{wf}:batch{batch_id}:{annotator}"))
            timing_rows.append(dict(
                session_id=session_id,
                annotator=annotator,
                workflow=wf,
                block=block,
                active_seconds=f"{active:.2f}",
                wall_seconds="", wall_source="unavailable",
            ))
    finally:
        con.close()

    out.mkdir(parents=True, exist_ok=True)
    for name, payload in datasets.items():
        write_json(out / f"{name}.json", payload)
    if val_reference is not None:
        write_json(out / "val_100.reference.json", val_reference)

    timings_path = out / "timings.csv"
    fields = ["session_id", "annotator", "workflow", "block", "active_seconds", "wall_seconds", "wall_source"]
    with timings_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(timing_rows)
    timing_details = timing_breakdown(timings_path)
    timing_totals = read_timings(timings_path)

    metadata = dict(
        manifest_sha256=digest(datasets["reference"]["images"]),
        predictions_sha256=digest(datasets["ai_prelabel"]),
        inference_seconds=round(inference_seconds, 4),
        checkpoint="yolo_kitti.pt (yolo-kitti-bdd5-cpu)",
        source=source_label,
        notes="Imported from main m49_portal.db; inference_seconds sums recorded Batch 2 durations.",
    )
    metadata_path = out / "ai_prelabel.json.metadata.json"
    write_json(metadata_path, metadata)

    base_cfg_path = ws / "configs" / "benchmark.json"
    benchmark_cfg = read_json(base_cfg_path) if base_cfg_path.is_file() else dict(
        tie_seeds=[17, 23, 31],
        correction_match_iou=0.5,
        geometry_pixels=1.0,
        bootstrap_samples=1000,
        currency="VND",
        protocol_version="proposal-0.1",
    )
    benchmark_cfg["data_kind"] = "real"
    benchmark_cfg["reference_audit_confirmed"] = bool(confirm_reference_audit)
    benchmark_cfg["timing_source"] = "m49_portal.db member_assignments.active_time_sec; wall time unavailable"
    if human_hourly_rate is not None:
        benchmark_cfg["human_hourly_rate"] = float(human_hourly_rate)
    if machine_hourly_rate is not None:
        benchmark_cfg["machine_hourly_rate"] = float(machine_hourly_rate)
    write_json(out / "benchmark_eval.json", benchmark_cfg)

    manifest = dict(
        source=source_label,
        db_sha256=file_hash(db_path),
        golden_images=len(datasets["reference"]["images"]),
        val_images=len(val_reference["images"]) if val_reference is not None else 0,
        val_overlap_checked=bool(val_reference is not None),
        box_counts={name: len(payload["annotations"]) for name, payload in datasets.items()},
        clipped_boxes=clipped_log,
        wall_time_available=False,
        timing_totals=timing_totals,
        inference_seconds=metadata["inference_seconds"],
    )
    write_json(out / "import_manifest.json", manifest)

    result_info = dict(
        output_dir=str(out),
        images_dir=str(img_dst),
        manifest=manifest,
        run_dir=None,
        run_id=None,
    )
    if evaluate:
        target_runs = Path(runs_dir).resolve() if runs_dir else (ws / "artifacts" / "runs").resolve()
        run_path = evaluate_run(
            datasets["reference"],
            {wf: datasets[wf] for wf in ("manual", "ai_prelabel", "ai_assisted")},
            target_runs,
            benchmark_cfg,
            timing_totals,
            metadata,
            timing_details=timing_details,
        )
        result_info["run_dir"] = str(run_path)
        result_info["run_id"] = run_path.name
    return result_info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-ref", default="origin/main")
    parser.add_argument("--source-dir")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--output-dir")
    parser.add_argument("--images-dir")
    parser.add_argument("--runs-dir")
    parser.add_argument("--no-include-val", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--confirm-reference-audit", action="store_true")
    parser.add_argument("--human-hourly-rate", type=float)
    parser.add_argument("--machine-hourly-rate", type=float)
    args = parser.parse_args(argv)

    ws = Path(args.workspace).resolve()
    out_dir = Path(args.output_dir) if args.output_dir else (ws / "artifacts" / "inputs" / "main_200")
    img_dir = Path(args.images_dir) if args.images_dir else (ws / "artifacts" / "images")
    runs_dir = Path(args.runs_dir) if args.runs_dir else (ws / "artifacts" / "runs")

    if args.source_dir:
        info = import_main_dataset(
            args.source_dir, out_dir, img_dir, workspace=ws,
            include_val=not args.no_include_val,
            confirm_reference_audit=args.confirm_reference_audit,
            human_hourly_rate=args.human_hourly_rate,
            machine_hourly_rate=args.machine_hourly_rate,
            source_label=f"local:{Path(args.source_dir).name}",
            evaluate=args.evaluate,
            runs_dir=runs_dir,
        )
    else:
        with tempfile.TemporaryDirectory() as tmp:
            extracted = _extract_main_data_from_git(args.git_ref, tmp, workspace=ws)
            info = import_main_dataset(
                extracted, out_dir, img_dir, workspace=ws,
                include_val=not args.no_include_val,
                confirm_reference_audit=args.confirm_reference_audit,
                human_hourly_rate=args.human_hourly_rate,
                machine_hourly_rate=args.machine_hourly_rate,
                source_label=args.git_ref,
                evaluate=args.evaluate,
                runs_dir=runs_dir,
            )
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

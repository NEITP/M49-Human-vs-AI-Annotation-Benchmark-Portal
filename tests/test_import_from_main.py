"""Unit tests for importing main-branch 200/200 data and --local-review mode."""
import base64
import importlib.util
import json
import sqlite3
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import annotabench.api as api
from annotabench.data import read_json, validate

REPO = Path(__file__).resolve().parents[1]


def _load_tool(name):
    path = REPO / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"tool_{name}_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _create_mini_main_source(root):
    src = root / "main_data"
    img_dir = src / "curated" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    for fname, color in (("g1.jpg", "gray"), ("g2.jpg", "navy"), ("v1.jpg", "olive")):
        Image.new("RGB", (100, 80), color).save(img_dir / fname, format="JPEG")

    gt_g1 = [{"id": "gt_0", "label": "car", "bbox": [10.0, 10.0, 50.0, 40.0], "confidence": 1.0, "occluded": False, "truncated": False}]
    gt_g2 = [{"id": "gt_0", "label": "traffic_light", "bbox": [70.0, 5.0, 82.0, 25.0], "confidence": 1.0, "occluded": False, "truncated": False}]
    gt_v1 = [{"id": "gt_0", "label": "pedestrian", "bbox": [20.0, 20.0, 35.0, 60.0], "confidence": 1.0, "occluded": False, "truncated": False}]

    sealed = {"g1.jpg": gt_g1, "g2.jpg": gt_g2, "v1.jpg": gt_v1}
    (src / "gt_sealed.dat").write_bytes(base64.b64encode(zlib.compress(json.dumps(sealed).encode("utf-8"))))

    db_path = src / "m49_portal.db"
    con = sqlite3.connect(str(db_path))
    con.executescript(
        """
        CREATE TABLE image_frames (
            id INTEGER PRIMARY KEY,
            image_name TEXT UNIQUE NOT NULL,
            width INTEGER,
            height INTEGER,
            split_role TEXT,
            batch_id INTEGER,
            stratum TEXT,
            weather TEXT,
            timeofday TEXT,
            scene TEXT,
            occlusion_ratio REAL,
            gt_json TEXT
        );
        CREATE TABLE frame_annotations (
            id INTEGER PRIMARY KEY,
            frame_id INTEGER NOT NULL,
            workflow TEXT NOT NULL,
            annotator_name TEXT,
            prior_time_sec REAL,
            active_time_sec REAL,
            boxes_json TEXT
        );
        CREATE TABLE member_assignments (
            id INTEGER PRIMARY KEY,
            member_id INTEGER NOT NULL,
            member_name TEXT NOT NULL,
            role_title TEXT,
            workflow TEXT NOT NULL,
            batch_id INTEGER NOT NULL,
            image_count INTEGER,
            status TEXT,
            cvat_task_id INTEGER,
            cvat_job_url TEXT,
            prior_time_sec REAL,
            active_time_sec REAL
        );
        """
    )
    con.execute(
        "INSERT INTO image_frames VALUES (1, 'g1.jpg', 100, 80, 'golden_100', 1, 'day_clear', 'clear', 'daytime', 'city', 0.0, ?)",
        (json.dumps(gt_g1),),
    )
    con.execute(
        "INSERT INTO image_frames VALUES (2, 'g2.jpg', 100, 80, 'golden_100', 1, 'night_clear', 'clear', 'night', 'city', 0.0, ?)",
        (json.dumps(gt_g2),),
    )
    con.execute(
        "INSERT INTO image_frames VALUES (3, 'v1.jpg', 100, 80, 'pilot_val_200', 1, 'day_clear', 'clear', 'daytime', 'city', 0.0, ?)",
        (json.dumps(gt_v1),),
    )

    # g1 has boxes across all 3 workflows (including 1 out-of-bounds box in ai_human); g2 is 0-bbox.
    manual_g1 = [{"id": "1", "label": "car", "bbox": [11.0, 11.0, 49.0, 39.0], "confidence": 1.0}]
    ai_g1 = [{"id": "2", "label": "car", "bbox": [10.0, 10.0, 48.0, 38.0], "confidence": 0.91}]
    assisted_g1 = [{"id": "3", "label": "heavy_vehicle", "bbox": [80.0, -1.5, 110.0, 70.0], "confidence": 1.0}]

    ann_rows = [
        (1, 1, "manual", "Real Name One", 5.0, 20.0, json.dumps(manual_g1)),
        (2, 1, "ai_prelabel", "yolo-kitti-bdd5-cpu", 0.12, 0.12, json.dumps(ai_g1)),
        (3, 1, "ai_human", "Real Name One", 0.0, 10.0, json.dumps(assisted_g1)),
        (4, 2, "manual", "Real Name One", 2.0, 5.0, "[]"),
        (5, 2, "ai_prelabel", "yolo-kitti-bdd5-cpu", 0.12, 0.12, "[]"),
        (6, 2, "ai_human", "Real Name One", 0.0, 3.0, "[]"),
    ]
    con.executemany("INSERT INTO frame_annotations VALUES (?, ?, ?, ?, ?, ?, ?)", ann_rows)
    con.executemany(
        "INSERT INTO member_assignments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 1, "Private Name", "user@example.invalid - Lead", "manual", 1, 2, "completed", 6, "https://cvat.invalid/tasks/6/jobs/26", 7.0, 25.0),
            (2, 1, "Private Name", "user@example.invalid - Lead", "ai_human", 1, 2, "completed", 9, "https://cvat.invalid/tasks/9/jobs/32", 0.0, 13.0),
        ],
    )
    con.commit()
    con.close()
    return src


def test_import_main_dataset_and_evaluate(tmp_path):
    importer = _load_tool("import_from_main")
    src = _create_mini_main_source(tmp_path)
    out = tmp_path / "inputs"
    imgs = tmp_path / "images"
    runs = tmp_path / "runs"

    info = importer.import_main_dataset(
        src, out, imgs, workspace=REPO,
        include_val=True, confirm_reference_audit=True,
        human_hourly_rate=100000, machine_hourly_rate=10000,
        source_label="unit_test", evaluate=True, runs_dir=runs,
    )
    assert info["manifest"]["golden_images"] == 2
    assert info["manifest"]["val_images"] == 1
    assert info["manifest"]["val_overlap_checked"] is True
    assert info["manifest"]["inference_seconds"] == pytest.approx(0.24)
    assert len(info["manifest"]["clipped_boxes"]) == 1

    ref = validate(read_json(out / "reference.json"))
    assert ref["images"][0]["attributes"]["annotators"] == {"manual": "A1", "ai_assisted": "A1"}
    assert ref["images"][0]["attributes"]["batch_id"] == 1
    manual = validate(read_json(out / "manual.json"), reference=ref)
    ai = validate(read_json(out / "ai_prelabel.json"), reference=ref, require_scores=True)
    assisted = validate(read_json(out / "ai_assisted.json"), reference=ref)
    validate(read_json(out / "val_100.reference.json"))

    assert manual["annotations"][0]["bbox"] == [11.0, 11.0, 38.0, 28.0]
    assert ai["annotations"][0]["score"] == pytest.approx(0.91)
    assert assisted["annotations"][0]["bbox"] == [80.0, 0.0, 20.0, 70.0]
    assert assisted["annotations"][0]["attributes"] == {"clipped": True}

    timings_text = (out / "timings.csv").read_text(encoding="utf-8")
    assert "A1" in timings_text and "ai_assisted" in timings_text
    for sensitive in ("Private Name", "user@example.invalid", "cvat.invalid", "Real Name One"):
        assert sensitive not in timings_text

    result = read_json(Path(info["run_dir"]) / "result.json")
    assert result["data_kind"] == "real"
    assert not info["manifest"]["wall_time_available"]
    details = result["timing_breakdown"]
    assert details["wall_totals"]["manual"] is None
    assert details["by_annotator"]["A1"]["ai_assisted"]["wall_seconds"] is None
    assert all(b["wall_seconds"] is None for b in details["by_block"].values())
    assert result["metrics"]["manual"]["resources"]["human_active_seconds"] == pytest.approx(25.0)
    assert result["metrics"]["ai_assisted"]["resources"]["human_active_seconds"] == pytest.approx(13.0)


@pytest.mark.parametrize("bad_case", ["missing_audit", "missing_image", "sealed_mismatch", "degenerate_box", "val_overlap"])
def test_import_main_fail_closed(tmp_path, bad_case):
    importer = _load_tool("import_from_main")
    src = _create_mini_main_source(tmp_path)
    out = tmp_path / "out"
    imgs = tmp_path / "imgs"

    if bad_case == "missing_audit":
        with pytest.raises(ValueError, match="confirm-reference-audit"):
            importer.import_main_dataset(src, out, imgs, workspace=REPO, evaluate=True, confirm_reference_audit=False)
        return
    if bad_case == "missing_image":
        (src / "curated/images/g2.jpg").unlink()
        with pytest.raises(FileNotFoundError):
            importer.import_main_dataset(src, out, imgs, workspace=REPO)
        return

    if bad_case == "val_overlap":
        (src / "curated/images/v1.jpg").write_bytes((src / "curated/images/g1.jpg").read_bytes())
        with pytest.raises(ValueError, match="overlaps"):
            importer.import_main_dataset(src, out, imgs, workspace=REPO)
        return

    con = sqlite3.connect(str(src / "m49_portal.db"))
    if bad_case == "sealed_mismatch":
        con.execute("UPDATE image_frames SET gt_json = '[]' WHERE id = 1")
    elif bad_case == "degenerate_box":
        bad = json.dumps([{"id": "1", "label": "car", "bbox": [60.0, 10.0, 40.0, 30.0], "confidence": 1.0}])
        con.execute("UPDATE frame_annotations SET boxes_json = ? WHERE id = 1", (bad,))
    con.commit()
    con.close()

    with pytest.raises(ValueError):
        importer.import_main_dataset(src, out, imgs, workspace=REPO)


def test_local_review_loopback_readonly_exposes_real_runs(tmp_path, monkeypatch):
    serve = _load_tool("serve")
    for host in ("0.0.0.0", "192.168.1.10"):
        with pytest.raises(ValueError, match="loopback"):
            serve.configure_local_review_env(host, tmp_path / "runs", tmp_path / "imgs")

    importer = _load_tool("import_from_main")
    src = _create_mini_main_source(tmp_path)
    out = tmp_path / "inputs"
    imgs = tmp_path / "images"
    runs = tmp_path / "runs"
    info = importer.import_main_dataset(
        src, out, imgs, workspace=REPO, confirm_reference_audit=True, evaluate=True, runs_dir=runs
    )
    run_id = info["run_id"]

    env = serve.configure_local_review_env("127.0.0.1", runs, imgs)
    assert env["ANNOTABENCH_LOCAL_REVIEW"] == "1"
    monkeypatch.setenv("ANNOTABENCH_LOCAL_REVIEW", "1")
    monkeypatch.delenv("ANNOTABENCH_DEMO", raising=False)
    monkeypatch.setattr(api, "ROOT", runs)
    monkeypatch.setattr(api, "IMAGES", imgs)
    monkeypatch.setattr(api, "AUTOMATION", tmp_path / "automation")
    monkeypatch.setattr(api, "identity_for_request", lambda request: None)

    with TestClient(api.app) as client:
        assert client.get("/health").json()["local_review_mode"] is True
        assert client.get("/auth/me").json()["username"] == "local_reviewer"
        assert client.get("/runs").json() == [{"run_id": run_id, "data_kind": "real"}]
        for route in ("/", f"/runs/{run_id}/metrics", f"/runs/{run_id}/images",
                      f"/runs/{run_id}/images/1", f"/runs/{run_id}/images/1/file"):
            assert client.get(route).status_code == 200, route
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            resp = client.request(method, "/automation/telemetry/pilot/sync", json={})
            assert resp.status_code == 403
            assert resp.json()["detail"] == "Local review mode is read-only"
        for route in ("/automation/reference", "/automation/reference/pilot", "/reference.html", "/reference.js"):
            assert client.get(route).status_code == 403
        assert client.get("/", headers={"X-Forwarded-For": "100.64.0.2"}, follow_redirects=False).status_code == 303
        assert client.get("/runs", headers={"X-Forwarded-For": "100.64.0.2"}).status_code == 401

        # Demo mode overrides local review if both env vars are set.
        monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
        assert client.get("/runs").json() == []
        assert client.get(f"/runs/{run_id}/metrics").status_code == 403

        monkeypatch.delenv("ANNOTABENCH_DEMO")
        monkeypatch.delenv("ANNOTABENCH_LOCAL_REVIEW")
        assert client.get("/runs").status_code == 401
        assert client.get("/", follow_redirects=False).status_code == 303

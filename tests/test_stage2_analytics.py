"""Tests for Stage 2 diagnostics, multi-run comparison, integrity verification, and Markdown report export."""
import importlib.util
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from annotabench import access, api
from annotabench.data import CLASSES, digest, write_json
from annotabench.pipeline import evaluate_run

REPO = Path(__file__).resolve().parents[1]


def _load_fixture_tool():
    spec = importlib.util.spec_from_file_location("create_fixture", REPO / "tools/create_fixture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_dataset(boxes):
    categories = [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
    images = [dict(id=1, file_name="a.png", width=640, height=360, attributes=dict(stratum="day_clear", annotators=dict(manual="A1", ai_assisted="A2")))]
    anns = [
        dict(id=i, image_id=1, category_id=cid, bbox=bbox, area=bbox[2] * bbox[3], iscrowd=0, **extra)
        for i, (cid, bbox, extra) in enumerate(boxes, 1)
    ]
    return dict(info=dict(dataset="synthetic", split="pilot"), images=images, categories=categories, annotations=anns)


def test_diagnostics_confusion_matrix_scales_and_hardest_images():
    from annotabench.diagnostics import compute_diagnostics

    ref = _make_dataset([
        (1, [10, 10, 20, 20], {}),       # small car (area 400)
        (2, [100, 50, 50, 50], {}),      # medium heavy_vehicle (area 2500)
        (3, [250, 50, 120, 120], {}),    # large pedestrian (area 14400)
    ])
    # Prediction: small car matched TP, heavy_vehicle misclassified as car (confusion!), pedestrian missed (FN), extra background traffic_light (FP)
    pred_pre = _make_dataset([
        (1, [10, 10, 20, 20], {"score": 0.95}),
        (1, [100, 50, 50, 50], {"score": 0.85}),
        (5, [500, 10, 30, 30], {"score": 0.65}),
    ])
    pred_manual = deepcopy(ref)
    pred_assisted = deepcopy(ref)
    diag = compute_diagnostics(ref, dict(manual=pred_manual, ai_prelabel=pred_pre, ai_assisted=pred_assisted))

    cm = diag["confusion_matrix"]["ai_prelabel"]
    # Ground truth car (idx 0) predicted as car (idx 0) == 1
    assert cm["matrix"][0][0] == 1
    # Ground truth heavy_vehicle (idx 1) predicted as car (idx 0) == 1
    assert cm["matrix"][1][0] == 1
    # Ground truth pedestrian (idx 2) missed == 1
    assert cm["missed"][2] == 1
    # Extra background traffic_light (idx 4) == 1
    assert cm["extra"][4] == 1

    scales = diag["by_scale"]["ai_prelabel"]
    assert scales["small"]["tp"] == 1 and scales["small"]["fp"] == 1 and scales["small"]["f1"] == pytest.approx(2 / 3)
    assert scales["medium"]["fn"] == 1 and scales["medium"]["fp"] == 1
    assert scales["large"]["fn"] == 1 and scales["large"]["recall"] == 0.0

    # Top confusions must list heavy_vehicle -> car
    assert any(c["true_class"] == "heavy_vehicle" and c["predicted_class"] == "car" and c["count"] == 1 for c in diag["top_confusions"]["ai_prelabel"])
    assert len(diag["hardest_images"]["ai_prelabel"]) == 1


def test_verify_run_integrity_and_cli_detect_tampering(tmp_path):
    from annotabench.diagnostics import verify_run_integrity

    run_dir = _load_fixture_tool().create_fixture(tmp_path / "demo")
    ok = verify_run_integrity(run_dir)
    assert ok["verdict"] == "VERIFIED"
    assert ok["verified"] is True
    assert all(ok["layers"].values())
    assert ok["mismatches"] == []

    # CLI exits 0 when verified
    proc = subprocess.run([sys.executable, "-m", "annotabench.cli", "verify-run", "--run-dir", str(run_dir)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["verdict"] == "VERIFIED"

    # Tamper manual.json directly -> must detect MISMATCH immediately
    manual_path = run_dir / "manual.json"
    original_manual = manual_path.read_text(encoding="utf-8")
    tampered = json.loads(original_manual)
    tampered["annotations"][0]["bbox"][0] += 5
    manual_path.write_text(json.dumps(tampered), encoding="utf-8")

    bad = verify_run_integrity(run_dir)
    assert bad["verdict"] == "MISMATCH"
    assert bad["verified"] is False
    assert bad["layers"]["artifact_hashes_match"] is False
    assert any("manual" in m for m in bad["mismatches"])

    proc_bad = subprocess.run([sys.executable, "-m", "annotabench.cli", "verify-run", "--run-dir", str(run_dir)], capture_output=True, text=True)
    assert proc_bad.returncode != 0

    # Restore and verify recovery
    manual_path.write_text(original_manual, encoding="utf-8")
    assert verify_run_integrity(run_dir)["verdict"] == "VERIFIED"


def test_endpoints_diagnostics_compare_verify_report_and_rbac(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo"
    fixture_mod = _load_fixture_tool()
    run1 = fixture_mod.create_fixture(demo_root)
    run2 = fixture_mod.create_fixture(demo_root, second_scenario=True)
    assert run1.name != run2.name

    monkeypatch.setattr(api, "ROOT", demo_root / "runs")
    monkeypatch.setattr(api, "IMAGES", demo_root / "images")
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A5", username="demo_viewer", id=0, csrf=""))

    # Add a fake real run to verify demo mode isolation on /runs/compare and /diagnostics
    real_id = "d" * 64
    write_json(demo_root / "runs" / real_id / "result.json", dict(run_id=real_id, data_kind="real"))

    client = TestClient(api.app)

    # Diagnostics
    diag_res = client.get(f"/runs/{run1.name}/diagnostics")
    assert diag_res.status_code == 200
    diag = diag_res.json()
    assert set(diag["confusion_matrix"]) == {"manual", "ai_prelabel", "ai_assisted"}
    assert set(diag["by_scale"]) == {"manual", "ai_prelabel", "ai_assisted"}

    # Compare two synthetic runs
    cmp_res = client.get(f"/runs/compare?baseline={run1.name}&candidate={run2.name}")
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["baseline_run_id"] == run1.name
    assert cmp_data["candidate_run_id"] == run2.name
    assert "provenance_diff" in cmp_data
    assert "workflows" in cmp_data

    # Demo isolation: comparing with a real run must fail with 403
    assert client.get(f"/runs/compare?baseline={run1.name}&candidate={real_id}").status_code == 403
    assert client.get(f"/runs/{real_id}/diagnostics").status_code == 403
    assert client.get(f"/runs/{real_id}/verify").status_code == 403
    assert client.get(f"/runs/{real_id}/report.md").status_code == 403

    # Verify endpoint
    ver_res = client.get(f"/runs/{run1.name}/verify")
    assert ver_res.status_code == 200
    assert ver_res.json()["verdict"] == "VERIFIED"

    # Markdown report
    md_res = client.get(f"/runs/{run1.name}/report.md")
    assert md_res.status_code == 200
    assert "text/markdown" in md_res.headers["content-type"]
    md = md_res.text
    assert run1.name in md
    assert "Manual" in md and "AI-assisted" in md and "Provenance" in md

    # Annotator A1 must be blocked (403) on all new endpoints when demo mode is off
    monkeypatch.delenv("ANNOTABENCH_DEMO")
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A1", username="alice", id=11, csrf="c"))
    for path in (
        f"/runs/{run1.name}/diagnostics",
        f"/runs/compare?baseline={run1.name}&candidate={run2.name}",
        f"/runs/{run1.name}/verify",
        f"/runs/{run1.name}/report.md",
    ):
        assert client.get(path).status_code == 403, path


def test_diagnostics_lru_cache_invalidation_and_no_store(tmp_path, monkeypatch):
    import os
    from annotabench import diagnostics as diag_mod

    demo_root = tmp_path / "demo"
    fixture_mod = _load_fixture_tool()
    run1 = fixture_mod.create_fixture(demo_root)
    run2 = fixture_mod.create_fixture(demo_root, second_scenario=True)

    monkeypatch.setattr(api, "ROOT", demo_root / "runs")
    monkeypatch.setattr(api, "IMAGES", demo_root / "images")
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A5", username="demo_viewer", id=0, csrf=""))
    api._cached_diagnostics.cache_clear()

    calls = 0
    orig = diag_mod.compute_diagnostics

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(diag_mod, "compute_diagnostics", counted)
    client = TestClient(api.app)

    r1 = client.get(f"/runs/{run1.name}/diagnostics")
    r2 = client.get(f"/runs/{run1.name}/diagnostics")
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json() == r2.json()
    assert calls == 1

    # Modifying manual.json invalidates cache and refreshes results
    manual_path = run1 / "manual.json"
    before = manual_path.stat()
    manual_data = json.loads(manual_path.read_text(encoding="utf-8"))
    if manual_data["annotations"]:
        manual_data["annotations"].pop(0)
    manual_path.write_text(json.dumps(manual_data), encoding="utf-8")
    os.utime(manual_path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))

    r3 = client.get(f"/runs/{run1.name}/diagnostics")
    assert r3.status_code == 200
    assert calls == 2

    # Ensure Cache-Control: no-store on all new endpoints
    for path in (
        f"/runs/compare?baseline={run1.name}&candidate={run2.name}",
        f"/runs/{run1.name}/diagnostics",
        f"/runs/{run1.name}/verify",
        f"/runs/{run1.name}/report.md",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert resp.headers.get("cache-control") == "no-store", path

"""Bảo vệ cách ly demo tổng hợp và hợp đồng đánh giá AI độc lập.

Synthetic preview isolation and standalone AI evaluation contracts."""
import ast
from copy import deepcopy
import importlib.util
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from starlette.requests import Request

from annotabench import api, pipeline
from annotabench.data import digest, read_json, write_json
from annotabench.evaluation import coco_ap, quality

REPO = Path(__file__).resolve().parents[1]


# Nạp công cụ theo đường dẫn repo để kiểm tra đúng module đang phát triển.
def tool(name):
    path = REPO / "tools" / f"{name}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if name in ("create_fixture", "serve"):
        expected = "create_fixture" if name == "create_fixture" else "configure_demo_env"
        assert any(isinstance(node, ast.FunctionDef) and node.name == expected for node in tree.body)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Tạo fixture demo trong thư mục tạm, tách khỏi dữ liệu thật.
@pytest.fixture
def demo(tmp_path):
    root = tmp_path / "demo"
    run = tool("create_fixture").create_fixture(root)
    return root, run


# Chỉ kiểm kê metadata để chứng minh tạo demo không đổi artifact có sẵn.
def test_fixture_is_rich_deterministic_and_isolated(tmp_path, monkeypatch):
    # Inventory metadata only: never read credentials or other real artifacts.
    def inventory():
        return {str(p): (p.stat().st_size, p.stat().st_mtime_ns)
                for p in (REPO / "artifacts").rglob("*") if p.is_file()}
    before = inventory()
    monkeypatch.chdir(tmp_path)
    module = tool("create_fixture")
    run = module.create_fixture(tmp_path / "demo")
    assert run == module.create_fixture(tmp_path / "demo")
    assert inventory() == before
    assert not (tmp_path / "artifacts").exists()
    root = tmp_path / "demo"
    assert len(list((root / "images").glob("*.png"))) == 4
    ref = read_json(root / "fixture/reference.json")
    assert [im["attributes"]["timeofday"] for im in ref["images"]].count("daytime") == 2
    assert [im["attributes"]["timeofday"] for im in ref["images"]].count("night") == 2
    assert sum(not any(a["image_id"] == im["id"] for a in ref["annotations"])
               for im in ref["images"]) == 1
    for name in ("reference", "manual", "ai_prelabel", "ai_assisted"):
        assert {a["category_id"] for a in read_json(root / f"fixture/{name}.json")["annotations"]} == {1, 2, 3, 4, 5}
    prediction = read_json(root / "fixture/ai_prelabel.json")
    seed = read_json(root / "fixture/ai_prelabel_seed.json")
    assert seed == pipeline.filter_predictions(prediction, ref, 0.25)
    assert min(a["score"] for a in prediction["annotations"]) == 0.08
    assert max(a["score"] for a in prediction["annotations"]) == 0.95
    result = read_json(run / "result.json")
    assert result["data_kind"] == "synthetic_fixture"
    assert result["ai_prelabel_operating"] == quality(ref, seed)
    assert result["timing_breakdown"]["session_count"] == 8
    assert set(result["timing_breakdown"]["by_annotator"]) == {"A1", "A2", "A3", "A4"}
    assert len(result["timing_breakdown"]["by_block"]) == 8
    assert set(result["metrics"]["manual"]["by_timeofday"]) == {"daytime", "night"}
    for key in ("deleted", "class_changed", "geometry_changed", "added"):
        assert result["correction"][key] > 0
    assert result["provenance"]["inference_metadata"]["manifest_sha256"] == digest(ref["images"])
    assert result["provenance"]["inference_metadata"]["predictions_sha256"] == digest(prediction)
    assert pipeline.read_timings(root / "fixture/timings.csv") == result["timing_breakdown"]["totals"]


# Demo phải chỉ đọc, ẩn run thật và chặn truy cập ngoài phạm vi cho phép.
def test_demo_loopback_readonly_and_real_runs_hidden(demo, monkeypatch):
    root, run = demo
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    monkeypatch.setattr(api, "ROOT", root / "runs")
    monkeypatch.setattr(api, "IMAGES", root / "images")
    monkeypatch.setattr(api, "AUTOMATION", root / "automation")
    monkeypatch.setattr(api, "identity_for_request", lambda request: None)
    real_id = "f" * 64
    write_json(root / "runs" / real_id / "result.json", dict(data_kind="real"))
    with TestClient(api.app) as client:
        assert client.get("/health").json()["demo_mode"] is True
        for path in ("/", "/index.html", "/app.js", "/auth.js", "/style.css", "/auth/me",
                     f"/runs/{run.name}/metrics", f"/runs/{run.name}/images/1/file"):
            assert client.get(path).status_code == 200, path
        assert client.get("/auth/me").json()["username"] == "demo_viewer"
        demo_runs = client.get("/runs").json()
        assert len(demo_runs) == 1
        assert demo_runs[0]["run_id"] == run.name
        assert demo_runs[0]["data_kind"] == "synthetic_fixture"
        for suffix in ("metrics", "images", "images/1", "images/1/file"):
            assert client.get(f"/runs/{real_id}/{suffix}").status_code == 403
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            for path in ("/automation/telemetry/pilot/sync", "/automation/audit/pilot", "/automation/final-lock", "/auth/logout", "/auth/login"):
                response = client.request(method, path, json={})
                assert response.status_code == 403
                assert response.json()["detail"] == "Demo mode is read-only"
        for path in ("/automation/reference", "/automation/reference/pilot", "/automation/reference/pilot/1/file", "/reference.html", "/reference.js"):
            assert client.get(path).status_code == 403
        for path in ("/", "/runs"):
            assert client.get(path, headers={"X-Forwarded-For": "100.64.0.2"}, follow_redirects=False).status_code in (401, 303)
        monkeypatch.delenv("ANNOTABENCH_DEMO")
        assert client.get("/health").json()["demo_mode"] is False
        assert client.get("/runs").status_code == 401
        assert client.get("/", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("host,forwarded,enabled,expected", [
    ("127.0.0.1", False, "1", True), ("::1", False, "1", True),
    ("localhost", False, "1", True), ("testclient", False, "1", True),
    ("100.64.0.2", False, "1", False), (None, False, "1", False),
    ("127.0.0.1", True, "1", False), ("127.0.0.1", False, "0", False),
])
def test_demo_request_gate(host, forwarded, enabled, expected, monkeypatch):
    monkeypatch.setenv("ANNOTABENCH_DEMO", enabled)
    request = Request(dict(type="http", client=(host, 123) if host else None,
                           headers=[(b"x-forwarded-for", b"")] if forwarded else []))
    assert api.is_demo_request(request) is expected


def test_serve_demo_env(tmp_path):
    serve = tool("serve")
    for host in ("0.0.0.0", "192.168.1.5"):
        with pytest.raises(ValueError, match="loopback"):
            serve.configure_demo_env(host, tmp_path / "rejected")
    assert not (tmp_path / "rejected").exists()
    root = tmp_path / "demo"
    env = serve.configure_demo_env("127.0.0.1", root)
    assert env["ANNOTABENCH_DEMO"] == "1"
    for key, folder in (("RUNS", "runs"), ("IMAGES", "images"), ("AUTOMATION", "automation")):
        assert Path(env["ANNOTABENCH_" + key]) == root / folder


def test_local_review_loopback_readonly_exposes_real_runs(demo, tmp_path, monkeypatch):
    serve = tool("serve")
    for host in ("0.0.0.0", "192.168.1.10"):
        with pytest.raises(ValueError, match="loopback"):
            serve.configure_local_review_env(host, tmp_path / "runs", tmp_path / "imgs")

    demo_root, demo_run = demo
    runs = tmp_path / "runs"
    imgs = demo_root / "images"
    real_id = "e" * 64
    real_dir = runs / real_id
    real_dir.mkdir(parents=True)
    for fname in ("reference.json", "manual.json", "ai_prelabel.json", "ai_assisted.json"):
        (real_dir / fname).write_bytes((demo_run / fname).read_bytes())
    result = read_json(demo_run / "result.json")
    result["run_id"] = real_id
    result["data_kind"] = "real"
    write_json(real_dir / "result.json", result)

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
        listed = client.get("/runs").json()
        assert len(listed) == 1
        assert listed[0]["run_id"] == real_id
        assert listed[0]["data_kind"] == "real"
        for route in ("/", f"/runs/{real_id}/metrics", f"/runs/{real_id}/images",
                      f"/runs/{real_id}/images/1", f"/runs/{real_id}/images/1/file"):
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
        assert client.get(f"/runs/{real_id}/metrics").status_code == 403

        monkeypatch.delenv("ANNOTABENCH_DEMO")
        monkeypatch.delenv("ANNOTABENCH_LOCAL_REVIEW")
        assert client.get("/runs").status_code == 401
        assert client.get("/", follow_redirects=False).status_code == 303


# Tạo fixture không được ghi đè dữ liệu đã có.
def test_fixture_preserves_existing_data(tmp_path):
    module = tool("create_fixture")
    unrelated = tmp_path / "real"
    unrelated.mkdir()
    original = unrelated / "human.json"
    original.write_bytes(b"human annotation")
    with pytest.raises(ValueError, match="empty or an existing synthetic"):
        module.create_fixture(unrelated)
    assert list(unrelated.iterdir()) == [original]
    assert original.read_bytes() == b"human annotation"
    root = tmp_path / "demo"
    module.create_fixture(root)
    protected = root / "fixture/manual.json"
    protected.write_bytes(b"edited by human")
    with pytest.raises(ValueError, match="Refusing to overwrite"):
        module.create_fixture(root)
    assert protected.read_bytes() == b"edited by human"


def test_nonloopback_demo_keeps_authentication(monkeypatch):
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    monkeypatch.setattr(api, "identity_for_request", lambda request: None)
    with TestClient(api.app, client=("192.168.1.5", 123)) as client:
        assert client.get("/runs").status_code == 401
        assert client.get("/", follow_redirects=False).status_code == 303


# Lọc seed phải giữ bộ confidence đầy đủ dành cho AP.
def test_prelabel_filter_keeps_full_ap_input(demo, tmp_path):
    root, _ = demo
    reference = read_json(root / "fixture/reference.json")
    prediction = read_json(root / "fixture/ai_prelabel.json")
    original = deepcopy(prediction)
    result = pipeline.evaluate_prelabel(reference, prediction, tmp_path / "ai.json",
        dict(data_kind="synthetic_fixture", tie_seeds=[17]), seed_conf=0.25)
    assert prediction == original
    assert result["operating_point"]["box_count"] == len(prediction["annotations"]) - 1
    assert result["metrics"]["overall"]["fp"] == result["operating_point"]["metrics"]["overall"]["fp"] + 1
    assert result["metrics"]["coco_ap"] == coco_ap(reference, prediction, human=False, seed=17)


def test_prelabel_atomic_failure_preserves_output(dataset, tmp_path, monkeypatch):
    reference, prediction = dataset
    output = tmp_path / "evaluation.json"
    output.write_bytes(b"previous evaluation")
    original_write = pipeline.write_json

    def interrupted(path, value):
        original_write(path, value)
        raise OSError("simulated write failure")

    monkeypatch.setattr(pipeline, "write_json", interrupted)
    with pytest.raises(OSError, match="simulated"):
        pipeline.evaluate_prelabel(reference, prediction, output, dict(data_kind="synthetic_fixture", tie_seeds=[17]))
    assert output.read_bytes() == b"previous evaluation"
    assert not output.with_suffix(".json.tmp").exists()


# Dựng ảnh và nhãn nhỏ cho đánh giá AI độc lập trên dữ liệu tổng hợp.
@pytest.fixture(params=["BDD100K", "KITTI"])
def dataset(request, tmp_path, demo):
    if request.param == "BDD100K":
        reference = read_json(demo[0] / "fixture/reference.json")
        reference["info"]["dataset"] = "BDD100K"
    else:
        labels, images = tmp_path / "label_2", tmp_path / "image_2"
        labels.mkdir()
        images.mkdir()
        Image.new("RGB", (32, 24)).save(images / "000001.png")
        (labels / "000001.txt").write_text("Car 0 0 0 1 2 15 12 1 2 3 4 5 6 0\n", encoding="utf-8")
        outputs = pipeline.prepare_kitti(labels, images, tmp_path / "kitti", 1, 0)
        reference = read_json(outputs["pilot"])
    prediction = deepcopy(reference)
    for annotation in prediction["annotations"]:
        annotation["score"] = 0.9
    return reference, prediction


# Đối chiếu đầu ra đánh giá độc lập và CLI, kể cả đầu vào lỗi.
def test_standalone_evaluation_and_cli(dataset, tmp_path):
    reference, prediction = dataset
    config = dict(data_kind="real", reference_audit_confirmed=True, tie_seeds=[17, 23])
    metadata = dict(manifest_sha256=digest(reference["images"]),
                    predictions_sha256=digest(prediction), inference_seconds=0.125)
    output = tmp_path / "results" / "prelabel.json"
    result = pipeline.evaluate_prelabel(reference, prediction, output, config, metadata, 0.25)
    assert result == read_json(output)
    assert not output.with_suffix(".tmp").exists()
    assert result["mode"] == "ai_prelabel_only" and result["human_work_claimed"] is False
    assert result["dataset"] == reference["info"]["dataset"]
    assert result["unsupported_classes"] == (["traffic_light"] if result["dataset"] == "KITTI" else [])
    assert result["metrics"]["coco_ap"] == coco_ap(reference, prediction, human=False, seed=17)
    assert result["metrics"]["map_tie_sensitivity"]["seeds"] == [17, 23]
    assert result["operating_point"] == dict(seed_conf=0.25, box_count=len(prediction["annotations"]), metrics=quality(reference, prediction))
    assert set(result["provenance"]) >= {"reference", "ai_prelabel", "config", "inference_metadata", "evaluator_source_sha256", "environment"}
    assert result["limitations"]
    assert "run_id" not in result and "manual" not in result["metrics"]
    assert pipeline.evaluate_prelabel(reference, prediction, output, config)["operating_point"] is None
    paths = {}
    for name, data in (("reference", reference), ("prediction", prediction), ("config", config), ("metadata", metadata)):
        paths[name] = tmp_path / f"{name}.json"
        write_json(paths[name], data)
    command = [sys.executable, "-m", "annotabench.cli", "evaluate-prelabel", "--reference", str(paths["reference"]),
               "--ai-prelabel", str(paths["prediction"]), "--config", str(paths["config"]), "--output", str(output),
               "--inference-metadata", str(paths["metadata"]), "--seed-conf", "0.25"]
    completed = subprocess.run(command, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    assert read_json(output) == result


@pytest.mark.parametrize("bad", ["audit", "kind", "ties", "manifest", "prediction", "duration", "nan", "missing_metadata", "scores", "seed"])
def test_prelabel_rejects_invalid_inputs(dataset, tmp_path, bad):
    reference, prediction = dataset
    config = dict(data_kind="synthetic_fixture", tie_seeds=[17])
    metadata = dict(manifest_sha256=digest(reference["images"]), predictions_sha256=digest(prediction), inference_seconds=1)
    seed = None
    if bad == "audit":
        config["data_kind"] = "real"
    elif bad == "kind":
        config["data_kind"] = "unknown"
    elif bad == "ties":
        config["tie_seeds"] = []
    elif bad in ("manifest", "prediction"):
        metadata["manifest_sha256" if bad == "manifest" else "predictions_sha256"] = "bad"
    elif bad in ("duration", "nan"):
        metadata["inference_seconds"] = -1 if bad == "duration" else float("nan")
    elif bad == "missing_metadata":
        metadata = {}
    elif bad == "scores":
        prediction["annotations"][0].pop("score")
    elif bad == "seed":
        seed = 0
    output = tmp_path / "invalid.json"
    with pytest.raises(ValueError):
        pipeline.evaluate_prelabel(reference, prediction, output, config, metadata, seed)
    assert not output.exists()


# Ngoại lệ hash chỉ chấp nhận khác biệt xuống dòng được cho phép.
def test_delivery_hash_exception_accepts_crlf_only():
    module = tool("build_delivery")
    relative = "tests/test_access_hardening.py"
    content = (REPO / relative).read_bytes().replace(b"\r\n", b"\n")
    module.scan_forbidden_content(relative, content)
    module.scan_forbidden_content(relative, content.replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="Forbidden content"):
        module.scan_forbidden_content(relative, content + b"\n# changed\n")

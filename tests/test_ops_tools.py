"""Bảo vệ cổng khoa học, nguồn gốc bằng chứng và an toàn gói bàn giao ngoại tuyến.

Offline operational tools: scientific gates, provenance and delivery safety."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from annotabench.data import CLASSES, digest, file_hash, write_json


ROOT = Path(__file__).resolve().parents[1]


# Nạp công cụ trực tiếp từ repo để kiểm tra đúng phiên bản hiện hành.
def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pilot = load("analyze_pilot")
evidence = load("build_evidence")
delivery = load("build_delivery")


# Tạo reference và dự đoán tổng hợp có nhiều mức confidence.
@pytest.fixture
def datasets():
    reference = dict(info={"split": "pilot"}, categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)],
        images=[dict(id=i, file_name=f"{i}.jpg", width=100, height=100) for i in (1, 2)],
        annotations=[dict(id=1, image_id=1, category_id=1, bbox=[10, 10, 20, 20])])
    prelabel = deepcopy(reference)
    prelabel["annotations"][0]["score"] = .8
    prelabel["annotations"].append(dict(id=2, image_id=2, category_id=2, bbox=[0, 0, 10, 10], score=.2))
    return reference, prelabel


# Chạy CLI trong tiến trình con và trả lỗi thật nếu lệnh thất bại.
def cli(script, *args):
    completed = subprocess.run([sys.executable, str(ROOT / "tools" / script), *map(str, args)],
                               capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    return completed


# Kiểm tra phân tích ngưỡng Pilot cùng các trường hợp đầu vào bị chặn.
def test_sweep(datasets):
    ref, pred = datasets
    original = deepcopy(pred)
    report = pilot.analyze_pilot(ref, pred, [.9, .1, .5, .5], assisted=ref)
    assert [r["threshold"] for r in report["thresholds"]] == [.1, .5, .9]
    assert [r["box_count"] for r in report["thresholds"]] == [2, 1, 0]
    assert [r["zero_box_images"] for r in report["thresholds"]] == [0, 1, 2]
    assert [r["box_reduction_vs_full"] for r in report["thresholds"]] == [0, .5, 1]
    assert report["reference_class_counts"] == dict(car=1, heavy_vehicle=0, pedestrian=0, two_wheeler=0, traffic_light=0)
    assert report["reference_zero_box_files"] == ["2.jpg"]
    assert report["reference_sha256"] == digest(ref)
    assert report["baseline_correction"]["initial_boxes"] == 2
    assert report["thresholds"][1]["overall"]["f1"] == 1
    assert pred == original


@pytest.mark.parametrize("thresholds", [[0], [-1], [1.01], [float("nan")], [float("inf")], [True], [], [".5"]])
def test_bad_thresholds(datasets, thresholds):
    with pytest.raises(ValueError):
        pilot.analyze_pilot(*datasets, thresholds)


def test_final_gate_and_empty(datasets):
    ref, pred = datasets
    ref["info"]["split"] = "final"
    with pytest.raises(ValueError, match="Refusing to sweep thresholds on final split without --allow-posthoc-analysis"):
        pilot.analyze_pilot(ref, pred)
    pred["annotations"] = []
    result = pilot.analyze_pilot(ref, pred, allow_posthoc_analysis=True)
    assert result["thresholds"][0]["box_reduction_vs_full"] is None
    assert result["thresholds"][0]["zero_box_images"] == 2


@pytest.mark.parametrize("target", ["prelabel", "assisted"])
def test_sweep_validates(datasets, target):
    ref, pred = datasets
    if target == "prelabel":
        del pred["annotations"][0]["score"]
        args = {}
    else:
        bad = deepcopy(ref)
        bad["images"] = []
        args = {"assisted": bad}
    with pytest.raises(ValueError):
        pilot.analyze_pilot(ref, pred, **args)


def test_pilot_cli(tmp_path, datasets):
    ref, pred = datasets
    write_json(tmp_path / "ref.json", ref)
    write_json(tmp_path / "pred.json", pred)
    cli("analyze_pilot.py", "--reference", tmp_path / "ref.json", "--prelabel", tmp_path / "pred.json",
        "--thresholds", ".1,.5", "--output-json", tmp_path / "out.json", "--output-md", tmp_path / "out.md")
    assert len(json.loads((tmp_path / "out.json").read_text())["thresholds"]) == 2
    assert "| Threshold |" in (tmp_path / "out.md").read_text()


# Dựng bộ bằng chứng tổng hợp tối thiểu cho kiểm tra preflight.
def populate_evidence(root, ref, split="final"):
    missing = evidence.build_evidence_ledger(root, split)["checks"]["missing_required"]
    for name in missing:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".json"):
            write_json(path, {})
        else:
            path.write_text("scientific evidence", encoding="utf-8")
    write_json(root / f"artifacts/data/{split}.reference.json", ref)
    write_json(root / f"artifacts/automation/{split}/reference_audit.json",
               dict(reference_sha256=digest(ref), confirmed=True, reviewer="A5"))


def test_missing_evidence(tmp_path):
    report = evidence.build_evidence_ledger(tmp_path)
    assert report["checks"]["ready_for_evaluation"] is False
    assert "artifacts/automation/final-lock.json" in report["checks"]["missing_required"]
    assert len(report["checks"]["missing_required"]) == 18
    assert not report["files"]


# Công cụ bằng chứng chỉ đọc mục cho phép và bỏ qua dữ liệu riêng.
@pytest.mark.parametrize("split", ["pilot", "final"])
def test_complete_evidence_ignores_private(tmp_path, datasets, monkeypatch, split):
    ref, _ = datasets
    populate_evidence(tmp_path, ref, split)
    secret = tmp_path / "artifacts/automation/.cvat-session.json"
    secret.write_text("must never be opened", encoding="utf-8")
    original = Path.open

    def guarded(path, *args, **kwargs):
        assert path.name not in evidence_secret_names
        return original(path, *args, **kwargs)

    evidence_secret_names = {".cvat-session.json", ".team-credentials.json", "private-access.json", "PRIVATE_REMINDERS.md"}
    monkeypatch.setattr(Path, "open", guarded)
    def no_listing(*args, **kwargs):
        pytest.fail("Evidence discovery must not enumerate directories")
    monkeypatch.setattr(Path, "iterdir", no_listing)
    report = evidence.build_evidence_ledger(tmp_path, split)
    assert report["checks"] == dict(audit_current=True, missing_required=[], ready_for_evaluation=True)
    item = next(f for f in report["files"] if f["path"].endswith(".reference.json"))
    assert item["canonical_json_sha256"] == digest(ref)
    assert item["file_sha256"] == file_hash(tmp_path / item["path"])
    assert item["file_sha256"] != item["canonical_json_sha256"]
    assert all(not Path(f["path"]).is_absolute() for f in report["files"])
    assert ".cvat-session" not in evidence.render_evidence_markdown(report)
    write_json(tmp_path / f"artifacts/automation/{split}/reference_audit.json", {})
    assert not evidence.build_evidence_ledger(tmp_path, split)["checks"]["ready_for_evaluation"]


# Tạo kết quả tổng hợp có provenance để thử sổ tổng hợp Final.
def recorded_result(ref):
    return dict(run_id="a" * 64, data_kind="synthetic_fixture", provenance={"reference": digest(ref)},
        metrics={"manual": dict(overall=dict(precision=.75, recall=.5, f1=.6, matched_iou=.8),
            coco_ap={"map_50_95": .4}, resources=dict(human_active_seconds=120, inference_seconds=0,
                human_seconds_per_image=60, human_seconds_per_box=120, cost=None),
            per_class={"car": {"f1": .6}}, by_timeofday={"night": {"recall": .5}})},
        timing_breakdown=dict(by_annotator={"A1": {"manual": {"active_seconds": 120}}},
                              by_block={"B1": {"active_seconds": 120}}),
        correction=dict(initial_boxes=2, final_boxes=1, correction_rate=.5, addition_rate=None),
        ai_prelabel_operating={"overall": {"recall": .5}}, paired_bootstrap={"samples": 1000},
        limitations=["Synthetic test, not human evidence"])


def test_final_ledger_and_cli(tmp_path, datasets):
    ref, _ = datasets
    populate_evidence(tmp_path, ref)
    result = recorded_result(ref)
    run = tmp_path / "runs" / result["run_id"]
    write_json(run / "result.json", result)
    ledger = evidence.build_evidence_ledger(tmp_path, mode="final", run_dir=run)
    assert ledger["provenance_reference_matches_current"] is True
    assert ledger["result_file_sha256"] == file_hash(run / "result.json")
    cli("build_evidence.py", "--workspace", tmp_path, "--mode", "final", "--run-dir", run,
        "--output-json", tmp_path / "ledger.json", "--output-md", tmp_path / "ledger.md",
        "--results-md", tmp_path / "results.md")
    md = (tmp_path / "results.md").read_text(encoding="utf-8")
    for word in (result["run_id"], "Overall", "Per-class", "Timeofday", "Timing", "Correction",
                 "ai_prelabel_operating", "initial_boxes", "final_boxes", "paired_bootstrap", "limitations", "N/A", "A1", "B1"):
        assert word in md
    assert "| manual | 0.75 | 0.5 | 0.6 | 0.8 | 0.4 | 2.0 |" in md
    result["provenance"]["reference"] = "b" * 64
    write_json(run / "result.json", result)
    assert evidence.build_evidence_ledger(tmp_path, mode="final", run_dir=run)["provenance_reference_matches_current"] is False
    assert "Chưa có" in evidence.render_results_markdown({})


def test_preflight_cli_missing(tmp_path):
    cli("build_evidence.py", "--mode", "preflight", "--workspace", tmp_path,
        "--output-json", tmp_path / "ledger.json", "--output-md", tmp_path / "ledger.md")
    ledger = json.loads((tmp_path / "ledger.json").read_text())
    assert ledger["checks"]["ready_for_evaluation"] is False
    assert len(ledger["checks"]["missing_required"]) == 18
    assert "canonical_json_sha256" in (tmp_path / "ledger.md").read_text()


@pytest.mark.parametrize("case", ["no_run", "bad_directory", "mismatch", "no_result"])
def test_bad_final_run(tmp_path, case):
    run = tmp_path / ("invalid" if case == "bad_directory" else "a" * 64)
    if case != "no_result":
        write_json(run / "result.json", {"run_id": "b" * 64})
    with pytest.raises((ValueError, FileNotFoundError)):
        evidence.build_evidence_ledger(tmp_path, mode="final", run_dir=None if case == "no_run" else run)


# Gói bàn giao phải có manifest checksum và giới hạn nội dung được lấy.
def test_delivery_manifest(tmp_path):
    root = tmp_path / "workspace"
    for path in ("src/code.py", "docs/report.md", "README.md", "artifacts/ignored.txt",
                 ".venv/ignored.txt", "other.txt", "src/__pycache__/ignored.pyc", "tests/ignored.pyo"):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.encode())
    run = root / "artifacts/runs" / ("a" * 64)
    write_json(run / "result.json", {"run_id": run.name})
    report = root / "artifacts/report.md"
    report.write_text("evidence", encoding="utf-8")
    output = tmp_path / "delivery.zip"
    stats = delivery.build_delivery_zip(root, output, [run], [report])
    with zipfile.ZipFile(output) as archive:
        manifest = json.loads(archive.read("SHA256SUMS.json"))
        assert list(manifest) == sorted(manifest)
        assert set(manifest) == {"src/code.py", "docs/report.md", "README.md",
            f"delivery_runs/{run.name}/result.json", "delivery_reports/report.md"}
        assert stats["file_count"] == stats["sha256sums_count"] == len(manifest)
        for name, item in manifest.items():
            assert item["file_sha256"] == hashlib.sha256(archive.read(name)).hexdigest()
        for name in ("src/code.py", "docs/report.md", "README.md"):
            assert archive.read(name) == (root / name).read_bytes()


# Tên file bị cấm phải bị loại trước khi đọc nội dung.
@pytest.mark.parametrize("name", [".cvat-session.json", ".team-credentials.json", "PRIVATE_REMINDERS.md",
                                  "private-access.json", ".env", "secret.PEM", "secret.key"])
def test_forbidden_names_no_read(tmp_path, monkeypatch, name):
    target = tmp_path / "docs" / name
    target.parent.mkdir()
    target.write_bytes(b"do not read")
    def forbidden_read(*args, **kwargs):
        pytest.fail("Filename must be rejected before reading")
    monkeypatch.setattr(Path, "read_bytes", forbidden_read)
    output = tmp_path / "output.zip"
    with pytest.raises(ValueError, match="Forbidden filename"):
        delivery.build_delivery_zip(tmp_path, output)
    assert not output.exists()
    assert not list(tmp_path.glob("*.tmp"))


# Mẫu nhạy cảm tổng hợp dùng thử bộ quét, không lấy thông tin thật.
def sensitive_examples():
    return ["host." + "tail12ab34.ts.net", "C:" + "\\Users\\alice\\repo",
            "Authorization:" + " Token secret123", "sessionid=" + "abcdefgh123",
            "csrftoken=" + "abcdefgh123", "-----BEGIN " + "RSA PRIVATE KEY-----"]


@pytest.mark.parametrize("index", range(6))
def test_content_fail_closed(tmp_path, index):
    (tmp_path / "README.md").write_text(sensitive_examples()[index], encoding="utf-8")
    output = tmp_path / "out.zip"
    with pytest.raises(ValueError, match="Forbidden content in README.md"):
        delivery.build_delivery_zip(tmp_path, output)
    assert not output.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_encoding_and_escaped_paths():
    value = sensitive_examples()[1]
    with pytest.raises(ValueError):
        delivery.scan_forbidden_content("report.json", json.dumps({"path": value}).encode())
    with pytest.raises(ValueError):
        delivery.scan_forbidden_content("report.txt", value.encode("utf-16"))
    for _, regex in delivery.PATTERNS:
        delivery.scan_forbidden_content("scanner.py", regex.encode())


def test_delivery_cli(tmp_path):
    (tmp_path / "README.md").write_text("clean", encoding="utf-8")
    cli("build_delivery.py", "--workspace", tmp_path, "--output", tmp_path / "out.zip")
    assert (tmp_path / "out.zip").is_file()


# Quét và đóng gói repo hiện hành để phát hiện nội dung không được bàn giao.
def test_repo_delivery_clean(tmp_path):
    stats = delivery.build_delivery_zip(ROOT, tmp_path / "repo-check.zip")
    assert stats["file_count"] > 30
    with zipfile.ZipFile(tmp_path / "repo-check.zip") as archive:
        names = set(archive.namelist())
        assert {".github/workflows/ci.yml", "nuclio-yolo-coco-bdd5/main.py",
                "nuclio-yolo-coco-bdd5/function.yaml", "deliverables/dac-ta-he-thong.md",
                "deliverables/so-do-kien-truc.svg", "pyproject.toml"} <= names
        assert not any(name.endswith(".pt") for name in names)


# Ngoại lệ fixture tổng hợp chỉ hợp lệ với đúng nội dung đã ghim hash.
def test_cookie_fixture_exception_is_content_pinned():
    path = ROOT / "tests/test_access_hardening.py"
    data = path.read_bytes()
    delivery.scan_forbidden_content("tests/test_access_hardening.py", data)
    with pytest.raises(ValueError, match="session cookie"):
        delivery.scan_forbidden_content("tests/test_access_hardening.py", data + b"\n# changed")
    with pytest.raises(ValueError, match="session cookie"):
        delivery.scan_forbidden_content("tests/unreviewed.py", data)


def test_duplicate_reports_and_non_json_run(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("clean", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        delivery.build_delivery_zip(tmp_path, tmp_path / "out.zip", include_files=[report, report])
    run = tmp_path / ("a" * 64)
    write_json(run / "result.json", {"run_id": run.name})
    (run / "not-json.txt").write_text("clean", encoding="utf-8")
    with pytest.raises(ValueError, match="Only JSON"):
        delivery.build_delivery_zip(tmp_path, tmp_path / "out.zip", include_runs=[run])


# Lỗi đóng gói phải giữ đầu ra cũ và từ chối nguồn symlink.
def test_failed_pack_preserves_existing_output(tmp_path):
    output = tmp_path / "out.zip"
    output.write_bytes(b"previous delivery")
    (tmp_path / "README.md").write_text(sensitive_examples()[0], encoding="utf-8")
    with pytest.raises(ValueError):
        delivery.build_delivery_zip(tmp_path, output)
    assert output.read_bytes() == b"previous delivery"


def test_symlink_sources_fail_closed(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("clean", encoding="utf-8")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p.name == "README.md" or original(p))
    with pytest.raises(ValueError, match="Symlink"):
        delivery.build_delivery_zip(tmp_path, tmp_path / "out.zip")
    assert not (tmp_path / "out.zip").exists()


def test_invalid_json_recorded_honestly(tmp_path):
    path = tmp_path / "configs/benchmark.json"
    path.parent.mkdir()
    path.write_text("not valid JSON", encoding="utf-8")
    ledger = evidence.build_evidence_ledger(tmp_path)
    assert ledger["files"][0]["json_error"] == "Invalid JSON"
    assert "canonical_json_sha256" not in ledger["files"][0]
    assert ledger["checks"]["ready_for_evaluation"] is False

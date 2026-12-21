"""Bảo vệ khóa Final, tính toàn vẹn đầu vào và nguồn gốc timing bằng dữ liệu tổng hợp.

Synthetic regression coverage for the final lock and timing provenance."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import csv
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

import annotabench.api as api
import annotabench.automation as automation
import annotabench.pipeline as pipeline
from annotabench.data import WORKFLOWS, digest, file_hash, read_json, validate, write_json
from annotabench.references import manifest_hash, revise_reference
from test_automation import sample


# Dựng workspace tạm đủ cấu hình, Pilot đã đánh giá và audit tổng hợp.
@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.delenv("ANNOTABENCH_WORKSPACE", raising=False)
    monkeypatch.setattr(api, "AUTOMATION", tmp_path / "artifacts/automation")
    monkeypatch.setattr(api, "ROOT", tmp_path / "artifacts/runs")
    reference, assignment = sample()
    reference["annotations"] = [dict(id=1, image_id=1, category_id=1, bbox=[10, 10, 20, 20])]
    for split in ("pilot", "final"):
        write_json(tmp_path / f"artifacts/data/{split}.reference.json", reference)
    write_json(tmp_path / "artifacts/data/assignments.json", assignment)
    write_json(api.AUTOMATION / "pilot/status.json", dict(status="evaluated", run="artifacts/runs/" + "a" * 64))
    write_json(api.ROOT / ("a" * 64) / "result.json", dict(provenance=dict(reference=digest(reference))))
    write_json(api.AUTOMATION / "pilot/reference_audit.json", dict(confirmed=True, reviewer="fixture_A5", reference_sha256=digest(reference)))
    write_json(tmp_path / "configs/automation.json", dict(weights="weights.pt", inference=dict(conf=.1)))
    write_json(tmp_path / "configs/benchmark.json", dict(data_kind="synthetic_fixture", tie_seeds=[17], bootstrap_samples=2))
    (tmp_path / "weights.pt").write_bytes(b"synthetic weights")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/annotation-guide.md").write_text("Synthetic guide", encoding="utf-8")
    assert Path.cwd() != tmp_path
    return tmp_path, reference, TestClient(api.app, raise_server_exceptions=False)


# Gửi yêu cầu khóa qua API để kiểm tra cùng cổng xác nhận như portal.
def lock(client, **extra):
    return client.post("/automation/final-lock", json=dict(confirmed=True, reviewer="fixture_A5", **extra))


# Khóa phải tìm đúng workspace ngay cả khi thư mục làm việc khác.
def test_final_lock_from_other_cwd(workspace):
    base, reference, client = workspace
    assert lock(client, notes="  Fixture pilot decision  ").status_code == 200
    saved = read_json(api.AUTOMATION / "final-lock.json")
    assert saved["notes"] == "Fixture pilot decision"
    assert saved["weights"] == "weights.pt" and str(base) not in saved["weights"]
    assert saved["inference"] == {"conf": .1}
    assert saved["checkpoint_sha256"] == file_hash(base / "weights.pt")
    assert saved["pilot_reviewed_by"] == "fixture_A5" and saved["pilot_reviewed_by_id"] == 5
    assert saved["pilot_reference_sha256"] == digest(reference)
    assert saved["pilot_run"] == "artifacts/runs/" + "a" * 64
    assert saved["benchmark_config_sha256"] == digest(read_json(base / "configs/benchmark.json"))
    assert saved["final_manifest_sha256"] == manifest_hash(reference)
    assert saved["final_assignments_sha256"] == digest(read_json(base / "artifacts/data/assignments.json"))
    assert saved["annotation_guide_sha256"] == file_hash(base / "docs/annotation-guide.md")
    assert datetime.fromisoformat(saved["locked_at"]).utcoffset().total_seconds() == 0
    original = (api.AUTOMATION / "final-lock.json").read_bytes()
    assert lock(client, notes="replacement").status_code == 409
    assert (api.AUTOMATION / "final-lock.json").read_bytes() == original


@pytest.mark.parametrize("missing,status,detail", [
    ("configs/automation.json", 422, "Automation configuration file not found"),
    ("weights.pt", 422, "Configured model weights file not found"),
    ("artifacts/data/pilot.reference.json", 409, "pilot reference"),
])
def test_final_lock_missing_inputs(workspace, missing, status, detail):
    base, _, client = workspace
    (base / missing).unlink()
    response = lock(client)
    assert response.status_code == status
    assert detail.lower() in response.json()["detail"].lower()
    assert not (api.AUTOMATION / "final-lock.json").exists()


@pytest.mark.parametrize("value", [None, "", "missing.pt", "docs"])
def test_final_lock_invalid_weights(workspace, value):
    base, _, client = workspace
    write_json(base / "configs/automation.json", dict(inference={}, weights=value))
    assert lock(client).status_code == 422


@pytest.mark.parametrize("relative", ["configs/benchmark.json", "artifacts/data/final.reference.json",
                                      "artifacts/data/assignments.json", "docs/annotation-guide.md"])
def test_lock_requires_all_inputs(workspace, relative):
    base, _, client = workspace
    (base / relative).unlink()
    assert lock(client).status_code == 422
    assert not (api.AUTOMATION / "final-lock.json").exists()


@pytest.mark.parametrize("role", ["A1", "A2", "A3", "A4", "A5"])
def test_status_config_from_other_cwd(workspace, monkeypatch, role):
    _, _, client = workspace
    monkeypatch.setattr(api, "identity_for_request", lambda request: dict(role=role))
    response = client.get("/automation/status")
    assert response.status_code == 200
    assert ("inference_config" in response.json()["pilot"]) == (role == "A5")
    if role == "A5":
        assert response.json()["pilot"]["inference_config"] == {"conf": .1}


def test_workspace_root_precedence(workspace, monkeypatch):
    base, _, _ = workspace
    assert api.workspace_root() == base.resolve()
    monkeypatch.setenv("ANNOTABENCH_WORKSPACE", str(base / "override"))
    assert api.workspace_root() == (base / "override").resolve()
    monkeypatch.delenv("ANNOTABENCH_WORKSPACE")
    monkeypatch.setattr(api, "AUTOMATION", base / "other")
    assert api.workspace_root() == Path(api.__file__).resolve().parents[2]


# Đối chiếu lock với các đầu vào hiện hành của workspace tạm.
def verify(base, reference):
    config = read_json(base / "configs/automation.json")
    config["weights"] = str(base / config["weights"])
    return automation.verify_final_lock(api.AUTOMATION / "final-lock.json", config, reference,
        base / "artifacts/data/assignments.json", base / "configs/benchmark.json", base / "docs/annotation-guide.md")


# Cho phép revision nhãn đã audit nhưng phát hiện đầu vào khóa bị đổi.
def test_verify_all_and_audited_label_revision(workspace):
    base, reference, client = workspace
    assert lock(client).status_code == 200
    verify(base, reference)
    candidate = deepcopy(reference)
    candidate["annotations"][0]["bbox"][0] += 1
    write_json(base / "candidate.json", candidate)
    current = base / "artifacts/data/final.reference.json"
    revise_reference(current, base / "candidate.json", api.AUTOMATION / "final", "fixture_A5", "Synthetic revision")
    revised = validate(read_json(current))
    write_json(api.AUTOMATION / "final/reference_audit.json", dict(confirmed=True, reviewer="fixture_A5", reference_sha256=digest(revised)))
    verify(base, revised)


@pytest.mark.parametrize("change,match", [
    ("inference", "inference"), ("reviewer", "pilot_reviewed_by"), ("lock_missing", "final-lock"),
    ("weights_missing", "weights|Checkpoint"), ("weights_changed", "Checkpoint"),
    ("benchmark", "benchmark"), ("assignments", "assignments"), ("guide", "guide"),
    ("benchmark_missing", "benchmark"), ("assignments_missing", "assignments"), ("guide_missing", "guide"),
    ("width", "manifest"), ("checksum", "manifest"), ("image_list", "manifest"),
])
def test_verify_rejects_changed_locked_inputs(workspace, change, match):
    base, reference, client = workspace
    assert lock(client).status_code == 200
    lock_path = api.AUTOMATION / "final-lock.json"
    if change in ("inference", "reviewer"):
        saved = read_json(lock_path)
        saved["inference" if change == "inference" else "pilot_reviewed_by"] = {} if change == "inference" else ""
        write_json(lock_path, saved)
    elif change == "lock_missing":
        lock_path.unlink()
    elif change.startswith("weights"):
        if change.endswith("missing"):
            (base / "weights.pt").unlink()
        else:
            (base / "weights.pt").write_bytes(b"changed")
    elif change.split("_")[0] in ("benchmark", "assignments", "guide"):
        key = change.split("_")[0]
        target = base / {"benchmark": "configs/benchmark.json", "assignments": "artifacts/data/assignments.json", "guide": "docs/annotation-guide.md"}[key]
        if change.endswith("missing"):
            target.unlink()
        elif key == "guide":
            target.write_text("changed", encoding="utf-8")
        else:
            write_json(target, dict(changed=True))
    elif change == "image_list":
        reference["images"].pop()
    else:
        reference["images"][0]["width" if change == "width" else "sha256"] = 101 if change == "width" else "changed"
    with pytest.raises(ValueError, match=match):
        verify(base, reference)


@pytest.mark.parametrize("null_fields", [False, True])
def test_reject_incomplete_legacy_lock(workspace, null_fields):
    base, reference, _ = workspace
    saved = dict(inference={"conf": .1}, pilot_reviewed_by="fixture_A5", checkpoint_sha256=file_hash(base / "weights.pt"))
    if null_fields:
        saved.update({key: None for key in ("benchmark_config_sha256", "final_manifest_sha256", "final_assignments_sha256", "annotation_guide_sha256")})
    write_json(api.AUTOMATION / "final-lock.json", saved)
    with pytest.raises(ValueError, match="benchmark_config"):
        verify(base, reference)


# Tạo timing tổng hợp có danh tính và mốc thời gian để kiểm tra nguồn gốc.
def timing_csv(path, optional=True):
    fields = ["session_id", "workflow", "active_seconds", "wall_seconds"]
    if optional:
        fields += ["annotator", "block"]
    rows = [dict(session_id="s1", workflow="manual", active_seconds=10, wall_seconds=12, annotator="A2", block="m2"),
            dict(session_id="s2", workflow="ai_assisted", active_seconds=5, wall_seconds=8, annotator="A1", block="a1"),
            dict(session_id="s3", workflow="manual", active_seconds=2, wall_seconds=3, annotator="A2", block="m2"),
            dict(session_id="s4", workflow="manual", active_seconds=3, wall_seconds=4, annotator="A1", block="m1")]
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return rows


# Kiểm tra phân rã thời gian và từ chối timing không hợp lệ.
@pytest.mark.parametrize("optional", [False, True])
def test_timing_breakdown(tmp_path, optional):
    path = tmp_path / "timing.csv"
    timing_csv(path, optional)
    details = pipeline.timing_breakdown(path)
    assert details["totals"] == pipeline.read_timings(path) == dict(manual=15., ai_prelabel=0., ai_assisted=5.)
    assert details["wall_totals"] == dict(manual=19., ai_prelabel=0., ai_assisted=8.)
    assert details["session_count"] == 4
    if optional:
        assert list(details["by_annotator"]) == ["A1", "A2"]
        assert details["by_annotator"]["A2"]["manual"] == dict(active_seconds=12., wall_seconds=15., sessions=2, blocks=["m2"])
        assert details["by_annotator"]["A1"]["manual"]["blocks"] == ["m1"]
        assert list(details["by_block"]) == ["a1", "m1", "m2"]
        assert details["by_block"]["m2"] == dict(annotator="A2", workflow="manual", active_seconds=12., wall_seconds=15., sessions=2)
    else:
        assert details["by_annotator"] == details["by_block"] == {}


@pytest.mark.parametrize("change", ["duplicate", "active_gt_wall", "nan", "inf", "negative", "workflow", "missing_workflow"])
def test_invalid_timing_rejected(tmp_path, change):
    path = tmp_path / "timing.csv"
    rows = timing_csv(path)
    if change == "duplicate": rows[1]["session_id"] = "s1"
    elif change == "active_gt_wall": rows[0]["active_seconds"] = 20
    elif change == "nan": rows[0]["active_seconds"] = "NaN"
    elif change == "inf": rows[0]["wall_seconds"] = "Inf"
    elif change == "negative": rows[0]["active_seconds"] = -1
    elif change == "workflow": rows[0]["workflow"] = "ai_prelabel"
    else: rows[1]["active_seconds"] = 0
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, rows[0].keys())
        writer.writeheader(); writer.writerows(rows)
    for reader in (pipeline.read_timings, pipeline.timing_breakdown):
        with pytest.raises(ValueError): reader(path)


# Chuẩn bị bộ nhãn cho ba workflow nhằm kiểm tra timing khi đánh giá.
def evaluation_inputs(reference, empty=False):
    predictions = {name: deepcopy(reference) for name in WORKFLOWS}
    for annotation in predictions["ai_prelabel"]["annotations"]:
        annotation["score"] = .9
    if empty:
        predictions["ai_assisted"]["annotations"] = []
    metadata = dict(manifest_sha256=digest(reference["images"]), predictions_sha256=digest(predictions["ai_prelabel"]), inference_seconds=4.)
    return predictions, metadata


# Đánh giá phải giữ đúng tài nguyên và danh tính timing.
@pytest.mark.parametrize("empty", [False, True])
def test_evaluate_resources_and_timing_identity(workspace, empty):
    base, reference, _ = workspace
    path = base / "timing.csv"; timing_csv(path)
    details = pipeline.timing_breakdown(path)
    predictions, metadata = evaluation_inputs(reference, empty)
    config = read_json(base / "configs/benchmark.json")
    run = pipeline.evaluate_run(reference, predictions, base / "runs", config, details["totals"], metadata, timing_details=details)
    result = read_json(run / "result.json")
    assert result["timing_breakdown"] == result["provenance"]["timing_details"] == details
    for workflow, human, sequential in (("manual", 15., 15.), ("ai_prelabel", 0., 4.), ("ai_assisted", 5., 9.)):
        resources = result["metrics"][workflow]["resources"]
        boxes = len(predictions[workflow]["annotations"])
        assert resources["image_count"] == 2 and resources["submitted_boxes"] == boxes
        assert resources["human_seconds_per_image"] == human / 2
        assert resources["human_seconds_per_box"] == (human / boxes if boxes else None)
        assert resources["sequential_seconds_per_image"] == sequential / 2
        assert resources["human_active_seconds"] == human and resources["sequential_seconds"] == sequential
        assert {"inference_seconds", "cost", "currency", "cost_basis"} <= resources.keys()
    changed = deepcopy(details); changed["by_annotator"]["A2"]["manual"]["blocks"].append("other")
    assert pipeline.evaluate_run(reference, predictions, base / "runs", config, details["totals"], metadata, timing_details=changed) != run
    with pytest.raises(ValueError, match="totals"):
        pipeline.evaluate_run(reference, predictions, base / "runs", config, dict(manual=999), metadata, timing_details=details)


def test_evaluate_without_timings(workspace):
    base, reference, _ = workspace
    predictions, _ = evaluation_inputs(reference)
    run = pipeline.evaluate_run(reference, predictions, base / "runs", read_json(base / "configs/benchmark.json"))
    result = read_json(run / "result.json")
    assert result["timing_breakdown"] is None
    resources = result["metrics"]["manual"]["resources"]
    assert all(resources[key] is None for key in ("human_seconds_per_image", "human_seconds_per_box", "sequential_seconds_per_image"))


def test_cli_evaluate_includes_breakdown(workspace):
    base, reference, _ = workspace
    predictions, metadata = evaluation_inputs(reference)
    timing_path = base / "timing.csv"; timing_csv(timing_path)
    command = [sys.executable, "-m", "annotabench.cli", "evaluate", "--reference", str(base / "artifacts/data/final.reference.json"),
        "--config", str(base / "configs/benchmark.json"), "--timings", str(timing_path), "--output", str(base / "runs")]
    for name, prediction in predictions.items():
        write_json(base / f"{name}.json", prediction)
        command += ["--" + name.replace("_", "-"), str(base / f"{name}.json")]
    write_json(base / "metadata.json", metadata)
    command += ["--inference-metadata", str(base / "metadata.json")]
    completed = subprocess.run(command, capture_output=True, text=True, check=True)
    result = read_json(Path(completed.stdout.strip().splitlines()[-1]) / "result.json")
    assert result["timing_breakdown"] == pipeline.timing_breakdown(timing_path)
    assert result["metrics"]["manual"]["resources"]["human_seconds_per_image"] == 7.5


def test_blank_optional_timing_columns(tmp_path):
    path = tmp_path / "timing.csv"
    path.write_text("session_id,workflow,active_seconds,wall_seconds,annotator,block\n"
                    "s1,manual,1,2,,\ns2,ai_assisted,3,4,,\n", encoding="utf-8")
    details = pipeline.timing_breakdown(path)
    assert details["by_annotator"] == details["by_block"] == {}
    assert details["totals"] == dict(manual=1., ai_prelabel=0., ai_assisted=3.)


# Cổng khóa phải chạy trước suy luận để tránh dùng cấu hình đã lệch.
def test_final_main_checks_extended_lock_before_inference(workspace, monkeypatch):
    base, _, client = workspace
    assert lock(client).status_code == 200
    (base / "docs/annotation-guide.md").write_text("changed guide", encoding="utf-8")
    monkeypatch.chdir(base)
    monkeypatch.setattr(sys, "argv", ["automation", "--split", "final", "--step", "infer"])
    def unexpected_inference(*args):
        pytest.fail("Inference must not start after a locked input changed")
    monkeypatch.setattr(automation, "infer_once", unexpected_inference)
    with pytest.raises(ValueError, match="guide"):
        automation.main()


def test_automation_evaluate_passes_timing_details(workspace, monkeypatch):
    base, reference, _ = workspace
    monkeypatch.chdir(base)
    monkeypatch.setattr(sys, "argv", ["automation", "--split", "pilot", "--step", "evaluate"])
    assignment = read_json(base / "artifacts/data/assignments.json")
    write_json(base / "artifacts/data/pilot.assignments.json", assignment)
    plan = automation.task_plan(reference, assignment, "pilot")
    folder = api.AUTOMATION / "pilot"
    write_json(folder / "state.json", dict(tasks={s["key"]: dict(s, id=i, url="unused") for i, s in enumerate(plan)}))
    write_json(folder / "status.json", dict(status="human_submissions_collected"))
    predictions, metadata = evaluation_inputs(reference)
    write_json(folder / "ai_prelabel.json", predictions["ai_prelabel"])
    write_json(folder / "ai_prelabel.json.metadata.json", metadata)
    for name in ("manual", "ai_assisted"):
        write_json(folder / "submissions" / f"{name}.json", predictions[name])
    timing_path = folder / "timings.csv"
    with timing_path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, ["session_id", "annotator", "block", "workflow", "active_seconds", "wall_seconds"])
        writer.writeheader()
        writer.writerows(dict(session_id=str(i), annotator=s["annotator"], block=s["block"], workflow=s["workflow"],
                              active_seconds=2, wall_seconds=3) for i, s in enumerate(plan))
    class OfflineCVAT:
        url = "http://localhost:8080"
        def __init__(self, *args): pass
        def request(self, *args): return dict(username="fixture")
    monkeypatch.setattr(automation, "CVAT", OfflineCVAT)
    monkeypatch.setattr(automation, "migrate_state", lambda state, *args: state)
    monkeypatch.setattr(automation, "collect", lambda *args: dict(status="human_submissions_collected"))
    captured = {}
    def evaluated(*args, **kwargs):
        captured.update(timings=args[4], details=kwargs["timing_details"])
        return base / "synthetic-run"
    monkeypatch.setattr(pipeline, "evaluate_run", evaluated)
    automation.main()
    assert captured["details"] == pipeline.timing_breakdown(timing_path)
    assert captured["timings"] == captured["details"]["totals"]


# Ghi chú trên biểu mẫu phải được đưa vào DOM bằng thao tác an toàn.
def test_final_and_audit_forms_notes_use_safe_dom():
    script = r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.style={};}
  append(...nodes){this.children.push(...nodes);}
  set innerHTML(value){throw Error('Unsafe HTML insertion');}
}
const context={document:{createElement:t=>new Element(t),createTextNode:text=>({textContent:text})}};
vm.createContext(context);
const source=fs.readFileSync(process.argv[1],'utf8').replace('load();setInterval(load,30000);','');
vm.runInContext(source,context);
for(const audit of [false,true]) {
  const section=new Element('section');
  context.confirmation(section,audit?'/automation/audit/pilot':'/automation/final-lock',audit,'hash');
  const form=section.children[0], notes=form.children.find(n=>n.tag==='textarea');
  assert(notes);assert.strictEqual(notes.required,audit);assert(notes.placeholder.length>0);
  if(!audit)assert(notes.placeholder.includes('tùy chọn'));
}
"""
    path = Path(api.__file__).parent / "static/workflow.js"
    subprocess.run(["node", "-e", script, str(path)], capture_output=True, text=True, check=True)


@pytest.mark.parametrize("step", ["plan", "infer", "sync", "collect", "all", "evaluate", "telemetry"])
def test_evaluated_split_is_terminal(workspace, monkeypatch, step):
    base, _, _ = workspace
    folder = api.AUTOMATION / "pilot"
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    monkeypatch.chdir(base)
    monkeypatch.setattr(sys, "argv", ["automation", "--step", step])
    monkeypatch.setattr(automation, "_run", lambda *_: pytest.fail("must stop before side effects"))
    if step == "telemetry":
        with pytest.raises(ValueError, match="Timing is locked"):
            automation.main()
    else:
        automation.main()
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


def test_calibration_changes_run_identity(workspace):
    base, reference, _ = workspace
    predictions, _ = evaluation_inputs(reference)
    config = read_json(base / "configs/benchmark.json")
    calibration = {"A1": reference, "A2": deepcopy(reference)}
    def evaluate():
        return pipeline.evaluate_run(reference, predictions, base / "runs", config,
                                     calibration_submissions=calibration)
    first = evaluate()
    assert evaluate() == first
    calibration["A2"]["annotations"][0]["bbox"][0] += 2
    second = evaluate()
    assert first != second
    assert read_json(first / "result.json")["inter_annotator_agreement"]["mean_iou"] == 1
    assert read_json(second / "result.json")["inter_annotator_agreement"]["mean_iou"] < 1


@pytest.mark.parametrize("reason", ["evaluated", "final-lock"])
def test_revision_cli_honors_portal_locks(workspace, reason):
    base, ref, client = workspace
    if reason == "final-lock":
        assert lock(client).status_code == 200
        write_json(api.AUTOMATION / "pilot/status.json", {"status": "planned"})
    ref["annotations"][0]["bbox"][0] += 1
    write_json(base / "revision.json", ref)
    current = base / "artifacts/data/pilot.reference.json"
    before = current.read_bytes()
    tool = Path(__file__).resolve().parents[1] / "tools/revise_reference.py"
    result = subprocess.run([sys.executable, str(tool), "--split", "pilot", "--candidate",
                             "revision.json", "--reviewer", "fixture", "--notes", "test"],
                            cwd=base, text=True, capture_output=True)
    assert result.returncode and "Ground truth is locked" in result.stderr
    assert current.read_bytes() == before


def test_final_lock_defers_during_concurrent_update(workspace):
    from annotabench.references import split_writer
    _, _, client = workspace
    with split_writer(api.AUTOMATION / "final"):
        assert lock(client).status_code == 409
        assert not (api.AUTOMATION / "final-lock.json").exists()
    assert lock(client).status_code == 200

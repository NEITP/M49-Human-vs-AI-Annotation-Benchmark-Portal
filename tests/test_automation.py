"""Bảo vệ lập kế hoạch, đồng bộ CVAT và các cổng thu bài, timing, audit."""

from copy import deepcopy

import pytest

from annotabench.automation import collect, cvat_shapes, synchronize, task_plan
from annotabench.data import CLASSES


def test_atomic_json_concurrent_writers_and_failed_serialization_preserve_file(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from annotabench.automation import atomic_json
    from annotabench.data import read_json
    target = tmp_path / 'state.json'
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: atomic_json(target, dict(value=i)), range(40)))
    before = read_json(target)
    assert before['value'] in range(40)
    with pytest.raises(ValueError):
        atomic_json(target, dict(value=float('nan')))
    assert read_json(target) == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ['state.json']


# Tạo hai ảnh và phân công chéo để kiểm tra tách biệt hai workflow của người.
def sample():
    reference = dict(images=[dict(id=i, file_name=f"{i}.jpg", width=100, height=100) for i in range(1, 3)],
                     categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)], annotations=[])
    assignment = dict(assignments=[dict(image_id=1, file_name="1.jpg", manual="A1", ai_assisted="A2"),
                                  dict(image_id=2, file_name="2.jpg", manual="A2", ai_assisted="A1")])
    return reference, assignment


# Kế hoạch phải tránh lặp ảnh theo người và không làm lộ nhãn tham chiếu.
def test_plan_keeps_humans_on_different_images_and_has_no_reference_boxes():
    reference, assignment = sample()
    plan = task_plan(reference, assignment, "pilot")
    assert len(plan) == 4
    assert all("annotations" not in spec for spec in plan)
    assignment["assignments"][0]["ai_assisted"] = "A1"
    with pytest.raises(ValueError):
        task_plan(reference, assignment, "pilot")


def test_shapes_use_server_frame_order_and_server_label_ids():
    reference, _ = sample()
    prediction = dict(annotations=[dict(image_id=1, category_id=1, bbox=[10, 20, 30, 40])])
    frames = [dict(name="2.jpg"), dict(name="1.jpg")]
    labels = [dict(id=90+i, name=n) for i, n in enumerate(CLASSES)]
    shape = cvat_shapes(prediction, frames, labels, reference["images"])[0]
    assert shape["frame"] == 1 and shape["label_id"] == 90
    assert shape["points"] == [10, 20, 40, 60]
    with pytest.raises(ValueError, match="CVAT taxonomy must match exactly five benchmark classes"):
        cvat_shapes(prediction, frames, labels[:-1], reference["images"])
    with pytest.raises(ValueError):
        cvat_shapes(prediction, frames[:1], labels, reference["images"])


# Ghi nhận thao tác trên CVAT giả để phát hiện việc ghi đè nhãn.
class FakeCVAT:
    url = "http://localhost:8080"

    def __init__(self, spec, existing_shapes=None):
        self.spec = spec
        self.task = dict(id=7, name=spec["name"], size=1)
        self.annotations = dict(version=0, shapes=existing_shapes or [], tags=[], tracks=[])
        self.writes = []

    def list(self, path):
        if path.startswith("/api/tasks"):
            return [self.task]
        if path.startswith("/api/labels"):
            return [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
        return [dict(id=8, state="new")]

    def request(self, method, path, data=None, **kwargs):
        if method == "PUT":
            self.writes.append(deepcopy(data))
            self.annotations = data
            return data
        if path.endswith("/data/meta"):
            return dict(frames=[dict(name=im["file_name"]) for im in self.spec["images"]])
        if path.endswith("/annotations/"):
            return deepcopy(self.annotations)
        return self.task


# Chạy lại đồng bộ phải giữ nguyên phần nhãn người đã sửa.
def test_resume_does_not_replace_human_edits(tmp_path):
    reference, assignment = sample()
    prediction = deepcopy(reference)
    prediction["annotations"] = [dict(id=1, image_id=1, category_id=1, bbox=[10, 10, 20, 20], score=.8)]
    spec = next(s for s in task_plan(reference, assignment, "pilot") if s["key"] == "ai_assisted_A2")
    client = FakeCVAT(spec)
    state_path = tmp_path / "state.json"
    synchronize(client, reference, prediction, [spec], state_path, tmp_path)
    assert len(client.writes) == 1
    client.annotations["shapes"][0]["points"] = [11, 11, 30, 30]
    synchronize(client, reference, prediction, [spec], state_path, tmp_path)
    assert len(client.writes) == 1
    assert client.annotations["shapes"][0]["points"] == [11, 11, 30, 30]


def test_unknown_existing_annotations_are_never_overwritten(tmp_path):
    reference, assignment = sample()
    spec = next(s for s in task_plan(reference, assignment, "pilot") if s["key"] == "ai_assisted_A2")
    client = FakeCVAT(spec, existing_shapes=[dict(id=1)])
    with pytest.raises(ValueError, match="refusing to overwrite"):
        synchronize(client, reference, reference, [spec], tmp_path / "state.json", tmp_path)
    assert not client.writes


# Nhãn AI có sẵn không được xem là bài người đã hoàn thành.
def test_collect_does_not_treat_seeded_ai_as_human_completion(tmp_path):
    reference, assignment = sample()
    plan = task_plan(reference, assignment, "pilot")
    client = FakeCVAT(plan[0])
    state = dict(tasks={s["key"]: dict(id=7) for s in plan})
    result = collect(client, reference, plan, state, tmp_path)
    assert result["status"] == "waiting_for_human_submissions"
    assert len(result["waiting"]) == len(plan)
    assert not list(tmp_path.iterdir())


# API timer thủ công đã gỡ (404); đồng bộ telemetry ClickHouse vào timings.csv phải idempotent.
def test_manual_timing_api_removed_and_cvat_telemetry_sync_is_idempotent(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import annotabench.api as api
    from annotabench.automation import sync_cvat_telemetry
    from annotabench.data import write_json
    monkeypatch.setattr(api, "AUTOMATION", tmp_path)
    write_json(tmp_path / "pilot/state.json", dict(tasks={"manual_A1": dict(id=7, annotator="A1", workflow="manual", block="pilot_A1_manual")}))
    client = TestClient(api.app)
    assert client.get("/automation/timings").status_code == 404
    assert client.post("/automation/timings", json={}).status_code in (404, 405)
    class CVATWithEvents:
        url = "http://localhost:8080"
        def list(self, path): return [dict(id=8, start_frame=0, stop_frame=1, assignee={"id": 17}, state="completed")]
        def request(self, method, path, data=None, raw=False):
            if method == "POST": return {"rq_id": "r1"}
            return b"task_id,job_id,user_id,timestamp,scope,payload\n7,8,17,2026-01-01T00:00:00Z,open:job,{}\n7,8,17,2026-01-01T00:00:10Z,close:job,{}\n"
        def wait(self, rq): return {"result_url": "events.csv"}
    sync_cvat_telemetry(CVATWithEvents(), tmp_path / "pilot")
    first = (tmp_path / "pilot/timings.csv").read_text(encoding="utf-8")
    sync_cvat_telemetry(CVATWithEvents(), tmp_path / "pilot")
    second = (tmp_path / "pilot/timings.csv").read_text(encoding="utf-8")
    assert first == second
    assert len(first.splitlines()) == 2


# Audit và khóa Final chỉ được đi tiếp khi đủ điều kiện trước đó.
def test_audit_requires_reference_and_final_lock_requires_evaluated_pilot(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import annotabench.api as api
    from annotabench.data import write_json
    monkeypatch.setattr(api, "AUTOMATION", tmp_path)
    write_json(tmp_path / "pilot/status.json", dict(status="waiting_for_human_submissions"))
    client = TestClient(api.app)
    assert client.post("/automation/audit/pilot", json=dict(confirmed=True, reviewer="A5", notes="checked")).status_code == 409
    assert client.post("/automation/final-lock", json=dict(confirmed=True, reviewer="A5")).status_code == 409
    assert not (tmp_path / "final-lock.json").exists()


def test_measured_timings_require_each_assigned_block(tmp_path):
    from annotabench.automation import measured_timings
    reference, assignment = sample()
    plan = task_plan(reference, assignment, "pilot")
    path = tmp_path / "timings.csv"
    path.write_text("session_id,annotator,workflow,block,active_seconds,wall_seconds\na,A1,manual,pilot_A1_manual,1,2\n")
    with pytest.raises(ValueError, match="Missing measured timing"):
        measured_timings(path, plan)


def test_compose_cvat_uses_host_gateway_and_local_traefik_route(monkeypatch):
    import io
    from annotabench.automation import CVAT
    def respond(request, timeout):
        assert request.full_url == "http://host.docker.internal:8080/api/events/download"
        assert request.get_header("Host") == "localhost:8080"
        return io.BytesIO(b"{}")
    monkeypatch.setattr("urllib.request.urlopen", respond)
    client = CVAT("http://host.docker.internal:8080")
    assert client.request("GET", "http://localhost:8080/api/events/download") == {}

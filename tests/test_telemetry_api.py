"""ClickHouse telemetry and safe correction-action API integration."""
import csv
import json
from io import StringIO

import pytest
from fastapi.testclient import TestClient

from annotabench.automation import fetch_cvat_telemetry, parse_cvat_events_csv, sync_cvat_telemetry
from annotabench.data import write_json
import annotabench.api as api


def test_parse_events_frame_switch_and_idle_gaps():
    rows = [
        {"task_id": "7", "job_id": "2", "timestamp": "2026-01-01T00:00:00Z", "scope": "open:job", "payload": "{}"},
        {"task_id": "7", "job_id": "2", "timestamp": "2026-01-01T00:00:10Z", "scope": "change:frame", "payload": '{"to": 4}'},
        {"task_id": "7", "job_id": "2", "timestamp": "2026-01-01T00:00:30Z", "scope": "update:annotations", "payload": "{}"},
        {"task_id": "7", "job_id": "2", "timestamp": "2026-01-01T00:05:00Z", "scope": "close:job", "payload": "{}"},
        {"task_id": "8", "job_id": "2", "timestamp": "2026-01-01T00:05:10Z", "scope": "ignored", "payload": "{}"},
    ]
    for row in rows:
        row["user_name"] = "worker"
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    result = parse_cvat_events_csv(output.getvalue(), 7, {2: (1, 5, "worker")}, 60)
    assert result["total_sec"] == 30
    assert result["wall_sec"] == 300.0
    assert result["per_job_sec"] == {2: 30.0}
    assert result["per_frame_sec"] == {1: 10.0, 4: 20.0}
    assert result["idle_gaps_skipped"] == 1
    for bad in (True, 0, float("nan"), float("inf")):
        with pytest.raises(ValueError): parse_cvat_events_csv("", 1, {}, bad)


class FakeCVAT:
    url = "http://localhost:8080"
    def list(self, path): return [{"id": 3, "start_frame": 1, "stop_frame": 4, "assignee": {"id": 17}, "state": "completed"}]
    def request(self, method, path, data=None, raw=False):
        if method == "POST": return {"rq_id": "r1"}
        if path == "events.csv": return b"task_id,job_id,user_id,timestamp,scope,payload\n1,3,17,2026-01-01T00:00:00Z,open:job,{}\n1,3,17,2026-01-01T00:00:09Z,close:job,{}\n"
        return b"task_id,job_id,user_id,timestamp,scope,payload\n1,3,17,2026-01-01T00:00:00Z,open:job,{}\n1,3,17,2026-01-01T00:00:09Z,close:job,{}\n"
    def wait(self, rq): return {"result_url": "events.csv"}


def test_parser_sorts_jobs_and_ignores_bad_events():
    result = parse_cvat_events_csv('task_id,job_id,user_id,timestamp,scope,payload\n1,2,17,2026-01-01T00:00:20Z,close:job,{}\n1,2,17,2026-01-01T00:00:00Z,change:frame,"{""to"":999}"\n1,3,17,2026-01-01T00:00:00Z,open:job,{}\n1,3,17,2026-01-01T00:00:20Z,close:job,{}\n1,2,invalid,open:job,{}\n1,unknown,2026-01-01T00:00:00Z,open:job,{}\n', 1, {2: (0, 4, {"id": 17}), 3: (5, 9, {"id": 17})}, 20)
    assert result["total_sec"] == 40
    assert result["per_frame_sec"] == {0: 20, 5: 20}
    assert result["per_job_sec"] == {2: 20, 3: 20}


def test_fetch_and_sync_write_telemetry_and_timings_csv(tmp_path):
    client = FakeCVAT()
    fetched = fetch_cvat_telemetry(client, 1)
    assert fetched["job_states"] == {3: "completed"}
    assert fetched["wall_sec"] == 9.0
    folder = tmp_path / "pilot"; folder.mkdir()
    write_json(folder / "state.json", {"tasks": {
        "done": {"id": 1, "block": "pilot_A1_manual", "annotator": "A1", "workflow": "manual"},
        "wip": {"id": 2, "block": "pilot_A2_manual", "annotator": "A2", "workflow": "manual"},
    }})
    class MixedCVAT(FakeCVAT):
        def list(self, path):
            if "task_id=2&" in path:
                return [{"id": 4, "start_frame": 1, "stop_frame": 4, "assignee": {"id": 17}, "state": "in progress"}]
            return super().list(path)
    result = sync_cvat_telemetry(MixedCVAT(), folder)
    assert result["timing_source"] == "cvat_clickhouse"
    assert result["recorded_blocks"] == 1
    by_block = {b["block"]: b for b in result["blocks"]}
    assert by_block["pilot_A1_manual"] == {
        "block": "pilot_A1_manual", "annotator": "A1", "workflow": "manual", "task_id": 1,
        "clickhouse_seconds": 9.0, "wall_seconds": 9.0,
        "job_status": "completed", "job_states": {"3": "completed"},
        "idle_gaps_skipped": 0, "recorded_to_timings": True,
    }
    assert by_block["pilot_A2_manual"]["recorded_to_timings"] is False
    rows = list(csv.DictReader((folder / "timings.csv").open(encoding="utf-8", newline="")))
    assert len(rows) == 1
    assert rows[0]["block"] == "pilot_A1_manual"
    assert float(rows[0]["active_seconds"]) == 9.0
    assert float(rows[0]["wall_seconds"]) == 9.0
    assert json.loads((folder / "telemetry.json").read_text())["blocks"] == json.loads(json.dumps(result["blocks"]))
    second = sync_cvat_telemetry(MixedCVAT(), folder)
    rows_again = list(csv.DictReader((folder / "timings.csv").open(encoding="utf-8", newline="")))
    assert rows_again == rows
    assert second["recorded_blocks"] == 1


def test_sync_removes_stale_timing_when_last_completed_job_is_reopened(tmp_path):
    write_json(tmp_path / 'state.json', {'tasks': {
        'done': {'id': 1, 'block': 'pilot_A1_manual', 'annotator': 'A1', 'workflow': 'manual'},
    }})
    assert sync_cvat_telemetry(FakeCVAT(), tmp_path)['recorded_blocks'] == 1
    class Reopened(FakeCVAT):
        def list(self, path):
            return [dict(id=3, start_frame=1, stop_frame=4, state='in progress')]
    assert sync_cvat_telemetry(Reopened(), tmp_path)['recorded_blocks'] == 0
    with (tmp_path / 'timings.csv').open(encoding='utf-8', newline='') as stream:
        assert list(csv.DictReader(stream)) == []


@pytest.mark.parametrize("states, expected_status, expected_states", [
    ({3: "in progress", 2: "completed"}, "#2:completed, #3:in progress", {"2": "completed", "3": "in progress"}),
    ({}, "unknown", {}),
])
def test_sync_job_status_is_readable_string(tmp_path, monkeypatch, states, expected_status, expected_states):
    monkeypatch.setattr("annotabench.automation.fetch_cvat_telemetry", lambda *args: dict(total_sec=0, idle_gaps_skipped=0, job_states=states))
    write_json(tmp_path / "state.json", {"tasks": {"one": {"id": 1, "block": "pilot_A1_manual"}}})
    result = sync_cvat_telemetry(FakeCVAT(), tmp_path)
    block = result["blocks"][0]
    assert isinstance(block["job_status"], str)
    assert block["job_status"] == expected_status
    assert block["job_states"] == expected_states
    assert list(block["job_states"]) == list(expected_states)
    assert json.loads((tmp_path / "telemetry.json").read_text(encoding="utf-8")) == result


def test_telemetry_api_role_csrf_demo_and_payload_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "AUTOMATION", tmp_path / "automation")
    monkeypatch.setattr(api, "check_csrf", lambda req, actor: req.headers.get("X-M49-CSRF") == "good")
    monkeypatch.setattr(api, "identity_for_request", lambda req: {"id": 1, "username": "manager", "role": "A5", "csrf": "good"})
    monkeypatch.setattr("annotabench.automation.sync_cvat_telemetry", lambda *args: {"blocks": []})
    role = {"name": "A5"}
    monkeypatch.setattr(api, "identity_for_request", lambda req: {"id": 1, "username": "manager", "role": role["name"], "csrf": "good"})
    client = TestClient(api.app)
    assert client.post("/automation/telemetry/pilot/sync", json={}, headers={"X-M49-CSRF": "good"}).status_code == 200
    (tmp_path / "automation" / "pilot").mkdir(parents=True)
    write_json(tmp_path / "automation" / "pilot" / "telemetry.json", {"blocks": [1]})
    assert "telemetry" in client.get("/automation/status").json()["pilot"]
    role["name"] = "A1"
    assert "telemetry" not in client.get("/automation/status").json()["pilot"]
    role["name"] = "A5"
    assert client.post("/automation/telemetry/pilot/sync", json={}, headers={}).status_code == 403
    for body in ({"password": "x"}, {"token": "x"}, {"cvat_url": "x"}, {"idle_cutoff_sec": 0}, {"idle_cutoff_sec": 601}, {"idle_cutoff_sec": True}, {"idle_cutoff_sec": float("nan")}):
        assert client.post("/automation/telemetry/pilot/sync", content=json.dumps(body), headers={"Content-Type": "application/json", "X-M49-CSRF": "good"}).status_code == 422
    for worker in ("A1", "A2", "A3", "A4"):
        role["name"] = worker
        assert client.post("/automation/telemetry/pilot/sync", json={}, headers={"X-M49-CSRF": "good"}).status_code == 403
    role["name"] = "A5"
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    assert client.post("/automation/telemetry/pilot/sync", json={}, headers={"X-M49-CSRF": "good"}).status_code == 403
    monkeypatch.delenv("ANNOTABENCH_DEMO")


def test_telemetry_api_defaults_origin_and_errors(tmp_path, monkeypatch):
    import annotabench.automation as automation
    monkeypatch.setattr(api, "AUTOMATION", tmp_path)
    actor = {"role": "A5", "csrf": "good"}
    monkeypatch.setattr(api, "identity_for_request", lambda req: actor)
    monkeypatch.setattr(api, "check_csrf", lambda req, value: req.headers.get("X-M49-CSRF") == "good")
    calls = []
    monkeypatch.setattr(automation, "CVAT", lambda *args: object())
    monkeypatch.setattr(automation, "sync_cvat_telemetry", lambda *args: calls.append(args) or {"blocks": []})
    client = TestClient(api.app)
    headers = {"X-M49-CSRF": "good"}
    assert client.post("/automation/telemetry/pilot/sync", headers=headers).status_code == 200
    assert calls[0][1:] == (tmp_path / "pilot", 60.0)
    assert client.post("/automation/telemetry/unknown/sync", headers=headers).status_code == 404
    assert client.post("/automation/telemetry/pilot/sync", headers={**headers, "Origin": "https://other.invalid"}).status_code == 403
    for error, status in [(ValueError("not synchronized"), 409), (RuntimeError("unsupported"), 502), (OSError("offline"), 502)]:
        def fail(*args):
            raise error
        monkeypatch.setattr(automation, "sync_cvat_telemetry", fail)
        assert client.post("/automation/telemetry/pilot/sync", headers=headers).status_code == status
    monkeypatch.setattr(api, "identity_for_request", lambda req: None)
    assert client.post("/automation/telemetry/pilot/sync", headers=headers).status_code == 401


def test_fetch_errors_and_incomplete_or_locked(tmp_path, monkeypatch):
    client = FakeCVAT()
    monkeypatch.setattr(client, "wait", lambda rq: {})
    with pytest.raises(RuntimeError, match="result_url"):
        fetch_cvat_telemetry(client, 1)
    monkeypatch.setattr(client, "request", lambda *args, **kwargs: {})
    with pytest.raises(RuntimeError, match="events/export"):
        fetch_cvat_telemetry(client, 1)
    with pytest.raises(ValueError, match="Split tasks not synchronized yet"):
        sync_cvat_telemetry(FakeCVAT(), tmp_path)
    write_json(tmp_path / "state.json", {"tasks": {
        "one": {"id": 1, "block": "b", "annotator": "A1", "workflow": "manual"},
    }})
    monkeypatch.setattr("annotabench.automation.fetch_cvat_telemetry", lambda *args: dict(total_sec=0.0, wall_sec=0.0, idle_gaps_skipped=0, job_states={1: "completed"}))
    res_zero = sync_cvat_telemetry(FakeCVAT(), tmp_path)
    assert res_zero["recorded_blocks"] == 0
    assert not (tmp_path / "timings.csv").exists()
    monkeypatch.setattr("annotabench.automation.fetch_cvat_telemetry", lambda *args: dict(total_sec=12.0, wall_sec=15.0, idle_gaps_skipped=0, job_states={1: "in progress"}))
    res_wip = sync_cvat_telemetry(FakeCVAT(), tmp_path)
    assert res_wip["recorded_blocks"] == 0
    assert not (tmp_path / "timings.csv").exists()
    write_json(tmp_path / "status.json", {"status": "evaluated"})
    with pytest.raises(ValueError, match="Timing is locked"):
        sync_cvat_telemetry(FakeCVAT(), tmp_path)


def test_detail_actions_and_result_config_cache(tmp_path, monkeypatch):
    from annotabench.data import CLASSES
    folder = tmp_path / ("a" * 64)
    image = dict(id=1, file_name="frame.jpg", width=500, height=100)
    def box(ident, x, category=1, score=1):
        return dict(id=ident, image_id=1, category_id=category, bbox=[x, 0, 20, 20], score=score)
    before = [box(1, 0), box(2, 50), box(3, 100), box(4, 150, score=0.1), box(5, 200)]
    after = [box(11, 0), box(12, 52), box(13, 100, category=2), box(14, 150), box(15, 300)]
    for name in ["reference"] + api.WORKFLOWS:
        write_json(folder / (name + ".json"), dict(images=[image], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)], annotations=before if name == "ai_prelabel" else after))
    result = dict(data_kind="synthetic_fixture", provenance=dict(config=dict(cvat_seed_conf=0.5)))
    write_json(folder / "result.json", result)
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(api, "identity_for_request", lambda req: {"role": "A5"})
    client = TestClient(api.app)
    url = f"/runs/{folder.name}/images/1"
    assert client.get(url).json()["correction_actions"] == {"11": "accepted", "12": "resized", "13": "relabeled", "14": "added", "15": "added"}
    result["provenance"]["config"].update(cvat_seed_conf=0.01, geometry_pixels=3)
    write_json(folder / "result.json", result)
    actions = client.get(url).json()["correction_actions"]
    assert actions["14"] == "accepted" and actions["12"] == "accepted"
    after[0]["id"] = None
    del after[1]["id"]
    write_json(folder / "ai_assisted.json", dict(images=[image], annotations=after))
    assert client.get(url).status_code == 200


def test_cli_downstream_export_train_and_kitti(tmp_path, monkeypatch, capsys):
    import sys
    import annotabench.cli as cli
    import annotabench.downstream as downstream
    from annotabench.data import CLASSES
    image_root = tmp_path / "images"
    image_root.mkdir()
    paths = []
    for index, split in enumerate(("train", "val"), 1):
        (image_root / (split + ".jpg")).write_bytes(split.encode())
        path = tmp_path / (split + ".json")
        write_json(path, dict(images=[dict(id=index, file_name=split + ".jpg", width=100, height=100)], categories=[dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)], annotations=[]))
        paths.append(str(path))
    monkeypatch.setattr(sys, "argv", ["annotabench", "downstream-export", "--train", paths[0], "--val", paths[1], "--images", str(image_root), "--output", str(tmp_path / "out")])
    cli.main()
    assert json.loads(capsys.readouterr().out)["train_images"] == 1
    assert (tmp_path / "out" / "data.yaml").is_file()
    called = []
    monkeypatch.setattr(downstream, "run_downstream_benchmark", lambda *args: called.append(args) or {"ok": True})
    monkeypatch.setattr(sys, "argv", ["annotabench", "downstream-train", "--manual", paths[0], "--ai-prelabel", paths[0], "--ai-assisted", paths[0], "--val", paths[1], "--images", str(image_root), "--output", str(tmp_path / "trained")])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {"ok": True}
    assert called[0][4:] == ("yolo26n.pt", 40, 640, (17, 23, 31), "cpu")
    monkeypatch.setattr(cli, "prepare_kitti", lambda *args: called.append(args))
    monkeypatch.setattr(sys, "argv", ["annotabench", "prepare-kitti", "--labels-dir", "labels", "--images", "images", "--output", "output", "--van-policy", "heavy_vehicle"])
    cli.main()
    assert called[-1][-2] == "heavy_vehicle"


@pytest.mark.parametrize("owner,seconds", [({"id": 7, "username": "worker"}, 10), (None, 0)])
def test_exclude_reviewers_and_anonymous_events(owner, seconds):
    rows = ("task_id,job_id,user_id,user_name,timestamp\n"
            "1,2,7,worker,2026-01-01T00:00:00Z\n"
            "1,2,7,worker,2026-01-01T00:00:10Z\n"
            "1,2,5,worker,2026-01-01T00:00:20Z\n"
            "1,2,5,manager,2026-01-01T00:00:40Z\n"
            "1,2,,,2026-01-01T00:00:45Z\n")
    result = parse_cvat_events_csv(rows, 1, {2: (0, 4, owner)})
    assert result["total_sec"] == result["wall_sec"] == seconds


def test_reassigned_job_cannot_be_attributed_to_original_worker():
    with pytest.raises(ValueError, match="assignee"):
        fetch_cvat_telemetry(FakeCVAT(), 1, expected_user_id=99)


def test_missing_event_identity_cannot_replace_timings(tmp_path):
    class Anonymous(FakeCVAT):
        def request(self, method, path, data=None, raw=False):
            if raw:
                return b"task_id,job_id,timestamp\n"
            return super().request(method, path, data, raw)
    write_json(tmp_path / "state.json", {"tasks": {"job": {"id": 1}}})
    target = tmp_path / "timings.csv"
    target.write_bytes(b"existing")
    with pytest.raises(RuntimeError, match="lacks user identity"):
        sync_cvat_telemetry(Anonymous(), tmp_path)
    assert target.read_bytes() == b"existing"

"""Bảo vệ cổng timing đo theo block và khóa ghi sau khi đánh giá."""

import csv
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import annotabench.automation as automation
import annotabench.api as api
from annotabench.data import read_json, write_json
from test_automation import sample


# Dựng đầu vào đánh giá cô lập với CVAT và audit giả.
@pytest.fixture
def evaluation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    reference, assignment = sample()
    plan = automation.task_plan(reference, assignment, 'pilot')
    root = tmp_path / 'artifacts/automation/pilot'
    write_json(tmp_path / 'artifacts/data/pilot.reference.json', reference)
    write_json(tmp_path / 'artifacts/data/pilot.assignments.json', assignment)
    write_json(tmp_path / 'configs/automation.json', dict(weights='unused'))
    write_json(tmp_path / 'configs/benchmark.json', {})
    for name in ('manual', 'ai_assisted'):
        write_json(root / 'submissions' / f'{name}.json', reference)
    write_json(root / 'ai_prelabel.json', reference)
    write_json(root / 'state.json', dict(tasks={s['key']: dict(s, url='unused') for s in plan}))
    write_json(root / 'status.json', dict(status='waiting_for_reference_audit'))
    class Client:
        url = 'http://localhost:8080'
        def __init__(self, *args): pass
        def request(self, *args): return dict(username='fixture')
    monkeypatch.setattr(automation, 'CVAT', Client)
    monkeypatch.setattr(automation, 'collect', lambda *args: dict(status='human_submissions_collected'))
    monkeypatch.setattr(automation, 'current_audit', lambda *args: dict(confirmed=True))
    monkeypatch.setattr(sys, 'argv', ['automation', '--step', 'evaluate'])
    return root, plan


# Tạo CSV timing tổng hợp; cho phép biến đổi hàng để thử dữ liệu lỗi.
def timing_csv(root, plan, changes=None):
    rows = [dict(session_id=str(i), annotator=s['annotator'], workflow=s['workflow'],
                 block=s['block'], active_seconds=1, wall_seconds=2) for i, s in enumerate(plan)]
    if changes:
        changes(rows)
    with (root / 'timings.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


# Thiếu timing phải cập nhật trạng thái chờ và chỉ rõ block còn thiếu.
@pytest.mark.parametrize('present', [False, True, 'zero'])
def test_missing_timing_updates_status(evaluation, present):
    root, plan = evaluation
    if present == 'zero':
        timing_csv(root, plan, lambda rows: rows[-1].update(active_seconds=0))
    elif present:
        timing_csv(root, plan[:-1])
    automation.main()
    status = read_json(root / 'status.json')
    assert status['status'] == 'waiting_for_measured_timings'
    assert status['required'] == str(Path('artifacts/automation/pilot/timings.csv'))
    assert status['missing_blocks'] == sorted(s['block'] for s in (plan[-1:] if present else plan))


# Dữ liệu timing sai phải bị từ chối dù mới thu được một phần.
@pytest.mark.parametrize('corruption, message', [
    (lambda rows: rows[0].update(annotator='A9'), 'assignment'),
    (lambda rows: rows[1].update(session_id=rows[0]['session_id']), 'Duplicate session'),
    (lambda rows: rows[0].update(active_seconds=3), 'active_seconds'),
])
def test_invalid_partial_timing_still_fails_closed(evaluation, corruption, message):
    root, plan = evaluation
    timing_csv(root, plan[:-1], corruption)
    with pytest.raises(ValueError, match=message):
        automation.main()


# Sau đánh giá, yêu cầu đồng bộ telemetry/timing không được làm đổi dữ liệu đã dùng.
@pytest.mark.parametrize('existing', [False, True])
def test_evaluated_split_rejects_timing_without_writes(tmp_path, monkeypatch, existing):
    monkeypatch.setattr(api, 'AUTOMATION', tmp_path)
    root = tmp_path / 'pilot'
    task = dict(id=1, annotator='A1', workflow='manual', block='pilot_A1_manual')
    write_json(root / 'state.json', dict(tasks={'manual_A1': task}))
    class CVATTelemetry:
        url = 'http://localhost:8080'
        def list(self, path): return [dict(id=3, start_frame=0, stop_frame=1, assignee={"id": 17}, state='completed')]
        def request(self, method, path, data=None, raw=False):
            if method == 'POST': return dict(rq_id='r1')
            return b'task_id,job_id,user_id,timestamp,scope,payload\n1,3,17,2026-01-01T00:00:00Z,open:job,{}\n1,3,17,2026-01-01T00:00:05Z,close:job,{}\n'
        def wait(self, rq): return dict(result_url='events.csv')
    monkeypatch.setattr(automation, 'CVAT', lambda *args: CVATTelemetry())
    client = TestClient(api.app)
    if existing:
        assert client.post('/automation/telemetry/pilot/sync', json={}).status_code == 200
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    write_json(root / 'status.json', dict(status='evaluated'))
    response = client.post('/automation/telemetry/pilot/sync', json={})
    assert response.status_code == 409
    assert response.json()['detail'] == 'Timing is locked after split evaluation; existing timings preserved'
    assert {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.name != 'status.json'} == before


# --step all tự động đồng bộ ClickHouse telemetry khi thiếu timings.csv và fail-closed khi lỗi.
def test_automation_all_auto_syncs_cvat_telemetry(evaluation, tmp_path, monkeypatch):
    import annotabench.pipeline as pipeline
    root, plan = evaluation
    (tmp_path / 'weights.pt').write_bytes(b'w')
    write_json(tmp_path / 'configs/automation.json', dict(weights='weights.pt', inference=dict(conf=0.25, nms_iou=0.5, imgsz=640, device='cpu', seed=17)))
    write_json(root / 'ai_prelabel.json.metadata.json', dict(inference_seconds=0.1))
    state_tasks = {s['key']: dict(s, id=idx, url='unused') for idx, s in enumerate(plan, 1)}
    write_json(root / 'state.json', dict(tasks=state_tasks))

    class AutoCVAT:
        url = 'http://localhost:8080'
        fail_events = True
        def list(self, path):
            return [dict(id=10, start_frame=0, stop_frame=1, assignee={"id": 17}, state='completed')]
        def request(self, method, path, data=None, raw=False):
            if path == '/api/users/self':
                return dict(username='fixture')
            if path.startswith('/api/events/export'):
                if self.fail_events:
                    raise RuntimeError('ClickHouse unavailable')
                tid = int(path.split('task_id=')[1])
                self._tid = tid
                return dict(rq_id='r1')
            return (f'task_id,job_id,user_id,timestamp,scope,payload\n'
                    f'{self._tid},10,17,2026-01-01T00:00:00Z,open:job,{{}}\n'
                    f'{self._tid},10,17,2026-01-01T00:00:12Z,close:job,{{}}\n').encode()
        def wait(self, rq):
            return dict(result_url='events.csv')

    cvat = AutoCVAT()
    monkeypatch.setattr(automation, 'CVAT', lambda *args: cvat)
    monkeypatch.setattr(automation, 'infer_once', lambda *args: read_json(root / 'ai_prelabel.json'))
    monkeypatch.setattr(automation, 'synchronize', lambda *args: state_tasks and read_json(root / 'state.json'))
    monkeypatch.setattr(pipeline, 'evaluate_run', lambda *args, **kwargs: tmp_path / 'artifacts/runs' / ('a' * 64))
    monkeypatch.setattr(sys, 'argv', ['automation', '--step', 'all'])

    automation.main()
    assert read_json(root / 'status.json')['status'] == 'waiting_for_measured_timings'
    assert not (root / 'timings.csv').exists()

    cvat.fail_events = False
    automation.main()
    assert read_json(root / 'status.json')['status'] == 'evaluated'
    assert (root / 'timings.csv').is_file()
    assert read_json(root / 'telemetry.json')['timing_source'] == 'cvat_clickhouse'

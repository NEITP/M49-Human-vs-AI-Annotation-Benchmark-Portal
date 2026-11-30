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


# Sau đánh giá, yêu cầu timing không được làm đổi dữ liệu đã dùng.
@pytest.mark.parametrize('existing', [False, True])
def test_evaluated_split_rejects_timing_without_writes(tmp_path, monkeypatch, existing):
    monkeypatch.setattr(api, 'AUTOMATION', tmp_path)
    root = tmp_path / 'pilot'
    task = dict(annotator='A1', workflow='manual', block='pilot_A1_manual')
    write_json(root / 'state.json', dict(tasks={'manual_A1': task}))
    client = TestClient(api.app)
    row = dict(task, session_id=str(uuid.uuid4()), active_seconds=1, wall_seconds=2)
    if existing:
        assert client.post('/automation/timings', json=row).status_code == 200
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    write_json(root / 'status.json', dict(status='evaluated'))
    response = client.post('/automation/timings', json=dict(row, session_id=str(uuid.uuid4())))
    assert response.status_code == 409
    assert response.json()['detail'] == 'Timing is locked after split evaluation; existing timings preserved'
    assert {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.name != 'status.json'} == before


# Chạy kịch bản Timer trong Node VM để kiểm tra khôi phục và khóa tab.
def test_timer_hardening():
    subprocess.run(['node', 'tests/timer_hardening_check.js'], check=True, capture_output=True, text=True, encoding='utf-8')

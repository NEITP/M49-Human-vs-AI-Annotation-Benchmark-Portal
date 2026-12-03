"""Bảo vệ thứ tự workflow, sức khỏe watcher và snapshot thu bài sớm."""

import asyncio
import importlib.util
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import annotabench.api as api
import annotabench.automation as automation
import annotabench.cvat_gateway as gateway
from annotabench.data import digest, read_json, write_json
from test_automation import sample


# Dựng portal tạm có hai split và thứ tự block theo vai.
@pytest.fixture
def portal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(api, 'AUTOMATION', tmp_path / 'automation')
    reference, assignment = sample()
    plan = automation.task_plan(reference, assignment, 'pilot')
    tasks = {s['key']: dict(s, id=i, initial_shapes=3) for i, s in enumerate(plan, 1)}
    for split in ('pilot', 'final'):
        write_json(api.AUTOMATION / split / 'state.json', dict(tasks=tasks))
        name = 'assignments.json' if split == 'final' else 'pilot.assignments.json'
        write_json(tmp_path / 'data' / name, dict(block_order={
            'A1': ['manual', 'ai_assisted'], 'A2': ['ai_assisted', 'manual']}))
    return TestClient(api.app)


# Thứ tự block và phạm vi nhìn thấy phải theo phân công của từng vai.
@pytest.mark.parametrize('role,expected', [
    ('A1', [('A1', 'manual', 1), ('A1', 'ai_assisted', 2)]),
    ('A2', [('A2', 'ai_assisted', 1), ('A2', 'manual', 2)]),
    ('A5', [('A1', 'manual', 1), ('A1', 'ai_assisted', 2),
            ('A2', 'ai_assisted', 1), ('A2', 'manual', 2)]),
])
def test_block_order(portal, monkeypatch, role, expected):
    monkeypatch.setattr(api, 'identity_for_request', lambda r: dict(role=role))
    for group in portal.get('/automation/status').json().values():
        assert [(t['annotator'], t['workflow'], t.get('step')) for t in group['tasks']] == expected


def test_missing_assignment_is_compatible(portal):
    for path in (api.AUTOMATION.parent / 'data').glob('*assignments.json'):
        path.unlink()
    result = portal.get('/automation/status')
    assert result.status_code == 200
    assert all('step' not in t for t in result.json()['pilot']['tasks'])


@pytest.mark.parametrize('record,health', [
    (None, 'not_running'),
    ({'last_check': datetime.now(timezone.utc).isoformat(), 'waiting': 'pilot_lock'}, 'ok'),
    ({'last_check': (datetime.now(timezone.utc) - timedelta(seconds=180)).isoformat()}, 'stale'),
    ({'last_check': 'invalid'}, 'stale'),
    ({}, 'stale'),
    ({'last_check': '2026-01-01T00:00:00'}, 'stale'),
    ({'returncode': 1}, 'error'),
    ({'stopped': True, 'returncode': 1, 'stopped_at': 'done'}, 'stopped'),
])
def test_watcher_health_is_manager_only(portal, monkeypatch, record, health):
    if record is not None:
        write_json(api.AUTOMATION / 'pilot/watcher.json', dict(record, stop_file='private', secret='hidden'))
    group = portal.get('/automation/status').json()['pilot']
    watcher = group.get('watcher', {})
    assert watcher.get('health') == health
    assert set(watcher) <= {'health', 'last_check', 'waiting', 'returncode', 'stopped_at'}
    if record is not None:
        assert watcher.get('last_check') == record.get('last_check')
        if health in ('ok', 'stale'):
            assert watcher.get('waiting') == record.get('waiting')
    monkeypatch.setattr(api, 'identity_for_request', lambda r: dict(role='A1'))
    assert all('watcher' not in g for g in portal.get('/automation/status').json().values())


# Giả lập chỉ một phần task đã hoàn tất để kiểm tra thu bài tăng dần.
class PartialCVAT:
    def __init__(self, completed=True):
        self.completed = completed
        self.annotations = {'version': 1, 'shapes': [], 'tags': [], 'tracks': []}

    def list(self, path):
        return [dict(id=1, state='completed' if self.completed and 'task_id=1&' in path else 'new')]

    def request(self, method, path):
        assert method == 'GET' and path == '/api/tasks/1/annotations/'
        return self.annotations


# Chuẩn bị thu bài một phần mà không cần CVAT thật.
def partial_collection(tmp_path, completed=True):
    reference, assignment = sample()
    plan = automation.task_plan(reference, assignment, 'pilot')[:2]
    state = dict(tasks={s['key']: dict(id=i) for i, s in enumerate(plan, 1)})
    return PartialCVAT(completed), reference, plan, state, tmp_path / 'submissions'


# Chụp task hoàn tất sớm và phát hiện chỉnh sửa sau snapshot.
def test_completed_task_snapshot_before_other_submissions(tmp_path):
    args = partial_collection(tmp_path)
    client, _, plan, _, output = args
    assert automation.collect(*args)['status'] == 'waiting_for_human_submissions'
    folder = output / 'task_snapshots'
    assert read_json(folder / f"{plan[0]['key']}.annotations.json") == client.annotations
    snapshot = read_json(folder / f"{plan[0]['key']}.snapshot.json")
    assert snapshot['annotation_sha256'] == digest(client.annotations)
    assert snapshot['task_id'] == 1
    assert all(snapshot[k] == plan[0][k] for k in ('key', 'block', 'workflow', 'annotator'))
    assert datetime.fromisoformat(snapshot['recorded_at']).tzinfo is not None
    assert not (output / 'collection.json').exists()
    assert not list(output.glob('*.json'))
    assert automation.collect(*args)['status'] == 'waiting_for_human_submissions'


def test_early_snapshot_preserves_original_after_edit(tmp_path):
    args = partial_collection(tmp_path)
    automation.collect(*args)
    path = args[-1] / 'task_snapshots' / f"{args[2][0]['key']}.annotations.json"
    original = path.read_bytes()
    args[0].annotations['version'] = 2
    with pytest.raises(ValueError, match='changed after early snapshot'):
        automation.collect(*args)
    assert path.read_bytes() == original


def test_new_jobs_do_not_create_snapshot_directory(tmp_path):
    args = partial_collection(tmp_path, completed=False)
    assert automation.collect(*args)['status'] == 'waiting_for_human_submissions'
    assert not args[-1].exists()


def test_missing_reference_returns_404(portal):
    result = portal.get('/automation/reference/pilot')
    assert result.status_code == 404
    assert result.json()['detail'] == 'Reference file not prepared'


# Chặn đường dẫn đăng ký đã chuẩn hóa trước khi gửi tới upstream.
@pytest.mark.parametrize('path', ['//api/auth/register', '/API/auth/register/'])
def test_gateway_normalizes_registration_before_upstream(monkeypatch, path):
    monkeypatch.setenv('ANNOTABENCH_CVAT_PUBLIC', 'https://cvat.example.test')
    def forbidden(**kwargs):
        pytest.fail('Registration reached upstream')
    monkeypatch.setattr(gateway.httpx, 'AsyncClient', forbidden)
    # ASGI scope preserves a leading double slash (URL clients can interpret it as a host).
    request = Request(dict(type='http', method='POST', scheme='https', path=path,
                           raw_path=path.encode(), query_string=b'', headers=[
                               (b'origin', b'https://cvat.example.test')], server=('cvat.example.test', 443)))
    result = asyncio.run(gateway.proxy(path.lstrip('/'), request))
    assert result.status_code == 403


# Giới hạn log và bảo đảm import script không tự khởi chạy watcher.
def test_log_rotation_is_bounded_and_import_safe(tmp_path):
    path = Path(__file__).resolve().parents[1] / 'tools/watch_workflow.py'
    spec = importlib.util.spec_from_file_location('c02d_watcher', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    log = tmp_path / 'watch.log'
    module.rotate_log(log, max_bytes=5)
    log.write_text('small')
    module.rotate_log(log, max_bytes=5)
    assert log.read_text() == 'small' and not log.with_suffix('.log.1').exists()
    log.write_text('oversized')
    module.rotate_log(log, max_bytes=5)
    assert not log.exists() and log.with_suffix('.log.1').read_text() == 'oversized'
    log.write_text('new oversized')
    module.rotate_log(log, max_bytes=5)
    assert log.with_suffix('.log.1').read_text() == 'new oversized'
    assert len(list(tmp_path.iterdir())) == 1


def test_workflow_step_guidance_and_safe_watcher_alert():
    script = r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.style={};this.textContent='';}
  append(...items){this.children.push(...items);}
  replaceChildren(){this.children=[];}
}
const root=new Element('main');
const group={status:{status:'assigned'},tasks:[{step:1,annotator:'A2',workflow:'ai_assisted',block:'pilot_A2',url:'/tasks/1'}],watcher:{health:'stale',last_check:'<img src=x onerror=alert(1)>'}};
const context={document:{createElement:t=>new Element(t),getElementById:()=>root},URLSearchParams,setInterval:()=>{},fetch:async()=>({ok:true,json:async()=>({pilot:group})})};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
setImmediate(()=>{
  const all=[];function walk(n){all.push(n);n.children.forEach(walk);}walk(root);
  assert(all.some(n=>n.textContent==='Bước 1 · A2 · AI-assisted · Block: pilot_A2'));
  assert(all.some(n=>n.textContent.includes('Bước 1 trước')&&n.textContent.includes('Bước 2')));
  const alert=all.find(n=>n.role==='alert');assert(alert);
  assert(alert.textContent.includes('stale')&&alert.textContent.includes(group.watcher.last_check));
  assert(!all.some(n=>n.tag==='img'));
  group.status.status='evaluated';vm.runInContext('load()',context);
  setImmediate(()=>{const nodes=[];function scan(n){nodes.push(n);n.children.forEach(scan);}scan(root);assert(!nodes.some(n=>n.role==='alert'));});
});
"""
    path = Path(__file__).resolve().parents[1] / 'src/annotabench/static/workflow.js'
    subprocess.run(['node', '-e', script, str(path)], check=True, capture_output=True, text=True)


# Ghi kế hoạch và danh sách việc phải nguyên tử để giữ đầu ra cũ khi lỗi.
@pytest.mark.parametrize('failure', [None, 'plan', 'worklist'])
def test_main_atomic_plan_and_worklist_preserve_old_outputs(tmp_path, monkeypatch, failure):
    monkeypatch.chdir(tmp_path)
    reference, assignment = sample()
    root = tmp_path / 'artifacts/automation/pilot'
    write_json(tmp_path / 'artifacts/data/pilot.reference.json', reference)
    write_json(tmp_path / 'artifacts/data/pilot.assignments.json', assignment)
    write_json(tmp_path / 'configs/automation.json', dict(weights='unused'))
    write_json(root / 'ai_prelabel.json', reference)
    plan = automation.task_plan(reference, assignment, 'pilot')
    write_json(root / 'state.json', dict(tasks={s['key']: dict(s, id=i, url='unused') for i, s in enumerate(plan)}))
    write_json(root / 'plan.json', ['preserved plan'])
    worklist = root / 'worklist.csv'
    worklist.write_bytes(b'preserved worklist')
    monkeypatch.setattr(sys, 'argv', ['automation', '--step', 'collect'])
    monkeypatch.setattr(automation, 'archive_reference', lambda *a: None)
    monkeypatch.setattr(automation, 'migrate_state', lambda state, *a: state)
    monkeypatch.setattr(automation, 'collect', lambda *a: dict(status='waiting_for_human_submissions'))
    class Client:
        url = 'http://localhost:8080'
        def __init__(self, *args): pass
        def request(self, *args): return dict(username='fixture')
    monkeypatch.setattr(automation, 'CVAT', Client)
    real_write = automation.write_json
    def observed_write(path, value):
        path = Path(path)
        if path.name.startswith('plan.json'):
            assert path.name == 'plan.json.tmp'
            assert read_json(root / 'plan.json') == ['preserved plan']
            if failure == 'plan':
                raise OSError('interrupted plan')
        real_write(path, value)
    monkeypatch.setattr(automation, 'write_json', observed_write)
    real_writer = automation.csv.DictWriter
    def observed_writer(target, **kwargs):
        assert Path(target.name).name == 'worklist.csv.tmp'
        assert worklist.read_bytes() == b'preserved worklist'
        if failure == 'worklist':
            raise OSError('interrupted worklist')
        return real_writer(target, **kwargs)
    monkeypatch.setattr(automation.csv, 'DictWriter', observed_writer)
    if failure:
        with pytest.raises(OSError, match='interrupted'):
            automation.main()
        assert worklist.read_bytes() == b'preserved worklist'
        if failure == 'plan':
            assert read_json(root / 'plan.json') == ['preserved plan']
    else:
        automation.main()
        assert read_json(root / 'plan.json') == plan
        assert worklist.read_text(encoding='utf-8-sig').startswith('annotator,workflow,block,url')
        assert not (root / 'plan.json.tmp').exists()
        assert not (root / 'worklist.csv.tmp').exists()


@pytest.mark.parametrize('source', ['json', 'csv'])
def test_task_timing_flags_and_image_counts(portal, monkeypatch, source):
    reference, assignment = sample()
    write_json(api.AUTOMATION.parent / 'data/pilot.reference.json', reference)
    write_json(api.AUTOMATION.parent / 'data/assignments.json', assignment)
    row = dict(annotator='A1', workflow='manual', block='pilot_A1_manual', active_seconds=3)
    folder = api.AUTOMATION / 'pilot'
    if source == 'json':
        write_json(folder / 'timing_sessions/valid.json', row)
        write_json(folder / 'timing_sessions/zero.json', dict(row, annotator='A2', active_seconds=0))
        (folder / 'timing_sessions/broken.json').write_text('{', encoding='utf-8')
        write_json(folder / 'timing_sessions/not-object.json', [])
    else:
        import csv
        with (folder / 'timings.csv').open('w', newline='', encoding='utf-8') as target:
            writer = csv.DictWriter(target, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
            writer.writerow(dict(row, annotator='A2', active_seconds='nan'))
    for role in ('A5', 'A1', 'A2'):
        monkeypatch.setattr(api, 'identity_for_request', lambda r: dict(role=role))
        result = portal.get('/automation/status').json()
        assert result['pilot']['image_count'] == result['final']['image_count'] == 2
        tasks = result['pilot']['tasks']
        assert all(isinstance(t['timing_recorded'], bool) for t in tasks)
        assert sum(t['timing_recorded'] for t in tasks) == (0 if role == 'A2' else 1)
        if role != 'A5':
            assert all(t['annotator'] == role for t in tasks)
            assert 'reference_sha256' not in result['pilot']


def test_workflow_polling_focus_and_new_rendering():
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.textContent='';}
 append(...items){this.children.push(...items);}
 replaceChildren(){this.children=[];}
 contains(active){return active===this.active;}
}
const root=new Element('main'),events={};let calls=0;
const group={image_count:7,status:{status:'evaluated'},audit_current:true,inference_config:{conf:0.25},tasks:[{step:1,annotator:'A1',workflow:'manual',block:'pilot_A1_manual',url:'/tasks/1',timing_recorded:true}]};
const data={pilot:group,final:{status:{status:'evaluated'},tasks:[]}};
const doc={visibilityState:'visible',createElement:t=>new Element(t),getElementById:()=>root,addEventListener:(key,fn)=>events[key]=fn};
const context={document:doc,URLSearchParams,setInterval(){},setTimeout:fn=>fn(),fetch:async()=>{calls++;return {ok:true,json:async()=>data};}};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
setImmediate(async()=>{
 const nodes=()=>{let all=[];function walk(n){all.push(n);n.children.forEach(walk);}walk(root);return all;};
 assert(nodes().some(n=>n.textContent==='Pilot · 7 ảnh'));
 assert(nodes().some(n=>n.textContent==='✓ Đã ghi timing'));
 assert.equal(nodes().filter(n=>n.className==='btn').length,2);
 assert(nodes().some(n=>n.tag==='table'));assert(!nodes().some(n=>n.tag==='pre'));
 doc.createTextNode=text=>({textContent:text});
 for(const audit of [true,false]){
   const section=new Element('section');context.confirmation(section,audit?'/automation/audit/pilot':'/automation/final-lock',audit,'hash');
   const form=section.children[0];for(const input of form.children.filter(n=>['input','textarea'].includes(n.tag)&&n.type!=='checkbox')){
     assert(input.id);assert(form.children.some(n=>n.tag==='label'&&n.htmlFor===input.id));
   }
 }

 const progress=()=>nodes().filter(n=>n.className==='progress-wrap');
 assert.equal(progress().length,1);
 assert.equal(progress()[0].children[0].textContent,'Tiến độ timing: 1 / 1 block (100%)');
 data.final.tasks=[{...group.tasks[0]}, {...group.tasks[0],timing_recorded:false}, {...group.tasks[0],timing_recorded:'true'}];
 await vm.runInContext('load()',context);
 assert.equal(progress().length,2);
 assert.equal(progress()[1].children[0].textContent,'Tiến độ timing: 1 / 3 block (33%)');
 assert.equal(progress()[1].children[1].children[0].style.width,'33%');
 const before=root.children[0];doc.activeElement={closest:()=>({})};root.active=doc.activeElement;
 group.image_count=8;await vm.runInContext('load()',context);assert.equal(root.children[0],before);
 doc.activeElement=null;events.focusout();assert(nodes().some(n=>n.textContent==='Pilot · 8 ảnh'));
 doc.visibilityState='hidden';const count=calls;await vm.runInContext('load()',context);assert.equal(calls,count);
});
"""
    path = Path(__file__).resolve().parents[1] / 'src/annotabench/static/workflow.js'
    result = subprocess.run(['node', '-e', script, str(path)], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr

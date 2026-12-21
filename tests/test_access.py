"""Bảo vệ đăng nhập, phân quyền theo vai và danh tính của phiên trên portal."""

import json
import pytest
from fastapi.testclient import TestClient
from annotabench.data import write_json
from annotabench import access
import annotabench.api as api


# Dựng người dùng và phản hồi CVAT giả trong thư mục tạm, không gọi dịch vụ thật.
@pytest.fixture
def enrolled(tmp_path, monkeypatch):
    path=tmp_path/'access.json'
    write_json(path,dict(users={'alice':dict(id=11,role='A1'),'manager':dict(id=15,role='A5')}))
    monkeypatch.setenv('ANNOTABENCH_ACCESS',str(path))
    monkeypatch.setattr(api,'AUTOMATION',tmp_path/'automation')
    access.SESSIONS.clear();access.ATTEMPTS.clear()
    from annotabench.automation import CVAT
    def request(self,method,path,data=None):
        if path=='/api/auth/login':
            if data['password']!='correct':raise RuntimeError('denied')
            self.test_username=data['username'];return dict(key='fixture-token')
        name=self.test_username
        return dict(username=name,id=11 if name=='alice' else 15,groups=['worker'] if name=='alice' else ['admin'])
    monkeypatch.setattr(CVAT,'request',request)
    return TestClient(api.app)


# Đăng nhập qua API để các kịch bản sau dùng phiên và CSRF hợp lệ.
def signin(client,username='alice'):
    response=client.post('/auth/login',json=dict(username=username,password='correct'))
    assert response.status_code==200
    return {'X-M49-CSRF':response.json()['csrf']}


# Kiểm tra từ chối truy cập khi chưa xác thực hoặc thông tin đăng nhập sai.
def test_anonymous_and_invalid_login_fail_closed(enrolled):
    assert enrolled.get('/runs').status_code==401
    assert enrolled.get('/automation/status').status_code==401
    assert enrolled.post('/auth/login',json=dict(username='alice',password='wrong')).status_code==401
    assert enrolled.post('/auth/login',json=dict(username='unknown',password='correct')).status_code==401


@pytest.mark.parametrize('path',['/','/index.html','/app.js','/runs','/runs/'+'a'*64+'/images/1','/docs','/openapi.json','/reference.html','/reference.js','/automation/reference/pilot','/automation/reference/pilot/1/file'])
def test_worker_cannot_access_reference_or_manager_pages(enrolled,path):
    signin(enrolled)
    assert enrolled.get(path).status_code==403


# Giới hạn task và timing theo đúng danh tính của người đang đăng nhập.
def test_worker_only_sees_own_tasks_and_cannot_impersonate(enrolled):
    folder=api.AUTOMATION/'pilot'
    write_json(folder/'state.json',dict(tasks={'one':dict(id=1,annotator='A1',workflow='manual',block='pilot_A1_manual'), 'two':dict(id=2,annotator='A2',workflow='ai_assisted',block='pilot_A2_ai_assisted')}))
    write_json(folder/'status.json',dict(status='waiting',reference_sha256='secret',waiting=[dict(task_id=2)]))
    headers=signin(enrolled)
    payload=enrolled.get('/automation/status').json()
    assert len(payload['pilot']['tasks'])==1
    assert payload['pilot']['tasks'][0]['annotator']=='A1'
    assert 'secret' not in json.dumps(payload)
    assert enrolled.post('/automation/audit/pilot',json={},headers=headers).status_code==403
    assert enrolled.post('/automation/final-lock',json={},headers=headers).status_code==403
    assert enrolled.post('/automation/telemetry/pilot/sync',json={},headers=headers).status_code==403
    assert enrolled.get('/timer.html').status_code==403


# Bảo vệ vòng đời phiên và yêu cầu ghi có kiểm tra CSRF.
def test_session_csrf_logout_and_revocation(enrolled,tmp_path):
    headers=signin(enrolled)
    assert enrolled.cookies.get('m49_session')
    assert enrolled.post('/auth/logout').status_code==403
    assert enrolled.post('/auth/logout',headers={**headers,'Origin':'https://evil.invalid'}).status_code==403
    assert enrolled.post('/auth/logout',headers=headers).status_code==200
    assert enrolled.get('/auth/me').status_code==401
    signin(enrolled)
    write_json(tmp_path/'access.json',dict(users={}))
    assert enrolled.get('/auth/me').status_code==401


def test_manager_can_access_runs(enrolled):
    signin(enrolled,'manager')
    assert enrolled.get('/runs').status_code==200


def test_removed_timer_assets_and_endpoint_are_unavailable(enrolled):
    signin(enrolled)
    for path in ('/timer.html', '/timer.js', '/timer-identity.js'):
        assert enrolled.get(path).status_code == 403
    assert enrolled.post('/automation/timings', json={}).status_code == 403
    headers = signin(enrolled, 'manager')
    for path in ('/timer.html', '/timer.js', '/timer-identity.js', '/automation/timings'):
        assert enrolled.get(path).status_code == 404
    assert enrolled.post('/automation/timings', json={}, headers=headers).status_code in (404, 405)


# Reference và audit phải dùng quyền quản lý cùng danh tính đã xác thực.
def test_reference_and_audit_require_manager_and_record_authenticated_identity(enrolled):
    from test_automation import sample
    from annotabench.data import digest,read_json
    ref,_=sample()
    write_json(api.AUTOMATION.parent/'data/pilot.reference.json',ref)
    headers=signin(enrolled,'manager')
    assert enrolled.get('/automation/reference/pilot').json()['reference']==ref
    payload=dict(confirmed=True,reviewer='forged_name',notes='Fixture audit',reference_sha256=digest(ref))
    assert enrolled.post('/automation/audit/pilot',json=payload,headers=headers).status_code==200
    recorded=read_json(api.AUTOMATION/'pilot/reference_audit.json')
    assert recorded['reviewer']=='manager' and recorded['reviewer_id']==15


def test_static_cache_and_gzip_preserve_security(monkeypatch):
    monkeypatch.setattr(api, 'identity_for_request', lambda r: dict(role='A5'))
    client = TestClient(api.app)
    for path in ('/style.css', '/app.js'):
        response = client.get(path, headers={'Accept-Encoding': 'gzip'})
        assert response.headers['Cache-Control'] == 'private, no-cache'
        assert response.headers['Content-Encoding'] == 'gzip'
        assert response.headers['X-Content-Type-Options'] == 'nosniff'
        assert response.headers['X-Frame-Options'] == 'DENY'
        assert response.headers.get('etag')
    for path in ('/', '/workflow.html', '/login.html', '/health', '/automation/status'):
        assert client.get(path).headers['Cache-Control'] == 'no-store'


def test_denied_requests_are_never_cached(monkeypatch):
    monkeypatch.setattr(api, 'identity_for_request', lambda r: None)
    response = TestClient(api.app).get('/automation/status')
    assert response.status_code == 401
    assert response.headers['Cache-Control'] == 'no-store'
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['X-Frame-Options'] == 'DENY'


def test_logout_button_prefers_header_navigation():
    import subprocess
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('src/annotabench/static/auth.js','utf8');
(async()=>{for(const hasNav of [true,false]){
 let navButtons=[],bodyButtons=[];
 const doc={getElementById:()=>null,querySelectorAll:()=>[],createElement:()=>({}),body:{prepend:n=>bodyButtons.push(n)}};
 if(hasNav)doc.querySelector=()=>({append:n=>navButtons.push(n)});
 const context={document:doc,window:{fetch:async()=>({ok:true,json:async()=>({role:'A5',username:'fixture',cvat_url:'/cvat'})})},location:{href:'https://portal.test/',origin:'https://portal.test'},URL};
 vm.createContext(context);vm.runInContext(source,context);await new Promise(setImmediate);
 assert.equal(navButtons.length,hasNav?1:0);assert.equal(bodyButtons.length,hasNav?0:1);
 assert.equal((navButtons[0]||bodyButtons[0]).textContent,'Đăng xuất · fixture');
}})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('path', ['/members.html', '/members.js', '/admin/members'])
def test_members_manager_only(enrolled, path):
    assert enrolled.get(path).status_code == 401
    headers = signin(enrolled)
    assert enrolled.get(path).status_code == 403
    assert enrolled.put('/admin/members', json={}, headers=headers).status_code == 403
    assert enrolled.post('/automation/reference/pilot', json={}, headers=headers).status_code == 403


def test_members_update_revokes_sessions_and_rejects_stale_or_self_removal(enrolled):
    headers = signin(enrolled, 'manager')
    original = enrolled.get('/admin/members').json()
    users = dict(original['users'], alice=dict(id=11, role='A2'))
    payload = dict(users=users, version=original['version'])
    assert enrolled.put('/admin/members', json=payload).status_code == 403
    updated = enrolled.put('/admin/members', json=payload, headers=headers)
    assert updated.status_code == 200
    assert enrolled.put('/admin/members', json=payload, headers=headers).status_code == 409
    for invalid in ({'alice': users['alice']}, dict(users, alice=dict(id=15, role='A1')), dict(users, alice=dict(id=11, role='admin'))):
        assert enrolled.put('/admin/members', json=dict(users=invalid, version=updated.json()['version']), headers=headers).status_code == 422
    worker = TestClient(api.app)
    signin(worker)
    assert worker.get('/auth/me').json()['role'] == 'A2'
    payload = dict(users=original['users'], version=updated.json()['version'])
    assert enrolled.put('/admin/members', json=payload, headers=headers).status_code == 200
    assert worker.get('/auth/me').status_code == 401


def test_revoked_session_does_not_return_when_original_role_is_restored(enrolled):
    worker = TestClient(api.app)
    signin(worker)
    headers = signin(enrolled, 'manager')
    original = enrolled.get('/admin/members').json()
    changed = dict(original['users'], alice=dict(id=11, role='A2'))
    response = enrolled.put('/admin/members', json=dict(users=changed, version=original['version']), headers=headers)
    assert response.status_code == 200
    restored = enrolled.put('/admin/members', json=dict(users=original['users'], version=response.json()['version']), headers=headers)
    assert restored.status_code == 200
    assert worker.get('/auth/me').status_code == 401


def test_members_reject_ambiguous_role_and_fail_closed_on_broken_config(enrolled, tmp_path):
    headers = signin(enrolled, 'manager')
    state = enrolled.get('/admin/members').json()
    ambiguous = dict(state['users'], another=dict(id=16, role='A1'))
    assert enrolled.put('/admin/members', json=dict(users=ambiguous, version=state['version']), headers=headers).status_code == 422
    (tmp_path / 'access.json').write_text('{broken', encoding='utf-8')
    assert enrolled.get('/auth/me').status_code == 401
    assert enrolled.post('/auth/login', json=dict(username='alice', password='correct')).status_code == 401


def test_ground_truth_bounds_streamed_upload_and_rejects_malformed_json(enrolled, monkeypatch):
    headers = signin(enrolled, 'manager')
    monkeypatch.setattr(api, 'MAX_REFERENCE_BYTES', 128)
    assert enrolled.post('/automation/reference/pilot', content=iter([b' ' * 100, b' ' * 100]), headers=headers).status_code == 413
    for body in (b'{invalid', b'[]', b'null', b'\xff'):
        assert enrolled.post('/automation/reference/pilot', content=body, headers=headers).status_code == 422
    assert not (api.AUTOMATION.parent / 'data/pilot.reference.json').exists()


def test_ground_truth_upload_versions_validation_and_locks(enrolled):
    from copy import deepcopy
    from test_automation import sample
    from annotabench.data import digest, read_json
    ref, _ = sample()
    payload = dict(reference=ref, notes='Reviewed source', reference_sha256=None)
    route = '/automation/reference/pilot'
    assert enrolled.post(route, json=payload).status_code == 401
    headers = signin(enrolled, 'manager')
    assert enrolled.post(route, json=payload).status_code == 403
    result = enrolled.post(route, json=payload, headers=headers)
    assert result.status_code == 200 and result.json()['audit_current'] is False
    current = api.AUTOMATION.parent / 'data/pilot.reference.json'
    assert read_json(current) == ref
    assert enrolled.post(route, json=payload, headers=headers).status_code == 409
    revised = deepcopy(ref)
    revised['annotations'] = [dict(id=1, image_id=1, category_id=1, bbox=[1, 1, 10, 10])]
    payload.update(reference=revised, reference_sha256=digest(ref))
    assert enrolled.post(route, json=payload, headers=headers).status_code == 200
    history = api.AUTOMATION / 'pilot/references'
    assert read_json(history / f'{digest(ref)}.json') == ref
    records = [read_json(p) for p in (history / 'revisions').glob('*.json')]
    assert len(records) == 2 and all(r['reviewer'] == 'manager' for r in records)
    payload['reference_sha256'] = digest(revised)
    bad = deepcopy(revised); bad['images'][0]['width'] += 1
    assert enrolled.post(route, json=dict(payload, reference=bad), headers=headers).status_code == 422
    for invalid in ({}, None, dict(revised, annotations=[dict(id=1, image_id=1, category_id=1, bbox=[-1, 0, 1, 1])])):
        assert enrolled.post(route, json=dict(payload, reference=invalid), headers=headers).status_code == 422
    assert read_json(current) == revised
    write_json(api.AUTOMATION / 'pilot/status.json', dict(status='evaluated'))
    assert enrolled.post(route, json=payload, headers=headers).status_code == 409
    assert enrolled.post('/automation/reference/unknown', json=payload, headers=headers).status_code == 404


def test_login_reports_cvat_outage_without_leaking_details(enrolled, monkeypatch):
    from annotabench.automation import CVAT
    def offline(*args):
        raise ConnectionError("fixture upstream details")
    monkeypatch.setattr(CVAT, "request", offline)
    response = enrolled.post("/auth/login", json={"username": " alice ", "password": "fixture"})
    assert response.status_code == 503
    assert response.json() == {"detail": "CVAT unavailable"}

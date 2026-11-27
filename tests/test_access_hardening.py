from copy import deepcopy
import httpx
import pytest
from fastapi.testclient import TestClient
import annotabench.cvat_gateway as gateway
from annotabench.automation import synchronize,task_plan
from annotabench.data import write_json
from test_automation import sample,FakeCVAT


@pytest.fixture
def proxy_mock(monkeypatch):
    monkeypatch.setenv('ANNOTABENCH_CVAT_PUBLIC','https://host.example:8443')
    seen=[]
    def handler(request):
        seen.append(request)
        return httpx.Response(200,headers=[('Set-Cookie','sessionid=cvat-only; Path=/; HttpOnly'),('Set-Cookie','csrftoken=csrf; Path=/'),('Set-Cookie','m49_session=should-not-pass; Path=/')],json={'ok':True})
    real=httpx.AsyncClient
    monkeypatch.setattr(gateway.httpx,'AsyncClient',lambda **kwargs:real(transport=httpx.MockTransport(handler),**kwargs))
    return TestClient(gateway.app),seen


@pytest.mark.parametrize('headers',[{}, {'Referer':'https://evil.invalid/page'}, {'Origin':'null'}, {'Origin':'https://evil.invalid','Referer':'https://host.example:8443/'}])
def test_gateway_never_forges_trust_for_unknown_write_source(proxy_mock,headers):
    client,seen=proxy_mock
    assert client.post('/api/auth/login',headers=headers,json={}).status_code==403
    assert not seen


def test_gateway_cookie_separation_secure_flags_and_signup_block(proxy_mock):
    client,seen=proxy_mock
    response=client.post('/api/auth/login',headers={'Origin':'https://host.example:8443','Cookie':'m49_session=portal-secret; sessionid=cvat-cookie; csrftoken=csrf'},json={})
    assert response.status_code==200
    assert 'm49_session' not in seen[0].headers.get('cookie','')
    assert 'portal-secret' not in str(seen[0].headers)
    assert 'sessionid=cvat-cookie' in seen[0].headers['cookie']
    cookies=response.headers.get_list('set-cookie')
    assert len(cookies)==2 and all('Secure' in c for c in cookies)
    assert all('m49_session' not in c for c in cookies)
    seen.clear()
    assert client.post('/api/auth/register/',headers={'Origin':'https://host.example:8443'},json={}).status_code==403
    assert not seen


def test_gateway_accepts_checked_same_origin_referer(proxy_mock):
    client,seen=proxy_mock
    assert client.post('/api/auth/login',headers={'Referer':'https://host.example:8443/auth/login'},json={}).status_code==200
    assert seen[0].headers['origin']=='http://localhost'


@pytest.mark.parametrize('users',[{}, {'only_a1':dict(id=1,role='A1')}])
def test_missing_role_stops_sync_before_any_cvat_call(tmp_path,monkeypatch,users):
    path=tmp_path/'access.json';write_json(path,dict(users=users))
    monkeypatch.setenv('ANNOTABENCH_ACCESS',str(path))
    ref,assign=sample();plan=task_plan(ref,assign,'pilot')
    class NoCalls(FakeCVAT):
        def list(self,path):raise AssertionError('CVAT called before role preflight')
        def request(self,*args,**kwargs):raise AssertionError('CVAT changed before role preflight')
    with pytest.raises(ValueError,match='account mapping'):
        synchronize(NoCalls(plan[0]),ref,ref,plan,tmp_path/'state.json',tmp_path)
    assert not (tmp_path/'state.json').exists()


def test_browser_timer_defaults_to_authenticated_identity_and_blocks_other_session():
    import shutil,subprocess
    if not shutil.which('node'):
        pytest.skip('Node needed for browser identity state simulation')
    subprocess.run(['node','tests/timer_identity_check.js'],check=True,capture_output=True,text=True)


def test_expired_session_does_not_navigate_away_during_timing_save():
    import shutil,subprocess
    if not shutil.which('node'):
        pytest.skip('Node needed for session expiry simulation')
    subprocess.run(['node','tests/auth_expiry_check.js'],check=True,capture_output=True,text=True)

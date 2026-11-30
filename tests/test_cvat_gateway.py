"""Bảo vệ kiểm tra origin khi ghi và giới hạn viết lại liên kết CVAT."""

from fastapi.testclient import TestClient
from annotabench.cvat_gateway import app, rewrite_links


# Origin lạ phải bị chặn trước khi yêu cầu có thể tới CVAT.
def test_gateway_rejects_foreign_write_origin_before_upstream(monkeypatch):
    monkeypatch.setenv('ANNOTABENCH_CVAT_PUBLIC','https://host.example:8443')
    c=TestClient(app)
    assert c.post('/api/auth/login',json={},headers={'Origin':'https://evil.invalid'}).status_code==403


# Chỉ thay origin dự kiến, giữ nguyên liên kết tới máy chủ không liên quan.
def test_gateway_rewrites_only_expected_origin():
    assert rewrite_links({'result_url':'http://localhost/api/requests/1'},'https://host.example:8443')['result_url']=='https://host.example:8443/api/requests/1'
    assert rewrite_links('https://unrelated.invalid/','https://host.example:8443')=='https://unrelated.invalid/'

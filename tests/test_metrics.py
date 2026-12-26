from fastapi.testclient import TestClient

from annotabench import api


def test_metrics_endpoint_exposes_prometheus_text_on_loopback():
    client = TestClient(api.app)
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    assert "annotabench_process_uptime_seconds" in res.text
    assert "annotabench_http_requests_total" in res.text
    assert "annotabench_runs_total" in res.text


def test_metrics_endpoint_rejects_forwarded_requests():
    client = TestClient(api.app)
    res = client.get("/metrics", headers={"x-forwarded-for": "203.0.113.10"})
    assert res.status_code in (401, 403)

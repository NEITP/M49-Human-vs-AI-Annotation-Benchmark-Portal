"""OpenAPI 3.1 schema completeness, drift detection, and RBAC protection tests."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

import annotabench.api as api

ROOT = Path(__file__).resolve().parents[1]
OPENAPI_PATH = ROOT / "docs" / "openapi.json"


def test_openapi_routes_have_tags_and_summaries():
    schema = api.app.openapi()
    assert schema.get("openapi", "").startswith("3.")
    paths = schema.get("paths", {})
    assert "/runs/compare" in paths
    assert "/runs/{run_id}/diagnostics" in paths
    assert "/runs/{run_id}/verify" in paths
    assert "/runs/{run_id}/report.md" in paths
    for path, methods in paths.items():
        for method, operation in methods.items():
            if method.lower() not in ("get", "post", "put", "delete", "patch"):
                continue
            assert operation.get("tags"), f"Missing tags for {method.upper()} {path}"
            assert operation.get("summary"), f"Missing summary for {method.upper()} {path}"


def test_exported_openapi_matches_live_schema():
    assert OPENAPI_PATH.is_file(), "docs/openapi.json missing; run python tools/export_openapi.py"
    stored = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    live = api.app.openapi()
    assert stored == live, "docs/openapi.json is out of date; re-run python tools/export_openapi.py"


def test_openapi_and_docs_rbac_enforcement(monkeypatch):
    monkeypatch.delenv("ANNOTABENCH_DEMO", raising=False)
    monkeypatch.delenv("ANNOTABENCH_LOCAL_REVIEW", raising=False)
    client = TestClient(api.app)

    # Unauthenticated -> 401
    monkeypatch.setattr(api, "identity_for_request", lambda r: None)
    assert client.get("/openapi.json").status_code == 401
    assert client.get("/docs").status_code == 401

    # Annotator A1 -> 403
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A1", id=11, username="alice", csrf="c"))
    assert client.get("/openapi.json").status_code == 403
    assert client.get("/docs").status_code == 403

    # Manager A5 -> 200
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A5", id=5, username="lead", csrf="c"))
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200

    # Demo mode (loopback) -> 200
    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    monkeypatch.setattr(api, "identity_for_request", lambda r: None)
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200

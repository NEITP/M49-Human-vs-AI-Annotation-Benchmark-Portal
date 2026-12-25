"""Regression tests for Stage 1 security headers, session hygiene, /runs resilience, and UI fixes."""
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from annotabench import access, api
from annotabench.data import write_json

ROOT = Path(__file__).resolve().parents[1]


def test_revoke_session_and_prune_stale_attempts(monkeypatch):
    access.SESSIONS.clear()
    access.ATTEMPTS.clear()
    token = "sample-session-token"
    key = hashlib.sha256(token.encode()).hexdigest()
    access.SESSIONS[key] = dict(username="manager", id=1, role="A5", csrf="c", expires=time.monotonic() + 3600)
    assert hasattr(access, "revoke_session")
    access.revoke_session(token)
    assert key not in access.SESSIONS
    # Revoking unknown/empty token must be a safe no-op
    access.revoke_session("")
    access.revoke_session("missing")

    # Seed stale IPs older than 60s and confirm login prunes them
    now = time.monotonic()
    access.ATTEMPTS["10.0.0.1"] = [now - 120.0]
    access.ATTEMPTS["10.0.0.2"] = [now - 90.0]
    monkeypatch.setattr(access, "members", lambda: {})
    with pytest.raises(Exception):
        access.login("nobody", "pw", "10.0.0.3")
    assert "10.0.0.1" not in access.ATTEMPTS
    assert "10.0.0.2" not in access.ATTEMPTS
    assert "10.0.0.3" in access.ATTEMPTS


def test_sign_in_handles_missing_client_without_500(monkeypatch):
    class FakeRequest:
        client = None
        url = type("U", (), {"scheme": "http"})()

    class FakeResponse:
        def set_cookie(self, *args, **kwargs):
            pass

    captured = {}

    def fake_login(username, password, address):
        captured["address"] = address
        return "tok", dict(username=username, role="A5", csrf="csrf-tok")

    monkeypatch.setattr(access, "login", fake_login)
    result = api.sign_in(dict(username="manager", password="secret"), FakeRequest(), FakeResponse())
    assert result == dict(username="manager", role="A5", csrf="csrf-tok")
    assert captured["address"] == "unknown"


def test_security_headers_portal_and_docs(monkeypatch):
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A5", username="m", id=1, csrf="c"))
    client = TestClient(api.app)
    for path in ("/health", "/", "/app.js", "/login.html"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        csp = response.headers.get("Content-Security-Policy", "")
        assert "script-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "object-src 'none'" in csp

    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert docs_res.headers["Referrer-Policy"] == "no-referrer"
    docs_csp = docs_res.headers.get("Content-Security-Policy", "")
    assert "cdn.jsdelivr.net" in docs_csp


def test_list_runs_skips_corrupt_enriches_and_sorts_newest_first(tmp_path, monkeypatch):
    older_id = "1" * 64
    newer_id = "2" * 64
    corrupt_id = "3" * 64
    real_id = "4" * 64

    def make_run(rid, data_kind, dataset, split, image_count, f1_m, f1_a, mtime_sec):
        folder = tmp_path / rid
        folder.mkdir()
        write_json(folder / "result.json", dict(
            run_id=rid,
            data_kind=data_kind,
            metrics=dict(
                manual=dict(overall=dict(f1=f1_m), resources=dict(image_count=image_count)),
                ai_assisted=dict(overall=dict(f1=f1_a), resources=dict(image_count=image_count)),
            ),
        ))
        write_json(folder / "reference.json", dict(
            info=dict(dataset=dataset, split=split),
            images=[dict(id=i) for i in range(1, image_count + 1)],
            categories=[],
            annotations=[],
        ))
        os.utime(folder / "result.json", (mtime_sec, mtime_sec))

    now = time.time()
    make_run(older_id, "synthetic_fixture", "BDD100K", "pilot", 4, 0.71, 0.82, now - 300)
    make_run(newer_id, "synthetic_fixture", "KITTI", "final", 12, 0.75, 0.88, now - 10)
    make_run(real_id, "real", "BDD100K", "final", 48, 0.80, 0.89, now - 5)
    corrupt_dir = tmp_path / corrupt_id
    corrupt_dir.mkdir()
    (corrupt_dir / "result.json").write_text("{broken json", encoding="utf-8")

    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(api, "identity_for_request", lambda r: dict(role="A5"))
    monkeypatch.delenv("ANNOTABENCH_DEMO", raising=False)

    client = TestClient(api.app)
    runs = client.get("/runs").json()
    assert [r["run_id"] for r in runs] == [real_id, newer_id, older_id]
    assert runs[1]["dataset"] == "KITTI"
    assert runs[1]["split"] == "final"
    assert runs[1]["image_count"] == 12
    assert runs[1]["f1_manual"] == 0.75
    assert runs[1]["f1_ai_assisted"] == 0.88
    assert isinstance(runs[1]["modified_at"], str)

    monkeypatch.setenv("ANNOTABENCH_DEMO", "1")
    demo_runs = client.get("/runs").json()
    assert [r["run_id"] for r in demo_runs] == [newer_id, older_id]


def test_frontend_stage1_bug_fixes():
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('src/annotabench/static/app.js', 'utf8');
const html = fs.readFileSync('src/annotabench/static/index.html', 'utf8');
class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.style = {}; this.value = ''; this._text = ''; this.checked = false; this.disabled = false; this.className = ''; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  setAttribute(k, v) { (this.attributes ??= {})[k] = String(v); }
  getAttribute(k) { return this.attributes?.[k] ?? null; }
  addEventListener(t, h) { (this.listeners ??= {})[t] = h; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this._text = ''; this.children = c; }
}
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element('el')]));
for (const k of ['tp', 'fp', 'fn']) nodes['filter-' + k].checked = true;
nodes.class.value = 'overall';
nodes.workflow.value = 'manual';
nodes['compare-mode'].checked = false;
nodes['error-mode'].checked = false;
nodes['image-metrics-compare'].textContent = 'STALE COMPARISON';
const ctx = vm.createContext({
  document: { getElementById: id => nodes[id], createElement: t => new Element(t), documentElement: new Element('html') },
  fetch: async () => ({ ok: true, json: async () => [] }),
  localStorage: { getItem: () => null }, location: { search: '' }, URLSearchParams, setInterval: () => {},
});
vm.runInContext(source, ctx);
const q = { precision: .8, recall: .75, f1: .774, matched_iou: .9, images: 2 };
const m = sec => ({ overall: { ...q }, per_class: {}, coco_ap: { map_50_95: .6 }, resources: { human_active_seconds: sec, inference_seconds: 10, image_count: 2, submitted_boxes: 4, human_seconds_per_image: sec / 2, human_seconds_per_box: sec / 4, cost: 0 } });
ctx.fixture = { metrics: { manual: m(120), ai_prelabel: m(0), ai_assisted: m(90) } };
vm.runInContext('current = fixture; render(); draw();', ctx);
assert.equal(nodes['image-metrics-compare'].textContent, '');
assert.equal(nodes['action-mode'].disabled, true);
nodes.workflow.value = 'ai_assisted';
vm.runInContext('draw();', ctx);
assert.equal(nodes['action-mode'].disabled, false);
nodes['error-mode'].checked = true;
vm.runInContext('draw();', ctx);
assert.equal(nodes['action-mode'].disabled, true);
assert.equal(nodes.metrics.children[2].children[6].className, 'num-col best-value');
"""
    res = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stdout + res.stderr

"""Bảo vệ cấu trúc trang dashboard cho A5 và các kịch bản hiển thị trong Node VM."""

from html.parser import HTMLParser
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

import annotabench.api as api


ROOT = Path(__file__).resolve().parents[1]
OLD_IDS = "run status comparison metrics bars correction notes class download viewer image workflow gt canvas image-status".split()
NEW_IDS = "kpi-cards prev-image next-image image-counter image-sort timeofday-section timing-section speed-summary timeofday-body annotator-timing-body block-timing-body operating-summary time-bars correction-bars download-csv error-mode image-metrics error-legend".split()


# Phân tích HTML để kiểm tra ID duy nhất, thứ tự script và điều khiển cần thiết.
@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_dashboard_page_for_a5(path, monkeypatch):
    monkeypatch.setattr(api, "identity_for_request", lambda request: dict(role="A5", id=5, username="fixture_A5"))

    class Page(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
            self.scripts = []
            self.attributes = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if "id" in attrs:
                self.ids.append(attrs["id"])
                self.attributes[attrs["id"]] = attrs
            if tag == "script":
                self.scripts.append(attrs.get("src"))

    response = TestClient(api.app).get(path)
    assert response.status_code == 200
    page = Page()
    page.feed(response.text)
    assert set(OLD_IDS + NEW_IDS) <= set(page.ids)
    assert set("class-chart ci-chart image-list compare-mode compare-workflow compare-pane "
               "canvas-compare primary-canvas-title compare-canvas-title image-metrics-compare".split()) <= set(page.ids)
    for box_type in ("tp", "fp", "fn"):
        attrs = page.attributes[f"filter-{box_type}"]
        assert attrs["type"] == "checkbox" and "checked" in attrs and "disabled" in attrs
    assert "hidden" in page.attributes["compare-pane"]
    assert len(page.ids) == len(set(page.ids))
    assert page.scripts == ["/auth.js", "/app.js"]
    assert page.attributes["error-mode"]["type"] == "checkbox"
    assert "checked" not in page.attributes["error-mode"]
    assert page.attributes["image-metrics"]["role"] == "status"
    assert "Tải bảng CSV" in response.text
    assert response.text.index('id="image-status"') < response.text.index('id="image-metrics"')
    assert "Giây người/ảnh" in response.text
    assert "Giây người/hộp" in response.text


# Chạy từng kịch bản VM để kiểm tra render, xuất CSV và lớp phủ lỗi hộp.
@pytest.mark.parametrize("scenario", ["full", "legacy", "xss", "csv", "boxes", "operating", "viewer", "kpis", "navigation", "parallel", "reference", "charts", "compare"])
def test_dashboard_render(scenario):
    result = subprocess.run(
        ["node", "tests/dashboard_check.js", scenario], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_dashboard_layout_contract():
    html = (ROOT / 'src/annotabench/static/index.html').read_text(encoding='utf8')
    css = (ROOT / 'src/annotabench/static/style.css').read_text(encoding='utf8')
    assert '<nav class="subnav"' in html
    for target in ['comparison', 'timeofday-section', 'timing-section', 'viewer']:
        assert f'href="#{target}"' in html
    assert html.index('id="class"') < html.index('id="metrics"')
    assert 'position: sticky' in css and 'top: 0' in css
    assert 'width: auto' in css and 'max-width: 100%' in css
    assert 'gap: 10px 14px' in css and '#image-counter {' in css
    assert 'main > section:first-child:not(.intro)' in css and 'min-width: 240px' in css
    assert 'nét chấm-gạch' in html and 'nét đứt' in html


def test_dashboard_uses_dedicated_timer():
    script = (ROOT / "src/annotabench/static/app.js").read_text(encoding="utf-8")
    html = (ROOT / "src/annotabench/static/index.html").read_text(encoding="utf-8")
    assert "annotabench-timer" not in script
    assert 'href="/timer.html"' in html


def test_vietnamese_errors_and_shared_styles():
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('src/annotabench/static/login.js','utf8').split('// Gửi form')[0];
const context={};vm.createContext(context);vm.runInContext(source,context);
for(const message of ['Invalid credentials or CVAT unavailable','Account is not enrolled for this portal','Too many sign-in attempts','Username and password required','Sign in required','A5 access required','CSRF validation failed','Timing is locked after split evaluation; existing timings preserved','Session ID already contains different timing; original preserved','Session must match a CVAT block from the workflow page','Cannot submit timing for another annotator','Valid session UUID','Reference changed','Finish the pilot benchmark','HTTP 401','HTTP 403','HTTP 404','HTTP 409','HTTP 422','HTTP 500','offline']){
 const translated=context.m49ErrorMessage(message);assert(!translated.includes(message));assert(/[àáảãạăâđêôơư]/i.test(translated));
}
"""
    result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
    css = (ROOT / 'src/annotabench/static/style.css').read_text(encoding='utf-8')
    assert 'main a {' in css and 'text-decoration: underline' in css
    assert '#session-expired {' in css and 'header nav button' in css

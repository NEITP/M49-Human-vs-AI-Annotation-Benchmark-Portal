"""Bảo vệ cấu trúc trang dashboard cho A5 và các kịch bản hiển thị trong Node VM."""

from html.parser import HTMLParser
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

import annotabench.api as api


ROOT = Path(__file__).resolve().parents[1]
OLD_IDS = "run status comparison metrics bars correction notes class download viewer image workflow gt canvas image-status timer annotator timing-workflow block clock start pause finish timer-status".split()
NEW_IDS = "speed-summary timeofday-body annotator-timing-body block-timing-body operating-summary time-bars correction-bars download-csv error-mode image-metrics error-legend".split()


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
    assert len(page.ids) == len(set(page.ids))
    assert page.scripts == ["/auth.js", "/app.js", "/timer-identity.js"]
    assert page.attributes["error-mode"]["type"] == "checkbox"
    assert "checked" not in page.attributes["error-mode"]
    assert page.attributes["image-metrics"]["role"] == "status"
    assert "Tải bảng CSV" in response.text
    assert response.text.index('id="image-status"') < response.text.index('id="image-metrics"')
    assert "Giây người/ảnh" in response.text
    assert "Giây người/hộp" in response.text


# Chạy từng kịch bản VM để kiểm tra render, xuất CSV và lớp phủ lỗi hộp.
@pytest.mark.parametrize("scenario", ["full", "legacy", "xss", "csv", "boxes", "operating", "viewer"])
def test_dashboard_render(scenario):
    result = subprocess.run(
        ["node", "tests/dashboard_check.js", scenario], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr

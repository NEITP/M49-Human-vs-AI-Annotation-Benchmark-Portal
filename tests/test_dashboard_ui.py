from html.parser import HTMLParser
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

import annotabench.api as api


ROOT = Path(__file__).resolve().parents[1]
OLD_IDS = "run status comparison metrics bars correction notes class download viewer image workflow gt canvas image-status timer annotator timing-workflow block clock start pause finish timer-status".split()
NEW_IDS = "speed-summary timeofday-body annotator-timing-body block-timing-body".split()


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_dashboard_page_for_a5(path, monkeypatch):
    monkeypatch.setattr(api, "identity_for_request", lambda request: dict(role="A5", id=5, username="fixture_A5"))

    class Page(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
            self.scripts = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if "id" in attrs:
                self.ids.append(attrs["id"])
            if tag == "script":
                self.scripts.append(attrs.get("src"))

    response = TestClient(api.app).get(path)
    assert response.status_code == 200
    page = Page()
    page.feed(response.text)
    assert set(OLD_IDS + NEW_IDS) <= set(page.ids)
    assert len(page.ids) == len(set(page.ids))
    assert page.scripts == ["/auth.js", "/app.js", "/timer-identity.js"]
    assert "Giây người/ảnh" in response.text
    assert "Giây người/hộp" in response.text


@pytest.mark.parametrize("scenario", ["full", "legacy", "xss"])
def test_dashboard_render(scenario):
    result = subprocess.run(
        ["node", "tests/dashboard_check.js", scenario], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr

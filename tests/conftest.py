"""Cấu hình fixture chung để tách kiểm thử chức năng khỏi kiểm thử xác thực."""

import pytest


# Giả lập vai quản lý cho test cũ; riêng nhóm phân quyền dùng xác thực thật.
@pytest.fixture(autouse=True)
def existing_api_tests_use_manager(monkeypatch, request, tmp_path):
    """Legacy functional tests use an explicit manager; access tests use real auth."""
    if request.module.__name__ == "test_access":
        return
    monkeypatch.setenv("ANNOTABENCH_ACCESS", str(tmp_path / "unconfigured-access.json"))
    import annotabench.api as api
    monkeypatch.setattr(api, "identity_for_request", lambda request: dict(username="fixture_A5",id=5,role="A5",csrf="fixture"))
    monkeypatch.setattr(api, "check_csrf", lambda request, actor: True)

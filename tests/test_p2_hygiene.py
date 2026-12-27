"""Bảo vệ lọc crowd và các điều kiện vệ sinh cấu hình triển khai đợt 2C.

Regression coverage for Wave 2C conversion and deployment hygiene."""

import json
from pathlib import Path
import re

from PIL import Image, __version__ as pillow_version
import pytest

from annotabench.data import CLASSES, read_json, validate
from annotabench.pipeline import prepare


ROOT = Path(__file__).resolve().parents[1]


# Dùng nhãn tổng hợp để kiểm tra bỏ crowd mà giữ nguyên hộp thông thường.
@pytest.mark.parametrize("include_crowd", [False, True])
def test_prepare_skips_crowd_and_preserves_regular_boxes(tmp_path, include_crowd):
    images = tmp_path / "images"
    images.mkdir()
    regular = [
        dict(category="car", box2d=dict(x1=10, y1=20, x2=30, y2=50)),
        dict(category="person", attributes={"crowd": False}, iscrowd=0,
             box2d=dict(x1=40, y1=10, x2=50, y2=60)),
    ]
    records = []
    for index in range(2):
        name = f"frame{index}.png"
        Image.new("RGB", (100, 80)).save(images / name)
        labels = list(regular)
        if include_crowd:
            labels.append(dict(category="car", attributes={"crowd": True},
                               box2d=dict(x1=0, y1=0, x2=90, y2=70)))
            if index:
                labels.append(dict(category="person", iscrowd=1,
                                   box2d=dict(x1=0, y1=0, x2=90, y2=70)))
                # Both flags identify one region, counted only once.
                labels.append(dict(category="car", attributes={"crowd": True}, iscrowd=1,
                                   box2d=dict(x1=0, y1=0, x2=90, y2=70)))
        records.append(dict(name=name, labels=labels))
    labels_path = tmp_path / "labels.json"
    labels_path.write_text(json.dumps(records), encoding="utf-8")

    prepare(labels_path, images, tmp_path / "output", pilot_count=1, final_count=1)

    for split in ("pilot", "final"):
        data = read_json(tmp_path / "output" / f"{split}.reference.json")
        validate(data)
        image = data["images"][0]
        expected_skips = (3 if image["file_name"] == "frame1.png" else 1) if include_crowd else 0
        assert data["info"]["conversion_stats"] == {"skipped_crowd_boxes": expected_skips}
        assert data["categories"] == [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
        assert image["id"] == 1
        assert (image["width"], image["height"]) == (100, 80)
        assert len(image["sha256"]) == 64
        assert data["annotations"] == [
            dict(id=1, image_id=1, category_id=1, bbox=[10, 20, 20, 30],
                 area=600, iscrowd=0, attributes={}),
            dict(id=2, image_id=1, category_id=3, bbox=[40, 10, 10, 50],
                 area=500, iscrowd=0, attributes={"crowd": False}),
        ]


# Kiểm tra cấu hình container theo các yêu cầu triển khai của repo.
def test_container_configuration():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "python:3.12-slim@sha256:" in dockerfile
    assert "FROM ${PYTHON_IMAGE}" in dockerfile
    assert "WORKDIR /app" in dockerfile
    assert re.search(r"^USER\s+annotabench\s*$", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile
    assert "urllib.request" in dockerfile
    assert "http://127.0.0.1:8000/health" in dockerfile
    assert "timeout=3" in dockerfile
    assert "ENV ANNOTABENCH_WORKSPACE=/app" in dockerfile
    assert "--proxy-headers" in dockerfile
    for directory in ("src", "configs", "docs"):
        assert f"COPY {directory} ./{directory}" in dockerfile
    assert "127.0.0.1:8000:8000" in compose
    assert "host.docker.internal:host-gateway" in compose
    assert "ANNOTABENCH_CVAT:-http://host.docker.internal:8080" in compose
    assert "ANNOTABENCH_CVAT_PUBLIC:-http://localhost:8080" in compose
    mounts = [line.strip().split("#", 1)[0].strip() for line in compose.splitlines()
              if line.strip().startswith("- ./")]
    assert "- ./artifacts:/app/artifacts" in mounts
    assert not any("/app/artifacts:ro" in mount for mount in mounts)
    assert "- ./configs:/app/configs:ro" in mounts
    assert "- ./docs:/app/docs:ro" in mounts
    for name, path in {"WORKSPACE": "/app", "AUTOMATION": "/app/artifacts/automation",
                       "RUNS": "/app/artifacts/runs", "IMAGES": "/app/artifacts/images"}.items():
        assert f"ANNOTABENCH_{name}: {path}" in compose


# Kiểm tra cấu hình CI và sự hiện diện của giấy phép.
def test_ci_and_license():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    for required in ("pytest", "actions/checkout@", "actions/setup-python@",
                     "actions/setup-node@", "contents: read", "push",
                     "pull_request", "ubuntu-latest", 'python-version: "3.12"',
                     'node-version: "20"', 'python -m pip install -e ".[test]"',
                     "docker build"):
        assert required in workflow
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    for required in ("MIT License", "Third-Party Licenses & Dataset Terms",
                     "AGPL-3.0", "ultralytics", ".[inference]", "BDD100K", "KITTI"):
        assert required in license_text


# Đối chiếu ràng buộc Pillow với phiên bản thực đang được kiểm thử.
def test_pillow_requirement_and_installed_version():
    assert '"pillow>=13,<14"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert int(pillow_version.split(".")[0]) >= 13

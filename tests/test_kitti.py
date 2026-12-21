"""Bảo vệ chuyển đổi KITTI bằng ảnh và nhãn nhỏ được tạo trong kiểm thử.

KITTI conversion contracts, using only tiny generated images and labels."""
from copy import deepcopy
import subprocess
import sys
from pathlib import Path

from PIL import Image
import pytest

from annotabench.data import CLASSES, WORKFLOWS, file_hash, read_json, validate
from annotabench.pipeline import assignments, evaluate_run, prepare_kitti


# Tạo một dòng nhãn KITTI với lớp và hộp có thể tùy chỉnh.
def label(kind="Car", box=(1, 2, 15, 12)):
    return f"{kind} 0.25 1 -1 {' '.join(map(str, box))} 1 2 3 4 5 6 0"


# Ghi cặp ảnh và nhãn tổng hợp trong thư mục tạm.
def sample(root, stem="000001", lines=None, extension=".png"):
    labels, images = root / "label_2", root / "image_2"
    labels.mkdir(exist_ok=True, parents=True)
    images.mkdir(exist_ok=True, parents=True)
    Image.new("RGB", (20, 16), "gray").save(images / (stem + extension))
    (labels / (stem + ".txt")).write_text(
        "\n".join([label()] if lines is None else lines) + "\n", encoding="utf-8")
    return labels, images


# Gọi converter rồi đọc các split để đối chiếu nội dung.
def convert(root, **kwargs):
    paths = prepare_kitti(root / "label_2", root / "image_2", root / "out",
                          pilot_count=kwargs.pop("pilot_count", 1),
                          final_count=kwargs.pop("final_count", 0), **kwargs)
    return {split: read_json(path) for split, path in paths.items()}


# Kiểm tra ánh xạ lớp, checksum và chia Pilot/Final tái lập không giao nhau.
def test_mapping_manifest_and_deterministic_disjoint_splits(tmp_path):
    for index in reversed(range(8)):
        sample(tmp_path, f"{index:06}", [label(k) for k in
               ("Car", "Truck", "Pedestrian", "Cyclist", "Person_sitting", "Tram", "Misc")],
               extension=".JPG" if index % 2 else ".png")
    first = convert(tmp_path, pilot_count=3, final_count=3, seed=19)
    paths = prepare_kitti(tmp_path / "label_2", tmp_path / "image_2", tmp_path / "again", 3, 3, 19)
    assert all(isinstance(path, Path) for path in paths.values())
    assert first == {split: read_json(path) for split, path in paths.items()}
    assert not {im["file_name"] for im in first["pilot"]["images"]} & {
        im["file_name"] for im in first["final"]["images"]}
    for split, data in first.items():
        validate(data)
        assert data["categories"] == [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
        assert {a["category_id"] for a in data["annotations"]} == {1, 2, 3, 4}
        assert [a["id"] for a in data["annotations"]] == list(range(1, len(data["annotations"]) + 1))
        assert [im["id"] for im in data["images"]] == [1, 2, 3]
        for image in data["images"]:
            assert (image["width"], image["height"]) == (20, 16)
            assert image["sha256"] == file_hash(tmp_path / "image_2" / image["file_name"])
            assert len(image["sha256"]) == 64
            assert image["attributes"]["kitti_stem"] == Path(image["file_name"]).stem
        assert data["annotations"][0]["attributes"] == dict(
            kitti_type="Car", truncated=0.25, occluded=1, clipped=False)
        info = data["info"]
        assert (info["dataset"], info["split"], info["seed"], info["status"]) == (
            "KITTI", split, 19, "reference_requires_audit")
        assert info["unsupported_classes"] == ["traffic_light"]
        assert info["conversion_stats"]["excluded_labels"] == {
            "Person_sitting": 3, "Tram": 3, "Misc": 3}
        assert "traffic_light" in " ".join(info["limitations"])
        assert "iscrowd" in " ".join(info["limitations"])


# Chính sách Van và DontCare phải tường minh trước bước lấy mẫu.
@pytest.mark.parametrize("policy,category", [("exclude", None), ("car", 1), ("heavy_vehicle", 2)])
def test_explicit_van_policies(tmp_path, policy, category):
    sample(tmp_path, lines=[label("Van")])
    data = convert(tmp_path, van_policy=policy)["pilot"]
    assert [a["category_id"] for a in data["annotations"]] == ([] if category is None else [category])
    assert data["info"]["van_policy"] == policy
    assert data["info"]["category_aliases"].get("Van") == (None if category is None else policy)
    assert data["info"]["conversion_stats"]["excluded_labels"] == ({"Van": 1} if category is None else {})


@pytest.mark.parametrize("kwargs", [dict(van_policy="truck"), dict(pilot_count=-1),
    dict(final_count=-1), dict(pilot_count=0, final_count=0)])
def test_invalid_arguments(tmp_path, kwargs):
    with pytest.raises(ValueError):
        convert(tmp_path, **kwargs)


def test_dontcare_kept_or_skipped_before_sampling(tmp_path):
    sample(tmp_path, "000001", [label(), label("DontCare"), label("DontCare")])
    sample(tmp_path, "000002", [])
    data = convert(tmp_path, pilot_count=2)["pilot"]
    assert data["info"]["conversion_stats"]["dontcare_boxes"] == 2
    assert data["info"]["conversion_stats"]["skipped_dontcare_images"] == 0
    assert {im["attributes"]["kitti_stem"]: im["attributes"]["dontcare_count"]
            for im in data["images"]} == {"000001": 2, "000002": 0}
    assert len(data["annotations"]) == 1
    assert all(a["iscrowd"] == 0 and not a.get("ignore") for a in data["annotations"])
    data = convert(tmp_path, skip_dontcare_images=True)["pilot"]
    assert data["images"][0]["attributes"]["kitti_stem"] == "000002"
    assert data["info"]["skip_dontcare_images"] is True
    assert data["info"]["conversion_stats"]["skipped_dontcare_images"] == 1
    assert data["info"]["conversion_stats"]["dontcare_boxes"] == 0
    with pytest.raises(ValueError, match="Not enough readable KITTI images"):
        convert(tmp_path, pilot_count=2, skip_dontcare_images=True)


# Bảo toàn tọa độ lẻ và cắt hộp đúng biên khi chỉ tạo Final.
def test_final_only_and_fractional_clipping(tmp_path):
    sample(tmp_path, lines=[label(box=(-0.5, -2, 21, 17)), label(box=(0.25, 1.5, 19.75, 15.5))])
    data = convert(tmp_path, pilot_count=0, final_count=1)
    assert set(data) == {"final"}
    assert not (tmp_path / "out/pilot.reference.json").exists()
    final = validate(data["final"])
    assert final["annotations"][0]["bbox"] == [0.0, 0.0, 20.0, 16.0]
    assert final["annotations"][0]["area"] == 320
    assert final["annotations"][0]["attributes"]["clipped"] is True
    assert final["annotations"][1]["bbox"] == [0.25, 1.5, 19.5, 14.0]
    assert final["annotations"][1]["attributes"]["clipped"] is False
    assert final["info"]["conversion_stats"]["clipped_boxes"] == 1


# Từ chối hình học, dòng nhãn và ảnh không thể ánh xạ an toàn.
@pytest.mark.parametrize("box", [(21, 1, 30, 10), (-5, 1, -1, 10), (1, 17, 5, 20),
    (2, 2, 2, 4), (3, 2, 1, 4), (1, 4, 5, 4),
    (float("nan"), 1, 5, 6), (1, float("inf"), 5, 6),
    (1, 1, float("-inf"), 6), (1, 1, 5, float("nan"))])
def test_invalid_geometry(tmp_path, box):
    sample(tmp_path, lines=[label(box=box)])
    with pytest.raises(ValueError):
        convert(tmp_path)


@pytest.mark.parametrize("line", ["Car 0 0 0 1 2 3 4", label().replace("0.25", "oops"),
    label().replace("0.25", "nan"), label().replace("0.25 1", "0.25 1.5"),
    label().rsplit(" ", 1)[0] + " invalid"])
def test_malformed_rows(tmp_path, line):
    sample(tmp_path, lines=[line])
    with pytest.raises(ValueError):
        convert(tmp_path)


def test_ambiguous_image_stem(tmp_path):
    labels, images = sample(tmp_path)
    Image.new("RGB", (20, 16)).save(images / "000001.jpg")
    with pytest.raises(ValueError, match="Ambiguous image files for stem: 000001"):
        prepare_kitti(labels, images, tmp_path / "out", 1, 0)


def test_missing_and_unreadable_images_and_blank_rows(tmp_path):
    labels, images = sample(tmp_path, lines=["", "  ", label() + " 0.9"])
    (labels / "missing.txt").write_text(label(), encoding="utf-8")
    (labels / "broken.txt").write_text(label(), encoding="utf-8")
    (images / "broken.jpeg").write_bytes(b"not an image")
    data = convert(tmp_path)["pilot"]
    assert len(data["images"]) == len(data["annotations"]) == 1
    with pytest.raises(ValueError, match="Not enough readable KITTI images for requested splits"):
        convert(tmp_path, pilot_count=2)


# Kiểm tra CLI KITTI xuyên suốt từ chuẩn bị tới phân công và đánh giá.
def test_cli_assign_and_evaluate_end_to_end(tmp_path):
    for index in range(12):
        sample(tmp_path, f"{index:06}", [label("Car"), label("Truck"), label("Pedestrian")])
    completed = subprocess.run([sys.executable, "-m", "annotabench.cli",
        "prepare-kitti", "--labels-dir", str(tmp_path / "label_2"),
        "--images", str(tmp_path / "image_2"), "--output", str(tmp_path / "out"),
        "--pilot", "0", "--final", "12", "--seed", "23", "--van-policy", "car",
        "--skip-dontcare-images"], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    reference = validate(read_json(tmp_path / "out/final.reference.json"))
    assert reference["info"]["van_policy"] == "car"
    assert reference["info"]["skip_dontcare_images"] is True
    assert reference["info"]["seed"] == 23
    assignments(reference, tmp_path / "assignments.json")
    assert len(read_json(tmp_path / "assignments.json")["assignments"]) == 12
    predictions = {name: deepcopy(reference) for name in WORKFLOWS}
    for annotation in predictions["ai_prelabel"]["annotations"]:
        annotation["score"] = 0.9
    config = dict(data_kind="synthetic_fixture", bootstrap_samples=5, tie_seeds=[17])
    run = evaluate_run(reference, predictions, tmp_path / "runs", config)
    result = read_json(run / "result.json")
    for metrics in result["metrics"].values():
        assert metrics["per_class"]["traffic_light"]["recall"] is None
        assert metrics["coco_ap"]["ap50"] == pytest.approx(1)
    # The existing evaluator exposes aggregate AP only. Evaluate a heavy_vehicle-only
    # projection to verify absent-class AP stays N/A without changing its API.
    heavy_reference = dict(reference, annotations=[])
    heavy_predictions = {name: dict(value, annotations=[]) for name, value in predictions.items()}
    heavy_run = evaluate_run(heavy_reference, heavy_predictions, tmp_path / "runs", config)
    for metrics in read_json(heavy_run / "result.json")["metrics"].values():
        assert metrics["per_class"]["traffic_light"]["recall"] is None
        assert metrics["coco_ap"]["ap50"] is None
        assert metrics["coco_ap"]["map_50_95"] is None

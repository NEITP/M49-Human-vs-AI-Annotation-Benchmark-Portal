import base64
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest
from PIL import Image

from annotabench import data
from annotabench import downstream


def make_data(root, filename, image_id, payload=None):
    path = root / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (100, 80), (image_id % 256, 80, 120)).save(path)
    image = {"id": image_id, "file_name": filename, "width": 100, "height": 80}
    cats = [{"id": i + 1, "name": name} for i, name in enumerate(data.CLASSES)]
    ann = {"id": image_id, "image_id": image_id, "category_id": 1, "bbox": [10, 8, 30, 20]}
    return {"images": [image], "categories": cats, "annotations": [ann]}


def test_export_yolo_dataset_and_provenance(tmp_path):
    root = tmp_path / "source"
    train = make_data(root, "train.png", 1)
    val = make_data(root, "val.png", 2)
    result = downstream.export_yolo_dataset(train, val, root, tmp_path / "out")
    assert result["train_images"] == result["val_images"] == 1
    assert result["classes"] == list(data.CLASSES)
    assert result["train_sha256"] == data.digest(train)
    assert result["val_sha256"] == data.digest(val)
    label = (tmp_path / "out/labels/train/train.txt").read_text().split()
    assert int(label[0]) == 0
    assert list(map(float, label[1:])) == pytest.approx([.25, .225, .3, .25])
    yaml = (tmp_path / "out/data.yaml").read_text()
    assert "train: images/train" in yaml and "val: images/val" in yaml
    assert all(name in yaml for name in data.CLASSES)


def test_export_rejects_duplicate_bytes_without_manifest_hashes(tmp_path):
    root = tmp_path / 'source'
    train = make_data(root, 'train.png', 1)
    val = make_data(root, 'val.png', 1)
    with pytest.raises(ValueError, match='content overlap'):
        downstream.export_yolo_dataset(train, val, root, tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('other_name', ['nested/train.png', 'train.jpg'])
def test_export_rejects_flat_filename_and_label_collisions(tmp_path, other_name):
    root = tmp_path / 'source'
    train = make_data(root, 'train.png', 1)
    extra = make_data(root, other_name, 2)
    train['images'] += extra['images']; train['annotations'] += extra['annotations']
    val = make_data(root, 'val.png', 3)
    with pytest.raises(ValueError, match='Duplicate output'):
        downstream.export_yolo_dataset(train, val, root, tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_export_preserves_existing_dataset_instead_of_mixing_runs(tmp_path):
    root = tmp_path / 'source'
    train = make_data(root, 'train.png', 1)
    val = make_data(root, 'val.png', 2)
    out = tmp_path / 'out'
    downstream.export_yolo_dataset(train, val, root, out)
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob('*') if p.is_file()}
    with pytest.raises(ValueError, match='already exists'):
        downstream.export_yolo_dataset(train, val, root, out)
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize("case", ["filename", "sha"])
def test_reject_overlap(tmp_path, case):
    root = tmp_path / "source"
    train = make_data(root, "same.png" if case == "filename" else "a.png", 1)
    val = make_data(root, "same.png" if case == "filename" else "b.png", 2)
    if case == "sha":
        val["images"][0]["sha256"] = train["images"][0]["sha256"] = "a" * 64
    with pytest.raises(ValueError, match="overlap"):
        downstream.export_yolo_dataset(train, val, root, tmp_path / "out")


@pytest.mark.parametrize("kind", ["missing", "traversal", "checksum"])
def test_reject_unsafe_or_bad_image(tmp_path, kind):
    root = tmp_path / "root"
    train = make_data(root, "train.png", 1)
    val = make_data(root, "val.png", 2)
    if kind == "missing":
        (root / "train.png").unlink()
    elif kind == "traversal":
        train["images"][0]["file_name"] = "../outside.png"
    else:
        train["images"][0]["sha256"] = "0" * 64
    with pytest.raises((ValueError, FileNotFoundError)):
        downstream.export_yolo_dataset(train, val, root, tmp_path / "out")


def test_runner_fails_closed_missing_weights(tmp_path):
    root = tmp_path / "src"
    train = make_data(root, "train.png", 1)
    val = make_data(root, "val.png", 2)
    with pytest.raises(FileNotFoundError):
        downstream.run_downstream_benchmark({"w": train}, val, root, tmp_path / "out", weights=tmp_path / "missing.pt")


def test_runner_no_fake_metrics_when_ultralytics_import_fails(tmp_path, monkeypatch):
    root = tmp_path / "src"
    train = make_data(root, "train.png", 1)
    val = make_data(root, "val.png", 2)
    weights = tmp_path / "model.pt"
    weights.write_bytes(b"weights")
    monkeypatch.setitem(sys.modules, "ultralytics", None)
    with pytest.raises(RuntimeError, match="Ultralytics"):
        downstream.run_downstream_benchmark({"w": train}, val, root, tmp_path / "out", weights=weights)


def test_runner_multiseed_report(tmp_path, monkeypatch):
    root = tmp_path / "src"
    train = make_data(root, "train.png", 1)
    val = make_data(root, "val.png", 2)
    weights = tmp_path / "model.pt"
    weights.write_bytes(b"weights")
    calls = []

    class Metrics:
        def __init__(self, seed):
            self.box = types.SimpleNamespace(map50=seed / 100, map=seed / 200)

    class FakeYOLO:
        def __init__(self, path):
            assert path == str(weights)
            self.seed = None
        def train(self, **kwargs):
            self.seed = kwargs["seed"]
            calls.append(("train", self.seed))
        def val(self, **kwargs):
            calls.append(("val", self.seed))
            return Metrics(self.seed)

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    report = downstream.run_downstream_benchmark({"manual": train}, val, root, tmp_path / "out", weights=weights, seeds=(2, 4))
    result = report["workflows"]["manual"]
    assert result["map50"]["runs"] == [.02, .04]
    assert result["map50"]["mean"] == pytest.approx(.03)
    assert result["map50"]["std"] == pytest.approx(.01)
    assert result["map50_95"]["runs"] == [.01, .02]
    assert json.loads((tmp_path / "out/downstream_report.json").read_text()) == report
    assert calls == [("train", 2), ("val", 2), ("train", 4), ("val", 4)]


@pytest.mark.parametrize("has_response", [False, True])
def test_nuclio_mapping_and_handler_filters_classes(has_response):
    path = Path(__file__).parents[1] / "nuclio-yolo-coco-bdd5" / "main.py"
    spec = importlib.util.spec_from_file_location("nuclio_bdd5_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.COCO_TO_BDD5 == {"car": "car", "truck": "heavy_vehicle", "bus": "heavy_vehicle",
        "train": "heavy_vehicle", "person": "pedestrian", "bicycle": "two_wheeler",
        "motorcycle": "two_wheeler", "traffic light": "traffic_light"}

    class Scalar(float):
        def item(self): return float(self)
    class Box:
        def __init__(self, cls, conf=.9):
            self.cls, self.conf, self.xyxy = Scalar(cls), Scalar(conf), [[1, 2, 3, 4]]
    class Model:
        def predict(self, **kwargs):
            assert kwargs["conf"] == .22 and kwargs["verbose"] is False
            return [types.SimpleNamespace(names={0:"car",1:"truck",2:"bus",3:"person",4:"bicycle",5:"motorcycle",6:"traffic light",7:"dog",8:"bench"}, boxes=[Box(i) for i in range(9)])]
    from io import BytesIO
    stream = BytesIO()
    Image.new("RGB", (3, 3)).save(stream, format="PNG")
    context = types.SimpleNamespace(user_data=types.SimpleNamespace(model=Model(), device="cpu"))
    if has_response:
        context.Response = lambda **kwargs: types.SimpleNamespace(**kwargs)
    response = module.handler(context, {"body": json.dumps({"image": base64.b64encode(stream.getvalue()).decode()})})
    if has_response:
        assert response.headers == {}
        assert response.content_type == "application/json"
        assert response.status_code == 200
        output = json.loads(response.body)
    else:
        assert isinstance(response, str)
        output = json.loads(response)
    assert [item["label"] for item in output] == ["car", "heavy_vehicle", "heavy_vehicle", "pedestrian", "two_wheeler", "two_wheeler", "traffic_light"]


def test_nuclio_cvat_discovery_annotations():
    path = Path(__file__).parents[1] / "nuclio-yolo-coco-bdd5" / "function.yaml"
    lines = path.read_text(encoding="utf-8").splitlines()
    # Read the JSON block scalar without adding a mandatory PyYAML dependency.
    metadata = lines[lines.index("metadata:") + 1:lines.index("spec:")]
    annotations = metadata[metadata.index("  annotations:") + 1:]
    assert "    framework: pytorch" in annotations
    start = annotations.index("    spec: |") + 1
    block = []
    for line in annotations[start:]:
        if line.strip() and not line.startswith("      "):
            break
        block.append(line)
    labels = json.loads("\n".join(block))
    assert labels == [
        {"id": i, "name": name, "type": "rectangle"}
        for i, name in enumerate(["car", "heavy_vehicle", "pedestrian", "two_wheeler", "traffic_light"])
    ]


def test_mismatched_workflow_frames_rejected_before_training(tmp_path):
    root = tmp_path / "src"
    train = make_data(root, "train.png", 1)
    other = make_data(root, "other.png", 2)
    val = make_data(root, "val.png", 3)
    workflows = {"manual": train, "ai_prelabel": train, "ai_assisted": other}
    with pytest.raises(ValueError, match="reference images"):
        downstream.run_downstream_benchmark(workflows, val, root, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_nuclio_checkpoint_verified_before_model_load(tmp_path, monkeypatch):
    folder = Path(__file__).parents[1] / "nuclio-yolo-coco-bdd5"
    config = (folder / "function.yaml").read_text(encoding="utf-8")
    assert "@sha256:" in config and ":latest" not in config and "sha256sum -c" in config
    spec = importlib.util.spec_from_file_location("nuclio_test", folder / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checkpoint = tmp_path / "weights.pt"
    checkpoint.write_bytes(b"fixture")
    monkeypatch.setenv("YOLO_WEIGHTS", str(checkpoint))
    monkeypatch.setenv("YOLO_WEIGHTS_SHA256", data.file_hash(checkpoint))
    monkeypatch.setitem(sys.modules, "torch", None)
    calls = []
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=calls.append))
    context = types.SimpleNamespace(user_data=types.SimpleNamespace())
    module.init_context(context)
    checkpoint.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        module.init_context(context)
    assert calls == [str(checkpoint)]

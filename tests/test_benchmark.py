"""Bảo vệ phép đo chất lượng, chuẩn hóa dữ liệu và khả năng tái lập benchmark."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from annotabench.data import CLASSES, import_coco, validate
from annotabench.evaluation import coco_ap, correction, iou, match, quality
from annotabench.pipeline import assignments, evaluate_run, read_timings


# Reference tối thiểu dùng chung để kiểm tra matching và AP.
@pytest.fixture
def reference():
    return dict(images=[dict(id=1,file_name="a.jpg",width=100,height=100)],categories=[dict(id=i,name=n) for i,n in enumerate(CLASSES,1)],annotations=[dict(id=1,image_id=1,category_id=1,bbox=[10,10,20,20])])


# Matching phải xử lý hình học, hộp trùng và sai lớp đúng quy tắc một đối một.
def test_geometry_and_duplicates(reference):
    assert iou([0,0,10,10],[5,0,10,10]) == pytest.approx(1/3)
    prediction=deepcopy(reference)
    prediction["annotations"].append(dict(reference["annotations"][0],id=2))
    result=quality(reference,prediction)["overall"]
    assert (result["tp"],result["fp"],result["fn"]) == (1,1,0)


def test_matching_maximizes_pair_count():
    left=[dict(category_id=1,bbox=[0,0,10,10]),dict(category_id=1,bbox=[4,0,10,10])]
    right=[dict(category_id=1,bbox=[1,0,10,10]),dict(category_id=1,bbox=[-3,0,10,10])]
    assert len(match(left,right,.5)) == 2


def test_wrong_class_is_missed_and_extra(reference):
    prediction=deepcopy(reference);prediction["annotations"][0]["category_id"]=2
    result=quality(reference,prediction)["overall"]
    assert (result["tp"],result["fp"],result["fn"]) == (0,1,1)


def test_empty_prediction_coco(reference):
    prediction=deepcopy(reference);prediction["annotations"]=[]
    assert coco_ap(reference,prediction)["map_50_95"] == 0
    assert quality(reference,prediction)["overall"]["recall"] == 0


def test_perfect_coco(reference):
    prediction=deepcopy(reference);prediction["annotations"][0]["score"]=.9
    assert coco_ap(reference,prediction)["map_50_95"] == pytest.approx(1)


# Tách số hộp thêm khỏi tỷ lệ sửa trên snapshot AI ban đầu.
def test_correction_union_and_additions(reference):
    assisted=deepcopy(reference)
    assisted["annotations"][0].update(category_id=2,bbox=[12,10,20,20])
    assisted["annotations"].append(dict(id=2,image_id=1,category_id=3,bbox=[70,70,10,10]))
    values=correction(reference,assisted)
    assert values["correction_rate"] == 1
    assert values["class_changed"] == values["geometry_changed"] == values["added"] == 1
    empty=deepcopy(reference);empty["annotations"]=[]
    assert correction(empty,assisted)["correction_rate"] is None


# Chặn dữ liệu không hợp lệ trước khi tính chỉ số.
@pytest.mark.parametrize("change",["missing","duplicate","bad_bbox","nan","taxonomy"])
def test_validation(reference,change):
    data=deepcopy(reference)
    if change=="missing":data["images"]=[]
    if change=="duplicate":data["annotations"].append(data["annotations"][0])
    if change=="bad_bbox":data["annotations"][0]["bbox"]=[99,0,20,20]
    if change=="nan":data["annotations"][0]["bbox"][0]=float("nan")
    if change=="taxonomy":data["categories"][0]["name"]="other"
    with pytest.raises(ValueError):validate(data,reference)


@pytest.mark.parametrize("field,value", [
    ("id", True), ("id", 1.0), ("width", float("nan")), ("height", float("inf")),
    ("width", True), ("file_name", ""), ("file_name", "C:\\images\\a.jpg"),
    ("file_name", "..\\outside.jpg"), ("file_name", "C:relative.jpg"),
    ("attributes", None),
])
def test_reject_invalid_image_metadata_on_every_platform(reference, field, value):
    candidate = deepcopy(reference)
    candidate['images'][0][field] = value
    with pytest.raises(ValueError):
        validate(candidate)


@pytest.mark.parametrize("field,value", [("bbox", [True, 0, 1, 1]), ("bbox", None),
    ("bbox", [0, 0, 1]), ("score", True), ("category_id", True), ("image_id", 1.0)])
def test_reject_invalid_annotation_types(reference, field, value):
    candidate = deepcopy(reference)
    candidate['annotations'][0][field] = value
    with pytest.raises(ValueError):
        validate(candidate)


# Bảo vệ hồi quy ID annotation: chỉ chấp nhận số nguyên dương, không nhận bool.
@pytest.mark.parametrize("with_reference", [False, True])
@pytest.mark.parametrize("annotation_id", [0, -1, False, True, 1.5, 1.0, "1", None])
def test_validation_rejects_invalid_annotation_ids(reference, with_reference, annotation_id):
    data = deepcopy(reference)
    data["annotations"][0]["id"] = annotation_id
    with pytest.raises(ValueError, match="Annotation ID must be a positive integer"):
        validate(data, reference if with_reference else None)


@pytest.mark.parametrize("with_reference", [False, True])
def test_validation_rejects_missing_annotation_id(reference, with_reference):
    data = deepcopy(reference)
    del data["annotations"][0]["id"]
    with pytest.raises(ValueError, match="Annotation ID must be a positive integer"):
        validate(data, reference if with_reference else None)


@pytest.mark.parametrize("with_reference", [False, True])
def test_validation_accepts_positive_annotation_ids(reference, with_reference):
    data = deepcopy(reference)
    data["annotations"].append(dict(data["annotations"][0], id=2, bbox=[50,50,10,10]))
    assert validate(data, reference if with_reference else None) is data


def test_evaluate_run_rejects_zero_reference_annotation_id(reference, tmp_path):
    predictions = {name: deepcopy(reference) for name in ["manual", "ai_prelabel", "ai_assisted"]}
    predictions["ai_prelabel"]["annotations"][0]["score"] = .9
    reference["annotations"][0]["id"] = 0
    config = dict(data_kind="synthetic_fixture", tie_seeds=[17], bootstrap_samples=20)
    with pytest.raises(ValueError, match="Annotation ID must be a positive integer"):
        evaluate_run(reference, predictions, tmp_path / "runs", config)
    assert not (tmp_path / "runs").exists()


def test_evaluate_run_positive_annotation_ids_preserve_perfect_ap(reference, tmp_path):
    from annotabench.data import read_json

    reference["annotations"].append(dict(reference["annotations"][0], id=2, bbox=[50,50,10,10]))
    predictions = {name: deepcopy(reference) for name in ["manual", "ai_prelabel", "ai_assisted"]}
    for annotation in predictions["ai_prelabel"]["annotations"]:
        annotation["score"] = .9
    config = dict(data_kind="synthetic_fixture", tie_seeds=[17], bootstrap_samples=20)
    path = evaluate_run(reference, predictions, tmp_path, config)
    for metrics in read_json(path / "result.json")["metrics"].values():
        assert metrics["coco_ap"]["map_50_95"] == pytest.approx(1)
        assert metrics["coco_ap"]["ap50"] == pytest.approx(1)


def test_import_coco_normalizes_zero_annotation_id(reference):
    exported = deepcopy(reference)
    exported["annotations"][0]["id"] = 0
    normalized = import_coco(reference, [exported])
    assert normalized["annotations"][0]["id"] == 1
    assert validate(normalized, reference) is normalized
    assert exported["annotations"][0]["id"] == 0


# Chuẩn hóa ID xuất từ CVAT và phát hiện thiếu dữ liệu xuất.
def test_cvat_remap_and_missing_export(reference):
    exported=deepcopy(reference)
    exported["images"][0]["id"]=99
    exported["annotations"][0]["image_id"]=99
    assert import_coco(reference,[exported])["annotations"][0]["image_id"]==1
    with pytest.raises(ValueError):import_coco(reference,[])


def test_assignments_balanced(reference,tmp_path):
    from annotabench.data import read_json
    reference["images"]=[dict(id=i,file_name=f"{i}.jpg",width=100,height=100) for i in range(1,49)]
    path=tmp_path/"assign.json";assignments(reference,path)
    rows=read_json(path)["assignments"]
    for who in ["A1","A2","A3","A4"]:
        assert sum(r["manual"]==who for r in rows)==12
        assert sum(r["ai_assisted"]==who for r in rows)==12
    assert all(r["manual"]!=r["ai_assisted"] for r in rows)


# Cùng đầu vào phải tạo run tái lập và đọc được qua API.
def test_run_reproducible_and_api(reference,tmp_path,monkeypatch):
    import annotabench.api as api
    predictions={name:deepcopy(reference) for name in ["manual","ai_prelabel","ai_assisted"]}
    predictions["ai_prelabel"]["annotations"][0]["score"]=.9
    config=dict(data_kind="synthetic_fixture",tie_seeds=[17],bootstrap_samples=20)
    path=evaluate_run(reference,predictions,tmp_path,config)
    assert path==evaluate_run(reference,predictions,tmp_path,config)
    monkeypatch.setattr(api,"ROOT",tmp_path)
    client=TestClient(api.app)
    assert client.get("/runs").json()[0]["data_kind"]=="synthetic_fixture"
    assert client.get(f"/runs/{path.name}/metrics").json()["metrics"]["manual"]["resources"]["cost"] is None
    assert client.get(f"/runs/{path.name}/images/1").status_code==200
    assert client.get("/runs/invalid/metrics").status_code==404
    assert client.get("/").status_code==200


def test_timing_duplicates(tmp_path):
    path=tmp_path/"times.csv"
    path.write_text("session_id,workflow,active_seconds,wall_seconds\na,manual,2,3\na,ai_assisted,2,3\n")
    with pytest.raises(ValueError):read_timings(path)


# Kiểm tra luồng CLI từ chuẩn bị dữ liệu tới xuất nhãn.
def test_normal_cli_prepare_and_export(tmp_path,monkeypatch):
    import json
    import sys
    import zipfile
    from PIL import Image
    from annotabench.cli import main
    from annotabench.data import read_json
    from annotabench.pipeline import prepare
    images=tmp_path/"images";images.mkdir()
    labels=[]
    for index in range(24):
        name=f"{index}.jpg"
        Image.new("RGB",(100,100)).save(images/name)
        labels.append(dict(name=name,attributes=dict(timeofday="daytime" if index%2 else "night"),labels=[dict(category="car",box2d=dict(x1=10,y1=10,x2=30,y2=30)),dict(category="person",box2d=dict(x1=50,y1=10,x2=60,y2=50))]))
    path=tmp_path/"labels.json";path.write_text(json.dumps(labels))
    prepare(path,images,tmp_path/"data",12,12)
    pilot=read_json(tmp_path/"data/pilot.reference.json")
    final=read_json(tmp_path/"data/final.reference.json")
    assert not {im["file_name"] for im in pilot["images"]} & {im["file_name"] for im in final["images"]}
    assert all(len(im["sha256"])==64 for im in final["images"])
    assert {a["category_id"] for a in final["annotations"]} == {1,3}
    exported=tmp_path/"export.zip"
    monkeypatch.setattr(sys,"argv",["annotabench","export-cvat","--annotations",str(tmp_path/"data/final.reference.json"),"--output",str(exported)])
    main()
    with zipfile.ZipFile(exported) as archive:
        assert json.loads(archive.read("annotations/instances_default.json"))["images"] == final["images"]


# Metadata suy luận phải gắn đúng dữ liệu và cấu hình đã dùng.
def test_inference_metadata_binding(reference,tmp_path):
    from annotabench.data import digest
    predictions={name:deepcopy(reference) for name in ["manual","ai_prelabel","ai_assisted"]}
    predictions["ai_prelabel"]["annotations"][0]["score"]=.9
    metadata=dict(manifest_sha256=digest(reference["images"]),predictions_sha256="wrong",inference_seconds=1)
    with pytest.raises(ValueError,match="snapshot"):
        evaluate_run(reference,predictions,tmp_path,dict(data_kind="synthetic_fixture"),inference_metadata=metadata)

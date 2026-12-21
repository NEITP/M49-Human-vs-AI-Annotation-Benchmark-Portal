from copy import deepcopy

from annotabench.data import BDD_TO_UNIFIED, CLASSES, COCO_TO_UNIFIED, STRATA, classify_stratum, validate
from annotabench.evaluation import anchoring_bias, correction, correction_box_actions, inter_annotator_agreement, quality


def test_taxonomy_and_strata():
    assert CLASSES == ["car", "heavy_vehicle", "pedestrian", "two_wheeler", "traffic_light"]
    assert STRATA == ["day_clear", "night_clear", "adverse_weather", "dense_occluded"]
    assert BDD_TO_UNIFIED["truck"] == BDD_TO_UNIFIED["bus"] == "heavy_vehicle"
    assert COCO_TO_UNIFIED["traffic light"] == "traffic_light"
    boxes = [{"attributes": {"occluded": True}} for _ in range(15)]
    assert classify_stratum({}, boxes) == "dense_occluded"
    assert classify_stratum({"weather": "rainy"}, []) == "adverse_weather"
    assert classify_stratum({"timeofday": "night"}, []) == "night_clear"
    assert classify_stratum({"stratum": "night_clear"}, []) == "night_clear"


def test_quality_stratum_and_anchoring_bias():
    ref = dict(images=[dict(id=1, attributes={"stratum": "day_clear"})],
               annotations=[dict(id=1, image_id=1, category_id=1, bbox=[0, 0, 10, 10])])
    exact = dict(annotations=[dict(id=2, image_id=1, category_id=1, bbox=[0, 0, 10, 10])])
    loose = dict(annotations=[dict(id=3, image_id=1, category_id=1, bbox=[0, 0, 7, 10])])
    assert quality(ref, exact)["by_stratum"]["day_clear"]["tp"] == 1
    assert anchoring_bias(ref, exact, loose)["index"] == 1
    assert anchoring_bias(ref, loose, exact)["index"] == -1
    assert anchoring_bias(ref, exact, exact)["index"] == 0
    assert anchoring_bias(ref, {"annotations": []}, {"annotations": []})["index"] is None


def test_correction_actions_iaa_and_class_denominators():
    before_boxes = [
        dict(id=1, category_id=1, bbox=[0, 0, 20, 20]),
        dict(id=2, category_id=2, bbox=[30, 0, 20, 20]),
        dict(id=3, category_id=3, bbox=[60, 0, 20, 20]),
        dict(id=4, category_id=4, bbox=[90, 0, 20, 20]),
    ]
    after_boxes = [
        dict(id=11, category_id=1, bbox=[0, 0, 18, 20]),
        dict(id=12, category_id=3, bbox=[30, 0, 20, 20]),
        dict(id=13, category_id=3, bbox=[60, 0, 20, 20]),
        dict(id=14, category_id=5, bbox=[120, 0, 20, 20]),
    ]
    actions = correction_box_actions(before_boxes, after_boxes)
    assert set(actions.values()) == {"resized", "relabeled", "accepted", "added"}
    before = dict(images=[dict(id=1, attributes={"stratum": "night_clear"})],
                  annotations=[dict(a, image_id=1) for a in before_boxes])
    after = dict(images=deepcopy(before["images"]), annotations=[dict(a, image_id=1) for a in after_boxes])
    result = correction(before, after)
    assert result["actions"] == dict(accepted=1, resized=1, relabeled=1, deleted=1, added=1)
    assert result["relabeled_and_resized"] == 0
    assert result["by_class"]["heavy_vehicle"]["relabeled"] == 1
    assert result["by_class"]["heavy_vehicle"]["deleted"] == 0
    assert sum(result["actions"][k] for k in ("accepted", "resized", "relabeled", "deleted")) == result["initial_boxes"]
    ann1 = dict(images=[dict(id=1)], annotations=[dict(a, image_id=1) for a in before_boxes[:1]])
    ann2 = dict(images=[dict(id=1)], annotations=[dict(a, image_id=1) for a in before_boxes[:1]])
    assert inter_annotator_agreement(before, {"a": ann1, "b": ann2})["status"] == "measured"
    assert inter_annotator_agreement(before, {"a": ann1, "b": {"images": [], "annotations": []}}) == dict(status="not_measured", mean_iou=None, pair_count=0, overlap_images=0)

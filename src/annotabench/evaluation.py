"""Tính chất lượng, sửa nhãn và bất định theo quy tắc ghép cặp của benchmark."""
import contextlib
import io
from copy import deepcopy

import numpy as np
from scipy.optimize import linear_sum_assignment

from .data import CLASSES, classify_stratum


# Tính giao trên hợp bbox [x, y, width, height] liên tục, không cộng thêm một pixel.
def iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    intersection = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(0, min(ay + ah, by + bh) - max(ay, by))
    return intersection / (aw * ah + bw * bh - intersection)


# Ghép 1–1 bằng linear_sum_assignment: ưu tiên số cặp hợp lệ rồi mới tổng IoU.
def match(left, right, threshold=0.5, same_class=True):
    """Maximize eligible pair count first, then total IoU. Invalid edges score zero."""
    if not left or not right:
        return []
    overlaps = np.array([[iou(a["bbox"], b["bbox"]) for b in right] for a in left])
    eligible = overlaps >= threshold
    if same_class:
        eligible &= np.array([[a["category_id"] == b["category_id"] for b in right] for a in left])
    bonus = min(len(left), len(right)) + 1
    # Bonus lớn hơn mọi lợi ích IoU khi đổi số cặp: ưu tiên số TP trước độ khít bbox.
    scores = np.where(eligible, bonus + overlaps, 0)
    rows, columns = linear_sum_assignment(scores, maximize=True)
    return [(int(r), int(c), float(overlaps[r, c])) for r, c in zip(rows, columns) if eligible[r, c]]


# Cộng TP/FP/FN theo micro; mẫu số rỗng trả None thay vì tạo chỉ số giả.
def summarize(rows):
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    return dict(tp=tp, fp=fp, fn=fn, precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
                matched_iou=sum(r["iou_sum"] for r in rows) / tp if tp else None,
                images=len(rows))


# Tính overall, per_class, by_timeofday và per_image với matching cùng lớp tại IoU 0.5.
def _image_stratum(image, annotations):
    return classify_stratum(image.get("attributes") or {}, annotations)


def quality(reference, prediction):
    rows = []
    per_class = {name: [] for name in CLASSES}
    groups = {}
    strata_groups = {}
    for image in reference["images"]:
        truth = [a for a in reference["annotations"] if a["image_id"] == image["id"]]
        proposed = [a for a in prediction["annotations"] if a["image_id"] == image["id"]]
        pairs = match(truth, proposed)
        row = dict(image_id=image["id"], tp=len(pairs), fp=len(proposed) - len(pairs), fn=len(truth) - len(pairs), iou_sum=sum(p[2] for p in pairs))
        rows.append(row)
        group = image.get("attributes", {}).get("timeofday", "unspecified")
        groups.setdefault(group, []).append(row)
        strata_groups.setdefault(_image_stratum(image, truth), []).append(row)
        for class_id, name in enumerate(CLASSES, 1):
            gt_class = [a for a in truth if a["category_id"] == class_id]
            pred_class = [a for a in proposed if a["category_id"] == class_id]
            matched = match(gt_class, pred_class)
            per_class[name].append(dict(tp=len(matched), fp=len(pred_class)-len(matched), fn=len(gt_class)-len(matched), iou_sum=sum(p[2] for p in matched)))
    return dict(overall=summarize(rows), per_class={k: summarize(v) for k, v in per_class.items()},
                by_timeofday={k: summarize(v) for k, v in groups.items()},
                by_stratum={k: summarize(v) for k, v in strata_groups.items()}, per_image=rows)


# Đo sửa ròng qua hai snapshot, không suy ra thao tác thực tế hay thao tác đã hoàn tác.
def _correction_image(left, right, match_threshold, geometry_pixels):
    locked = []
    if left and right:
        overlaps = np.array([[iou(a["bbox"], b["bbox"]) for b in right] for a in left])
        unchanged = np.zeros(overlaps.shape, dtype=bool)
        for l, a in enumerate(left):
            x, y, w, h = a["bbox"]
            for r, b in enumerate(right):
                xx, yy, ww, hh = b["bbox"]
                delta = max(abs(x-xx), abs(y-yy), abs(x+w-xx-ww), abs(y+h-yy-hh))
                unchanged[l, r] = a["category_id"] == b["category_id"] and delta <= geometry_pixels and overlaps[l, r] >= match_threshold
        bonus = min(len(left), len(right)) + 1
        rows, columns = linear_sum_assignment(np.where(unchanged, bonus + overlaps, 0), maximize=True)
        locked = [(int(l), int(r)) for l, r in zip(rows, columns) if unchanged[l, r]]
    used_l, used_r = {l for l, _ in locked}, {r for _, r in locked}
    rem_l, rem_r = [i for i in range(len(left)) if i not in used_l], [i for i in range(len(right)) if i not in used_r]
    pairs = [(l, r, 1.0) for l, r in locked]
    if rem_l and rem_r:
        pairs.extend((rem_l[l], rem_r[r], score) for l, r, score in match([left[i] for i in rem_l], [right[i] for i in rem_r], match_threshold, same_class=False))
    matched_l, matched_r = {l for l, _, _ in pairs}, {r for _, r, _ in pairs}
    counts = dict(accepted=0, resized=0, relabeled=0, deleted=len(left)-len(matched_l), added=len(right)-len(matched_r))
    by_class = {name: dict(initial=0, final=0, accepted=0, resized=0, relabeled=0, deleted=0, added=0) for name in CLASSES}
    for a in left: by_class[CLASSES[a["category_id"]-1]]["initial"] += 1
    for b in right: by_class[CLASSES[b["category_id"]-1]]["final"] += 1
    for l, r, _ in pairs:
        a, b = left[l], right[r]
        x,y,w,h=a["bbox"]; xx,yy,ww,hh=b["bbox"]
        changed_geometry=max(abs(x-xx),abs(y-yy),abs(x+w-xx-ww),abs(y+h-yy-hh)) > geometry_pixels
        action="relabeled" if a["category_id"] != b["category_id"] else ("resized" if changed_geometry else "accepted")
        counts[action] += 1
        by_class[CLASSES[a["category_id"]-1]][action] += 1
    for i,a in enumerate(left):
        if i not in matched_l: by_class[CLASSES[a["category_id"]-1]]["deleted"] += 1
    for i,b in enumerate(right):
        if i not in matched_r: by_class[CLASSES[b["category_id"]-1]]["added"] += 1
    return counts, by_class, pairs


def correction_box_actions(before_boxes, after_boxes, match_threshold=0.5, geometry_pixels=1.0):
    _, _, pairs = _correction_image(before_boxes, after_boxes, match_threshold, geometry_pixels)
    used = {r for _, r, _ in pairs}
    actions = {}
    for l,r,_ in pairs:
        a,b=before_boxes[l],after_boxes[r]; x,y,w,h=a["bbox"]; xx,yy,ww,hh=b["bbox"]
        geom=max(abs(x-xx),abs(y-yy),abs(x+w-xx-ww),abs(y+h-yy-hh)) > geometry_pixels
        actions[str(b["id"])]="relabeled" if a["category_id"] != b["category_id"] else ("resized" if geom else "accepted")
    for i,b in enumerate(after_boxes):
        if i not in used: actions[str(b["id"])]="added"
    return actions


def correction(before, after, match_threshold=0.5, geometry_pixels=1.0):
    actions=dict(accepted=0,resized=0,relabeled=0,deleted=0,added=0)
    by_stratum={}
    by_class={name:dict(initial=0,final=0,accepted=0,resized=0,relabeled=0,deleted=0,added=0) for name in CLASSES}
    class_changed=geometry_changed=relabeled_and_resized=0
    for image in before["images"]:
        left=[a for a in before["annotations"] if a["image_id"]==image["id"]]
        right=[a for a in after["annotations"] if a["image_id"]==image["id"]]
        counts,classes,pairs=_correction_image(left,right,match_threshold,geometry_pixels)
        for k,v in counts.items(): actions[k]+=v
        for name,values in classes.items():
            for k,v in values.items(): by_class[name][k]+=v
        group=by_stratum.setdefault(_image_stratum(image,left),dict(accepted=0,resized=0,relabeled=0,deleted=0,added=0))
        for k,v in counts.items(): group[k]+=v
        for l,r,_ in pairs:
            a,b=left[l],right[r]; x,y,w,h=a["bbox"]; xx,yy,ww,hh=b["bbox"]
            cc=a["category_id"] != b["category_id"]
            cg=max(abs(x-xx),abs(y-yy),abs(x+w-xx-ww),abs(y+h-yy-hh)) > geometry_pixels
            class_changed+=int(cc); geometry_changed+=int(cg); relabeled_and_resized+=int(cc and cg)
    initial,final=len(before["annotations"]),len(after["annotations"])
    for values in by_class.values(): values["correction_rate"]=(values["resized"]+values["relabeled"]+values["deleted"])/values["initial"] if values["initial"] else None
    edited=actions["resized"]+actions["relabeled"]
    return dict(method="net_snapshot_geometry_matching",initial_boxes=initial,final_boxes=final,deleted=actions["deleted"],added=actions["added"],class_changed=class_changed,geometry_changed=geometry_changed,correction_rate=(actions["deleted"]+edited)/initial if initial else None,addition_rate=actions["added"]/final if final else None,match_threshold=match_threshold,geometry_pixels=geometry_pixels,actions=actions,relabeled_and_resized=relabeled_and_resized,by_stratum=by_stratum,by_class=by_class)


def anchoring_bias(reference, manual_prediction, assisted_prediction, iou_threshold=0.5, loose_low=0.55, loose_high=0.80):
    def scores(prediction):
        result=[]
        for image in reference["images"]:
            truth=[a for a in reference["annotations"] if a["image_id"]==image["id"]]
            proposed=[a for a in prediction["annotations"] if a["image_id"]==image["id"]]
            result.extend(v for _,_,v in match(truth,proposed,iou_threshold))
        return result
    manual,assisted=scores(manual_prediction),scores(assisted_prediction)
    ratio=lambda values: sum(loose_low<=v<loose_high for v in values)/len(values) if values else None
    mr,ar=ratio(manual),ratio(assisted)
    return dict(index=ar-mr if ar is not None and mr is not None else None,manual_loose_ratio=mr,assisted_loose_ratio=ar,manual_matched=len(manual),assisted_matched=len(assisted),loose_band=[loose_low,loose_high])


def inter_annotator_agreement(reference, submissions_by_annotator, iou_threshold=0.5):
    names=sorted(submissions_by_annotator); matched=[]; overlap=set()
    for i,left_name in enumerate(names):
        for right_name in names[i+1:]:
            left=submissions_by_annotator[left_name]; right=submissions_by_annotator[right_name]
            lids={a["image_id"] for a in left.get("annotations",[])}; rids={a["image_id"] for a in right.get("annotations",[])}
            for image_id in lids & rids:
                l=[a for a in left["annotations"] if a["image_id"]==image_id]; r=[a for a in right["annotations"] if a["image_id"]==image_id]
                if l and r:
                    overlap.add(image_id); matched.extend(v for _,_,v in match(l,r,iou_threshold))
    if len(names)<2 or not matched: return dict(status="not_measured",mean_iou=None,pair_count=0,overlap_images=0)
    return dict(status="measured",mean_iou=sum(matched)/len(matched),pair_count=len(matched),overlap_images=len(overlap))


# Chạy COCOeval; nhãn người dùng score 1.0, seed kiểm soát thứ tự tie để đo độ nhạy AP.
def coco_ap(reference, prediction, human=False, seed=17):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval

    rng = np.random.default_rng(seed)
    annotations = deepcopy(prediction["annotations"])
    # COCO sắp score ổn định; xáo thứ tự tie theo seed, caller chạy nhiều seed để báo khoảng nhạy.
    annotations = [annotations[i] for i in rng.permutation(len(annotations))]
    results = [dict(image_id=a["image_id"], category_id=a["category_id"], bbox=a["bbox"], score=1.0 if human else a["score"]) for a in annotations]
    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO()
        gt.dataset = deepcopy(reference)
        gt.dataset.setdefault("info", {})
        for annotation in gt.dataset["annotations"]:
            annotation["area"] = annotation["bbox"][2] * annotation["bbox"][3]
            annotation["iscrowd"] = 0
        gt.createIndex()
        if results:
            dt = gt.loadRes(results)
        else:
            dt = COCO()
            dt.dataset = dict(images=gt.dataset["images"], categories=gt.dataset["categories"], annotations=[])
            dt.createIndex()
        evaluator = COCOeval(gt, dt, "bbox")
        evaluator.params.imgIds = sorted(im["id"] for im in reference["images"])
        evaluator.params.catIds = list(range(1, len(CLASSES) + 1))
        evaluator.evaluate()
        evaluator.accumulate()
        evaluator.summarize()
    return dict(map_50_95=float(evaluator.stats[0]) if evaluator.stats[0] >= 0 else None,
                ap50=float(evaluator.stats[1]) if evaluator.stats[1] >= 0 else None,
                max_detections=100, tie_seed=seed, human_constant_score=human)


# Lấy mẫu ghép cặp theo scene_id hoặc ảnh, ước lượng CI chênh lệch micro-F1 assisted–manual.
def paired_bootstrap(reference, manual_rows, assisted_rows, seed=17, samples=1000):
    groups = {}
    for index, image in enumerate(reference["images"]):
        groups.setdefault(image.get("scene_id", str(image["id"])), []).append(index)
    clusters = list(groups.values())
    rng = np.random.default_rng(seed)
    differences = []
    for _ in range(samples):
        indices = [i for c in rng.integers(0, len(clusters), len(clusters)) for i in clusters[c]]
        manual = summarize([manual_rows[i] for i in indices])["f1"]
        assisted = summarize([assisted_rows[i] for i in indices])["f1"]
        if manual is not None and assisted is not None:
            differences.append(assisted - manual)
    interval = np.quantile(differences, [0.025, 0.975]).tolist() if differences else None
    return dict(quantity="assisted_minus_manual_micro_f1", percentile_95=interval, seed=seed, samples=samples,
                valid_samples=len(differences), clusters=len(clusters))

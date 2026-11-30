"""Tính chất lượng, sửa nhãn và bất định theo quy tắc ghép cặp của benchmark."""
import contextlib
import io
from copy import deepcopy

import numpy as np
from scipy.optimize import linear_sum_assignment

from .data import CLASSES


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
def quality(reference, prediction):
    rows = []
    per_class = {name: [] for name in CLASSES}
    groups = {}
    for image in reference["images"]:
        truth = [a for a in reference["annotations"] if a["image_id"] == image["id"]]
        proposed = [a for a in prediction["annotations"] if a["image_id"] == image["id"]]
        pairs = match(truth, proposed)
        row = dict(image_id=image["id"], tp=len(pairs), fp=len(proposed) - len(pairs), fn=len(truth) - len(pairs), iou_sum=sum(p[2] for p in pairs))
        rows.append(row)
        group = image.get("attributes", {}).get("timeofday", "unspecified")
        groups.setdefault(group, []).append(row)
        for class_id, name in enumerate(CLASSES, 1):
            gt_class = [a for a in truth if a["category_id"] == class_id]
            pred_class = [a for a in proposed if a["category_id"] == class_id]
            matched = match(gt_class, pred_class)
            per_class[name].append(dict(tp=len(matched), fp=len(pred_class)-len(matched), fn=len(gt_class)-len(matched), iou_sum=sum(p[2] for p in matched)))
    return dict(overall=summarize(rows), per_class={k: summarize(v) for k, v in per_class.items()},
                by_timeofday={k: summarize(v) for k, v in groups.items()}, per_image=rows)


# Đo sửa ròng qua hai snapshot, không suy ra thao tác thực tế hay thao tác đã hoàn tác.
def correction(before, after, match_threshold=0.5, geometry_pixels=1.0):
    deleted = added = class_changed = geometry_changed = edited = 0
    for image in before["images"]:
        left = [a for a in before["annotations"] if a["image_id"] == image["id"]]
        right = [a for a in after["annotations"] if a["image_id"] == image["id"]]
        if left and right:
            overlaps = np.array([[iou(a["bbox"], b["bbox"]) for b in right] for a in left])
            unchanged = np.zeros(overlaps.shape, dtype=bool)
            for l, a in enumerate(left):
                x, y, w, h = a["bbox"]
                for r, b in enumerate(right):
                    xx, yy, ww, hh = b["bbox"]
                    edge_delta = max(abs(x-xx), abs(y-yy), abs(x+w-xx-ww), abs(y+h-yy-hh))
                    unchanged[l, r] = (a["category_id"] == b["category_id"]
                                       and edge_delta <= geometry_pixels
                                       and overlaps[l, r] >= match_threshold)
            # L2, pha 1: khóa tối đa cặp không đổi rồi tối đa IoU, tránh ghép chéo tạo sửa giả.
            bonus = min(len(left), len(right)) + 1
            scores = np.where(unchanged, bonus + overlaps, 0)
            rows, columns = linear_sum_assignment(scores, maximize=True)
            locked = [(l, r) for l, r in zip(rows, columns) if unchanged[l, r]]
            locked_left = {l for l, _ in locked}
            locked_right = {r for _, r in locked}
            left = [a for l, a in enumerate(left) if l not in locked_left]
            right = [a for r, a in enumerate(right) if r not in locked_right]
        # Pha 2: ghép phần còn lại không ràng buộc lớp để nhận ra cả đổi lớp lẫn đổi hình học.
        pairs = match(left, right, match_threshold, same_class=False)
        deleted += len(left) - len(pairs)
        added += len(right) - len(pairs)
        for l, r, _ in pairs:
            changed_class = left[l]["category_id"] != right[r]["category_id"]
            x, y, w, h = left[l]["bbox"]
            xx, yy, ww, hh = right[r]["bbox"]
            changed_geometry = max(abs(x-xx), abs(y-yy), abs(x+w-xx-ww), abs(y+h-yy-hh)) > geometry_pixels
            class_changed += int(changed_class)
            geometry_changed += int(changed_geometry)
            edited += int(changed_class or changed_geometry)
    initial, final = len(before["annotations"]), len(after["annotations"])
    return dict(method="net_snapshot_geometry_matching", initial_boxes=initial, final_boxes=final,
                deleted=deleted, added=added, class_changed=class_changed, geometry_changed=geometry_changed,
                correction_rate=(deleted+edited)/initial if initial else None,
                addition_rate=added/final if final else None,
                match_threshold=match_threshold, geometry_pixels=geometry_pixels)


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
        evaluator.params.catIds = list(range(1, 5))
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

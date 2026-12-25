"""Multi-run benchmark comparison engine with explicit provenance diff warnings."""
from .data import CLASSES, STRATA, WORKFLOWS


def _num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    return float(val)


def _delta(base, cand):
    b, c = _num(base), _num(cand)
    if b is None or c is None:
        return None
    return round(c - b, 6)


def _speedup(result):
    metrics = result.get("metrics") or {}
    m_sec = _num(((metrics.get("manual") or {}).get("resources") or {}).get("human_active_seconds"))
    a_sec = _num(((metrics.get("ai_assisted") or {}).get("resources") or {}).get("human_active_seconds"))
    if m_sec and a_sec and a_sec > 0:
        return m_sec / a_sec
    return None


def compare_runs(baseline, candidate):
    """Compare two benchmark result dicts and surface provenance differences honestly."""
    base_prov = baseline.get("provenance") or {}
    cand_prov = candidate.get("provenance") or {}
    base_cfg = base_prov.get("config") or {}
    cand_cfg = cand_prov.get("config") or {}

    same_reference = (
        base_prov.get("reference") is not None
        and base_prov.get("reference") == cand_prov.get("reference")
    )
    changed_config = {}
    for key in sorted(set(base_cfg) | set(cand_cfg)):
        if base_cfg.get(key) != cand_cfg.get(key):
            changed_config[key] = dict(baseline=base_cfg.get(key), candidate=cand_cfg.get(key))

    warnings = []
    if not same_reference:
        warnings.append("Hai run không dùng cùng phiên bản reference SHA-256; chênh lệch chỉ mang tính tham khảo.")
    if baseline.get("data_kind") != candidate.get("data_kind"):
        warnings.append("Hai run khác loại dữ liệu (data_kind).")

    workflows = {}
    for wf in WORKFLOWS:
        bm = (baseline.get("metrics") or {}).get(wf) or {}
        cm = (candidate.get("metrics") or {}).get(wf) or {}
        b_ov, c_ov = bm.get("overall") or {}, cm.get("overall") or {}
        b_res, c_res = bm.get("resources") or {}, cm.get("resources") or {}
        b_map = (bm.get("coco_ap") or {}).get("map_50_95")
        c_map = (cm.get("coco_ap") or {}).get("map_50_95")
        workflows[wf] = dict(
            baseline=dict(
                precision=b_ov.get("precision"),
                recall=b_ov.get("recall"),
                f1=b_ov.get("f1"),
                matched_iou=b_ov.get("matched_iou"),
                map_50_95=b_map,
                human_active_seconds=b_res.get("human_active_seconds"),
                human_seconds_per_image=b_res.get("human_seconds_per_image"),
                cost=b_res.get("cost"),
            ),
            candidate=dict(
                precision=c_ov.get("precision"),
                recall=c_ov.get("recall"),
                f1=c_ov.get("f1"),
                matched_iou=c_ov.get("matched_iou"),
                map_50_95=c_map,
                human_active_seconds=c_res.get("human_active_seconds"),
                human_seconds_per_image=c_res.get("human_seconds_per_image"),
                cost=c_res.get("cost"),
            ),
            delta=dict(
                precision=_delta(b_ov.get("precision"), c_ov.get("precision")),
                recall=_delta(b_ov.get("recall"), c_ov.get("recall")),
                f1=_delta(b_ov.get("f1"), c_ov.get("f1")),
                matched_iou=_delta(b_ov.get("matched_iou"), c_ov.get("matched_iou")),
                map_50_95=_delta(b_map, c_map),
                human_active_seconds=_delta(b_res.get("human_active_seconds"), c_res.get("human_active_seconds")),
                human_seconds_per_image=_delta(b_res.get("human_seconds_per_image"), c_res.get("human_seconds_per_image")),
                cost=_delta(b_res.get("cost"), c_res.get("cost")),
            ),
        )

    per_class = {}
    for cname in CLASSES:
        per_class[cname] = {
            wf: _delta(
                (((baseline.get("metrics") or {}).get(wf) or {}).get("per_class") or {}).get(cname, {}).get("f1"),
                (((candidate.get("metrics") or {}).get(wf) or {}).get("per_class") or {}).get(cname, {}).get("f1"),
            )
            for wf in WORKFLOWS
        }

    per_stratum = {}
    all_strata = sorted(set(STRATA) | {
        st
        for res in (baseline, candidate)
        for wf in WORKFLOWS
        for st in (((res.get("metrics") or {}).get(wf) or {}).get("by_stratum") or {})
    })
    for st in all_strata:
        per_stratum[st] = {
            wf: _delta(
                (((baseline.get("metrics") or {}).get(wf) or {}).get("by_stratum") or {}).get(st, {}).get("f1"),
                (((candidate.get("metrics") or {}).get(wf) or {}).get("by_stratum") or {}).get(st, {}).get("f1"),
            )
            for wf in WORKFLOWS
        }

    b_corr, c_corr = baseline.get("correction") or {}, candidate.get("correction") or {}
    b_sp, c_sp = _speedup(baseline), _speedup(candidate)
    b_anch = (baseline.get("anchoring_bias") or {}).get("index")
    c_anch = (candidate.get("anchoring_bias") or {}).get("index")

    return dict(
        baseline_run_id=baseline.get("run_id"),
        candidate_run_id=candidate.get("run_id"),
        provenance_diff=dict(
            same_reference=same_reference,
            baseline_reference=base_prov.get("reference"),
            candidate_reference=cand_prov.get("reference"),
            baseline_data_kind=baseline.get("data_kind"),
            candidate_data_kind=candidate.get("data_kind"),
            changed_config=changed_config,
            warnings=warnings,
        ),
        speedup=dict(baseline=b_sp, candidate=c_sp, delta=_delta(b_sp, c_sp)),
        correction=dict(
            correction_rate_delta=_delta(b_corr.get("correction_rate"), c_corr.get("correction_rate")),
            addition_rate_delta=_delta(b_corr.get("addition_rate"), c_corr.get("addition_rate")),
            baseline_correction_rate=b_corr.get("correction_rate"),
            candidate_correction_rate=c_corr.get("correction_rate"),
            baseline_addition_rate=b_corr.get("addition_rate"),
            candidate_addition_rate=c_corr.get("addition_rate"),
        ),
        anchoring_bias=dict(baseline=b_anch, candidate=c_anch, delta=_delta(b_anch, c_anch)),
        workflows=workflows,
        per_class_f1_delta=per_class,
        per_stratum_f1_delta=per_stratum,
    )

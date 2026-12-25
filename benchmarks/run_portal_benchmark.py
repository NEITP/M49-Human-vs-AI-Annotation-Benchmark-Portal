"""Benchmark AnnotaBench evaluation pipeline (Pilot vs Final) and Portal API cold/warm LRU cache latency."""
import argparse
import csv
import importlib.util
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from annotabench import api  # noqa: E402
from annotabench.data import CLASSES, STRATA, WORKFLOWS, digest, write_json  # noqa: E402
from annotabench.diagnostics import compute_diagnostics, verify_run_integrity  # noqa: E402
from annotabench.evaluation import coco_ap, correction, paired_bootstrap, quality  # noqa: E402
from annotabench.pipeline import evaluate_run  # noqa: E402


def _make_synthetic_split(root: Path, n_images: int, boxes_per_image: int = 8, seed: int = 42):
    rng = random.Random(seed)
    images_dir = root / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    categories = [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
    images = []
    ref_anns, man_anns, pre_anns, ass_anns = [], [], [], []
    aid = 1
    for idx in range(1, n_images + 1):
        fname = f"bench_{idx:03d}.png"
        Image.new("RGB", (640, 360), (120, 130, 140)).save(images_dir / fname)
        st = STRATA[(idx - 1) % len(STRATA)]
        images.append(dict(
            id=idx,
            file_name=fname,
            width=640,
            height=360,
            attributes=dict(stratum=st, timeofday="night" if "night" in st else "daytime", annotators=dict(manual="A1", ai_assisted="A2")),
        ))
        for _ in range(boxes_per_image):
            x = rng.randint(10, 500)
            y = rng.randint(10, 250)
            w = rng.randint(20, 110)
            h = rng.randint(20, 90)
            cid = rng.randint(1, len(CLASSES))
            ref_anns.append(dict(id=aid, image_id=idx, category_id=cid, bbox=[x, y, w, h], area=w * h, iscrowd=0))
            man_anns.append(dict(id=aid, image_id=idx, category_id=cid, bbox=[max(0, x + rng.randint(-2, 2)), max(0, y + rng.randint(-2, 2)), w, h], area=w * h, iscrowd=0))
            pre_cid = cid if rng.random() > 0.2 else rng.randint(1, len(CLASSES))
            pre_anns.append(dict(id=aid, image_id=idx, category_id=pre_cid, bbox=[max(0, x + rng.randint(-6, 6)), max(0, y + rng.randint(-6, 6)), w, h], area=w * h, iscrowd=0, score=round(rng.uniform(0.35, 0.98), 3)))
            ass_anns.append(dict(id=aid, image_id=idx, category_id=cid if rng.random() > 0.05 else pre_cid, bbox=[max(0, x + rng.randint(-3, 3)), max(0, y + rng.randint(-3, 3)), w, h], area=w * h, iscrowd=0))
            aid += 1

    base = dict(info=dict(dataset="synthetic_benchmark", split=f"n{n_images}"), images=images, categories=categories)
    paths = {}
    for name, anns in (("reference", ref_anns), ("manual", man_anns), ("ai_prelabel", pre_anns), ("ai_assisted", ass_anns)):
        p = root / f"{name}.json"
        write_json(p, dict(base, annotations=anns))
        paths[name] = p
    timings = root / "timings.csv"
    with timings.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["annotator", "workflow", "block", "active_seconds", "wall_seconds", "sessions"])
        w.writeheader()
        w.writerow(dict(annotator="A1", workflow="manual", block="b1", active_seconds=n_images * 22.0, wall_seconds=n_images * 25.0, sessions=1))
        w.writerow(dict(annotator="A2", workflow="ai_assisted", block="b2", active_seconds=n_images * 12.0, wall_seconds=n_images * 15.0, sessions=1))
    paths["timings"] = timings
    paths["cfg"] = json.loads((ROOT / "configs" / "benchmark.json").read_text(encoding="utf-8"))
    return paths


def _bench_pipeline(name: str, n_images: int):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        p = _make_synthetic_split(root, n_images=n_images)
        cfg = p["cfg"]
        ref = json.loads(p["reference"].read_text(encoding="utf-8"))
        man = json.loads(p["manual"].read_text(encoding="utf-8"))
        pre = json.loads(p["ai_prelabel"].read_text(encoding="utf-8"))
        ass = json.loads(p["ai_assisted"].read_text(encoding="utf-8"))

        timings = {}
        t0 = time.perf_counter()
        q_man = quality(ref, man)
        q_ass = quality(ref, ass)
        timings["quality_2wf_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        for seed in cfg.get("tie_seeds", [17, 23, 31]):
            coco_ap(ref, pre, seed=seed)
        timings["coco_ap_3seeds_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        paired_bootstrap(ref, q_man["per_image"], q_ass["per_image"], seed=17, samples=cfg.get("bootstrap_samples", 1000))
        timings["bootstrap_1000_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        correction(pre, ass, cfg["correction_match_iou"], cfg["geometry_pixels"])
        timings["correction_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        compute_diagnostics(ref, dict(manual=man, ai_prelabel=pre, ai_assisted=ass))
        timings["diagnostics_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        runs_dir = root / "runs"
        bench_cfg = dict(cfg, data_kind="synthetic_fixture", human_hourly_rate=100000, machine_hourly_rate=10000)
        timings_map = {
            "manual": n_images * 22.0,
            "ai_prelabel": 0.0,
            "ai_assisted": n_images * 12.0,
        }
        t0 = time.perf_counter()
        run_dir = evaluate_run(
            ref,
            dict(manual=man, ai_prelabel=pre, ai_assisted=ass),
            runs_dir,
            bench_cfg,
            timings=timings_map,
            inference_metadata=dict(
                manifest_sha256=digest(ref["images"]),
                predictions_sha256=digest(pre),
                inference_seconds=n_images * 0.8,
            ),
        )
        timings["evaluate_run_total_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        ver = verify_run_integrity(run_dir)
        timings["verify_integrity_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        assert ver["verdict"] == "VERIFIED"

        return dict(split=name, images=n_images, boxes=n_images * 8, **timings)


def _pct(samples, q):
    s = sorted(samples)
    idx = min(len(s) - 1, int(round((len(s) - 1) * q)))
    return round(s[idx], 3)


def _bench_api(iterations: int = 30):
    spec = importlib.util.spec_from_file_location("create_fixture", ROOT / "tools" / "create_fixture.py")
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)

    with tempfile.TemporaryDirectory() as td:
        demo_root = Path(td)
        run1 = fixture.create_fixture(demo_root)
        run2 = fixture.create_fixture(demo_root, second_scenario=True)

        orig_root, orig_images, orig_id = api.ROOT, api.IMAGES, api.identity_for_request
        orig_demo = os.environ.get("ANNOTABENCH_DEMO")
        try:
            api.ROOT = demo_root / "runs"
            api.IMAGES = demo_root / "images"
            api.identity_for_request = lambda r: dict(role="A5", username="bench", id=0, csrf="")
            os.environ["ANNOTABENCH_DEMO"] = "1"
            client = TestClient(api.app)

            endpoints = [
                ("GET /health", "/health"),
                ("GET /runs", "/runs"),
                ("GET /runs/{id}/metrics", f"/runs/{run1.name}/metrics"),
                ("GET /runs/{id}/images/1", f"/runs/{run1.name}/images/1"),
                ("GET /runs/{id}/diagnostics", f"/runs/{run1.name}/diagnostics"),
                ("GET /runs/{id}/verify", f"/runs/{run1.name}/verify"),
                ("GET /runs/compare", f"/runs/compare?baseline={run1.name}&candidate={run2.name}"),
            ]

            results = []
            for label, url in endpoints:
                api._cached_run_summary.cache_clear()
                api._cached_run.cache_clear()
                api._cached_diagnostics.cache_clear()

                t0 = time.perf_counter()
                r = client.get(url)
                cold_ms = round((time.perf_counter() - t0) * 1000, 3)
                assert r.status_code == 200, (url, r.status_code)

                warm = []
                for _ in range(iterations):
                    t0 = time.perf_counter()
                    rw = client.get(url)
                    warm.append((time.perf_counter() - t0) * 1000)
                    assert rw.status_code == 200
                results.append(dict(
                    endpoint=label,
                    cold_ms=cold_ms,
                    warm_p50_ms=_pct(warm, 0.50),
                    warm_p95_ms=_pct(warm, 0.95),
                    warm_p99_ms=_pct(warm, 0.99),
                    warm_mean_ms=round(statistics.mean(warm), 3),
                    speedup_cold_over_p50=round(cold_ms / max(_pct(warm, 0.50), 0.001), 2),
                ))
            return results
        finally:
            api.ROOT = orig_root
            api.IMAGES = orig_images
            api.identity_for_request = orig_id
            if orig_demo is None:
                os.environ.pop("ANNOTABENCH_DEMO", None)
            else:
                os.environ["ANNOTABENCH_DEMO"] = orig_demo


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=30)
    args = parser.parse_args()

    report = dict(
        environment=dict(python=platform.python_version(), os=platform.system(), machine=platform.machine()),
        pipeline=[_bench_pipeline("Pilot", 12), _bench_pipeline("Final", 48)],
        api=_bench_api(args.iterations),
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Chạy portal; --demo dùng dữ liệu tổng hợp riêng và chỉ cho phép host loopback."""
import os
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import uvicorn

# Chặn --demo ngoài loopback và trỏ preview về thư mục fixture cô lập.
def configure_demo_env(host, demo_dir):
    """Prepare an isolated synthetic preview, bound only to loopback."""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("Demo mode is restricted to loopback hosts only")
    # The sibling import works for direct execution and import-by-path alike.
    import importlib.util
    spec = importlib.util.spec_from_file_location("annotabench_demo_fixture", Path(__file__).with_name("create_fixture.py"))
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    root = Path(demo_dir).resolve()
    fixture.create_fixture(root)
    fixture.create_fixture(root, second_scenario=True)
    return dict(ANNOTABENCH_DEMO="1", ANNOTABENCH_RUNS=str(root / "runs"),
                ANNOTABENCH_IMAGES=str(root / "images"), ANNOTABENCH_AUTOMATION=str(root / "automation"))


# Chặn --local-review ngoài loopback và trỏ portal về thư mục run/ảnh thật ở chế độ chỉ đọc.
def configure_local_review_env(host, runs_dir="artifacts/runs", images_dir="artifacts/images"):
    """Prepare a read-only loopback session for reviewing recorded runs without CVAT."""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("Local review mode is restricted to loopback hosts only")
    return dict(
        ANNOTABENCH_LOCAL_REVIEW="1",
        ANNOTABENCH_RUNS=str(Path(runs_dir).resolve()),
        ANNOTABENCH_IMAGES=str(Path(images_dir).resolve()),
    )


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "3000")))
    parser.add_argument("--strictPort", action="store_true")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--demo-dir", default=os.environ.get("ANNOTABENCH_DEMO_DIR", "artifacts/demo"))
    parser.add_argument("--local-review", action="store_true")
    parser.add_argument("--runs-dir", default="artifacts/runs")
    parser.add_argument("--images-dir", default="artifacts/images")
    args = parser.parse_args()
    if args.demo and args.local_review:
        parser.error("--demo and --local-review cannot be used together")
    if args.demo:
        os.environ.update(configure_demo_env(args.host, args.demo_dir))
        host = f"[{args.host}]" if ":" in args.host else args.host
        print(f"DEMO TỔNG HỢP (read-only): http://{host}:{args.port}")
    elif args.local_review:
        os.environ.update(configure_local_review_env(args.host, args.runs_dir, args.images_dir))
        host = f"[{args.host}]" if ":" in args.host else args.host
        print(f"XEM CỤC BỘ (read-only): http://{host}:{args.port}")
    uvicorn.run("annotabench.api:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()

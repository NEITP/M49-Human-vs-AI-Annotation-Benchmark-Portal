"""Cung cấp API Portal, phân quyền, timing, audit tham chiếu và khóa Final."""
import os
import re
import csv
import math
import threading
import uuid
import functools
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from .data import WORKFLOWS, digest, file_hash, read_json, write_json
from .references import current_audit, manifest_hash
from . import access
identity_for_request = access.identity
check_csrf = access.valid_csrf

app = FastAPI(title="AnnotaBench", version="0.1.0")
app.add_middleware(GZipMiddleware, minimum_size=1000)
ROOT = Path(os.environ.get("ANNOTABENCH_RUNS", "artifacts/runs")).resolve()
IMAGES = Path(os.environ.get("ANNOTABENCH_IMAGES", "artifacts/images")).resolve()
STATIC = Path(__file__).parent / "static"
AUTOMATION = Path(os.environ.get("ANNOTABENCH_AUTOMATION", "artifacts/automation")).resolve()
TIMING_LOCK = threading.Lock()


# Xác định gốc workspace để đọc cấu hình và hash đầu vào thí nghiệm.
def workspace_root():
    configured = os.environ.get("ANNOTABENCH_WORKSPACE")
    if configured:
        return Path(configured).resolve()
    if AUTOMATION.parent.name == "artifacts":
        return AUTOMATION.parent.parent.resolve()
    return Path(__file__).resolve().parents[2]


# Chỉ cấp quyền xem --demo khi bật chế độ, kết nối loopback và không có x-forwarded-for.
def is_demo_request(request):
    return (os.environ.get("ANNOTABENCH_DEMO") == "1"
            and request.client is not None
            and request.client.host in ("127.0.0.1", "::1", "localhost", "testclient")
            and "x-forwarded-for" not in request.headers)


# RBAC fail-closed: thiếu phiên bị chặn; A1–A4 chỉ dùng allowlist, phần còn lại dành cho A5.
@app.middleware("http")
async def access_control(request, call_next):
    path = request.url.path
    def secured(response):
        response.headers["Cache-Control"] = (
            "private, no-cache" if response.status_code == 200 and path.endswith((".css", ".js"))
            else "no-store"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    public = {"/health", "/login.html", "/login.js", "/style.css", "/auth/login"}
    demo = is_demo_request(request)
    if demo:
        # Demo chỉ đọc, kể cả route login công khai, để không phát sinh ghi qua CVAT.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            return secured(JSONResponse({"detail": "Demo mode is read-only"}, status_code=403))
        if (path == "/automation/reference" or path.startswith("/automation/reference/")
                or path in ("/reference.html", "/reference.js")):
            return secured(JSONResponse({"detail": "Reference endpoints disabled in demo mode"}, status_code=403))
        request.state.actor = {"id": 0, "username": "demo_viewer", "role": "A5", "csrf": ""}
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        # Origin được gửi lên phải khớp Portal; thao tác ghi có phiên còn phải qua CSRF bên dưới.
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return secured(JSONResponse({"detail": "Cross-origin write rejected"}, status_code=403))
    if path not in public and not demo:
        actor = identity_for_request(request)
        if actor is None:
            if path in ("/", "/workflow.html", "/timer.html", "/index.html"):
                return secured(RedirectResponse("/login.html", status_code=303))
            return secured(JSONResponse({"detail": "Sign in required"}, status_code=401))
        participant = {"/auth/me", "/auth/logout", "/auth.js", "/workflow.html", "/workflow.js", "/timer.html", "/timer.js", "/timer-identity.js", "/automation/status", "/automation/timings"}
        if path not in participant and actor["role"] != "A5":
            return secured(JSONResponse({"detail": "A5 access required"}, status_code=403))
        if request.method not in ("GET", "HEAD", "OPTIONS") and not check_csrf(request, actor):
            return secured(JSONResponse({"detail": "CSRF validation failed"}, status_code=403))
        request.state.actor = actor
    response = await call_next(request)
    return secured(response)



# Tạo cookie HttpOnly/SameSite strict sau xác thực CVAT; Secure khi dùng HTTPS.
@app.post("/auth/login")
def sign_in(payload: dict, request: Request, response: Response):
    username, password = payload.get("username"), payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or len(username)>150 or len(password)>256:
        raise HTTPException(422, "Username and password required")
    session, actor = access.login(username, password, request.client.host)
    response.set_cookie(access.COOKIE, session, httponly=True, samesite="strict", secure=request.url.scheme == "https", max_age=4*3600)
    return {key: actor[key] for key in ("username", "role", "csrf")}


# Trả danh tính phiên và URL CVAT cho giao diện làm bài.
@app.get("/auth/me")
def whoami(request: Request):
    return dict({key: request.state.actor[key] for key in ("username", "role", "csrf")}, cvat_url=os.environ.get("ANNOTABENCH_CVAT_PUBLIC", "http://localhost:8080"))


# Thu hồi phiên trong RAM và xóa cookie trình duyệt.
@app.post("/auth/logout")
def sign_out(request: Request, response: Response):
    import hashlib
    access.SESSIONS.pop(hashlib.sha256(request.cookies.get(access.COOKIE, "").encode()).hexdigest(), None)
    response.delete_cookie(access.COOKIE, httponly=True, samesite="strict", secure=request.url.scheme == "https")
    return {"status": "signed_out"}


# Chỉ nhận run ID dạng hash; demo chỉ đọc synthetic_fixture để cách ly dữ liệu thật.
def run_folder(run_id):
    if not re.fullmatch(r"[a-f0-9]{64}", run_id):
        raise HTTPException(404, "Unknown run")
    path = ROOT / run_id
    if not (path / "result.json").is_file():
        raise HTTPException(404, "Unknown run")
    if (os.environ.get("ANNOTABENCH_DEMO") == "1"
            and read_json(path / "result.json").get("data_kind") != "synthetic_fixture"):
        raise HTTPException(403, "Only synthetic_fixture runs are accessible in demo mode")
    return path


# Cung cấp trạng thái phục vụ và thông tin kết nối công khai.
@app.get("/health")
def health(request: Request):
    return {"status":"ok", "request_scheme": request.url.scheme,
            "demo_mode": os.environ.get("ANNOTABENCH_DEMO") == "1",
            "cvat_public_origin": os.environ.get("ANNOTABENCH_CVAT_PUBLIC", "http://localhost:8080").rstrip("/")}


# A1–A4 chỉ thấy task của mình; A5 xem thêm watcher, audit và cấu hình Pilot.
@app.get("/automation/status")
def automation_status(request: Request):
    result = {}
    for split in ("pilot", "final"):
        folder = AUTOMATION / split
        status = read_json(folder / "status.json") if (folder / "status.json").is_file() else {"status": "not_started"}
        state = read_json(folder / "state.json") if (folder / "state.json").is_file() else {"tasks": {}}
        tasks = [{key: task.get(key) for key in ("id", "url", "block", "workflow", "annotator", "initial_shapes")}
                 for task in state["tasks"].values()]
        assignment_path = AUTOMATION.parent / "data" / ("assignments.json" if split == "final" else "pilot.assignments.json")
        block_order = read_json(assignment_path).get("block_order", {}) if assignment_path.is_file() else {}
        # Chỉ xuất số lượng ảnh, không xuất nội dung reference cho annotator.
        reference_path = AUTOMATION.parent / "data" / f"{split}.reference.json"
        image_count = None
        if reference_path.is_file():
            image_count = len(read_json(reference_path).get("images", []))
        else:
            image_ids = set()
            for task in state["tasks"].values():
                image_ids.update(task.get("image_ids", []))
                image_ids.update(im["id"] for im in task.get("images", []) if isinstance(im, dict) and "id" in im)
            if assignment_path.is_file():
                image_ids.update(row["image_id"] for row in read_json(assignment_path).get("assignments", []) if "image_id" in row)
            if image_ids:
                image_count = len(image_ids)
        measured = set()
        records = []
        for session_path in (folder / "timing_sessions").glob("*.json"):
            try:
                records.append(read_json(session_path))
            except (ValueError, OSError):
                continue
        csv_path = folder / "timings.csv"
        if csv_path.is_file():
            with csv_path.open(encoding="utf-8-sig", newline="") as source:
                records.extend(csv.DictReader(source))
        for record in records:
            try:
                active = float(record["active_seconds"])
                if math.isfinite(active) and active > 0:
                    measured.add(tuple(record[key] for key in ("annotator", "workflow", "block")))
            except (KeyError, ValueError, TypeError):
                continue
        for task in tasks:
            task["timing_recorded"] = tuple(task.get(key) for key in ("annotator", "workflow", "block")) in measured
        public = os.environ.get("ANNOTABENCH_CVAT_PUBLIC", "http://localhost:8080").rstrip("/")
        for task in tasks:
            task["url"] = f"{public}/tasks/{task['id']}"
            order = block_order.get(task.get("annotator"))
            if isinstance(order, list) and task.get("workflow") in order:
                task["step"] = order.index(task["workflow"]) + 1
        tasks.sort(key=lambda t: (t.get("annotator", ""), t.get("step", 99), t.get("workflow", "")))
        result[split] = {"status": status, "tasks": tasks, "image_count": image_count}
        if request.state.actor["role"] != "A5":
            own = [t for t in tasks if t["annotator"] == request.state.actor["role"]]
            own.sort(key=lambda t: (t.get("step", 99), t.get("workflow", "")))
            for task in own:
                task.pop("initial_shapes", None)
            result[split] = {"status": {"status": "assigned" if own else "not_started"}, "tasks": own, "image_count": image_count}
            continue
        watcher_path = folder / "watcher.json"
        if not watcher_path.is_file():
            watcher = {"health": "not_running"}
        else:
            record = read_json(watcher_path)
            last_check = record.get("last_check")
            if record.get("stopped") is True:
                watcher = dict(health="stopped", stopped_at=record.get("stopped_at"), last_check=last_check)
            elif record.get("returncode") not in (None, 0):
                watcher = dict(health="error", returncode=record["returncode"], last_check=last_check)
            else:
                try:
                    checked = datetime.fromisoformat(last_check.replace("Z", "+00:00"))
                    fresh = checked.tzinfo is not None and (datetime.now(timezone.utc) - checked).total_seconds() <= 120
                except (AttributeError, TypeError, ValueError):
                    fresh = False
                watcher = dict(health="ok" if fresh else "stale", last_check=last_check, waiting=record.get("waiting"))
        result[split]["watcher"] = watcher
        reference_path = AUTOMATION.parent / "data" / f"{split}.reference.json"
        if reference_path.is_file():
            key = digest(read_json(reference_path))
            result[split]["reference_sha256"] = key
            result[split]["audit_current"] = current_audit(folder, read_json(reference_path)) is not None
    config_path = workspace_root() / "configs/automation.json"
    if config_path.is_file() and request.state.actor["role"] == "A5":
        result["pilot"]["inference_config"] = read_json(config_path)["inference"]
    return result


# Nhận timing đúng block/vai trò; UUID không được dùng lại với nội dung khác.
@app.post("/automation/timings")
def record_timing(row: dict, request: Request):
    fields = ["session_id", "annotator", "workflow", "block", "active_seconds", "wall_seconds"]
    try:
        row = {key: row[key] for key in fields}
        session_id = str(uuid.UUID(row["session_id"]))
        active, wall = float(row["active_seconds"]), float(row["wall_seconds"])
        if not math.isfinite(wall) or not 0 < active <= wall:
            raise ValueError("Invalid duration")
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, "Valid session UUID and 0 < active_seconds <= wall_seconds are required") from None
    if request.state.actor["role"] != "A5" and row["annotator"] != request.state.actor["role"]:
        raise HTTPException(403, "Cannot submit timing for another annotator")
    selected = None
    for split in ("pilot", "final"):
        state_path = AUTOMATION / split / "state.json"
        if state_path.is_file():
            tasks = read_json(state_path)["tasks"].values()
            if any(all(task.get(key) == row[key] for key in ("annotator", "workflow", "block")) for task in tasks):
                selected = AUTOMATION / split
    if selected is None:
        raise HTTPException(422, "Session must match a CVAT block from the workflow page")
    with TIMING_LOCK:
        # Sau evaluated trả 409, giữ timing đã dùng cho kết quả có thể tái lập.
        status_path = selected / "status.json"
        if status_path.is_file() and read_json(status_path).get("status") == "evaluated":
            raise HTTPException(409, "Timing is locked after split evaluation; existing timings preserved")
        sessions = selected / "timing_sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        path = sessions / f"{session_id}.json"
        if path.exists() and read_json(path) != row:
            raise HTTPException(409, "Session ID already contains different timing; original preserved")
        write_json(path.with_suffix(".tmp"), row)
        path.with_suffix(".tmp").replace(path)
        temporary = selected / "timings.csv.tmp"
        with temporary.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fields)
            writer.writeheader()
            for session in sorted(sessions.glob("*.json")):
                writer.writerow(read_json(session))
        temporary.replace(selected / "timings.csv")
    return {"status": "saved", "session_id": session_id}


# Cấp nhãn tham chiếu cho A5 qua middleware, tránh rò rỉ tới annotator.
@app.get("/automation/reference/{split}")
def reference_for_manager(split: str):
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    path = AUTOMATION.parent / "data" / f"{split}.reference.json"
    if not path.is_file():
        raise HTTPException(404, "Reference file not prepared")
    reference = read_json(path)
    return dict(reference=reference, reference_sha256=digest(reference))


# Phục vụ ảnh audit trong thư mục cho phép, chặn đường dẫn vượt ra ngoài.
@app.get("/automation/reference/{split}/{image_id}/file")
def reference_image(split: str, image_id: int):
    reference = reference_for_manager(split)["reference"]
    selected = next((im for im in reference["images"] if im["id"] == image_id), None)
    if selected is None:
        raise HTTPException(404, "Unknown image")
    path = (IMAGES / selected["file_name"]).resolve()
    if not path.is_relative_to(IMAGES) or not path.is_file():
        raise HTTPException(404, "Image unavailable")
    return FileResponse(path)


# Ghi xác nhận của người quản lý đúng hash revision; không ký audit thay con người.
@app.post("/automation/audit/{split}")
def confirm_reference_audit(split: str, payload: dict, request: Request):
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    folder = AUTOMATION / split
    reference_path = AUTOMATION.parent / "data" / f"{split}.reference.json"
    if not reference_path.is_file():
        raise HTTPException(409, "Prepare the reference before recording its audit")
    if payload.get("confirmed") is not True or not str(payload.get("reviewer", "")).strip() or not str(payload.get("notes", "")).strip():
        raise HTTPException(422, "Explicit audit confirmation, reviewer and audit notes are required")
    reference = read_json(reference_path)
    if payload.get("reference_sha256") != digest(reference):
        raise HTTPException(409, "Reference changed; refresh and audit the current version")
    from .references import archive_reference
    archive_reference(folder, reference)
    version_audit = folder / "references" / (digest(reference) + ".audit.json")
    if version_audit.exists():
        raise HTTPException(409, "This reference version already has an immutable audit")
    audit = dict(confirmed=True, reviewer=request.state.actor["username"], reviewer_id=request.state.actor["id"], notes=payload["notes"],
                 reference_sha256=digest(reference), recorded_at=datetime.now(timezone.utc).isoformat())
    from .automation import atomic_json
    write_json(version_audit, audit)
    atomic_json(folder / "reference_audit.json", audit)
    return {"status": "audit_recorded"}


# Chỉ khóa khi Pilot đã đánh giá và audit còn hiệu lực; đóng băng cấu hình/model/manifest.
@app.post("/automation/final-lock")
def lock_final(payload: dict, request: Request):
    status_path = AUTOMATION / "pilot/status.json"
    if not status_path.is_file() or read_json(status_path)["status"] != "evaluated":
        raise HTTPException(409, "Finish the pilot benchmark before locking final settings")
    if payload.get("confirmed") is not True or not str(payload.get("reviewer", "")).strip():
        raise HTTPException(422, "Confirm pilot review and provide the reviewer")
    reference_path = AUTOMATION.parent / "data/pilot.reference.json"
    if not reference_path.is_file():
        raise HTTPException(409, "Prepare the pilot reference before locking final settings")
    reference = read_json(reference_path)
    pilot_run = read_json(status_path).get("run", "")
    run_id = Path(pilot_run).name
    result_path = ROOT / run_id / "result.json"
    if not re.fullmatch(r"[a-f0-9]{64}", run_id) or not result_path.is_file():
        raise HTTPException(409, "Evaluated pilot run unavailable; evaluate the current pilot first")
    result = read_json(result_path)
    if result.get("provenance", {}).get("reference") != digest(reference) or current_audit(AUTOMATION / "pilot", reference) is None:
        raise HTTPException(409, "Pilot reference changed or lacks audit; evaluate its current version before locking final")
    existing = AUTOMATION / "final-lock.json"
    if existing.exists():
        raise HTTPException(409, "Final is already locked; existing experiment preserved")
    base = workspace_root()
    config_path = base / "configs/automation.json"
    if not config_path.is_file():
        raise HTTPException(422, "Automation configuration file not found")
    config = read_json(config_path)
    from .automation import validate_seed_conf
    try:
        validate_seed_conf(config["inference"])
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    weights_value = config.get("weights")
    if not isinstance(weights_value, str) or not weights_value.strip():
        raise HTTPException(422, "Configured model weights file not found")
    weights_path = Path(weights_value)
    if not weights_path.is_absolute():
        weights_path = base / weights_path
    if not weights_path.is_file():
        raise HTTPException(422, "Configured model weights file not found")
    benchmark_path = base / "configs/benchmark.json"
    final_reference_path = AUTOMATION.parent / "data/final.reference.json"
    assignments_path = AUTOMATION.parent / "data/assignments.json"
    guide_path = base / "docs/annotation-guide.md"
    # Hash mở rộng ngăn đổi assignment, hướng dẫn hoặc manifest sau khi duyệt Pilot.
    lock = dict(inference=config["inference"], weights=str(weights_value), checkpoint_sha256=file_hash(weights_path),
                pilot_reviewed_by=request.state.actor["username"], pilot_reviewed_by_id=request.state.actor["id"],
                notes=str(payload.get("notes", "")).strip(), pilot_run=pilot_run,
                pilot_reference_sha256=digest(reference),
                benchmark_config_sha256=digest(read_json(benchmark_path)) if benchmark_path.is_file() else None,
                final_manifest_sha256=manifest_hash(read_json(final_reference_path)) if final_reference_path.is_file() else None,
                final_assignments_sha256=digest(read_json(assignments_path)) if assignments_path.is_file() else None,
                annotation_guide_sha256=file_hash(guide_path) if guide_path.is_file() else None,
                locked_at=datetime.now(timezone.utc).isoformat())
    from .automation import atomic_json
    atomic_json(existing, lock)
    return {"status": "final_locked", "inference": lock["inference"]}


@functools.lru_cache(maxsize=128)
def _cached_data_kind(path: str, mtime_ns: int, size: int):
    return read_json(Path(path))["data_kind"]


@functools.lru_cache(maxsize=32)
def _cached_run(folder: str, mtimes_tuple: tuple):
    sets = {name: read_json(Path(folder) / f"{name}.json")
            for name in ["reference"] + WORKFLOWS}
    reference = sets["reference"]
    annotations_by_image = {}
    for name, data in sets.items():
        index = {}
        for annotation in data["annotations"]:
            index.setdefault(annotation["image_id"], []).append(annotation)
        annotations_by_image[name] = index
    return dict(images=reference["images"],
                images_by_id={im["id"]: im for im in reference["images"]},
                categories=reference.get("categories", []),
                annotations_by_image=annotations_by_image)


def _run_data(run_id: str):
    folder = run_folder(run_id)
    stats = [(folder / f"{name}.json").stat() for name in ["reference"] + WORKFLOWS]
    return _cached_run(str(folder), tuple((s.st_mtime_ns, s.st_size) for s in stats))


# Liệt kê run có ID hợp lệ; demo chỉ hiển thị dữ liệu tổng hợp.
@app.get("/runs")
def list_runs():
    paths = sorted(ROOT.glob("*/result.json")) if ROOT.exists() else []
    runs = []
    for path in paths:
        if re.fullmatch(r"[a-f0-9]{64}", path.parent.name):
            stat = path.stat()
            runs.append(dict(run_id=path.parent.name, data_kind=_cached_data_kind(
                str(path), stat.st_mtime_ns, stat.st_size)))
    if os.environ.get("ANNOTABENCH_DEMO") == "1":
        runs = [run for run in runs if run["data_kind"] == "synthetic_fixture"]
    return runs


# Đọc kết quả đã lưu sau kiểm tra run và loại dữ liệu.
@app.get("/runs/{run_id}/metrics")
def metrics(run_id: str):
    return read_json(run_folder(run_id) / "result.json")


# Cung cấp manifest ảnh của run để giao diện chọn ảnh.
@app.get("/runs/{run_id}/images")
def images(run_id: str):
    return _run_data(run_id)["images"]


# Trả lớp phủ reference và ba workflow cho một ảnh; middleware bảo vệ quyền xem.
@app.get("/runs/{run_id}/images/{image_id}")
def detail(run_id: str, image_id: int):
    cached = _run_data(run_id)
    image = cached["images_by_id"].get(image_id)
    if image is None:
        raise HTTPException(404,"Unknown image")
    return dict(image=image, categories=cached["categories"], annotations={
        name: index.get(image_id, []) for name, index in cached["annotations_by_image"].items()})


# Phục vụ ảnh gốc sau kiểm tra đường dẫn nằm trong thư mục cho phép.
@app.get("/runs/{run_id}/images/{image_id}/file")
def image_file(run_id: str, image_id: int):
    image = _run_data(run_id)["images_by_id"].get(image_id)
    if image is None:
        raise HTTPException(404, "Unknown image")
    path = (IMAGES / image["file_name"]).resolve()
    if not path.is_relative_to(IMAGES) or not path.is_file():
        raise HTTPException(404,"Image file unavailable. Set ANNOTABENCH_IMAGES.")
    return FileResponse(path)


app.mount("/", StaticFiles(directory=STATIC,html=True),name="portal")

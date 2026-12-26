"""Cung cấp API Portal, phân quyền, timing, audit tham chiếu và khóa Final."""
import os
import re
import csv
import math
import threading
import time
import functools
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from .data import WORKFLOWS, digest, file_hash, read_json, write_json
from .references import current_audit, manifest_hash, require_editable_reference, split_writer, SplitBusy
from . import access
identity_for_request = access.identity
check_csrf = access.valid_csrf

OPENAPI_TAGS = [
    {"name": "Health", "description": "Kiểm tra trạng thái dịch vụ và chế độ vận hành Portal."},
    {"name": "Auth", "description": "Đăng nhập, đăng xuất và tra cứu phiên làm việc hiện tại."},
    {"name": "Admin", "description": "Quản lý allowlist thành viên A1–A5 trên Portal (chỉ A5)."},
    {"name": "Runs & Analytics", "description": "Danh sách run, chỉ số benchmark, so sánh đa run, chẩn đoán lỗi, xác minh SHA-256 và xuất báo cáo (chỉ A5)."},
    {"name": "Workflow & Automation", "description": "Trạng thái tác nghiệp CVAT, đồng bộ ClickHouse telemetry và khóa Final."},
    {"name": "Reference & Audit", "description": "Quản lý ground truth COCO theo phiên bản bất biến và xác nhận human audit (chỉ A5)."},
]

app = FastAPI(
    title="AnnotaBench",
    version="0.1.0",
    description=(
        "Portal benchmark ba quy trình gán nhãn Manual, AI-prelabel và AI-assisted trên taxonomy 5 lớp × 4 tầng "
        "với phân quyền fail-closed (A1–A4 / A5), xác minh provenance SHA-256 ba lớp, "
        "chẩn đoán ma trận nhầm lẫn 5×5 và so sánh đa run."
    ),
    openapi_tags=OPENAPI_TAGS,
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(SplitBusy)
async def split_busy(request, error):
    return JSONResponse({"detail": str(error)}, status_code=409)


ROOT = Path(os.environ.get("ANNOTABENCH_RUNS", "artifacts/runs")).resolve()
IMAGES = Path(os.environ.get("ANNOTABENCH_IMAGES", "artifacts/images")).resolve()
STATIC = Path(__file__).parent / "static"
AUTOMATION = Path(os.environ.get("ANNOTABENCH_AUTOMATION", "artifacts/automation")).resolve()
TIMING_LOCK = threading.Lock()
REFERENCE_LOCK = threading.Lock()
METRICS_LOCK = threading.Lock()
APP_STARTED_AT = time.monotonic()
HTTP_METRICS = {"requests": 0, "errors": 0}
MAX_REFERENCE_BYTES = 20 * 1024 * 1024


async def reference_upload_body(request: Request):
    # Bound streamed bodies too; Content-Length alone is not reliable for chunked uploads.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_REFERENCE_BYTES:
            raise HTTPException(413, "Ground truth request exceeds 20 MiB")
        body.extend(chunk)
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object")
        return payload
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, "Invalid ground truth JSON object") from None


# Xác định gốc workspace để đọc cấu hình và hash đầu vào thí nghiệm.
def workspace_root():
    configured = os.environ.get("ANNOTABENCH_WORKSPACE")
    if configured:
        return Path(configured).resolve()
    if AUTOMATION.parent.name == "artifacts":
        return AUTOMATION.parent.parent.resolve()
    return Path(__file__).resolve().parents[2]


# Chỉ cấp quyền xem cục bộ (demo hoặc local-review) khi bật chế độ, kết nối loopback và không có x-forwarded-for.
def _is_loopback_direct(request):
    return (request.client is not None
            and request.client.host in ("127.0.0.1", "::1", "localhost", "testclient")
            and "x-forwarded-for" not in request.headers)


def is_demo_request(request):
    return os.environ.get("ANNOTABENCH_DEMO") == "1" and _is_loopback_direct(request)


def is_local_review_request(request):
    return (os.environ.get("ANNOTABENCH_LOCAL_REVIEW") == "1"
            and os.environ.get("ANNOTABENCH_DEMO") != "1"
            and _is_loopback_direct(request))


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
        response.headers["Referrer-Policy"] = "no-referrer"
        if path in ("/docs", "/redoc", "/openapi.json") or path.startswith(("/docs/", "/redoc/")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
                "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
                "font-src 'self' https://fonts.gstatic.com; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
            )
        else:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "img-src 'self' data: blob:; "
                "font-src 'self' https://fonts.gstatic.com; "
                "connect-src 'self'; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
            )
        return response

    public = {"/health", "/login.html", "/login.js", "/style.css", "/auth/login"}
    if path == "/metrics" and _is_loopback_direct(request):
        public = public | {"/metrics"}
    demo = is_demo_request(request)
    local_review = (not demo) and is_local_review_request(request)
    if demo or local_review:
        mode_name = "Demo" if demo else "Local review"
        mode_slug = "demo" if demo else "local review"
        # Chế độ xem cục bộ chỉ đọc, kể cả route login công khai, để không phát sinh ghi.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            return secured(JSONResponse({"detail": f"{mode_name} mode is read-only"}, status_code=403))
        if (path == "/automation/reference" or path.startswith("/automation/reference/")
                or path.startswith("/admin/")
                or path in ("/reference.html", "/reference.js", "/members.html", "/members.js")):
            return secured(JSONResponse({"detail": f"Reference endpoints disabled in {mode_slug} mode"}, status_code=403))
        request.state.actor = {
            "id": 0,
            "username": "demo_viewer" if demo else "local_reviewer",
            "role": "A5",
            "csrf": "",
        }
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        # Origin được gửi lên phải khớp Portal; thao tác ghi có phiên còn phải qua CSRF bên dưới.
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return secured(JSONResponse({"detail": "Cross-origin write rejected"}, status_code=403))
    if path not in public and not demo and not local_review:
        actor = identity_for_request(request)
        if actor is None:
            if path in ("/", "/workflow.html", "/index.html"):
                return secured(RedirectResponse("/login.html", status_code=303))
            return secured(JSONResponse({"detail": "Sign in required"}, status_code=401))
        participant = {"/auth/me", "/auth/logout", "/auth.js", "/workflow.html", "/workflow.js", "/automation/status"}
        if path not in participant and actor["role"] != "A5":
            return secured(JSONResponse({"detail": "A5 access required"}, status_code=403))
        if request.method not in ("GET", "HEAD", "OPTIONS") and not check_csrf(request, actor):
            return secured(JSONResponse({"detail": "CSRF validation failed"}, status_code=403))
        request.state.actor = actor
    response = await call_next(request)
    with METRICS_LOCK:
        HTTP_METRICS["requests"] += 1
        if response.status_code >= 500:
            HTTP_METRICS["errors"] += 1
    return secured(response)



# Tạo cookie HttpOnly/SameSite strict sau xác thực CVAT; Secure khi dùng HTTPS.
@app.post("/auth/login", tags=["Auth"], summary="Đăng nhập bằng tài khoản CVAT và tạo cookie phiên")
def sign_in(payload: dict, request: Request, response: Response):
    username, password = payload.get("username"), payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or len(username)>150 or len(password)>256:
        raise HTTPException(422, "Username and password required")
    if not username.strip() or not password:
        raise HTTPException(422, "Username and password required")
    client_host = request.client.host if request.client else "unknown"
    session, actor = access.login(username.strip(), password, client_host)
    response.set_cookie(access.COOKIE, session, httponly=True, samesite="strict", secure=request.url.scheme == "https", max_age=4*3600)
    return {key: actor[key] for key in ("username", "role", "csrf")}


# Trả danh tính phiên và URL CVAT cho giao diện làm bài.
@app.get("/auth/me", tags=["Auth"], summary="Lấy thông tin tài khoản, vai trò và CSRF token hiện tại")
def whoami(request: Request):
    return dict({key: request.state.actor[key] for key in ("username", "role", "csrf")}, cvat_url=os.environ.get("ANNOTABENCH_CVAT_PUBLIC", "http://localhost:8080"))


@app.get("/admin/members", tags=["Admin"], summary="Danh sách thành viên được cấp quyền truy cập Portal (A5)")
def enrolled_members():
    users = access.members()
    return dict(users=users, version=digest(users), roles=access.ROLES)


@app.put("/admin/members", tags=["Admin"], summary="Cập nhật danh sách phân quyền thành viên A1–A5 (A5)")
def update_members(payload: dict, request: Request):
    with access.MEMBERS_LOCK:
        if payload.get("version") != digest(access.members()):
            raise HTTPException(409, "Membership changed; reload before saving")
        try:
            access.save_members(payload.get("users"), request.state.actor)
        except (ValueError, TypeError) as error:
            raise HTTPException(422, str(error)) from None
    return enrolled_members()


# Thu hồi phiên trong RAM và xóa cookie trình duyệt.
@app.post("/auth/logout", tags=["Auth"], summary="Thu hồi phiên làm việc và xóa cookie trình duyệt")
def sign_out(request: Request, response: Response):
    access.revoke_session(request.cookies.get(access.COOKIE, ""))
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
@app.get("/health", tags=["Health"], summary="Kiểm tra trạng thái hoạt động và chế độ demo/local-review")
def health(request: Request):
    return {"status":"ok", "request_scheme": request.url.scheme,
            "demo_mode": os.environ.get("ANNOTABENCH_DEMO") == "1",
            "local_review_mode": os.environ.get("ANNOTABENCH_LOCAL_REVIEW") == "1" and os.environ.get("ANNOTABENCH_DEMO") != "1",
            "cvat_public_origin": os.environ.get("ANNOTABENCH_CVAT_PUBLIC", "http://localhost:8080").rstrip("/")}


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    if not _is_loopback_direct(request):
        raise HTTPException(403, "Metrics endpoint is loopback-only")
    with METRICS_LOCK:
        req_total = HTTP_METRICS["requests"]
        err_total = HTTP_METRICS["errors"]
    run_count = len([p for p in ROOT.iterdir() if p.is_dir()]) if ROOT.is_dir() else 0
    uptime = max(0.0, time.monotonic() - APP_STARTED_AT)
    payload = "\n".join([
        "# HELP annotabench_process_uptime_seconds Seconds since server started.",
        "# TYPE annotabench_process_uptime_seconds gauge",
        f"annotabench_process_uptime_seconds {uptime:.3f}",
        "# HELP annotabench_http_requests_total Total HTTP requests handled.",
        "# TYPE annotabench_http_requests_total counter",
        f"annotabench_http_requests_total {req_total}",
        "# HELP annotabench_http_errors_total Total HTTP 5xx responses.",
        "# TYPE annotabench_http_errors_total counter",
        f"annotabench_http_errors_total {err_total}",
        "# HELP annotabench_runs_total Total benchmark run directories present.",
        "# TYPE annotabench_runs_total gauge",
        f"annotabench_runs_total {run_count}",
        "",
    ])
    return Response(content=payload, media_type="text/plain; version=0.0.4; charset=utf-8")


# A1–A4 chỉ thấy task của mình; A5 xem thêm watcher, audit và cấu hình Pilot.
@app.get("/automation/status", tags=["Workflow & Automation"], summary="Lấy tiến độ Pilot/Final, danh sách task CVAT và trạng thái watcher")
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
        csv_path = folder / "timings.csv"
        if csv_path.is_file():
            with csv_path.open(encoding="utf-8-sig", newline="") as source:
                for record in csv.DictReader(source):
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
        telemetry_path = folder / "telemetry.json"
        if telemetry_path.is_file():
            result[split]["telemetry"] = read_json(telemetry_path)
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


# Đồng bộ ClickHouse telemetry của CVAT cho A5; cập nhật telemetry.json và timings.csv cho block đã hoàn tất (khóa 409 sau evaluated).
@app.post("/automation/telemetry/{split}/sync", tags=["Workflow & Automation"], summary="Đồng bộ telemetry từ CVAT ClickHouse vào timings.csv (A5)")
def sync_telemetry(split: str, payload: dict | None = Body(default=None)):
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    forbidden = {"username", "password", "token", "api_key", "cvat_password", "cvat_token", "cvat_url", "url", "headers"}
    if forbidden.intersection(payload or {}):
        raise HTTPException(422, "Server-side CVAT session is required; do not send credentials")
    cutoff = (payload or {}).get("idle_cutoff_sec", 60.0)
    if (isinstance(cutoff, bool) or not isinstance(cutoff, (int, float))
            or not math.isfinite(cutoff) or not 0 < cutoff <= 600):
        raise HTTPException(422, "idle_cutoff_sec must be finite and in (0, 600]")
    from .automation import CVAT, sync_cvat_telemetry
    try:
        client = CVAT(os.environ.get("ANNOTABENCH_CVAT", "http://localhost:8080"),
                      os.environ.get("ANNOTABENCH_CVAT_CREDENTIALS", str(AUTOMATION / ".cvat-session.json")))
        with TIMING_LOCK, split_writer(AUTOMATION / split):
            return sync_cvat_telemetry(client, AUTOMATION / split, float(cutoff))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except (RuntimeError, OSError) as error:
        raise HTTPException(502, str(error)) from error


# Cấp nhãn tham chiếu cho A5 qua middleware, tránh rò rỉ tới annotator.
@app.get("/automation/reference/{split}", tags=["Reference & Audit"], summary="Tải ground truth COCO hiện hành của split (A5)")
def reference_for_manager(split: str):
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    path = AUTOMATION.parent / "data" / f"{split}.reference.json"
    if not path.is_file():
        raise HTTPException(404, "Reference file not prepared")
    reference = read_json(path)
    return dict(reference=reference, reference_sha256=digest(reference))


@app.post("/automation/reference/{split}", tags=["Reference & Audit"], summary="Nhập hoặc cập nhật phiên bản ground truth COCO (A5)")
def upload_reference(split: str, request: Request, payload: dict = Depends(reference_upload_body)):
    """Import COCO ground truth with optimistic concurrency and immutable history."""
    from .data import validate
    from .references import archive_reference, revise_reference
    from .automation import atomic_json
    from tempfile import TemporaryDirectory
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    notes = payload.get("notes")
    if not isinstance(notes, str) or not notes.strip():
        raise HTTPException(422, "Revision notes required")
    candidate = payload.get("reference")
    try:
        validate(candidate)
        digest(candidate)  # Reject non-JSON numbers, including metadata NaN.
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise HTTPException(422, "Invalid COCO ground truth: " + str(error)) from None
    folder = AUTOMATION / split
    current = AUTOMATION.parent / "data" / f"{split}.reference.json"
    with REFERENCE_LOCK, split_writer(folder):
        try:
            require_editable_reference(folder)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        previous = read_json(current) if current.is_file() else None
        if payload.get("reference_sha256") != (digest(previous) if previous else None):
            raise HTTPException(409, "Reference changed; reload before uploading")
        if previous is None and (folder / "state.json").exists():
            raise HTTPException(409, "Restore the original reference for existing CVAT tasks first")
        lock_path = AUTOMATION / "final-lock.json"
        if split == "final" and lock_path.exists():
            expected = read_json(lock_path).get("final_manifest_sha256")
            if expected and expected != manifest_hash(candidate):
                raise HTTPException(409, "Ground truth images differ from the locked Final manifest")
        try:
            if previous is not None:
                with TemporaryDirectory() as temporary:
                    candidate_path = Path(temporary) / "reference.json"
                    write_json(candidate_path, candidate)
                    record = revise_reference(current, candidate_path, folder, request.state.actor["username"], notes)
            else:
                key = archive_reference(folder, candidate)
                record = dict(reference_sha256=key, parent_reference_sha256=None,
                              reviewer=request.state.actor["username"], reviewer_id=request.state.actor["id"],
                              notes=notes, recorded_at=datetime.now(timezone.utc).isoformat(), audit_confirmed=False)
                write_json(folder / "references" / "revisions" / f"{key}.json", record)
                atomic_json(current, candidate)
        except (ValueError, KeyError, TypeError) as error:
            raise HTTPException(422, str(error)) from None
    return dict(status="reference_imported", reference_sha256=digest(candidate),
                images=len(candidate["images"]), annotations=len(candidate["annotations"]),
                audit_current=current_audit(folder, candidate) is not None)


# Phục vụ ảnh audit trong thư mục cho phép, chặn đường dẫn vượt ra ngoài.
@app.get("/automation/reference/{split}/{image_id}/file", tags=["Reference & Audit"], summary="Trả tệp ảnh phục vụ human audit ground truth (A5)")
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
@app.post("/automation/audit/{split}", tags=["Reference & Audit"], summary="Ghi nhận xác nhận human audit bất biến theo SHA-256 (A5)")
def confirm_reference_audit(split: str, payload: dict, request: Request):
    if split not in ("pilot", "final"):
        raise HTTPException(404, "Unknown split")
    with split_writer(AUTOMATION / split):
        return _confirm_reference_audit(split, payload, request)


def _confirm_reference_audit(split, payload, request):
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
@app.post("/automation/final-lock", tags=["Workflow & Automation"], summary="Khóa cấu hình, trọng số và manifest cho vòng Final (A5)")
def lock_final(payload: dict, request: Request):
    with split_writer(AUTOMATION / "pilot"), split_writer(AUTOMATION / "final"):
        return _lock_final(payload, request)


def _lock_final(payload, request):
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
    from .automation import task_plan
    from .data import validate
    for required in (benchmark_path, final_reference_path, assignments_path, guide_path):
        if not required.is_file():
            raise HTTPException(422, f"Missing required Final input: {required.name}")
    try:
        final_reference = validate(read_json(final_reference_path))
        assignments = read_json(assignments_path)
        task_plan(final_reference, assignments, "final")
        benchmark = read_json(benchmark_path)
        if not isinstance(benchmark, dict) or not benchmark or not guide_path.read_text(encoding="utf-8").strip():
            raise ValueError("Empty benchmark config or annotation guide")
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
        raise HTTPException(422, f"Invalid Final input: {error}") from None
    lock = dict(inference=config["inference"], weights=str(weights_value), checkpoint_sha256=file_hash(weights_path),
                pilot_reviewed_by=request.state.actor["username"], pilot_reviewed_by_id=request.state.actor["id"],
                notes=str(payload.get("notes", "")).strip(), pilot_run=pilot_run,
                pilot_reference_sha256=digest(reference),
                benchmark_config_sha256=digest(benchmark),
                final_manifest_sha256=manifest_hash(final_reference),
                final_assignments_sha256=digest(assignments),
                annotation_guide_sha256=file_hash(guide_path),
                locked_at=datetime.now(timezone.utc).isoformat())
    from .automation import atomic_json
    atomic_json(existing, lock)
    return {"status": "final_locked", "inference": lock["inference"]}


@functools.lru_cache(maxsize=128)
def _cached_run_summary(path: str, mtime_ns: int, size: int, ref_mtime_ns: int, ref_size: int):
    result_path = Path(path)
    data = read_json(result_path)
    metrics = data.get("metrics") or {}
    manual_m = metrics.get("manual") or {}
    assisted_m = metrics.get("ai_assisted") or {}
    image_count = (manual_m.get("resources") or {}).get("image_count")
    dataset = None
    split = None
    ref_path = result_path.parent / "reference.json"
    if ref_size >= 0 and ref_path.is_file():
        try:
            ref_data = read_json(ref_path)
            info = ref_data.get("info") or {}
            dataset = info.get("dataset")
            split = info.get("split")
            if image_count is None and isinstance(ref_data.get("images"), list):
                image_count = len(ref_data["images"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return dict(
        data_kind=data["data_kind"],
        image_count=image_count,
        dataset=dataset,
        split=split,
        f1_manual=(manual_m.get("overall") or {}).get("f1"),
        f1_ai_assisted=(assisted_m.get("overall") or {}).get("f1"),
        modified_at=datetime.fromtimestamp(mtime_ns / 1e9, tz=timezone.utc).isoformat(),
    )


def _cached_data_kind(path: str, mtime_ns: int, size: int):
    return _cached_run_summary(path, mtime_ns, size, -1, -1)["data_kind"]


@functools.lru_cache(maxsize=32)
def _cached_run(folder: str, mtimes_tuple: tuple):
    sets = {name: read_json(Path(folder) / f"{name}.json")
            for name in ["reference"] + WORKFLOWS}
    result_path = Path(folder) / "result.json"
    result = read_json(result_path)
    config = result.get("provenance", {}).get("config", {})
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
                annotations_by_image=annotations_by_image, config=config)


def _run_data(run_id: str):
    folder = run_folder(run_id)
    stats = [(folder / f"{name}.json").stat() for name in ["reference"] + WORKFLOWS]
    stats.append((folder / "result.json").stat())
    return _cached_run(str(folder), tuple((s.st_mtime_ns, s.st_size) for s in stats))


# Liệt kê run có ID hợp lệ; bỏ qua run lỗi, bổ sung tóm tắt và sắp xếp mới nhất trước.
@app.get("/runs", tags=["Runs & Analytics"], summary="Liệt kê các benchmark run hợp lệ kèm tóm tắt F1 và metadata (A5)")
def list_runs():
    paths = list(ROOT.glob("*/result.json")) if ROOT.exists() else []
    runs = []
    for path in paths:
        if not re.fullmatch(r"[a-f0-9]{64}", path.parent.name):
            continue
        try:
            stat = path.stat()
            ref_path = path.parent / "reference.json"
            if ref_path.is_file():
                ref_stat = ref_path.stat()
                ref_mtime_ns, ref_size = ref_stat.st_mtime_ns, ref_stat.st_size
            else:
                ref_mtime_ns, ref_size = -1, -1
            summary = _cached_run_summary(str(path), stat.st_mtime_ns, stat.st_size, ref_mtime_ns, ref_size)
            runs.append((stat.st_mtime_ns, dict(run_id=path.parent.name, **summary)))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    runs.sort(key=lambda pair: (-pair[0], pair[1]["run_id"]))
    items = [item for _, item in runs]
    if os.environ.get("ANNOTABENCH_DEMO") == "1":
        items = [run for run in items if run["data_kind"] == "synthetic_fixture"]
    return items


# Đọc kết quả đã lưu sau kiểm tra run và loại dữ liệu.
@app.get("/runs/compare", tags=["Runs & Analytics"], summary="So sánh hai benchmark run và cảnh báo khác biệt provenance (A5)")
def compare_two_runs(baseline: str, candidate: str):
    base_result = read_json(run_folder(baseline) / "result.json")
    cand_result = read_json(run_folder(candidate) / "result.json")
    from .comparison import compare_runs
    return compare_runs(base_result, cand_result)


@app.get("/runs/{run_id}/metrics", tags=["Runs & Analytics"], summary="Đọc toàn bộ kết quả result.json của một run (A5)")
def metrics(run_id: str):
    return read_json(run_folder(run_id) / "result.json")


@functools.lru_cache(maxsize=32)
def _cached_diagnostics(folder: str, mtimes_tuple: tuple):
    base = Path(folder)
    reference = read_json(base / "reference.json")
    predictions = {wf: read_json(base / f"{wf}.json") for wf in WORKFLOWS}
    result = read_json(base / "result.json")
    iou_threshold = (result.get("provenance") or {}).get("config", {}).get("correction_match_iou", 0.5)
    from .diagnostics import compute_diagnostics
    return compute_diagnostics(reference, predictions, iou_threshold=iou_threshold)


def _run_diagnostics(run_id: str):
    folder = run_folder(run_id)
    stats = [(folder / f"{name}.json").stat() for name in ["reference"] + WORKFLOWS]
    stats.append((folder / "result.json").stat())
    return _cached_diagnostics(str(folder), tuple((s.st_mtime_ns, s.st_size) for s in stats))


@app.get("/runs/{run_id}/diagnostics", tags=["Runs & Analytics"], summary="Ma trận nhầm lẫn 5×5, phân tích kích thước COCO và ảnh khó nhất (A5)")
def diagnostics(run_id: str):
    return _run_diagnostics(run_id)


@app.get("/runs/{run_id}/verify", tags=["Runs & Analytics"], summary="Xác minh toàn vẹn provenance SHA-256 ba lớp cho run (A5)")
def verify_run(run_id: str):
    folder = run_folder(run_id)
    from .diagnostics import verify_run_integrity
    return verify_run_integrity(folder)


@app.get("/runs/{run_id}/report.md", tags=["Runs & Analytics"], summary="Xuất báo cáo benchmark định dạng Markdown (A5)")
def report_markdown(run_id: str):
    folder = run_folder(run_id)
    result = read_json(folder / "result.json")
    from .diagnostics import render_run_report_markdown, verify_run_integrity
    diag = _run_diagnostics(run_id)
    integrity = verify_run_integrity(folder)
    markdown = render_run_report_markdown(result, diag, integrity)
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="benchmark-{run_id[:12]}.md"'},
    )


# Cung cấp manifest ảnh của run để giao diện chọn ảnh.
@app.get("/runs/{run_id}/images", tags=["Runs & Analytics"], summary="Lấy manifest danh sách ảnh trong một run (A5)")
def images(run_id: str):
    return _run_data(run_id)["images"]


# Trả lớp phủ reference và ba workflow cho một ảnh; middleware bảo vệ quyền xem.
@app.get("/runs/{run_id}/images/{image_id}", tags=["Runs & Analytics"], summary="Trả annotation, cặp ghép tối ưu và thao tác HITL cho một ảnh (A5)")
def detail(run_id: str, image_id: int):
    cached = _run_data(run_id)
    image = cached["images_by_id"].get(image_id)
    if image is None:
        raise HTTPException(404,"Unknown image")
    annotations = {name: index.get(image_id, []) for name, index in cached["annotations_by_image"].items()}
    before = [box for box in annotations.get("ai_prelabel", []) if box.get("id") is not None]
    seed_conf = cached["config"].get("cvat_seed_conf")
    if isinstance(seed_conf, (int, float)) and not isinstance(seed_conf, bool) and seed_conf > 0:
        before = [box for box in before if box.get("score", 1.0) >= float(seed_conf)]
    after = [box for box in annotations.get("ai_assisted", []) if box.get("id") is not None]
    from .evaluation import correction_box_actions, match
    matches = {
        workflow: [[g, p] for g, p, _ in match(annotations["reference"], annotations[workflow])]
        for workflow in WORKFLOWS
    }
    correction_actions = correction_box_actions(before, after,
        cached["config"].get("correction_match_iou", 0.5),
        cached["config"].get("geometry_pixels", 1.0)) if after else {}
    return dict(image=image, categories=cached["categories"], annotations=annotations,
                correction_actions=correction_actions, matches=matches)


# Phục vụ ảnh gốc sau kiểm tra đường dẫn nằm trong thư mục cho phép.
@app.get("/runs/{run_id}/images/{image_id}/file", tags=["Runs & Analytics"], summary="Trả tệp ảnh gốc của run (A5)")
def image_file(run_id: str, image_id: int):
    image = _run_data(run_id)["images_by_id"].get(image_id)
    if image is None:
        raise HTTPException(404, "Unknown image")
    path = (IMAGES / image["file_name"]).resolve()
    if not path.is_relative_to(IMAGES) or not path.is_file():
        raise HTTPException(404,"Image file unavailable. Set ANNOTABENCH_IMAGES.")
    return FileResponse(path)


app.mount("/", StaticFiles(directory=STATIC,html=True),name="portal")

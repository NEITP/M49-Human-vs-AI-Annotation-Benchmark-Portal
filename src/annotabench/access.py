"""Portal sessions backed by CVAT identity and an explicit local role allowlist.

Quản lý phiên Portal bằng danh tính CVAT và danh sách vai trò cho phép.
"""
import hashlib
import os
from pathlib import Path
import secrets
import threading
import time
from .data import read_json

SESSIONS = {}
ATTEMPTS = {}
LOCK = threading.Lock()
MEMBERS_LOCK = threading.Lock()
COOKIE = "m49_session"
ROLES = ("A1", "A2", "A3", "A4", "A5")


def access_path():
    return Path(os.environ.get("ANNOTABENCH_ACCESS", "artifacts/automation/access.json"))


def validate_members(users):
    if not isinstance(users, dict):
        raise ValueError("users must be an object")
    ids, worker_roles = set(), set()
    for username, member in users.items():
        if not isinstance(username, str) or not username.strip() or username != username.strip() or len(username) > 150:
            raise ValueError("Invalid CVAT username")
        if not isinstance(member, dict) or set(member) != {"id", "role"}:
            raise ValueError("Each member requires only id and role")
        uid = member["id"]
        if type(uid) is not int or uid <= 0 or uid in ids or member["role"] not in ROLES:
            raise ValueError("Require unique positive CVAT IDs and roles A1–A5")
        ids.add(uid)
        if member["role"] != "A5":
            if member["role"] in worker_roles:
                raise ValueError("Each annotator role A1–A4 must map to a single CVAT account")
            worker_roles.add(member["role"])
    return users


def save_members(users, actor):
    """Persist a reviewed allowlist and permanently revoke changed sessions."""
    validate_members(users)
    if users.get(actor["username"]) != {"id": actor["id"], "role": "A5"}:
        raise ValueError("You must retain your own A5 membership")
    from .automation import atomic_json
    existing = read_json(access_path())
    atomic_json(access_path(), dict(existing, users=users))
    with LOCK:
        for key, session in list(SESSIONS.items()):
            expected = dict(id=session["id"], role=session["role"])
            if users.get(session["username"]) != expected:
                del SESSIONS[key]


# Đọc allowlist tài khoản/vai trò; thiếu cấu hình thì không có thành viên.
def members():
    try:
        return validate_members(read_json(access_path())["users"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


# Phân biệt chưa cấu hình đăng ký với danh sách thành viên rỗng.
def enrollment_configured():
    return access_path().is_file()


def revoke_session(token):
    """Thread-safe revocation of a single session token."""
    if not token:
        return
    key = hashlib.sha256(token.encode()).hexdigest()
    with LOCK:
        SESSIONS.pop(key, None)


# Xác thực trực tiếp với CVAT rồi đối chiếu danh tính đã đăng ký.
def login(username, password, address):
    from .automation import CVAT
    from fastapi import HTTPException
    now = time.monotonic()
    with LOCK:
        # Dọn IP cũ quá 60s để tránh phình bộ nhớ khi bị quét brute-force.
        for ip in list(ATTEMPTS):
            kept = [t for t in ATTEMPTS[ip] if now - t < 60]
            if kept:
                ATTEMPTS[ip] = kept
            else:
                del ATTEMPTS[ip]
        # Giới hạn 8 lần/phút theo địa chỉ, kể cả tài khoản không tồn tại, để giảm brute-force.
        recent = ATTEMPTS.get(address, [])
        if len(recent) >= 8:
            raise HTTPException(429, "Too many login attempts; wait one minute")
        ATTEMPTS[address] = recent + [now]
    allowed = members().get(username)
    if not allowed:
        raise HTTPException(401, "Invalid credentials or account not enrolled")
    client = CVAT(os.environ.get("ANNOTABENCH_CVAT", "http://localhost:8080"))
    # Không kế thừa token người vận hành khi xác thực người tham gia.
    client.headers = {"Accept": "application/vnd.cvat+json"}
    try:
        token = client.request("POST", "/api/auth/login", dict(username=username, password=password))["key"]
        client.headers["Authorization"] = "Token " + token
        user = client.request("GET", "/api/users/self")
    except (OSError, KeyError, ValueError, TypeError):
        raise HTTPException(503, "CVAT unavailable") from None
    except RuntimeError as error:
        if getattr(error, "status_code", 401) not in (400, 401, 403):
            raise HTTPException(503, "CVAT unavailable") from None
        raise HTTPException(401, "Invalid credentials or account not enrolled") from None
    if user["id"] != allowed["id"] or user["username"] != username:
        raise HTTPException(401, "Account identity does not match enrollment")
    # A1–A4 phải chỉ có nhóm worker, không có quyền staff/superuser để tránh lộ reference.
    if allowed["role"] != "A5" and (user.get("is_superuser") or user.get("is_staff") or set(user.get("groups", [])) != {"worker"}):
        raise HTTPException(403, "Annotator must have only the CVAT worker role")
    session, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    actor = dict(username=username, id=user["id"], role=allowed["role"], csrf=csrf, expires=time.monotonic()+4*3600)
    with LOCK:
        for key in list(SESSIONS):
            if SESSIONS[key]["expires"] < time.monotonic():
                del SESSIONS[key]
        # RAM chỉ lưu khóa hash SHA-256 của token phiên; token gốc được trả cho trình duyệt.
        SESSIONS[hashlib.sha256(session.encode()).hexdigest()] = actor
    return session, actor


# Tra phiên còn hạn và kiểm tra lại allowlist để thu hồi/đổi vai trò có hiệu lực.
def identity(request):
    key = hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()
    actor = SESSIONS.get(key)
    if not actor or actor["expires"] <= time.monotonic():
        return None
    allowed = members().get(actor["username"])
    if not allowed or allowed.get("id") != actor["id"] or allowed.get("role") != actor["role"]:
        return None
    return actor


# So sánh token CSRF bằng compare_digest để hạn chế rò rỉ qua thời gian so sánh.
def valid_csrf(request, actor):
    return secrets.compare_digest(request.headers.get("X-M49-CSRF", ""), actor["csrf"])

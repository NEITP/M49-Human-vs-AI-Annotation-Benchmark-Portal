"""Portal sessions backed by CVAT identity and an explicit local role allowlist."""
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
COOKIE = "m49_session"


def members():
    path = Path(os.environ.get("ANNOTABENCH_ACCESS", "artifacts/automation/access.json"))
    return read_json(path)["users"] if path.is_file() else {}


def enrollment_configured():
    return Path(os.environ.get("ANNOTABENCH_ACCESS", "artifacts/automation/access.json")).is_file()


def login(username, password, address):
    from .automation import CVAT
    from fastapi import HTTPException
    with LOCK:
        recent = [t for t in ATTEMPTS.get(address, []) if time.monotonic()-t < 60]
        if len(recent) >= 8:
            raise HTTPException(429, "Too many login attempts; wait one minute")
        ATTEMPTS[address] = recent + [time.monotonic()]
    allowed = members().get(username)
    if not allowed:
        raise HTTPException(401, "Invalid credentials or account not enrolled")
    client = CVAT(os.environ.get("ANNOTABENCH_CVAT", "http://localhost:8080"))
    # Never inherit an operator token when authenticating a participant.
    client.headers = {"Accept": "application/vnd.cvat+json"}
    try:
        token = client.request("POST", "/api/auth/login", dict(username=username, password=password))["key"]
        client.headers["Authorization"] = "Token " + token
        user = client.request("GET", "/api/users/self")
    except Exception:
        raise HTTPException(401, "Invalid credentials or CVAT unavailable") from None
    if user["id"] != allowed["id"] or user["username"] != username:
        raise HTTPException(401, "Account identity does not match enrollment")
    if allowed["role"] != "A5" and (user.get("is_superuser") or user.get("is_staff") or set(user.get("groups", [])) != {"worker"}):
        raise HTTPException(403, "Annotator must have only the CVAT worker role")
    session, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    actor = dict(username=username, id=user["id"], role=allowed["role"], csrf=csrf, expires=time.monotonic()+4*3600)
    with LOCK:
        for key in list(SESSIONS):
            if SESSIONS[key]["expires"] < time.monotonic():
                del SESSIONS[key]
        SESSIONS[hashlib.sha256(session.encode()).hexdigest()] = actor
    return session, actor


def identity(request):
    key = hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()
    actor = SESSIONS.get(key)
    if not actor or actor["expires"] <= time.monotonic():
        return None
    allowed = members().get(actor["username"])
    if not allowed or allowed.get("id") != actor["id"] or allowed.get("role") != actor["role"]:
        return None
    return actor


def valid_csrf(request, actor):
    return secrets.compare_digest(request.headers.get("X-M49-CSRF", ""), actor["csrf"])

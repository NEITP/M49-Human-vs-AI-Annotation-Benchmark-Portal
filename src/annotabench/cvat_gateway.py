"""Loopback gateway for CVAT's localhost Traefik route behind private HTTPS Serve.

Origin is validated before rewriting to the fixed localhost upstream. This does
not authenticate users: CVAT still authenticates and authorizes every request.
Chuyển tiếp CVAT qua HTTPS công khai tới loopback; CVAT vẫn xác thực và phân quyền.
"""
import json
import os
import re
from urllib.parse import urlsplit
from http.cookies import SimpleCookie
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import Response

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


# Yêu cầu origin HTTPS tường minh, không chứa tài khoản hoặc đường dẫn.
def public_origin():
    value = os.environ["ANNOTABENCH_CVAT_PUBLIC"].rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.path:
        raise ValueError("Explicit HTTPS CVAT public origin required")
    return value


# Đổi link localhost trong JSON lồng nhau và redirect sang public origin.
def rewrite_links(value, origin):
    if isinstance(value, dict):
        return {k: rewrite_links(v, origin) for k,v in value.items()}
    if isinstance(value, list):
        return [rewrite_links(v, origin) for v in value]
    if isinstance(value, str):
        for prefix in ("http://localhost:8080/", "http://localhost/"):
            if value.startswith(prefix):return origin + "/" + value[len(prefix):]
    return value


# Kiểm tra Origin trước khi viết lại header tới upstream cố định; CVAT vẫn tự phân quyền.
@app.api_route("/{path:path}", methods=["GET","HEAD","POST","PUT","PATCH","DELETE","OPTIONS"])
async def proxy(path: str, request: Request):
    origin = public_origin()
    # L11: chuẩn hóa dấu /, chữ hoa và dấu / cuối để không lách chặn đăng ký (403).
    if re.sub(r"/+", "/", request.url.path).rstrip("/").lower() == "/api/auth/register":
        return Response("Registration is managed by A5", status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        supplied = request.headers.get("origin")
        referer = request.headers.get("referer", "")
        if (supplied and supplied != origin) or (not supplied and not referer.startswith(origin + "/")):
            return Response("Cross-origin write rejected",status_code=403)
    headers = {k:v for k,v in request.headers.items() if k.lower() not in {
        "host","content-length","connection","transfer-encoding","accept-encoding","origin","referer"
    } and not k.lower().startswith("x-forwarded-")}
    cookies = SimpleCookie()
    cookies.load(headers.pop("cookie", ""))
    # Cookie m49_ thuộc Portal, không chuyển sang CVAT; chiều phản hồi cũng được tách bên dưới.
    for name in list(cookies):
        if name.startswith("m49_"):
            del cookies[name]
    if cookies:
        headers["Cookie"] = "; ".join(f"{key}={value.value}" for key,value in cookies.items())
    headers.update(Host="localhost", Origin="http://localhost", Referer="http://localhost/")
    headers["X-Forwarded-Host"]="localhost"
    headers["X-Forwarded-Proto"]="http"
    target="http://127.0.0.1:8080"+request.scope["raw_path"].decode("ascii")
    if request.url.query:target+="?"+request.url.query
    try:
        async with httpx.AsyncClient(follow_redirects=False,timeout=120) as client:
            upstream=await client.request(request.method,target,headers=headers,content=await request.body())
    except httpx.HTTPError:
        return Response("CVAT upstream unavailable",status_code=502)
    content=upstream.content
    if "json" in upstream.headers.get("content-type","") and content:
        try:content=json.dumps(rewrite_links(upstream.json(),origin),ensure_ascii=False).encode()
        except (ValueError,UnicodeError):pass
    response=Response(content,status_code=upstream.status_code)
    for key,value in upstream.headers.multi_items():
        if key.lower() in {"content-length","content-encoding","transfer-encoding","connection"}:continue
        if key.lower()=="location":value=rewrite_links(value,origin)
        if key.lower()=="set-cookie":
            cookie = SimpleCookie();cookie.load(value)
            if not cookie or any(name.startswith("m49_") for name in cookie):
                continue
            for morsel in cookie.values():morsel["secure"] = True
            value = cookie.output(header="").strip()
        response.headers.append(key,value)
    response.headers["Cache-Control"]="no-store"
    return response

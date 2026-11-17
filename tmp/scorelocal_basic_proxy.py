"""Password-gated, loopback-only HTTP proxy for temporary ScoreLocal previews.

Run only behind a temporary HTTPS tunnel. It deliberately fails closed when
SCORELOCAL_PUBLIC_PASSWORD is not set and binds to localhost by default.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from functools import lru_cache
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from starlette.background import BackgroundTask

UPSTREAM = os.environ.get("SCORELOCAL_UPSTREAM", "http://127.0.0.1:8765").rstrip("/")
USERNAME = "score"
PUBLIC_SESSION_ID = os.environ.get("SCORELOCAL_PUBLIC_SESSION_ID", "")
PASSWORD_SALT = bytes.fromhex(os.environ.get("SCORELOCAL_PASSWORD_SALT", "")) if os.environ.get("SCORELOCAL_PASSWORD_SALT") else b""
PASSWORD_HASH = bytes.fromhex(os.environ.get("SCORELOCAL_PASSWORD_HASH", "")) if os.environ.get("SCORELOCAL_PASSWORD_HASH") else b""
PASSWORD_ITERATIONS = 310_000
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host",
}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
client = httpx.AsyncClient(timeout=None, follow_redirects=False)


@lru_cache(maxsize=8)
def authorized(header: str | None) -> bool:
    if not PASSWORD_HASH or not PASSWORD_SALT or not header:
        return False
    try:
        scheme, token = header.split(None, 1)
        if scheme.lower() != "basic":
            return False
        decoded = base64.b64decode(token, validate=True).decode("utf-8")
        supplied_user, supplied_password = decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        return False
    if not hmac.compare_digest(supplied_user, USERNAME):
        return False
    supplied_hash = hashlib.pbkdf2_hmac(
        "sha256", supplied_password.encode("utf-8"), PASSWORD_SALT, PASSWORD_ITERATIONS
    )
    return hmac.compare_digest(supplied_hash, PASSWORD_HASH)


@app.api_route(
    "/{path:path}",
    methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy(path: str, request: Request):
    if not PASSWORD_HASH or not PASSWORD_SALT:
        return PlainTextResponse("Preview access is not configured.", status_code=503)
    if not authorized(request.headers.get("authorization")):
        return PlainTextResponse(
            "Password required.",
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="ScoreLocal preview", charset="UTF-8"'},
        )

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        return PlainTextResponse("This preview is read-only.", status_code=405)
    path_only = request.url.path
    session_api = f"/api/sessions/{PUBLIC_SESSION_ID}" if PUBLIC_SESSION_ID else ""
    allowed = path_only in {"/", "/api/health"} or path_only.startswith("/static/assets/")
    if session_api and (
        path_only == session_api
        or path_only in {
            f"{session_api}/inputs/audio/file",
            f"{session_api}/inputs/midi/file",
            f"{session_api}/inputs/lyrics/file",
        }
    ):
        allowed = True
    if not allowed:
        return PlainTextResponse("This preview only contains the selected session.", status_code=404)

    raw_path = request.scope.get("raw_path", b"/").decode("ascii", "surrogateescape")
    query = request.scope.get("query_string", b"").decode("ascii", "surrogateescape")
    target = f"{UPSTREAM}{raw_path}"
    if query:
        target += f"?{query}"
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in HOP_BY_HOP and key.lower() != "authorization"
    }
    headers["host"] = "127.0.0.1:8765"
    upstream_request = client.build_request(
        request.method,
        target,
        headers=headers,
        content=request.stream(),
    )
    upstream_response = await client.send(upstream_request, stream=True)
    response_headers = {
        key: value
        for key, value in upstream_response.headers.items()
        if key.lower() not in HOP_BY_HOP and key.lower() != "content-length"
    }
    return StreamingResponse(
        upstream_response.aiter_raw(),
        status_code=upstream_response.status_code,
        headers=response_headers,
        background=BackgroundTask(upstream_response.aclose),
    )


@app.on_event("shutdown")
async def close_client():
    await client.aclose()

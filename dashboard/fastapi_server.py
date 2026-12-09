"""FastAPI Control Center. Retains the existing read-only monitoring API."""
from concurrent.futures import ThreadPoolExecutor
import json
import hmac
import os
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
VENDOR = BASE / ".backend-libs"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, PlainTextResponse
from starlette.concurrency import run_in_threadpool
import uvicorn
import server as monitoring
from authentication import COOKIE, SESSION_SECONDS, Sessions, load_verifier
from admin_protocol import RESTART_SERVICES, request_restart, valid_restart, valid_recovery

AUTH_ENABLED = os.getenv("DASHBOARD_AUTH_ENABLED") == "true"
AUTH_FILE = monitoring.STATE.parent / "auth-verifier.json"
ADMIN_ENABLED = os.getenv("DASHBOARD_ADMIN_ENABLED") == "true"
ADMIN_SOCKET = monitoring.STATE.parent / "admin.sock"
SESSIONS = Sessions()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
SECURITY = {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
}


def state(enabled, configured=True, session=None):
    admin = bool(enabled and ADMIN_ENABLED and session)
    return {"enabled": enabled, "configured": configured,
            "authenticated": session is not None, "csrf": session.csrf if session else None,
            "admin_enabled": admin, "agent_available": admin and ADMIN_SOCKET.is_socket(),
            "restart_services": [name for name, label in RESTART_SERVICES.items()
                                 if label in monitoring.SERVICES] if admin else []}


@app.middleware("http")
async def boundary(request: Request, call_next):
    host, origin = request.headers.get("host"), request.headers.get("origin")
    if not monitoring.allowed_request(host, origin, request.headers.get("sec-fetch-site")):
        response = PlainTextResponse("Forbidden", status_code=403)
    elif request.method not in ("GET", "POST", "HEAD"):
        response = PlainTextResponse("Method not allowed", status_code=405)
    elif request.method == "POST" and request.url.path in ("/api/auth/login", "/api/auth/logout", "/api/admin/restart", "/api/admin/recovery") and origin != "http://" + (host or ""):
        response = PlainTextResponse("Forbidden", status_code=403)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY)
    return response


def authorize(request):
    if not AUTH_ENABLED:
        return None
    verifier = load_verifier(AUTH_FILE)
    if verifier is None:
        return JSONResponse({"error": "auth_not_configured"}, status_code=503)
    if not SESSIONS.get(verifier, request.cookies.get(COOKIE)):
        return JSONResponse({"error": "authentication_required"}, status_code=401)
    return None


def asset_response(path, is_index=False):
    mime = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}.get(path.suffix)
    try:
        if not mime or path.is_symlink() or path.parent.is_symlink() or monitoring.DIST.is_symlink():
            raise OSError("Unsafe asset path")
        return Response(path.read_bytes(), media_type=mime)
    except OSError:
        return PlainTextResponse("Dashboard build unavailable" if is_index else "Not found",
                                 status_code=503 if is_index else 404)


@app.get("/")
def index():
    return asset_response(monitoring.DIST / "index.html", True)


@app.get("/assets/{name}")
def asset(name: str):
    if not monitoring.ASSET_ROUTE.fullmatch("/assets/" + name):
        return PlainTextResponse("Not found", status_code=404)
    return asset_response(monitoring.DIST / "assets" / name)


@app.get("/healthz")
def health():
    ready = (monitoring.DIST / "index.html").is_file()
    return PlainTextResponse("OK" if ready else "Dashboard build unavailable", status_code=200 if ready else 503)


@app.get("/api/status")
def status(request: Request):
    denied = authorize(request)
    if denied is not None:
        return denied
    with ThreadPoolExecutor(max_workers=8) as pool:
        return JSONResponse(list(pool.map(monitoring.probe, monitoring.SERVICES.items())))


@app.get("/api/overview")
def overview(request: Request):
    denied = authorize(request)
    if denied is not None:
        return denied
    result = monitoring.read_snapshot()
    return JSONResponse(result, status_code=200 if result["available"] else 503)


@app.get("/api/auth/session")
def auth_state(request: Request):
    if not AUTH_ENABLED:
        return JSONResponse(state(False))
    verifier = load_verifier(AUTH_FILE)
    if verifier is None:
        return JSONResponse(state(True, False), status_code=503)
    return JSONResponse(state(True, session=SESSIONS.get(verifier, request.cookies.get(COOKIE))))


async def bounded_json(request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise ValueError("Expected JSON")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 2048:
            raise ValueError("Request too large")
        data.extend(chunk)
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("Expected object")
    return value


@app.post("/api/auth/login")
async def login(request: Request):
    if not AUTH_ENABLED:
        return JSONResponse({"error": "auth_disabled"}, status_code=404)
    verifier = load_verifier(AUTH_FILE)
    if verifier is None:
        return JSONResponse({"error": "auth_not_configured"}, status_code=503)
    try:
        body = await bounded_json(request)
        if set(body) != {"password"} or not isinstance(body["password"], str):
            raise ValueError("Invalid login")
    except (ValueError, UnicodeError):
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    result, token, session = await run_in_threadpool(SESSIONS.login, verifier, body["password"], request.cookies.get(COOKIE))
    if result == "limited":
        return JSONResponse({"error": "rate_limited"}, status_code=429, headers={"Retry-After": "60"})
    if result != "ok":
        return JSONResponse({"error": "invalid_credentials"}, status_code=401)
    response = JSONResponse(state(True, session=session))
    # Plain HTTP is restricted to loopback/SSH. Do not use a public proxy.
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict", path="/")
    return response


@app.post("/api/auth/logout")
def logout(request: Request):
    if not AUTH_ENABLED:
        return JSONResponse({"error": "auth_disabled"}, status_code=404)
    verifier = load_verifier(AUTH_FILE)
    if verifier is None:
        return JSONResponse({"error": "auth_not_configured"}, status_code=503)
    if not SESSIONS.logout(verifier, request.cookies.get(COOKIE), request.headers.get("x-csrf-token")):
        return JSONResponse({"error": "invalid_session_or_csrf"}, status_code=403)
    response = JSONResponse(state(True))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
    return response


@app.post("/api/admin/restart")
@app.post("/api/admin/recovery")
async def admin_restart(request: Request):
    if not AUTH_ENABLED or not ADMIN_ENABLED:
        return JSONResponse({"result": "disabled"}, status_code=404)
    verifier = load_verifier(AUTH_FILE)
    session = SESSIONS.get(verifier, request.cookies.get(COOKIE)) if verifier else None
    csrf = request.headers.get("x-csrf-token", "")
    if session is None or not csrf.isascii() or not hmac.compare_digest(session.csrf, csrf):
        return JSONResponse({"result": "denied"}, status_code=403)
    try:
        body = await bounded_json(request)
        if request.url.path == "/api/admin/recovery":
            valid = valid_recovery(body)
        else:
            valid = valid_restart(body) and RESTART_SERVICES[body["service"]] in monitoring.SERVICES
        if not valid:
            raise ValueError("Invalid restart")
    except (ValueError, TypeError):
        return JSONResponse({"result": "invalid"}, status_code=400)
    result = await run_in_threadpool(request_restart, ADMIN_SOCKET, body)
    statuses = {"ok": 200, "accepted": 202, "disabled": 404, "invalid": 400, "denied": 403,
                "limited": 429, "busy": 409, "unavailable": 503, "failed": 502, "unknown": 504}
    return JSONResponse({"result": result}, status_code=statuses.get(result, 502))


@app.get("/api/admin/recovery")
def recovery_status(request: Request):
    if not AUTH_ENABLED or not ADMIN_ENABLED:
        return JSONResponse({"error": "disabled"}, status_code=404)
    denied = authorize(request)
    if denied is not None:
        return denied
    try:
        path = monitoring.STATE.parent / "recovery.json"
        if path.is_symlink():
            raise ValueError("Unsafe state")
        with path.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Invalid state")
        return JSONResponse(json.loads(data))
    except (OSError, ValueError):
        return JSONResponse({"job": None, "snapshots": [], "settings": {}}, status_code=503)


def main():
    uvicorn.run(app, host="0.0.0.0", port=8780, proxy_headers=False, access_log=False,
                server_header=False, limit_concurrency=32, timeout_keep_alive=5)


if __name__ == "__main__":
    main()

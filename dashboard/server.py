"""Loopback service launcher and sanitized read-only host snapshot."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
STATE = Path("/state/snapshot.json")
MAX_BYTES = 128 * 1024
VPN = os.getenv("VPN_ENABLED") == "true"
SERVICES = {
    "Jellyfin": ("jellyfin", 8096, "/health"),
    "Seerr": ("seerr", 5055, "/api/v1/settings/public"),
    "Radarr": ("radarr", 7878, "/ping"),
    "Sonarr": ("sonarr", 8989, "/ping"),
    "Prowlarr": ("prowlarr", 9696, "/ping"),
    "Deluge": ("gluetun" if VPN else "deluge", 8112, "/"),
}
for flag, name, host, port, path in (
    ("BAZARR_ENABLED", "Bazarr", "bazarr", 6767, "/"),
    ("QBITTORRENT_ENABLED", "qBittorrent", "gluetun" if VPN else "qbittorrent", 8080, "/"),
    ("SUGGESTARR_ENABLED", "SuggestArr", "suggestarr", 5000, "/api/health/live"),
    ("MAINTAINERR_ENABLED", "Maintainerr", "maintainerr", 6246, "/api/health/ready"),
    ("RECYCLARR_ENABLED", "Recyclarr", "recyclarr", 7983, "/livez"),
):
    if os.getenv(flag) == "true":
        SERVICES[name] = (host, port, path)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(item):
    name, (host, port, path) = item
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(f"http://{host}:{port}{path}", timeout=2) as response:
            available = 200 <= response.status < 400
    except urllib.error.HTTPError as error:
        available = 300 <= error.code < 400 or error.code in (401, 403)
        error.close()
    except (OSError, ValueError):
        available = False
    return {"name": name, "port": None if name == "Recyclarr" else port, "available": available}


def local_authority(host):
    # Exact loopback authorities only; DNS rebinding and external proxies are not supported.
    return host in ("localhost", "127.0.0.1", "[::1]", "localhost:8780",
                    "127.0.0.1:8780", "[::1]:8780")


def allowed_request(host, origin, fetch_site):
    if not local_authority(host) or fetch_site in ("cross-site", "same-site"):
        return False
    if origin is None:
        return True
    try:
        parsed = urlsplit(origin)
        return (parsed.scheme == "http" and parsed.netloc == host and not parsed.path
                and not parsed.query and not parsed.fragment)
    except ValueError:
        return False


def read_snapshot(path=STATE, now=None):
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Snapshot too large")
        snapshot = json.loads(data)
        if not isinstance(snapshot, dict) or snapshot.get("schema") != 1:
            raise ValueError("Invalid snapshot schema")
        timestamp = snapshot["generated_at"]
        if type(timestamp) is not int:
            raise ValueError("Invalid timestamp")
        age = (time.time() if now is None else now) - timestamp
        if age < -60:
            raise ValueError("Future snapshot")
        return {"available": True, "stale": age > 600, "snapshot": snapshot}
    except (OSError, ValueError, KeyError, TypeError):
        return {"available": False, "stale": True, "snapshot": None}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def reply(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not allowed_request(self.headers.get("Host"), self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site")):
            self.reply(b"Forbidden", "text/plain", 403)
            return
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.css": ("app.css", "text/css; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8")}
        if self.path in assets:
            name, mime = assets[self.path]
            self.reply((BASE / name).read_bytes(), mime)
        elif self.path == "/healthz":
            self.reply(b"OK", "text/plain")
        elif self.path == "/api/status":
            with ThreadPoolExecutor(max_workers=8) as pool:
                result = list(pool.map(probe, SERVICES.items()))
            self.reply(json.dumps(result).encode(), "application/json")
        elif self.path == "/api/overview":
            result = read_snapshot()
            self.reply(json.dumps(result).encode(), "application/json", 200 if result["available"] else 503)
        else:
            self.reply(b"Not found", "text/plain", 404)

    def do_POST(self):
        self.reply(b"Read-only dashboard", "text/plain", 405)

    do_PUT = do_PATCH = do_DELETE = do_POST


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8780), Handler).serve_forever()

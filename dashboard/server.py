"""Local-only service launcher and HTTP readiness monitor (no Docker socket)."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

BASE = Path(__file__).resolve().parent
VPN = os.getenv("VPN_ENABLED") == "true"
SERVICES = {
    "Jellyfin": ("jellyfin", 8096, "/health"),
    "Seerr": ("seerr", 5055, "/api/v1/settings/public"),
    "Radarr": ("radarr", 7878, "/ping"),
    "Sonarr": ("sonarr", 8989, "/ping"),
    "Prowlarr": ("prowlarr", 9696, "/ping"),
    "Deluge": ("gluetun" if VPN else "deluge", 8112, "/"),
}
if os.getenv("BAZARR_ENABLED") == "true":
    SERVICES["Bazarr"] = ("bazarr", 6767, "/")
if os.getenv("QBITTORRENT_ENABLED") == "true":
    SERVICES["qBittorrent"] = ("gluetun" if VPN else "qbittorrent", 8080, "/")
if os.getenv("SUGGESTARR_ENABLED") == "true":
    SERVICES["SuggestArr"] = ("suggestarr", 5000, "/api/health/live")
if os.getenv("MAINTAINERR_ENABLED") == "true":
    SERVICES["Maintainerr"] = ("maintainerr", 6246, "/api/health/ready")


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
    return {"name": name, "port": port, "available": available}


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
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.reply((BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/healthz":
            self.reply(b"OK", "text/plain")
        elif self.path == "/api/status":
            with ThreadPoolExecutor(max_workers=8) as pool:
                result = list(pool.map(probe, SERVICES.items()))
            self.reply(json.dumps(result).encode(), "application/json")
        else:
            self.reply(b"Not found", "text/plain", 404)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8780), Handler).serve_forever()

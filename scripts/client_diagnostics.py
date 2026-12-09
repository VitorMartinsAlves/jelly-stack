"""Read-only download client counters; never expose torrent titles or hashes."""
import http.cookiejar
import ipaddress
import json
import urllib.parse
import urllib.request

PORTS = {"deluge": 8112, "qbittorrent": 8080}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def base_url(services, name):
    mode = services[name].get("network_mode", "")
    owner = "gluetun" if mode in ("service:gluetun", "container:jelly-gluetun") else name
    for port in services[owner].get("ports", []):
        if str(port.get("target")) != str(PORTS[name]) or not str(port.get("published")).isdigit():
            continue
        host = port.get("host_ip") or "127.0.0.1"
        host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
        if not ipaddress.ip_address(host).is_loopback:
            raise ValueError("Diagnostics require a loopback binding")
        return f"http://{('[' + host + ']') if ':' in host else host}:{int(port['published'])}"
    raise ValueError("Missing client binding")


def summarize(rows):
    counts = dict(total=0, downloading=0, stalled=0, paused=0, errors=0, seeding=0)
    for row in rows:
        counts["total"] += 1
        state = str(row.get("state", "")).lower()
        if state in ("error", "missingfiles"):
            counts["errors"] += 1
        elif state.startswith(("paused", "stopped")):
            counts["paused"] += 1
        elif state in ("stalleddl", "stalled"):
            counts["stalled"] += 1
        elif state in ("downloading", "forceddl", "metadl"):
            counts["downloading"] += 1
        elif state in ("seeding", "uploading", "forcedup", "stalledup"):
            counts["seeding"] += 1
    return counts


def inspect(name, base, password):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def req(path, data=None, content_type="application/json"):
        request = urllib.request.Request(base + path, data=data, headers={
            "Referer": base + "/", "Origin": base, "Content-Type": content_type})
        with opener.open(request, timeout=5) as response:
            raw = response.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("Response too large")
        return raw
    if name == "qbittorrent":
        form = urllib.parse.urlencode({"username": "admin", "password": password}).encode()
        if req("/api/v2/auth/login", form, "application/x-www-form-urlencoded").strip() != b"Ok.":
            raise ValueError("Authentication failed")
        try:
            return summarize(json.loads(req("/api/v2/torrents/info")))
        finally:
            try:
                req("/api/v2/auth/logout", b"", "application/x-www-form-urlencoded")
            except OSError:
                pass
    def rpc(method, params):
        data = json.loads(req("/json", json.dumps({"method": method, "params": params, "id": 1}).encode()))
        if data.get("error") is not None:
            raise ValueError("RPC failed")
        return data["result"]
    if rpc("auth.login", [password]) is not True:
        raise ValueError("Authentication failed")
    try:
        return summarize(rpc("web.update_ui", [["state"], {}])["torrents"].values())
    finally:
        try:
            rpc("auth.logout", [])
        except (OSError, ValueError, KeyError):
            pass


def collect(services, values, query=inspect):
    reports, issues = {}, {}
    for name in PORTS:
        if name not in services:
            continue
        try:
            password = values.get(name.upper() + "_ADMIN_PASSWORD") or values.get("STACK_ADMIN_PASSWORD")
            if not password:
                raise ValueError("Missing password")
            row = query(name, base_url(services, name), password)
            reports[name] = row
            if row["errors"] or row["stalled"]:
                issues["queue/" + name + "/client"] = "client reports errors or stalls"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            reports[name] = {"unavailable": True}
            issues["queue/" + name + "/client"] = "client API unavailable"
    return reports, issues

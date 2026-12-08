#!/usr/bin/env python3
"""Read-only operations report and deployment port preflight (no secret output)."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import stat
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ARR = {"radarr": (7878, "v3"), "sonarr": (8989, "v3"), "prowlarr": (9696, "v1")}


def command(*args):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise OSError("Command failed")
    return result.stdout


def model():
    return json.loads(command("bash", "scripts/compose.sh", "config", "--format", "json"))


def bindings(services):
    result = []
    for name, service in services.items():
        for p in service.get("ports", []):
            port = p.get("published")
            if not str(port).isdigit() or int(port) == 0:
                continue
            result.append((name, str(p.get("host_ip") or "0.0.0.0"), int(port),
                           p.get("protocol", "tcp")))
    return result


def overlap(a, b):
    a, b = ipaddress.ip_address(a), ipaddress.ip_address(b)
    if a.version != b.version:
        # An unspecified IPv6 listener may also reserve IPv4.
        return (a.version == 6 and a.is_unspecified) or (b.version == 6 and b.is_unspecified)
    return a == b or a.is_unspecified or b.is_unspecified


def port_overlap(a, b):
    return a[2:] == b[2:] and overlap(a[1], b[1])


def active_bindings():
    ids = command("docker", "ps", "-q").split()
    if not ids:
        return []
    result = []
    for row in json.loads(command("docker", "inspect", *ids)):
        labels = row.get("Config", {}).get("Labels") or {}
        service = labels.get("com.docker.compose.service", "")
        own = (labels.get("com.docker.compose.project") == "jelly-stack" and
               row.get("Name") == "/jelly-" + service)
        for key, ports in (row.get("NetworkSettings", {}).get("Ports") or {}).items():
            protocol = key.rsplit("/", 1)[-1]
            for port in ports or []:
                result.append((service if own else "external-container", port["HostIp"],
                               int(port["HostPort"]), protocol))
    return result


def socket_available(binding):
    _, addr, port, protocol = binding
    family = socket.AF_INET6 if ipaddress.ip_address(addr).version == 6 else socket.AF_INET
    kind = socket.SOCK_DGRAM if protocol == "udp" else socket.SOCK_STREAM
    try:
        with socket.socket(family, kind) as sock:
            if protocol == "tcp":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((addr, port))
        return True
    except OSError:
        return False


def port_issues(planned, active, probe=socket_available):
    issues = {}
    for i, item in enumerate(planned):
        name, address, port, protocol = item
        key = f"port/{name}/{address}/{port}/{protocol}"
        if any(port_overlap(item, other) for other in planned[:i]):
            issues[key] = "duplicate published port in stack"
            continue
        matches = [other for other in active if port_overlap(item, other)]
        if any(other[0] == "external-container" for other in matches):
            issues[key] = "port published by another container"
            continue
        # Existing stack-owned containers will be reconciled by Compose.
        # Don't reject an already running stack or a VPN topology switch.
        if matches:
            continue
        if not probe(item):
            issues[key] = "host bind unavailable (occupied or invalid address)"
    return issues


def storage_report(services):
    groups = {}
    for service in services.values():
        for volume in service.get("volumes", []):
            target = volume.get("target", "")
            if volume.get("type") != "bind" or not target.startswith("/data"):
                continue
            source = Path(volume["source"])
            label = str(source)
            if label in groups:
                continue
            existing = source
            while not existing.exists() and existing != existing.parent:
                existing = existing.parent
            try:
                usage = shutil.disk_usage(existing)
                groups[label] = {"device": existing.stat().st_dev,
                                 "exists": source.exists(), "total": usage.total,
                                 "free": usage.free,
                                 "used_percent": round(100 * usage.used / usage.total, 1)}
            except OSError:
                groups[label] = {"unavailable": True}
    return groups


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def arr_request(service, route, services, method='GET', data=None):
    path = ROOT / "config" / service / "config.xml"
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Unsafe key path")
    key = ET.parse(path).findtext("ApiKey", "").strip()
    if not key:
        raise ValueError("Missing key")
    port, version = ARR[service]
    entry = next(p for p in bindings(services) if p[0] == service and p[2] == port)
    address = entry[1]
    if address == "0.0.0.0":
        address = "127.0.0.1"
    if address == "::":
        address = "::1"
    if ":" in address:
        address = "[" + address + "]"
    headers = {"X-Api-Key": key, "Accept": "application/json"}
    payload = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(data).encode()
    request = urllib.request.Request(f"http://{address}:{port}/api/{version}/{route}",
                                     data=payload, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=12) as response:
        raw = response.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("Oversize response")
        return json.loads(raw) if raw else None


def arr_get(service, route, services):
    return arr_request(service, route, services)


def observe_queue(rows, service, previous, now, stall_seconds=1800, max_gap=900):
    """Track only hashed identifiers and byte counts, never names or URLs."""
    current = {}
    stalled = 0
    for row in rows:
        if str(row.get("status", "")).lower() not in ("downloading", "stalled"):
            continue
        identifier = row.get("downloadId") or row.get("id")
        left = row.get("sizeleft")
        if identifier is None or not isinstance(left, (int, float)) or left <= 0:
            continue
        key = hashlib.sha256(f"{service}:{identifier}".encode()).hexdigest()
        old = previous.get(key, {})
        since = now
        if (isinstance(old, dict) and old.get("left") == left
                and isinstance(old.get("last"), (int, float))
                and isinstance(old.get("since"), (int, float))
                and 0 <= now - old["last"] <= max_gap
                and old["since"] <= old["last"]):
            since = old["since"]
        current[key] = {"left": left, "since": since, "last": now}
        if now - since >= stall_seconds:
            stalled += 1
    return current, stalled


def queue_summary(rows):
    counts = {"total": len(rows), "warning_or_error": 0, "reported_stalled": 0,
              "waiting_or_paused": 0, "missing_eta": 0, "import_blocked": 0}
    for row in rows:
        status = str(row.get("status", "")).lower()
        tracked = str(row.get("trackedDownloadStatus", "")).lower()
        state = str(row.get("trackedDownloadState", "")).lower()
        if status in ("warning", "failed", "error") or tracked in ("warning", "error"):
            counts["warning_or_error"] += 1
        if status == "stalled":
            counts["reported_stalled"] += 1
        if status in ("paused", "queued"):
            counts["waiting_or_paused"] += 1
        if (status == "downloading" and row.get("estimatedCompletionTime") is None
                and row.get("timeleft") in (None, "", "00:00:00")
                and isinstance(row.get("sizeleft"), (int, float)) and row["sizeleft"] > 0):
            counts["missing_eta"] += 1
        if state in ("importblocked", "importpending", "importfailed"):
            counts["import_blocked"] += 1
    return counts


def api_report(services, get=arr_get, previous=None, observations=None, now=None):
    report, issues = {}, {}
    for service in ARR:
        if service not in services:
            continue
        try:
            health = get(service, "health", services)
            report[service] = {"health_messages": len(health)}
            if health:
                issues["api/" + service + "/health"] = "application health warnings present"
            if service == "prowlarr":
                indexers = get(service, "indexer", services)
                enabled = [i for i in indexers if i.get("enable")]
                report[service]["indexers"] = len(indexers)
                report[service]["enabled_indexers"] = len(enabled)
                if not enabled:
                    issues["indexers"] = "no enabled indexers; configure authorized sources in Prowlarr"
                continue
            indexers = get(service, "indexer", services)
            report[service]["indexers"] = len(indexers)
            if not any(i.get("enableRss") or i.get("enableAutomaticSearch") or i.get("enableInteractiveSearch") for i in indexers):
                issues["api/" + service + "/indexers"] = "no active indexer integration"
            clients = get(service, "downloadclient", services)
            report[service]["enabled_clients"] = sum(bool(i.get("enable")) for i in clients)
            if not report[service]["enabled_clients"]:
                issues["api/" + service + "/clients"] = "no enabled download client"
            page = get(service, "queue?page=1&pageSize=250", services)
            rows = page.get("records", [])
            counts = queue_summary(rows)
            if observations is not None:
                samples, stalled = observe_queue(rows, service, (previous or {}).get(service, {}),
                                                  now if now is not None else time.time())
                observations[service] = samples
                counts["no_progress_30m"] = stalled
            counts["total"] = page.get("totalRecords", counts["total"])
            counts["sampled"] = min(counts["total"], 250)
            report[service]["queue"] = counts
            for field in ("warning_or_error", "reported_stalled", "no_progress_30m", "import_blocked"):
                if counts.get(field):
                    issues["queue/" + service + "/" + field] = "items require review"
        except (OSError, ValueError, KeyError, TypeError, StopIteration, ET.ParseError):
            report.setdefault(service, {})["unavailable"] = True
            issues["api/" + service] = "API unavailable or invalid response"
    return report, issues


def diagnose(services, minimum_free_gib=10, max_used=90, previous=None, observations=None, now=None):
    storage = storage_report(services)
    issues = {}
    for index, (path, row) in enumerate(sorted(storage.items())):
        if row.get("unavailable") or not row.get("exists"):
            issues[f"storage/{index}"] = "media path unavailable"
        elif row["free"] < minimum_free_gib * 1024**3 or row["used_percent"] >= max_used:
            issues[f"storage/{index}"] = "low free space"
    apps, api_issues = api_report(services, previous=previous, observations=observations, now=now)
    issues.update(api_issues)
    return {"storage": storage, "applications": apps, "issues": issues}


def tracked_diagnostics(services, root=ROOT, now=None):
    # Called only under the existing health-monitor flock. Do not persist raw media data.
    directory = root / "backups"
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe diagnostics state directory")
    path = directory / ".queue-observations.json"
    previous = {}
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe diagnostics state file")
        previous = json.loads(path.read_text())
        if not isinstance(previous, dict) or not all(isinstance(v, dict) for v in previous.values()):
            raise ValueError("Invalid diagnostics state")
    observations = {}
    report = diagnose(services, previous=previous, observations=observations, now=now)
    fd, name = tempfile.mkstemp(prefix=".queue-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(observations, stream)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("ports", "report"))
    parser.add_argument("--min-free-gib", type=int, default=10)
    parser.add_argument("--max-used-percent", type=int, default=90)
    args = parser.parse_args()
    if args.min_free_gib < 0 or not 1 <= args.max_used_percent <= 100:
        parser.error("Invalid storage thresholds")
    try:
        services = model()["services"]
        if args.action == "ports":
            issues = port_issues(bindings(services), active_bindings())
            for key, message in sorted(issues.items()):
                print(f"{key}: {message}")
            return int(bool(issues))
        report = diagnose(services, args.min_free_gib, args.max_used_percent)
        print(json.dumps(report, indent=2))
        return int(bool(report["issues"]))
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        print("Operations check unavailable; verify Docker, configuration and permissions.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

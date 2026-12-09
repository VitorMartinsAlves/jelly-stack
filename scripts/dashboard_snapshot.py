"""Publish a bounded, sanitized operational snapshot for the unprivileged dashboard."""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile
import time

import operations

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "dashboard-state"
MAX_BYTES = 128 * 1024
APP_NAMES = ("radarr", "sonarr", "prowlarr")
QUEUE_FIELDS = ("total", "sampled", "warning_or_error", "reported_stalled",
                "waiting_or_paused", "missing_eta", "import_blocked", "no_progress_30m")


def directory(root=ROOT):
    path = root / DIRECTORY
    try:
        path.mkdir(mode=0o755)
    except FileExistsError:
        pass
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError("Unsafe dashboard state directory")
    path.chmod(0o755)
    return path


def cpu_counters():
    fields = [int(v) for v in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    if len(fields) < 5:
        raise ValueError("Invalid CPU counters")
    return sum(fields), fields[3] + fields[4]


def cpu_percent(before, after):
    total, idle = after[0] - before[0], after[1] - before[1]
    if total <= 0 or not 0 <= idle <= total:
        return None
    return round(100 * (total - idle) / total, 1)


def host_metrics():
    result = {"cpu_percent": None, "logical_cpus": os.cpu_count(),
              "memory_total": None, "memory_available": None, "load_1m": None}
    try:
        before = cpu_counters()
        time.sleep(0.2)
        result["cpu_percent"] = cpu_percent(before, cpu_counters())
        result["load_1m"] = round(os.getloadavg()[0], 2)
    except (OSError, ValueError, IndexError):
        pass
    try:
        memory = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                memory[key] = int(value.split()[0]) * 1024
        total, available = memory["MemTotal"], memory["MemAvailable"]
        if 0 <= available <= total and total > 0:
            result.update(memory_total=total, memory_available=available)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    return result


def nonnegative(value):
    return value if type(value) is int and value >= 0 else None


def filesystem_rows(storage):
    grouped = {}
    missing = 0
    for row in storage.values():
        if row.get("unavailable") or not row.get("exists") or type(row.get("device")) is not int:
            missing += 1
            continue
        total, free = nonnegative(row.get("total")), nonnegative(row.get("free"))
        if total is None or free is None or total <= 0 or free > total:
            missing += 1
            continue
        device = row["device"]
        if device not in grouped:
            grouped[device] = {"total": total, "free": free, "mounts": 0}
        grouped[device]["mounts"] += 1
        # Multiple mounts of the same device may have different quota views;
        # use the most conservative reported availability, never sum capacity.
        grouped[device]["free"] = min(grouped[device]["free"], free)
        grouped[device]["total"] = max(grouped[device]["total"], total)
    rows = []
    for i, row in enumerate(grouped.values(), 1):
        rows.append({"id": i, **row, "used_percent": round(100 * (row["total"] - row["free"]) / row["total"], 1)})
    return {"filesystems": rows, "unavailable_mounts": missing,
            "same_device_candidate": bool(rows) and len(rows) == 1 and missing == 0}


def sanitize(report, host, now=None):
    apps = {}
    for service in APP_NAMES:
        source = report.get("applications", {}).get(service)
        if not isinstance(source, dict):
            continue
        item = {key: nonnegative(source[key]) for key in
                ("health_messages", "indexers", "enabled_indexers", "enabled_clients") if key in source}
        item["unavailable"] = source.get("unavailable") is True
        if isinstance(source.get("queue"), dict):
            item["queue"] = {key: nonnegative(source["queue"][key]) for key in QUEUE_FIELDS
                             if key in source["queue"]}
        apps[service] = item
    # Only fixed categories and counts, never report values or keys from upstream APIs.
    alerts = {key: 0 for key in ("storage", "indexers", "downloads", "applications")}
    for key in report.get("issues", {}):
        if key.startswith("storage/"):
            alerts["storage"] += 1
        elif key == "indexers" or key.endswith("/indexers"):
            alerts["indexers"] += 1
        elif key.startswith("queue/") or key.endswith("/clients"):
            alerts["downloads"] += 1
        else:
            alerts["applications"] += 1
    from log_summary import SERVICES
    def counters(section, names, keys):
        return {name: {**{key: nonnegative(row[key]) for key in keys if key in row},
                       "unavailable": row.get("unavailable") is True}
                for name, row in report.get(section, {}).items() if name in names and isinstance(row, dict)}
    clients = counters("clients", ("deluge", "qbittorrent"),
                       ("total", "downloading", "stalled", "paused", "errors", "seeding"))
    logs = counters("logs", SERVICES, ("sampled_lines", "errors", "warnings"))
    return {"clients": clients, "logs": logs, "schema": 1, "generated_at": int(time.time() if now is None else now),
            "host": {key: host.get(key) for key in ("cpu_percent", "logical_cpus", "memory_total",
                     "memory_available", "load_1m")},
            "storage": filesystem_rows(report.get("storage", {})),
            "applications": apps, "alerts": alerts}


def publish(report, root=ROOT, host=None, now=None):
    path = directory(root)
    snapshot = sanitize(report, host_metrics() if host is None else host, now)
    data = json.dumps(snapshot, allow_nan=False, separators=(",", ":")).encode()
    if len(data) > MAX_BYTES:
        raise ValueError("Dashboard snapshot too large")
    fd, name = tempfile.mkstemp(prefix=".snapshot-", dir=path)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(data)
        os.replace(name, path / "snapshot.json")
    finally:
        Path(name).unlink(missing_ok=True)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "collect"))
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    try:
        directory()
        if args.action == "collect":
            services = operations.model()["services"]
            if "dashboard" in services:
                publish(operations.diagnose(services))
    except (OSError, ValueError, KeyError, TypeError, operations.subprocess.TimeoutExpired):
        raise SystemExit("Dashboard snapshot unavailable; check local configuration.") from None


if __name__ == "__main__":
    main()

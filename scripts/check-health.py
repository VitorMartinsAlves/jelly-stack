#!/usr/bin/env python3
"""Read-only health check with optional ntfy alerts on state transitions."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=25)


def service_status(result):
    if result.returncode:
        return "missing or unavailable"
    parts = result.stdout.strip().split()
    if len(parts) != 2:
        return "unknown"
    state, health = parts
    if state != "running":
        return state if state in ("created", "exited", "dead", "restarting", "paused", "removing") else "unknown"
    if health in ("healthy", "none"):
        return None
    return health if health in ("starting", "unhealthy") else "unknown"


def failures():
    try:
        model = run("bash", "scripts/compose.sh", "config", "--services")
        if model.returncode:
            return {"stack": "configuration unavailable"}
        services = sorted(set(model.stdout.split()) - {"bootstrap", "deluge-init"})
        if not services or any(not re.fullmatch(r"[a-z][a-z0-9-]*", name) for name in services):
            return {"stack": "invalid service list"}
        failed = {}
        for name in services:
            result = run("docker", "inspect", "--type", "container", "--format",
                         "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
                         f"jelly-{name}")
            issue = service_status(result)
            if issue:
                failed[name] = issue
        return failed
    except (OSError, subprocess.TimeoutExpired):
        return {"stack": "health check unavailable"}


def notification_message(previous, current):
    if previous == current or (previous is None and not current):
        return None
    if not current:
        return "Jelly Stack: all monitored services recovered."
    return "Jelly Stack: " + "; ".join(f"{name}: {status}" for name, status in sorted(current.items()))


def read_notification_settings():
    values = {}
    for line in (ROOT / ".env").read_text().splitlines():
        key, separator, value = line.partition("=")
        if separator and key in ("NTFY_URL", "NTFY_TOKEN"):
            if key in values:
                raise ValueError("Duplicate ntfy setting.")
            values[key] = value
    return values.get("NTFY_URL", ""), values.get("NTFY_TOKEN", "")


def validate_topic(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or not parsed.path.strip("/")
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or any(c.isspace() for c in url)):
        raise ValueError("NTFY_URL must be an HTTPS topic URL without embedded credentials.")
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def notify(url, token, message):
    headers = {"Content-Type": "text/plain; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(validate_topic(url), data=message.encode(), headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise OSError("Notification delivery failed.")


def save_state(path, current):
    fd, temporary = tempfile.mkstemp(prefix=".health-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(current, stream)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def previous_state(path):
    try:
        value = json.loads(path.read_text())
        if isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
            return value
    except (OSError, ValueError):
        pass
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notify", action="store_true", help="Publish state changes to the configured ntfy topic")
    parser.add_argument("--diagnostics", action="store_true", help="Include storage, indexer and download queue warnings")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    os.umask(0o077)
    with open("/run/lock/jelly-stack.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Skipping health check: another Jelly Stack operation is running.")
            return 0
        current = failures()
        if args.diagnostics:
            try:
                import operations
                services = operations.model()["services"]
                report = operations.tracked_diagnostics(services)
                current.update(report["issues"])
                import client_diagnostics, log_summary
                values = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
                              if "=" in line and not line.lstrip().startswith("#"))
                report["clients"], client_issues = client_diagnostics.collect(services, values)
                current.update(client_issues)
                report["issues"].update(client_issues)
                if "dashboard" in services:
                    report["logs"] = log_summary.collect(services)
                if "dashboard" in services:
                    import dashboard_snapshot
                    dashboard_snapshot.publish(report)
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                current["diagnostics"] = "operational report unavailable"
        if current:
            for name, status in sorted(current.items()):
                print(f"{name}: {status}")
        else:
            print("All monitored services are running and healthy (where healthchecks exist).")
        if args.notify:
            try:
                url, token = read_notification_settings()
                validate_topic(url)
                backups = ROOT / "backups"
                info = backups.lstat()
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
                    raise ValueError("Backups directory must be root-owned and private.")
                state = backups / ".health-state.json"
                message = notification_message(previous_state(state), current)
                if message:
                    notify(url, token, message)
                    print("Health change notification sent.")
                save_state(state, current)
            except (OSError, ValueError, urllib.error.URLError):
                # Never print the URL, token, HTTP response or raw exception.
                print("Notification failed: check the private ntfy configuration and connectivity.")
                return 2
        return int(bool(current))


if __name__ == "__main__":
    raise SystemExit(main())

"""Bounded recovery operations. Child scripts own the stack-wide operation lock."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
import snapshot_guard

ACTIONS = ("backup", "update", "restore")
SAFE_FLAGS = ("VPN_ENABLED", "STORAGE_MODE", "DOWNLOAD_CLIENT", "MEDIA_LANGUAGE",
              "DEFAULT_QUALITY_PROFILE", "JELLYFIN_GPU", "BAZARR_ENABLED",
              "QBITTORRENT_ENABLED", "RECYCLARR_ENABLED", "SUGGESTARR_ENABLED",
              "MAINTAINERR_ENABLED", "DASHBOARD_ENABLED")


def inventory(root):
    result = []
    try:
        directory = snapshot_guard.private_directory(root / "backups")
        for path in sorted(directory.iterdir(), reverse=True):
            if not snapshot_guard.STAMP.fullmatch(path.name):
                continue
            try:
                snapshot_guard.private_directory(path)
                manifest = snapshot_guard.regular_file(path / "SHA256SUMS")
                archive = snapshot_guard.regular_file(path / "config.tar.gz")
                if manifest.stat().st_size <= 1024:
                    result.append({"name": path.name, "bytes": archive.stat().st_size})
            except (OSError, ValueError):
                continue
            if len(result) >= 50:
                break
    except (OSError, ValueError):
        pass
    return result


def settings(root):
    values = {}
    for line in (root / ".env").read_text().splitlines():
        key, sep, val = line.partition("=")
        if sep and key in SAFE_FLAGS and len(val) <= 40 and all(c.isalnum() or c in "-_" for c in val):
            values[key] = val
    return values


def publish(root, job=None):
    path = root / "dashboard-state" / "recovery.json"
    payload = {"job": job, "snapshots": inventory(root), "settings": settings(root)}
    fd, name = tempfile.mkstemp(prefix=".recovery-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            os.fchmod(stream.fileno(), 0o644)
            json.dump(payload, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def args_for(root, action, target):
    if action == "backup" and target == "":
        return ["bash", "scripts/backup.sh"]
    if action == "update" and target == "":
        return ["bash", "update.sh"]
    if action == "restore" and snapshot_guard.STAMP.fullmatch(target):
        # Verify again in restore.sh under its own operation lock.
        snapshot_guard.verify_snapshot(root / "backups" / target, root / "backups")
        return ["bash", "restore.sh", "backups/" + target]
    raise ValueError("Invalid recovery target")


def execute(root, job, env, audit):
    result = "unknown"
    try:
        args = args_for(root, job["action"], job["target"])
        # No timeout kill: interrupting backup/update/restore can prevent recovery.
        # The agent waits even if the dashboard itself stops or restarts.
        child = subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result = "ok" if child.returncode == 0 else "failed"
    except (OSError, ValueError):
        result = "failed"
    try:
        audit(result)
    except (OSError, ValueError):
        result = "unknown"
    publish(root, {**job, "result": result, "finished": int(time.time())})


def recover_interrupted(root):
    path = root / "dashboard-state" / "recovery.json"
    job = None
    try:
        previous = json.loads(path.read_text()).get("job")
        if isinstance(previous, dict) and previous.get("result") in ("running", "accepted"):
            job = {**previous, "result": "unknown", "finished": int(time.time())}
        elif isinstance(previous, dict):
            job = previous
    except (OSError, ValueError, TypeError):
        pass
    publish(root, job)

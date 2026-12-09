#!/usr/bin/env python3
"""Explicitly started host agent for a narrow, audited restart allowlist (Linux)."""
from collections import deque
from contextlib import contextmanager
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import stat
import struct
import subprocess
import sys
import time

from dashboard_snapshot import directory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
from admin_protocol import encode, receive, valid_restart, valid_recovery
import admin_recovery
from authentication import load_verifier

PEER_UID = 65534
LOCK = Path("/run/lock/jelly-stack.lock")
FLAGS = ("DASHBOARD_ENABLED", "DASHBOARD_AUTH_ENABLED", "DASHBOARD_ADMIN_ENABLED")
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
       "HOME": "/root", "DOCKER_HOST": "unix:///var/run/docker.sock", "LANG": "C.UTF-8"}


def enabled(root):
    values = {}
    for line in (root / ".env").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key in FLAGS:
            if key in values:
                return False
            values[key] = value
    return all(values.get(key) == "true" for key in FLAGS)


@contextmanager
def exclusive(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("Unsafe lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def audit(path, service, result, operation, action="restart"):
    fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077 or info.st_size > 8 * 1024 * 1024:
            raise ValueError("Unsafe or full audit log")
        data = encode({"time": int(time.time()), "operation": operation, "action": action,
                       "service": service, "result": result})
        if os.write(fd, data) != len(data):
            raise OSError("Audit write incomplete")
        os.fsync(fd)
    finally:
        os.close(fd)


def command(root, args, timeout):
    return subprocess.run(args, cwd=root, env=ENV, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, timeout=timeout, check=True).stdout


def restart(root, service):
    # The service string is already allowlisted, but revalidate here as defense in depth.
    from admin_protocol import RESTART_SERVICES
    if service not in RESTART_SERVICES:
        return "invalid"
    services = command(root, ["bash", "scripts/compose.sh", "config", "--services"], 10).splitlines()
    if service not in services:
        return "unavailable"
    raw = command(root, ["docker", "inspect", "--type", "container", "jelly-" + service], 10)
    records = json.loads(raw)
    if not isinstance(records, list) or len(records) != 1:
        return "unavailable"
    container = records[0]
    labels = container.get("Config", {}).get("Labels") or {}
    if (container.get("Name") != "/jelly-" + service
            or labels.get("com.docker.compose.project") != "jelly-stack"
            or labels.get("com.docker.compose.service") != service
            or container.get("State", {}).get("Running") is not True):
        return "unavailable"
    # Restart the validated existing container ID only: never create, remove or pull.
    identifier = container.get("Id", "")
    if len(identifier) != 64 or any(c not in "0123456789abcdef" for c in identifier):
        return "unavailable"
    command(root, ["docker", "restart", "--time", "15", identifier], 40)
    return "ok"


class Agent:
    def __init__(self, root=ROOT, clock=time.monotonic):
        self.root = root
        self.state = root / "dashboard-state"
        self.clock = clock
        self.attempts = deque()
        self.last_restart = None
        self.pending = None

    def handle(self, value):
        if not (valid_restart(value) or valid_recovery(value)):
            return "invalid"
        try:
            if not enabled(self.root):
                return "disabled"
            verifier = load_verifier(self.state / "auth-verifier.json")
            if verifier is None:
                return "denied"
            now = self.clock()
            while self.attempts and now - self.attempts[0] >= 60:
                self.attempts.popleft()
            if len(self.attempts) >= 5:
                return "limited"
            self.attempts.append(now)
            if not verifier.verify(value["password"]):
                return "denied"
            if self.last_restart is not None and now - self.last_restart < 30:
                return "limited"
            service = value["service"]
            if valid_recovery(value):
                return self.queue_recovery(value)
            with exclusive(LOCK):
                # Check opt-in again while holding the same lock as deploy/update/restore.
                if not enabled(self.root):
                    return "disabled"
                operation = os.urandom(16).hex()
                log = self.state / "admin-audit.jsonl"
                audit(log, service, "started", operation)
                self.last_restart = self.clock()
                try:
                    result = restart(self.root, service)
                except subprocess.TimeoutExpired:
                    result = "unknown"
                except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError):
                    result = "failed"
                try:
                    audit(log, service, result, operation)
                except (OSError, ValueError):
                    return "unknown"
                return result
        except BlockingIOError:
            return "busy"
        except (OSError, ValueError, TypeError):
            return "unavailable"


    def queue_recovery(self, value):
        # Release the shared lock before the child takes its own lock. A racing
        # operation is rejected by the child, never bypassed.
        with exclusive(LOCK):
            if not enabled(self.root):
                return "disabled"
            admin_recovery.args_for(self.root, value["action"], value["service"])
            operation = os.urandom(16).hex()
            job = {"operation": operation, "action": value["action"], "target": value["service"],
                   "result": "accepted", "started": int(time.time())}
            audit(self.state / "admin-audit.jsonl", value["service"], "started", operation, value["action"])
            admin_recovery.publish(self.root, job)
            self.pending = job
            self.last_restart = self.clock()
        return "accepted"

    def run_pending(self):
        if self.pending is None:
            return
        job, self.pending = self.pending, None
        if not enabled(self.root):
            admin_recovery.publish(self.root, {**job, "result": "disabled"})
            return
        admin_recovery.publish(self.root, {**job, "result": "running"})
        admin_recovery.execute(self.root, job, ENV,
            lambda result: audit(self.state / "admin-audit.jsonl", job["target"], result,
                                 job["operation"], job["action"]))


def serve(root=ROOT):
    state = directory(root)
    if not enabled(root) or load_verifier(state / "auth-verifier.json") is None:
        raise ValueError("Admin access is not enabled or password is missing")
    path = state / "admin.sock"
    with exclusive(state / ".agent.lock"):
        if path.exists() or path.is_symlink():
            info = path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != 0:
                raise ValueError("Unsafe socket path")
            path.unlink()
        agent = Agent(root)
        admin_recovery.recover_interrupted(root)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            try:
                os.chown(path, 0, PEER_UID)
                path.chmod(0o660)
                listener.listen(4)
                print("Control Center restart agent ready.", flush=True)
                while True:
                    client, _ = listener.accept()
                    with client:
                        try:
                            raw = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
                            _, uid, _ = struct.unpack("3i", raw)
                            if uid != PEER_UID:
                                continue
                            value = receive(client)
                            result = agent.handle(value)
                            client.settimeout(3)
                            client.sendall(encode({"result": result}))
                        except (OSError, ValueError, TypeError):
                            pass
                    agent.run_pending()
            finally:
                path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve",))
    parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo from a trusted checkout.")
    os.umask(0o077)
    # SIGTERM and Ctrl+C clean up the socket.
    def terminate(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        serve()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError):
        raise SystemExit("Agent unavailable: check local flags, password, socket and lock.") from None


if __name__ == "__main__":
    main()

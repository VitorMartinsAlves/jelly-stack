#!/usr/bin/env python3
"""Install hash-locked runtime wheels in the same pinned Alpine image as the panel."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "dashboard"
IMAGE = "python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"


def build(base=BASE):
    lock = base / "requirements.lock"
    if not stat.S_ISREG(lock.lstat().st_mode) or base.is_symlink():
        raise ValueError("Unsafe dependency lock")
    stamp = hashlib.sha256(IMAGE.encode() + platform.machine().encode() + lock.read_bytes()).hexdigest()
    target = base / ".backend-libs"
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError("Unsafe backend dependency directory")
    marker = target / ".build-id"
    if (marker.is_file() and not marker.is_symlink() and marker.read_text().strip() == stamp
            and (target / "fastapi/__init__.py").is_file() and (target / "uvicorn/__init__.py").is_file()):
        return False
    stage = Path(tempfile.mkdtemp(prefix=".backend-", dir=base))
    previous = None
    try:
        os.chown(stage, 65534, 65534)
        subprocess.run([
            "docker", "run", "--rm", "--pull", "missing", "--user", "65534:65534",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=512m,mode=1777",
            "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "--mount", f"type=bind,src={lock},dst=/requirements.lock,readonly",
            "--mount", f"type=bind,src={stage},dst=/output",
            IMAGE, "sh", "-ec",
            "python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: "
            "--require-hashes --no-compile --target /output -r /requirements.lock; "
            "PYTHONPATH=/output python -c 'import fastapi, uvicorn; print(fastapi.__version__, uvicorn.__version__)'"
        ], check=True, timeout=600)
        for path in [stage, *stage.rglob("*")]:
            info = path.lstat()
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError("Unsafe dependency output")
            os.chown(path, 0, 0)
            path.chmod(0o755 if path.is_dir() else 0o644)
        (stage / ".build-id").write_text(stamp + "\n")
        (stage / ".build-id").chmod(0o644)
        if target.exists():
            previous = Path(tempfile.mkdtemp(prefix=".backend-", dir=base))
            previous.rmdir()
            os.replace(target, previous)
        try:
            os.replace(stage, target)
        except OSError:
            if previous:
                os.replace(previous, target)
                previous = None
            raise
        if previous:
            shutil.rmtree(previous)
        return True
    finally:
        if stage.exists():
            shutil.rmtree(stage)


if __name__ == "__main__":
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    try:
        changed = build()
        print("Dashboard backend dependencies installed." if changed else "Dashboard backend dependencies already current.")
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Dashboard backend build failed; check Docker and PyPI connectivity.") from None

#!/usr/bin/env python3
"""Build the optional Vue dashboard in an isolated, disposable Node container."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "dashboard/frontend"
NODE_IMAGE = "node:24.22.1-bookworm-slim@sha256:be8204d4bd327363357f532187b752ff62759c31bedf98e9e18fc08c9cbd605c"
ASSET = re.compile(r"[A-Za-z0-9_-]+\.(?:js|css)")
INPUTS = ("package.json", "package-lock.json", "index.html", "tsconfig.json", "vite.config.ts")


def regular(path):
    return stat.S_ISREG(path.lstat().st_mode)


def fingerprint(source=FRONTEND):
    digest = hashlib.sha256(NODE_IMAGE.encode())
    if source.is_symlink() or (source / "src").is_symlink():
        raise ValueError("Unsafe frontend source")
    files = [source / name for name in INPUTS]
    files.extend(sorted((source / "src").rglob("*")))
    for path in files:
        if path.is_symlink():
            raise ValueError("Frontend input must not be a symlink")
        if path.is_dir():
            continue
        if not regular(path):
            raise ValueError("Invalid frontend input")
        digest.update(str(path.relative_to(source)).encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def valid_dist(path):
    try:
        if path.is_symlink() or not path.is_dir() or not regular(path / "index.html"):
            return False
        assets = path / "assets"
        if assets.is_symlink() or not assets.is_dir():
            return False
        names = list(assets.iterdir())
        return (bool(names) and all(regular(p) and ASSET.fullmatch(p.name) for p in names)
                and any(p.suffix == ".js" for p in names) and any(p.suffix == ".css" for p in names)
                and all(p.name in ("index.html", "assets", ".build-id") for p in path.iterdir()))
    except OSError:
        return False


def build(source=FRONTEND):
    stamp = fingerprint(source)
    target = source / "dist"
    marker = target / ".build-id"
    if target.is_symlink():
        raise ValueError("Unsafe dashboard output")
    if valid_dist(target) and marker.is_file() and not marker.is_symlink() and marker.read_text().strip() == stamp:
        return False
    if target.exists() and not target.is_dir():
        raise ValueError("Invalid dashboard output")
    stage = Path(tempfile.mkdtemp(prefix=".dist-", dir=source))
    previous = None
    try:
        # The builder can write only its temporary filesystem and output mount.
        os.chown(stage, 65534, 65534)
        subprocess.run([
            "docker", "run", "--rm", "--pull", "missing", "--user", "65534:65534",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=1g,mode=1777",
            "-e", "HOME=/tmp", "-e", "npm_config_cache=/tmp/npm-cache",
            "--mount", f"type=bind,src={source},dst=/source,readonly",
            "--mount", f"type=bind,src={stage},dst=/output",
            NODE_IMAGE, "sh", "-ec",
            "mkdir /tmp/frontend; cd /tmp/frontend; "
            "cp /source/package.json /source/package-lock.json /source/index.html "
            "/source/tsconfig.json /source/vite.config.ts .; cp -R /source/src .; "
            "npm ci --ignore-scripts --no-audit --no-fund; npm run build; cp -R dist/. /output/"
        ], check=True, timeout=900)
        if not valid_dist(stage):
            raise ValueError("Invalid compiled dashboard")
        # Return ownership to the host administrator; the runtime container only reads.
        for path in [stage, *stage.rglob("*")]:
            if path.is_symlink():
                raise ValueError("Unsafe generated asset")
            os.chown(path, os.geteuid(), os.getegid())
            path.chmod(0o755 if path.is_dir() else 0o644)
        with (stage / ".build-id").open("x") as stream:
            stream.write(stamp + "\n")
        (stage / ".build-id").chmod(0o644)
        if target.exists():
            previous = Path(tempfile.mkdtemp(prefix=".dist-", dir=source))
            previous.rmdir()
            os.replace(target, previous)
        try:
            os.replace(stage, target)
        except OSError:
            if previous is not None:
                os.replace(previous, target)
                previous = None
            raise
        if previous is not None:
            shutil.rmtree(previous)
        return True
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def main():
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    try:
        changed = build()
        print("Dashboard built." if changed else "Dashboard build already current.")
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Dashboard build failed; check Docker, npm connectivity and available memory.") from None


if __name__ == "__main__":
    main()

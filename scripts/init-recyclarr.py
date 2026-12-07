#!/usr/bin/env python3
"""Initialize Recyclarr without taking ownership of existing Arr profiles."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def safe_path(path):
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("Refusing symlinked Recyclarr configuration paths")


def create_private(path, content, uid, gid):
    safe_path(path)
    if path.exists():
        if not path.is_file():
            raise ValueError("Expected a regular Recyclarr configuration file")
        return False
    fd, name = tempfile.mkstemp(prefix=".jelly-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            os.fchown(stream.fileno(), uid, gid)
            stream.write(content)
        try:
            os.link(name, path)
        except FileExistsError:
            safe_path(path)
            return False
    finally:
        Path(name).unlink(missing_ok=True)
    return True


def prepare(root, uid, gid):
    directory = root / "config/recyclarr"
    safe_path(directory)
    directory.mkdir(mode=0o700, exist_ok=True)
    os.chown(directory, uid, gid)
    directory.chmod(0o700)
    key = directory / "server-api-key"
    create_private(key, secrets.token_hex(32) + "\n", uid, gid)
    if not re.fullmatch(r"[A-Za-z0-9_+/=-]{32,}", key.read_text().strip()):
        raise ValueError("Invalid existing Recyclarr server key")
    key.chmod(0o600)
    os.chown(key, uid, gid)
    create_private(directory / "settings.yml",
                   "server:\n  schedule:\n    cron: '0 4 * * *'\n", uid, gid)


def configure(root, uid, gid):
    directory = root / "config/recyclarr"
    safe_path(directory)
    config = directory / "recyclarr.yml"
    safe_path(config)
    extra = directory / "configs"
    safe_path(extra)
    if config.exists() or (extra.exists() and any(
            p.suffix.lower() in (".yml", ".yaml") for p in extra.iterdir())):
        return False
    result = {}
    for service, port, kind in (("radarr", 7878, "movie"), ("sonarr", 8989, "series")):
        source = root / "config" / service / "config.xml"
        safe_path(source)
        key = ET.parse(source).findtext("ApiKey", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9]{16,128}", key):
            raise ValueError("Missing or invalid Arr API key for " + service)
        result[service] = {"jelly-stack-" + service: {
            "base_url": f"http://{service}:{port}",
            "api_key": key,
            "quality_definition": {"type": kind},
        }}
    # JSON is a YAML subset; it avoids extra Python dependencies and escaping bugs.
    # No custom formats, profile replacement, naming, or deletion is requested.
    return create_private(config, json.dumps(result, indent=2) + "\n", uid, gid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "configure"))
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    os.umask(0o077)
    values = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
                  if line and not line.lstrip().startswith("#") and "=" in line)
    if values.get("RECYCLARR_ENABLED") != "true":
        return
    uid, gid = int(values.get("PUID") or 1000), int(values.get("PGID") or 1000)
    try:
        (prepare if args.action == "prepare" else configure)(ROOT, uid, gid)
    except (OSError, ValueError, ET.ParseError):
        raise SystemExit("Recyclarr initialization failed; check private config paths and Arr API keys.") from None


if __name__ == "__main__":
    main()

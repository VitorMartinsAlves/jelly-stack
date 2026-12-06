#!/usr/bin/env python3
"""Seed fresh optional service configs without replacing existing settings."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bootstrap"))
from stack_addons import bazarr_key


def qbit_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100000, dklen=64)
    return base64.b64encode(salt).decode() + ":" + base64.b64encode(digest).decode()


def create(path, content, uid, gid):
    if path.exists() or path.is_symlink():
        return False
    if any(parent.is_symlink() for parent in path.parents):
        raise ValueError("Refusing symlinked add-on configuration directory")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(path.parent, uid, gid)
    with path.open("x", encoding="utf-8") as stream:
        os.fchmod(stream.fileno(), 0o600)
        os.fchown(stream.fileno(), uid, gid)
        stream.write(content)
    return True


def seed(root, values):
    uid, gid = int(values.get("PUID") or 1000), int(values.get("PGID") or 1000)
    shared = values["STACK_ADMIN_PASSWORD"]
    if values.get("QBITTORRENT_AUTO_CONFIGURE") == "true":
        password = values.get("QBITTORRENT_ADMIN_PASSWORD") or shared
        path = root / "config/qbittorrent/qBittorrent/qBittorrent.conf"
        if not path.exists():
            if (path.parent / "BT_backup").exists():
                raise ValueError("Existing qBittorrent state found; configure its credentials manually.")
            content = ("[LegalNotice]\nAccepted=true\n\n[Preferences]\n"
                       "WebUI\\Username=admin\n"
                       'WebUI\\Password_PBKDF2="@ByteArray(' + qbit_hash(password) + ')"\n'
                       "WebUI\\LocalHostAuth=true\nWebUI\\AuthSubnetWhitelistEnabled=false\n"
                       "WebUI\\Address=*\nWebUI\\ServerDomains=*\nConnection\\UPnP=false\n")
            create(path, content, uid, gid)
    if values.get("BAZARR_AUTO_CONFIGURE") == "true":
        password = values.get("BAZARR_ADMIN_PASSWORD") or shared
        path = root / "config/bazarr/config/config.yaml"
        if not path.exists():
            if path.with_suffix(".ini").exists():
                raise ValueError("Existing Bazarr INI configuration found; migrate it before automatic setup.")
            # Bazarr uses MD5 for its own password field. Use a strong random password.
            settings = {"auth": {"type": "form", "username": values.get("STACK_ADMIN_USERNAME") or "admin",
                                 "password": hashlib.md5(password.encode()).hexdigest(),
                                 "apikey": values.get("BAZARR_API_KEY") or bazarr_key(password)}}
            create(path, json.dumps(settings) + "\n", uid, gid)


if __name__ == "__main__":
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    os.umask(0o077)
    values = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
                  if line and not line.lstrip().startswith("#") and "=" in line)
    seed(ROOT, values)

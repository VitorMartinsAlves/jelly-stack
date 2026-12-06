#!/usr/bin/env python3
"""Seed Deluge WebUI and daemon defaults without replacing existing user config."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import stat
import tempfile
from pathlib import Path


def atomic_write(path: Path, payload: str, mode: int, uid: int, gid: int) -> None:
    """Write via a private, unique file; never follow predictable .tmp symlinks."""
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchown(handle.fileno(), uid, gid)
            os.fchmod(handle.fileno(), mode)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_deluge_config(path: Path, values: dict) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"file": 1, "format": 1}) + "\n"
    payload += json.dumps(values, sort_keys=True) + "\n"
    uid = int(os.environ.get("PUID", "1000"))
    gid = int(os.environ.get("PGID", "1000"))
    atomic_write(path, payload, 0o600, uid, gid)
    return True


def read_deluge_config(path: Path, label: str) -> tuple[dict, dict]:
    """Read Deluge's two-document JSON format, including pretty-printed files."""
    try:
        content = path.read_text(encoding="utf-8")
        decoder = json.JSONDecoder()
        first_document = content.lstrip()
        header, header_end = decoder.raw_decode(first_document)
        remainder = first_document[header_end:].lstrip()
        settings, settings_end = decoder.raw_decode(remainder)

        if (
            not isinstance(header, dict)
            or not isinstance(header.get("file"), int)
            or isinstance(header.get("file"), bool)
            or header["file"] < 1
            or not isinstance(header.get("format"), int)
            or isinstance(header.get("format"), bool)
            or header["format"] < 1
        ):
            raise ValueError("invalid Deluge configuration version header")
        if not isinstance(settings, dict):
            raise ValueError("configuration body is not an object")
        if remainder[settings_end:].strip():
            raise ValueError("unexpected content after Deluge configuration body")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"{label} existe, mas não pode ser validado: {error}") from None

    return header, settings


def migrate_legacy_core_config(path: Path) -> bool:
    """Migrate only the exact paths written by the previous Jelly Stack default."""
    header, settings = read_deluge_config(path, "Deluge core.conf")

    # The file version belongs to the Deluge component and may advance
    # independently of the JSON serializer format. Keep newer file
    # versions intact; only skip migration when the serializer is unknown.
    if header["format"] != 1:
        print(
            "AVISO: core.conf usa um formato Deluge não reconhecido; "
            "configuração preservada sem migração.",
            file=__import__("sys").stderr,
        )
        return False

    legacy_defaults = {
        "download_location": "/data/downloads/complete",
        "move_completed": False,
        "move_completed_path": "/data/downloads/complete",
    }
    if any(settings.get(key) != value for key, value in legacy_defaults.items()):
        return False

    settings.update(
        {
            "download_location": "/data/downloads/incomplete",
            "move_completed": True,
            "move_completed_path": "/data/downloads/complete",
        }
    )

    metadata = path.stat()
    payload = json.dumps(header, sort_keys=True) + "\n" + json.dumps(settings, sort_keys=True) + "\n"
    atomic_write(path, payload, stat.S_IMODE(metadata.st_mode), metadata.st_uid, metadata.st_gid)
    return True


def main() -> None:
    password = os.environ["STACK_ADMIN_PASSWORD"]
    config_dir = Path(os.environ.get("DELUGE_CONFIG_DIR", "/config"))

    salt = hashlib.sha1(secrets.token_bytes(32)).hexdigest()
    password_hash = hashlib.sha1((salt + password).encode("utf-8")).hexdigest()

    web_created = write_deluge_config(
        config_dir / "web.conf",
        {
            "enabled": True,
            "port": 8112,
            "interface": "0.0.0.0",
            "https": False,
            "pwd_salt": salt,
            "pwd_sha1": password_hash,
            "session_timeout": 3600,
            "sessions": {},
            "base": "",
            "theme": "gray",
            "show_session_speed": False,
            "sidebar": True,
            "sidebar_multiple_filters": True,
        },
    )
    core_path = config_dir / "core.conf"
    core_created = write_deluge_config(
        core_path,
        {
            "download_location": "/data/downloads/incomplete",
            "enabled_plugins": ["Label"],
            "move_completed": True,
            "move_completed_path": "/data/downloads/complete",
            "autoadd_enable": False,
            "max_active_downloading": 5,
            "max_active_seeding": 5,
            "max_active_limit": 10,
            "listen_ports": [6881, 6881],
        },
    )
    core_migrated = False if core_created else migrate_legacy_core_config(core_path)

    # Deluge Web authenticates with a password only; its built-in account is admin.
    # Existing configuration is never overwritten here. The bootstrap can migrate
    # only the documented untouched default password after the WebUI starts.
    if not web_created:
        _, existing = read_deluge_config(config_dir / "web.conf", "Deluge web.conf")
        if not isinstance(existing.get("pwd_salt"), str) or not existing["pwd_salt"]:
            raise SystemExit("Deluge web.conf existe, mas não contém um pwd_salt válido.")
        if not isinstance(existing.get("pwd_sha1"), str) or not existing["pwd_sha1"]:
            raise SystemExit("Deluge web.conf existe, mas não contém um pwd_sha1 válido.")
    print(
        f"Deluge defaults: web.conf={'created' if web_created else 'preserved'}, "
        f"core.conf={'created' if core_created else 'migrated' if core_migrated else 'preserved'}",
        file=__import__("sys").stderr,
    )


if __name__ == "__main__":
    main()

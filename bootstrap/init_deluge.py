#!/usr/bin/env python3
"""Seed Deluge WebUI and daemon defaults without replacing existing user config."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from pathlib import Path


def write_deluge_config(path: Path, values: dict) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps({"file": 1, "format": 1}) + "\n"
    payload += json.dumps(values, sort_keys=True) + "\n"
    temporary.write_text(payload, encoding="utf-8")
    os.chmod(temporary, 0o600)
    uid = int(os.environ.get("PUID", "1000"))
    gid = int(os.environ.get("PGID", "1000"))
    os.chown(temporary, uid, gid)
    temporary.replace(path)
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
    core_created = write_deluge_config(
        config_dir / "core.conf",
        {
            "download_location": "/data/downloads/complete",
            "move_completed": False,
            "move_completed_path": "/data/downloads/complete",
            "autoadd_enable": False,
            "max_active_downloading": 5,
            "max_active_seeding": 5,
            "max_active_limit": 10,
            "listen_ports": [6881, 6881],
        },
    )

    # Deluge Web authenticates with a password only; its built-in account is admin.
    # Never overwrite a pre-existing web.conf: it may contain a user's real password.
    if not web_created:
        import json

        lines = (config_dir / "web.conf").read_text(encoding="utf-8").splitlines()
        if len(lines) < 2:
            raise SystemExit("Deluge web.conf existe, mas não pode ser validado.")
        existing = json.loads(lines[1])
        existing_salt = existing.get("pwd_salt", "")
        existing_hash = existing.get("pwd_sha1", "")
        expected = hashlib.sha1((existing_salt + password).encode("utf-8")).hexdigest()
        if not existing_salt or not secrets.compare_digest(existing_hash, expected):
            raise SystemExit(
                "Deluge já possui senha configurada diferente da senha definida no ambiente. "
                "Preservando a configuração existente; ajuste a senha do Deluge ou use um volume novo."
            )

    print(
        f"Deluge defaults: web.conf={'created' if web_created else 'preserved'}, "
        f"core.conf={'created' if core_created else 'preserved'}",
        file=__import__("sys").stderr,
    )


if __name__ == "__main__":
    main()

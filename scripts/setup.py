#!/usr/bin/env python3
"""Interactive, non-destructive first-install environment setup."""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def prompt(label, default):
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def prepare(root):
    target = root / ".env"
    if target.exists() or target.is_symlink():
        raise FileExistsError("Existing .env was not changed.")
    uid = os.environ.get("SUDO_UID", str(os.getuid()))
    gid = os.environ.get("SUDO_GID", str(os.getgid()))
    print("Jelly Stack — first-install configuration")
    language = prompt("Language (en or pt-BR)", "en")
    if language not in ("en", "pt-BR"):
        raise ValueError("Choose en or pt-BR.")
    english = language == "en"
    client = prompt("Download client (deluge or qbittorrent)", "deluge")
    if client not in ("deluge", "qbittorrent"):
        raise ValueError("Choose deluge or qbittorrent.")
    subtitles = prompt("Enable automatic Bazarr subtitle setup (yes/no)", "no")
    if subtitles not in ("yes", "no"):
        raise ValueError("Choose yes or no.")
    updates = {
        "DOWNLOAD_CLIENT": client,
        "QBITTORRENT_ENABLED": "true" if client == "qbittorrent" else "false",
        "QBITTORRENT_AUTO_CONFIGURE": "true" if client == "qbittorrent" else "false",
        "BAZARR_ENABLED": "true" if subtitles == "yes" else "false",
        "BAZARR_AUTO_CONFIGURE": "true" if subtitles == "yes" else "false",
        "PUID": prompt("Media owner UID", uid if uid != "0" else "1000"),
        "PGID": prompt("Media owner GID", gid if gid != "0" else "1000"),
        "TZ": prompt("Time zone", "Etc/UTC" if english else "America/Sao_Paulo"),
        "DATA_ROOT": prompt("Dedicated media directory", "./data"),
        "WEB_BIND_IP": prompt("Web bind IPv4 address (loopback recommended)", "127.0.0.1"),
        "STACK_ADMIN_PASSWORD": secrets.token_hex(32),
        "MEDIA_LANGUAGE": "default" if english else "pt-BR",
        "JELLYFIN_UI_CULTURE": "en-US" if english else "pt-BR",
        "JELLYFIN_METADATA_COUNTRY": "US" if english else "BR",
        "JELLYFIN_METADATA_LANGUAGE": "en" if english else "pt-BR",
    }
    if any("\n" in v or "\r" in v for v in updates.values()):
        raise ValueError("Multiline environment values are not supported.")
    lines = []
    for line in (root / ".env.example").read_text().splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={updates[key]}" if key in updates else line)
    fd, name = tempfile.mkstemp(prefix=".setup-", dir=root)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write("\n".join(lines) + "\n")
        # Validation is performed with the proposed .env in its actual directory.
        subprocess.run(
            ["bash", str(root / "scripts/validate-env.sh"), str(temporary)],
            check=True,
        )
        # Atomic creation without overwriting an existing configuration.
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal, or copy .env.example manually.")
    missing = [name for name in ("docker", "bash", "flock", "realpath", "tar", "install", "chown")
               if not shutil.which(name)]
    if missing:
        raise SystemExit("Missing host tools: " + ", ".join(missing))
    subprocess.run(["docker", "compose", "version"], check=True)
    try:
        prepare(ROOT)
    except (FileExistsError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
    print("Configuration saved with mode 600. Run sudo bash ./deploy.sh to install.")
    print("VPN and GPU are optional; configure their settings in .env before deploying.")


if __name__ == "__main__":
    main()

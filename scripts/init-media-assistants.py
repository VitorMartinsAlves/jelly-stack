#!/usr/bin/env python3
"""Prepare private optional assistant storage and conservative fresh settings."""
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def seed(root, values):
    uid, gid = int(values.get("PUID") or 1000), int(values.get("PGID") or 1000)
    for service in ("suggestarr", "maintainerr"):
        if values.get(service.upper() + "_ENABLED") != "true":
            continue
        directory = root / "config" / service
        if any(p.is_symlink() for p in (directory, *directory.parents)):
            raise ValueError("Refusing symlinked assistant configuration directory")
        directory.mkdir(mode=0o700, exist_ok=True)
        if not directory.is_dir():
            raise ValueError("Expected a configuration directory")
        os.chown(directory, uid, gid)
        directory.chmod(0o700)
        if service != "suggestarr":
            continue
        path = directory / "config.yaml"
        if path.is_symlink():
            raise ValueError("Refusing symlinked SuggestArr settings")
        if path.exists() or any(directory.iterdir()):
            # A missing YAML file in an existing installation is not a fresh install.
            continue
        config = {
            "AUTH_MODE": "enabled",
            "ALLOW_REGISTRATION": False,
            "REQUIRE_REQUEST_APPROVAL": True,
            "PAUSE_JOBS_WITH_PENDING_APPROVALS": True,
            "REQUEST_BACKEND": "seer",
            "REQUEST_FIRST_SEASON_ONLY": True,
            "EXCLUDE_REQUESTED": True,
            "EXCLUDE_DOWNLOADED": True,
            "SEER_AUTO_DECLINE_DAYS": 0,
            "SEER_AUTO_DECLINE_DRY_RUN": True,
            "SEASON_FOLLOWUP_ENABLED": False,
            "SETUP_COMPLETED": False,
            "TMDB_LANGUAGE": "pt-BR" if values.get("MEDIA_LANGUAGE", "pt-BR") == "pt-BR" else "en",
        }
        fd, name = tempfile.mkstemp(prefix=".jelly-", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                os.fchown(stream.fileno(), uid, gid)
                # JSON is valid YAML; no additional host dependencies.
                json.dump(config, stream, indent=2)
                stream.write("\n")
            try:
                os.link(name, path)
            except FileExistsError:
                if path.is_symlink():
                    raise ValueError("Refusing symlinked SuggestArr settings")
        finally:
            Path(name).unlink(missing_ok=True)


def main():
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    os.umask(0o077)
    values = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
                  if line and not line.lstrip().startswith("#") and "=" in line)
    try:
        seed(ROOT, values)
    except (OSError, ValueError):
        raise SystemExit("Assistant initialization failed; check private configuration directories.") from None


if __name__ == "__main__":
    main()

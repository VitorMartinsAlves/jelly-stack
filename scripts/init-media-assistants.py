#!/usr/bin/env python3
"""Prepare private assistant storage and optionally seed fresh integrations."""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ("suggestarr", "maintainerr")


def safe_path(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Refusing symlinked assistant configuration path")


def defaults(values):
    return {
        "AUTH_MODE": "enabled", "ALLOW_REGISTRATION": False,
        "REQUIRE_REQUEST_APPROVAL": True, "PAUSE_JOBS_WITH_PENDING_APPROVALS": True,
        "REQUEST_BACKEND": "seer", "REQUEST_FIRST_SEASON_ONLY": True,
        "EXCLUDE_REQUESTED": True, "EXCLUDE_DOWNLOADED": True,
        "SEER_AUTO_DECLINE_DAYS": 0, "SEER_AUTO_DECLINE_DRY_RUN": True,
        "SEASON_FOLLOWUP_ENABLED": False, "SETUP_COMPLETED": False,
        "TMDB_LANGUAGE": "pt-BR" if values.get("MEDIA_LANGUAGE", "pt-BR") == "pt-BR" else "en",
    }


def private_json(path, data, uid, gid, replace=False):
    safe_path(path)
    fd, name = tempfile.mkstemp(prefix=".jelly-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            os.fchown(stream.fileno(), uid, gid)
            json.dump(data, stream, indent=2)
            stream.write("\n")
        if replace:
            os.replace(name, path)
        else:
            os.link(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def marker(root, service, complete=False):
    state = "complete" if complete else "pending"
    return root / "config" / (".jelly-" + service + "-" + state + ".json")


def wants_auto(values, service):
    return (values.get(service.upper() + "_ENABLED") == "true" and
            values.get(service.upper() + "_AUTO_CONFIGURE") == "true")


def pending(root, values):
    services = []
    for service in SERVICES:
        path = marker(root, service)
        safe_path(path)
        if not path.exists() or not wants_auto(values, service):
            continue
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe assistant setup marker")
        if json.loads(path.read_text()) != {"service": service, "version": 1}:
            raise ValueError("Invalid assistant setup marker")
        if service == "suggestarr":
            config = root / "config/suggestarr/config.yaml"
            safe_path(config)
            if json.loads(config.read_text()) != defaults(values):
                raise ValueError("SuggestArr settings changed; automatic setup will not overwrite them")
        services.append(service)
    return services


def seed(root, values):
    uid, gid = int(values.get("PUID") or 1000), int(values.get("PGID") or 1000)
    for service in SERVICES:
        if values.get(service.upper() + "_ENABLED") != "true":
            continue
        directory = root / "config" / service
        safe_path(directory)
        directory.mkdir(mode=0o700, exist_ok=True)
        if not directory.is_dir():
            raise ValueError("Expected a configuration directory")
        fresh = not any(directory.iterdir())
        os.chown(directory, uid, gid)
        directory.chmod(0o700)
        if service == "suggestarr":
            path = directory / "config.yaml"
            safe_path(path)
            if not fresh:
                continue
            private_json(path, defaults(values), uid, gid)
        done = marker(root, service, complete=True)
        safe_path(done)
        if fresh and wants_auto(values, service) and not marker(root, service).exists() and not done.exists():
            private_json(marker(root, service), {"service": service, "version": 1},
                         os.geteuid(), os.getegid())


def finish(root, values, output):
    services = pending(root, values)
    bundle = output / "connections.json"
    safe_path(bundle)
    result = json.loads(bundle.read_text())
    if sorted(result.get("completed", [])) != sorted(services):
        raise ValueError("Incomplete assistant setup result")
    if "suggestarr" in services:
        keys = result["suggestarr"]
        if not all(isinstance(keys.get(k), str) and keys[k] for k in ("jellyfin", "seerr")):
            raise ValueError("Missing assistant integration key")
        config = defaults(values)
        config.update(SELECTED_SERVICE="jellyfin", JELLYFIN_API_URL="http://jellyfin:8096",
                      JELLYFIN_TOKEN=keys["jellyfin"], SEER_API_URL="http://seerr:5055",
                      SEER_TOKEN=keys["seerr"])
        if values.get("SUGGESTARR_TMDB_API_KEY"):
            config["TMDB_API_KEY"] = values["SUGGESTARR_TMDB_API_KEY"]
        # The operator still creates an account, selects libraries and confirms setup.
        config["SETUP_COMPLETED"] = False
        path = root / "config/suggestarr/config.yaml"
        info = path.stat()
        private_json(path, config, info.st_uid, info.st_gid, replace=True)
    for service in services:
        done = marker(root, service, complete=True)
        safe_path(done)
        os.replace(marker(root, service), done)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("prepare", "pending", "finish"), default="prepare")
    parser.add_argument("output", nargs="?", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    os.umask(0o077)
    values = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
                  if line and not line.lstrip().startswith("#") and "=" in line)
    try:
        if args.action == "prepare":
            seed(ROOT, values)
        elif args.action == "pending":
            print(" ".join(pending(ROOT, values)))
        elif args.output:
            finish(ROOT, values, args.output)
        else:
            raise ValueError("Missing setup result")
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("Assistant initialization failed; inspect private configuration and setup markers.") from None


if __name__ == "__main__":
    main()

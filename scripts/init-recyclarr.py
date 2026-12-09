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
DEFAULT_SETTINGS = "server:\n  schedule:\n    cron: '0 4 * * *'\n"
GUIDE_FORMATS = {
    "radarr": ("e7718d7a3ce595f289bfee26adc178f5", "90a6f9a284dff5103f6346090e6280c8"),
    "sonarr": ("ec8fa7296b64e8cd390a1600981f3923", "9c11cd3f07101cdba90a2d81cf0e56b4"),
}
BR_LANGUAGE = {"radarr": 30, "sonarr": 33}
PROFILES = ("Jelly Stack Recyclarr PT-BR 1080p", "Jelly Stack Recyclarr PT-BR 2160p")


def ptbr_formats(service):
    return [{
        "trash_id": f"jelly-stack-{service}-{suffix}-v1",
        "name": name, "includeCustomFormatWhenRenaming": False,
        "specifications": [{"name": name, "implementation": "LanguageSpecification",
                            "negate": False, "required": True, "fields": {"value": lang, "exceptLanguage": False}}],
    } for suffix, name, lang in (
        ("pt-br", "Jelly Stack Recyclarr - Brazilian Portuguese", BR_LANGUAGE[service]),
        ("pt", "Jelly Stack Recyclarr - Portuguese fallback", 18),
    )]


def advanced_config(base):
    result = json.loads(json.dumps(base))
    for service in GUIDE_FORMATS:
        item = result[service]["jelly-stack-" + service]
        profiles = []
        for name, resolution in zip(PROFILES, ("1080p", "2160p")):
            group = "Jelly Stack " + resolution
            profile = {"name": name, "min_format_score": 1000,
                       "reset_unmatched_scores": {"enabled": False},
                       "upgrade": {"allowed": True, "until_quality": group, "until_score": 10000},
                       "qualities": [{"name": group, "qualities": [
                           "Bluray-" + resolution, "WEBDL-" + resolution, "WEBRip-" + resolution]}]}
            if service == "radarr":
                profile["language"] = "Any"
            profiles.append(profile)
        item["quality_profiles"] = profiles
        ids = [c["trash_id"] for c in ptbr_formats(service)] + list(GUIDE_FORMATS[service])
        item["custom_formats"] = [{"trash_ids": [identifier], "score": score,
                                   "assign_scores_to": [{"name": name} for name in PROFILES]}
                                  for identifier, score in zip(ids, (10000, 2000, 5, -1000))]
        item["delete_old_custom_formats"] = False
    return result


def advanced_settings():
    # Pause all scheduled syncs until the operator has reviewed the first preview.
    return json.dumps({"server": {"schedule": {"enabled": False, "cron": "0 4 * * *"}},
                       "resource_providers": [
                           {"name": "jelly-stack-" + s, "type": "custom-formats",
                            "path": "jelly-stack-formats/" + s, "service": s}
                           for s in GUIDE_FORMATS]}, indent=2) + "\n"


def replace_private(path, content, uid, gid):
    safe_path(path)
    fd, name = tempfile.mkstemp(prefix=".jelly-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            os.fchown(stream.fileno(), uid, gid)
            stream.write(content)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def verify_remote():
    # Do not allow Recyclarr's name-based adoption to overwrite existing formats.
    import operations
    services = operations.model()["services"]
    for service in GUIDE_FORMATS:
        profiles = operations.arr_get(service, "qualityprofile", services)
        formats = operations.arr_get(service, "customformat", services)
        names = {x.casefold() for x in PROFILES}
        cf_names = {c["name"].casefold() for c in ptbr_formats(service)} | {"repack/proper", "lq"}
        if any(str(p.get("name", "")).casefold() in names for p in profiles):
            raise ValueError("Existing managed profile name; refusing adoption")
        if any(str(c.get("name", "")).casefold() in cf_names for c in formats):
            raise ValueError("Existing custom format name; refusing adoption")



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
                   DEFAULT_SETTINGS, uid, gid)


def configure(root, uid, gid, ptbr=False, remote_check=None):
    directory = root / "config/recyclarr"
    safe_path(directory)
    config = directory / "recyclarr.yml"
    safe_path(config)
    extra = directory / "configs"
    safe_path(extra)
    split_config = extra.exists() and any(
        p.suffix.lower() in (".yml", ".yaml") for p in extra.iterdir())
    if not ptbr and (config.exists() or split_config):
        return False
    if ptbr and split_config:
        raise ValueError("Custom split configuration exists; automatic PT-BR setup refused")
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
    if not ptbr:
        # Default behavior remains size-only.
        return create_private(config, json.dumps(result, indent=2) + "\n", uid, gid)
    advanced = advanced_config(result)
    if config.exists():
        current = json.loads(config.read_text())
        if current == advanced:
            return False
        if current != result:
            raise ValueError("Existing Recyclarr config differs from stack defaults")
    settings = directory / "settings.yml"
    safe_path(settings)
    if settings.read_text() not in (DEFAULT_SETTINGS, advanced_settings()):
        raise ValueError("Existing Recyclarr settings differ from stack defaults")
    # All remote and existing-file conflicts are checked before changing settings.
    (remote_check or verify_remote)()
    for service in GUIDE_FORMATS:
        resource = directory / "jelly-stack-formats" / service
        safe_path(resource)
        resource.mkdir(mode=0o700, parents=True, exist_ok=True)
        for parent in (resource.parent, resource):
            os.chown(parent, uid, gid)
            parent.chmod(0o700)
        for cf in ptbr_formats(service):
            path = resource / (cf["trash_id"] + ".json")
            payload = json.dumps(cf, indent=2) + "\n"
            if not create_private(path, payload, uid, gid) and path.read_text() != payload:
                raise ValueError("Existing local format differs from managed definition")
    replace_private(settings, advanced_settings(), uid, gid)
    replace_private(config, json.dumps(advanced, indent=2) + "\n", uid, gid)
    return True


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
        if args.action == "prepare":
            prepare(ROOT, uid, gid)
        else:
            configure(ROOT, uid, gid, ptbr=values.get("RECYCLARR_PTBR_ENABLED") == "true")
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ET.ParseError):
        raise SystemExit("Recyclarr initialization failed; check private config paths and Arr API keys.") from None


if __name__ == "__main__":
    main()

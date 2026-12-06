"""Validate the shared data mount without weakening the split-mode tests."""
import json
import sys
from pathlib import Path

services = json.loads(Path(sys.argv[1]).read_text())["services"]
mode = sys.argv[2]
roots = []
for service in ("radarr", "sonarr"):
    mounts = services[service]["volumes"]
    data = [m for m in mounts if m["target"] == "/data"]
    assert len(data) == 1, f"{service}: missing single data mount"
    assert not any(m["target"].startswith("/data/") for m in mounts), service
    assert any(m["target"] == "/config" for m in mounts), service
    roots.append(Path(data[0]["source"]))
assert roots[0] == roots[1]
download = next(m for m in services["deluge"]["volumes"] if m["target"] == "/data/downloads")
assert Path(download["source"]) == roots[0] / "downloads"
for target, subdir in (("/media/movies", "movies"), ("/media/tv", "tv")):
    mount = next(m for m in services["jellyfin"]["volumes"] if m["target"] == target)
    assert mount["read_only"] and Path(mount["source"]) == roots[0] / "media" / subdir
assert ("gluetun" in services) == (mode == "vpn")
print("Shared storage topology validated:", mode)

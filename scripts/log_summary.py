"""Summarize recent logs without publishing any raw log content."""
import re
import subprocess

SERVICES = ("jellyfin", "seerr", "radarr", "sonarr", "prowlarr", "deluge", "qbittorrent",
            "bazarr", "recyclarr", "suggestarr", "maintainerr", "gluetun")


def classify(raw):
    lines = raw.splitlines()[-100:]
    result = dict(sampled_lines=len(lines), errors=0, warnings=0)
    for line in lines:
        if re.search(r"\b(error|fatal|critical|exception)\b", line, re.I):
            result["errors"] += 1
        elif re.search(r"\b(warn|warning)\b", line, re.I):
            result["warnings"] += 1
    return result


def collect(services):
    result = {}
    for name in SERVICES:
        if name not in services:
            continue
        try:
            p = subprocess.run(["docker", "logs", "--since", "10m", "--tail", "100", "jelly-" + name],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=5, text=True, errors="replace")
            result[name] = classify(p.stdout) if p.returncode == 0 else {"unavailable": True}
        except (OSError, subprocess.TimeoutExpired):
            result[name] = {"unavailable": True}
    return result

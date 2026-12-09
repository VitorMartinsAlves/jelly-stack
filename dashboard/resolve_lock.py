"""Resolve Python 3.12 runtime wheels and emit an auditable hash lock (maintainer CI only)."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

BASE = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "report.json"
        subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
                        "--only-binary=:all:", "--report", str(report), "-r", str(BASE / "requirements.in")],
                       check=True)
        rows = json.loads(report.read_text())["install"]
    lines = ["# Generated for Python 3.12 Linux (amd64/arm64, glibc/musl).",
             "# Update via resolve_lock.py in a clean Python 3.12 environment."]
    for row in sorted(rows, key=lambda item: item["metadata"]["name"].lower()):
        name, version = row["metadata"]["name"], row["metadata"]["version"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", version):
            raise ValueError("Invalid metadata")
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as response:
            info = json.load(response)
        hashes = set()
        for wheel in info["urls"]:
            filename = wheel["filename"]
            if not filename.endswith(".whl"):
                continue
            tag = filename[:-4].rsplit("-", 3)
            if len(tag) != 4:
                continue
            _, py, abi, platform = tag
            if platform == "any" or (
                (py == "cp312" or (abi == "abi3" and re.fullmatch(r"cp3(?:[0-9]|1[012])", py)))
                and ("manylinux" in platform or "musllinux" in platform)
                and ("x86_64" in platform or "aarch64" in platform)):
                h = wheel["digests"]["sha256"]
                if not re.fullmatch(r"[0-9a-f]{64}", h):
                    raise ValueError("Invalid wheel hash")
                hashes.add(h)
        if not hashes:
            raise ValueError(f"No compatible wheels for {name}")
        lines.append(f"{name}=={version} " + " ".join("--hash=sha256:" + h for h in sorted(hashes)))
    lock = "\n".join(lines) + "\n"
    (BASE / "requirements.lock").write_text(lock)
    for i in range(0, len(lock), 1500):
        print("JELLY-PYLOCK " + json.dumps(lock[i:i+1500]))


if __name__ == "__main__":
    main()

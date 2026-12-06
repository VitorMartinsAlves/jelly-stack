#!/usr/bin/env python3
"""Upload a verified, encrypted configuration snapshot to a configured Restic repository."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", nargs="?", help="Local complete snapshot; default is newest")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    if not os.getenv("RESTIC_REPOSITORY") or not os.getenv("RESTIC_PASSWORD_FILE"):
        raise SystemExit("Set RESTIC_REPOSITORY and RESTIC_PASSWORD_FILE in a private environment.")
    directory = ROOT / "backups"
    with open("/run/lock/jelly-stack.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        candidates = sorted(directory.glob("snapshot-*"), reverse=True)
        if args.snapshot:
            requested = Path(args.snapshot)
            if requested.is_symlink():
                raise SystemExit("Refusing a symlinked snapshot.")
            candidates = [requested.resolve()]
        for path in candidates:
            if (path.parent != directory or path.is_symlink()
                    or not re.fullmatch(r"snapshot-\d{8}T\d{6}Z-\d+", path.name)):
                continue
            if not all((path / name).is_file() and not (path / name).is_symlink()
                       for name in ("SHA256SUMS", "compose.json", "config.tar.gz")):
                continue
            if subprocess.run(["sha256sum", "--check", "--strict", "SHA256SUMS"], cwd=path,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                continue
            # Include just the verified files. Repository credentials stay out of arguments and logs.
            result = subprocess.run(["restic", "backup", "--tag", "jelly-stack", str(path / "config.tar.gz"), str(path / "compose.json"), str(path / "SHA256SUMS")], capture_output=True)
            if result.returncode:
                raise SystemExit("Restic backup failed. Check repository access and credentials privately.")
            print("Encrypted configuration snapshot uploaded:", path.name)
            return
    raise SystemExit("No verified configuration snapshot found.")


if __name__ == "__main__":
    main()

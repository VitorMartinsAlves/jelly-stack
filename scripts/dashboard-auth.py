#!/usr/bin/env python3
"""Set or rotate the local Control Center password interactively."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys
import tempfile
from dashboard_snapshot import directory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
from authentication import make_verifier


def set_password(password, root=ROOT):
    value = make_verifier(password)
    path = directory(root)
    dest = path / "auth-verifier.json"
    if dest.is_symlink():
        raise ValueError("Unsafe credential path")
    fd, name = tempfile.mkstemp(prefix=".auth-", dir=path)
    try:
        with os.fdopen(fd, "w") as stream:
            os.fchmod(stream.fileno(), 0o640)
            os.fchown(stream.fileno(), 0, 65534)
            json.dump(value, stream)
        os.replace(name, dest)
    finally:
        Path(name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("set-password",))
    parser.parse_args()
    if os.geteuid() != 0 or not sys.stdin.isatty():
        raise SystemExit("Run with sudo in an interactive terminal.")
    password = getpass.getpass("Control Center password (at least 12 characters): ")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    try:
        set_password(password)
    except (OSError, ValueError):
        raise SystemExit("Could not set password; check password length and private state directory.") from None
    print("Control Center password updated. Existing sessions are invalidated.")


if __name__ == "__main__":
    main()

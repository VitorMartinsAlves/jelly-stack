#!/usr/bin/env python3
"""Opt-in retention for stack-owned snapshots and rollback image tags."""
import argparse
import datetime as dt
import fcntl
from pathlib import Path
import re
import shutil
import subprocess
from snapshot_guard import private_directory, verify_snapshot

ROOT = Path(__file__).resolve().parents[1]
STAMP = re.compile(r"snapshot-(\d{8}T\d{6}Z)-([0-9]+)$")


def candidates(directory, keep, days, now):
    snapshots = []
    for path in directory.iterdir():
        match = STAMP.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_dir():
            continue
        try:
            created = dt.datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
            verify_snapshot(path, directory)
        except (ValueError, OSError):
            continue
        snapshots.append((created, path))
    snapshots.sort(reverse=True)
    return [path for created, path in snapshots[keep:]
            if now - created >= dt.timedelta(days=days)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=int, default=3, help="Always retain at least this many complete snapshots")
    parser.add_argument("--days", type=int, default=21, help="Minimum age for removal")
    parser.add_argument("--apply", action="store_true", help="Actually delete; default is preview only")
    args = parser.parse_args()
    if args.keep < 1 or args.days < 1:
        parser.error("--keep and --days must be positive")
    if __import__("os").geteuid() != 0:
        raise SystemExit("Run with sudo.")
    backups = private_directory(ROOT / "backups")
    with open("/run/lock/jelly-stack.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        paths = candidates(backups, args.keep, args.days, dt.datetime.now(dt.timezone.utc))
        tags = subprocess.check_output(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"], text=True).splitlines()
        for path in paths:
            stamp = path.name.removeprefix("snapshot-")
            matching = [tag for tag in tags if tag.startswith("jelly-stack-rollback/") and tag.endswith(":" + stamp)]
            print(("Remove" if args.apply else "Would remove") + ": " + str(path))
            for tag in matching:
                print("  " + tag)
            if args.apply:
                shutil.rmtree(path)
                # Never force-remove images; Docker rejects deletion of in-use tags.
                for tag in matching:
                    subprocess.run(["docker", "image", "rm", tag], check=False)
        if not paths:
            print("No eligible complete snapshots.")
        elif not args.apply:
            print("Dry run only; add --apply to delete the listed snapshots.")


if __name__ == "__main__":
    main()

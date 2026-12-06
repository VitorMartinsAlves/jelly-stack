#!/usr/bin/env python3
"""Fail-closed preflight for local snapshots and configuration archives."""
import argparse
import hashlib
import hmac
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {"config.tar.gz", "compose.json"}
STAMP = re.compile(r"snapshot-\d{8}T\d{6}Z-\d+")


def private_directory(path, create=False):
    path = Path(path)
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Backup directory must be a real, private directory owned by the operator.")
    return path


def regular_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Snapshot components must be regular files.")
    return path


def digest(path):
    with regular_file(path).open("rb") as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def verify_snapshot(path, directory):
    directory = private_directory(directory)
    path = Path(path)
    if path.parent.resolve() != directory.resolve() or not STAMP.fullmatch(path.name):
        raise ValueError("Snapshot must be a direct child of the backup directory.")
    private_directory(path)
    manifest = regular_file(path / "SHA256SUMS")
    if manifest.stat().st_size > 1024:
        raise ValueError("Invalid snapshot checksum manifest.")
    expected = {}
    for line in manifest.read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64}) [ *](config\.tar\.gz|compose\.json)", line)
        if not match or match[2] in expected:
            raise ValueError("Invalid or duplicate snapshot checksum entry.")
        expected[match[2]] = match[1]
    if set(expected) != REQUIRED:
        raise ValueError("Incomplete snapshot checksum manifest.")
    for name, checksum in expected.items():
        if not hmac.compare_digest(digest(path / name), checksum):
            raise ValueError("Snapshot checksum mismatch.")
    return path


def archive_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Unsafe path in configuration archive.")
    if path.parts[0] != "config" and path != PurePosixPath(".env"):
        raise ValueError("Unexpected entry in configuration archive.")
    return path


def verify_archive(path):
    """Reject traversal, special files and unsafe links before GNU tar extraction."""
    members = {}
    with tarfile.open(regular_file(Path(path)), "r:gz") as archive:
        for member in archive:
            name = archive_path(member.name)
            if name in members:
                raise ValueError("Duplicate archive entry.")
            if not (member.isdir() or member.isfile() or member.islnk() or member.issym()):
                raise ValueError("Unsupported special file in configuration archive.")
            if member.mode & (stat.S_ISUID | stat.S_ISGID) and not member.isdir():
                raise ValueError("Privileged file mode in configuration archive.")
            members[name] = member
        if not (PurePosixPath("config") in members and members[PurePosixPath("config")].isdir()
                and PurePosixPath(".env") in members and members[PurePosixPath(".env")].isfile()):
            raise ValueError("Archive must contain config directory and regular .env file.")
        for name, member in members.items():
            for ancestor in name.parents:
                if ancestor in members and not members[ancestor].isdir():
                    raise ValueError("Archive entry crosses a non-directory ancestor.")
            if member.islnk():
                target = archive_path(member.linkname)
                if target == PurePosixPath(".env") or target not in members or not members[target].isfile():
                    raise ValueError("Unsafe hardlink in configuration archive.")
            if member.issym():
                # Only relative links contained in config, with no parent traversal.
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts or not target.parts:
                    raise ValueError("Unsafe symlink in configuration archive.")
                resolved = name.parent / target
                if resolved.parts[0] != "config":
                    raise ValueError("Symlink outside configuration directory.")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("prepare")
    archive = sub.add_parser("archive")
    archive.add_argument("path", type=Path)
    snapshot = sub.add_parser("snapshot")
    snapshot.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            private_directory(ROOT / "backups", create=True)
        elif args.action == "archive":
            verify_archive(args.path)
        else:
            path = verify_snapshot(args.path, ROOT / "backups")
            verify_archive(path / "config.tar.gz")
    except (OSError, ValueError, tarfile.TarError, UnicodeError):
        # Never emit archive names, content, credentials or external paths.
        raise SystemExit("Snapshot safety preflight failed; no restore attempted.") from None


if __name__ == "__main__":
    main()

"""Regression tests for archive and checksum preflight."""
import hashlib
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from snapshot_guard import private_directory, verify_archive, verify_snapshot


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backups = private_directory(self.root / "backups", create=True)
        self.snapshot = self.backups / "snapshot-20261206T040000Z-123"
        self.snapshot.mkdir(mode=0o700)

    def write_archive(self, entries=()):
        path = self.snapshot / "config.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name, kind, target in [("config", tarfile.DIRTYPE, ""), (".env", tarfile.REGTYPE, ""), *entries]:
                member = tarfile.TarInfo(name)
                member.type = kind
                member.linkname = target
                member.mode = 0o700 if kind == tarfile.DIRTYPE else 0o600
                archive.addfile(member, io.BytesIO(b"") if kind == tarfile.REGTYPE else None)
        return path

    def manifest(self):
        (self.snapshot / "compose.json").write_text("{}")
        (self.snapshot / "SHA256SUMS").write_text("".join(
            hashlib.sha256((self.snapshot / name).read_bytes()).hexdigest() + "  " + name + "\n"
            for name in ("config.tar.gz", "compose.json")))

    def test_valid_archive_and_manifest(self):
        path = self.write_archive([("config/file", tarfile.REGTYPE, ""), ("config/link", tarfile.SYMTYPE, "file")])
        self.manifest()
        self.assertTrue(verify_archive(path))
        self.assertEqual(verify_snapshot(self.snapshot, self.backups), self.snapshot)

    def test_malformed_manifest_and_corruption(self):
        self.write_archive()
        self.manifest()
        manifest = self.snapshot / "SHA256SUMS"
        manifest.write_text(manifest.read_text() + "0" * 64 + "  ../../outside\n")
        with self.assertRaises(ValueError):
            verify_snapshot(self.snapshot, self.backups)
        self.manifest()
        (self.snapshot / "compose.json").write_text("changed")
        with self.assertRaises(ValueError):
            verify_snapshot(self.snapshot, self.backups)

    def test_unsafe_members(self):
        for entry in [
            ("../outside", tarfile.REGTYPE, ""),
            ("/config/absolute", tarfile.REGTYPE, ""),
            ("config/link", tarfile.SYMTYPE, "../../outside"),
            ("config/link", tarfile.SYMTYPE, "/etc"),
            ("config/link", tarfile.LNKTYPE, ".env"),
            ("config/fifo", tarfile.FIFOTYPE, ""),
            (".env", tarfile.REGTYPE, ""),
        ]:
            with self.subTest(entry=entry):
                with self.assertRaises(ValueError):
                    verify_archive(self.write_archive([entry]))

    def test_symlink_ancestor(self):
        with self.assertRaises(ValueError):
            verify_archive(self.write_archive([("config/link", tarfile.SYMTYPE, "target"),
                                               ("config/link/file", tarfile.REGTYPE, "")]))

    def test_private_directory_and_symlink_component(self):
        self.backups.chmod(0o755)
        with self.assertRaises(ValueError):
            private_directory(self.backups)
        self.backups.chmod(0o700)
        self.write_archive()
        self.manifest()
        (self.snapshot / "compose.json").unlink()
        (self.snapshot / "compose.json").symlink_to("/dev/null")
        with self.assertRaises(ValueError):
            verify_snapshot(self.snapshot, self.backups)


if __name__ == "__main__":
    unittest.main()

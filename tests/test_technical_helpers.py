"""Offline regression checks for initial config and maintenance helpers."""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


init = load("init_addons", "scripts/init-addons.py")


class AddonTests(unittest.TestCase):
    def test_qbit_hash(self):
        salt, digest = (base64.b64decode(part) for part in init.qbit_hash("test-only-password").split(":"))
        self.assertEqual(len(salt), 16)
        self.assertEqual(digest, hashlib.pbkdf2_hmac("sha512", b"test-only-password", salt, 100000, dklen=64))

    def test_seed_preserves_existing_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            values = {"STACK_ADMIN_PASSWORD": "test-only-password", "PUID": str(os.getuid()),
                      "PGID": str(os.getgid()), "QBITTORRENT_AUTO_CONFIGURE": "true", "BAZARR_AUTO_CONFIGURE": "true"}
            init.seed(root, values)
            qbit = root / "config/qbittorrent/qBittorrent/qBittorrent.conf"
            bazarr = root / "config/bazarr/config/config.yaml"
            original = qbit.read_bytes()
            self.assertIn(b"Password_PBKDF2", original)
            self.assertEqual(json.loads(bazarr.read_text())["auth"]["type"], "form")
            self.assertEqual(qbit.stat().st_mode & 0o777, 0o600)
            self.assertEqual(bazarr.stat().st_mode & 0o777, 0o600)
            values["STACK_ADMIN_PASSWORD"] = "different-test-password"
            init.seed(root, values)
            self.assertEqual(qbit.read_bytes(), original)
            self.assertEqual(json.loads(bazarr.read_text())["auth"]["apikey"], init.bazarr_key("test-only-password"))


class QbitApiTests(unittest.TestCase):
    def test_empty_success_body_is_accepted_after_authenticated_preferences(self):
        import stack_addons
        class Fake:
            def form(self, path, values, headers):
                return None
            def request(self, path, headers):
                if path == "/app/preferences":
                    return {"save_path": "/data/downloads/complete", "temp_path": "/data/downloads/incomplete", "temp_path_enabled": True}
                return {"radarr-qbit": {}, "sonarr-qbit": {}}
        with patch.object(stack_addons, "Api", return_value=Fake()):
            self.assertTrue(stack_addons.configure_qbittorrent("test-only-password", "qbittorrent", lambda _, fn: fn()))

    def test_rejected_credentials_do_not_retry(self):
        import stack_addons
        class Fake:
            def form(self, path, values, headers):
                raise stack_addons.ApiError("Unauthorized", status=401)
        with patch.object(stack_addons, "Api", return_value=Fake()):
            with self.assertRaisesRegex(stack_addons.ApiError, "authentication failed"):
                stack_addons.configure_qbittorrent("test-only-password", "qbittorrent", lambda _, fn: fn())


if __name__ == "__main__":
    unittest.main()

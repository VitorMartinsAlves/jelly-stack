#!/usr/bin/env python3
"""End-to-end unit tests for Deluge first-run config seeding."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "bootstrap" / "init_deluge.py"


class DelugeInitTests(unittest.TestCase):
    def test_does_not_follow_predictable_temp_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            victim = config / "unrelated.txt"
            victim.write_text("preserve me", encoding="utf-8")
            (config / "web.conf.tmp").symlink_to(victim)
            env = os.environ.copy()
            env.update(STACK_ADMIN_PASSWORD="unit-test-password",
                       PUID=str(os.getuid()), PGID=str(os.getgid()),
                       DELUGE_CONFIG_DIR=str(config))
            result = subprocess.run([sys.executable, str(SCRIPT)], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(victim.read_text(encoding="utf-8"), "preserve me")
            self.assertEqual((config / "web.conf").stat().st_mode & 0o777, 0o600)


    def test_seeds_credentials_paths_and_preserves_existing_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            env = os.environ.copy()
            env["STACK_ADMIN_USERNAME"] = "admin"
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            first = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(first.returncode, 0, first.stderr)

            web_lines = (config / "web.conf").read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(web_lines[0]), {"file": 1, "format": 1})
            web = json.loads(web_lines[1])
            expected = hashlib.sha1(
                (web["pwd_salt"] + env["STACK_ADMIN_PASSWORD"]).encode("utf-8")
            ).hexdigest()
            self.assertEqual(web["pwd_sha1"], expected)
            self.assertEqual(web["port"], 8112)
            self.assertEqual((config / "web.conf").stat().st_uid, os.getuid())
            self.assertEqual((config / "web.conf").stat().st_gid, os.getgid())

            core_lines = (config / "core.conf").read_text(encoding="utf-8").splitlines()
            core = json.loads(core_lines[1])
            self.assertEqual(core["download_location"], "/data/downloads/incomplete")
            self.assertTrue(core["move_completed"])
            self.assertEqual(core["move_completed_path"], "/data/downloads/complete")
            self.assertIn("Label", core["enabled_plugins"])

            web_before = (config / "web.conf").read_bytes()
            core_before = (config / "core.conf").read_bytes()
            second = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual((config / "web.conf").read_bytes(), web_before)
            self.assertEqual((config / "core.conf").read_bytes(), core_before)

            env["STACK_ADMIN_PASSWORD"] = "different-password"
            third = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(third.returncode, 0, third.stderr)
            self.assertEqual((config / "web.conf").read_bytes(), web_before)
            self.assertEqual((config / "core.conf").read_bytes(), core_before)


    def test_preserves_pretty_printed_web_config(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            salt = "a" * 40
            password_hash = hashlib.sha1(
                (salt + "existing-deluge-password").encode("utf-8")
            ).hexdigest()
            web_settings = {
                "enabled": True,
                "port": 8112,
                "pwd_salt": salt,
                "pwd_sha1": password_hash,
                "sessions": {},
                "theme": "gray",
            }
            web_path = config / "web.conf"
            web_path.write_text(
                json.dumps({"file": 1, "format": 1}, indent=2)
                + "\n"
                + json.dumps(web_settings, indent=4)
                + "\n",
                encoding="utf-8",
            )
            before = web_path.read_bytes()

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(web_path.read_bytes(), before)

            # The other Deluge config is still initialized normally.
            self.assertTrue((config / "core.conf").is_file())

    def test_migrates_only_legacy_stack_download_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            core_path = config / "core.conf"
            legacy_settings = {
                "download_location": "/data/downloads/complete",
                "enabled_plugins": ["Label", "OtherPlugin"],
                "move_completed": False,
                "move_completed_path": "/data/downloads/complete",
                "max_active_downloading": 7,
            }
            core_path.write_text(
                json.dumps({"file": 1, "format": 1}) + "\n"
                + json.dumps(legacy_settings) + "\n",
                encoding="utf-8",
            )
            core_path.chmod(0o640)

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            lines = core_path.read_text(encoding="utf-8").splitlines()
            migrated = json.loads(lines[1])
            self.assertEqual(
                migrated["download_location"], "/data/downloads/incomplete"
            )
            self.assertTrue(migrated["move_completed"])
            self.assertEqual(
                migrated["move_completed_path"], "/data/downloads/complete"
            )
            self.assertEqual(migrated["max_active_downloading"], 7)
            self.assertEqual(migrated["enabled_plugins"], ["Label", "OtherPlugin"])
            self.assertEqual(core_path.stat().st_mode & 0o777, 0o640)

    def test_migrates_legacy_paths_with_newer_file_version_header(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            core_path = config / "core.conf"
            legacy_settings = {
                "download_location": "/data/downloads/complete",
                "enabled_plugins": ["Label"],
                "move_completed": False,
                "move_completed_path": "/data/downloads/complete",
            }
            original_header = {"file": 2, "format": 1}
            core_path.write_text(
                json.dumps(original_header) + "\n" + json.dumps(legacy_settings) + "\n",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            content = core_path.read_text(encoding="utf-8")
            header, offset = json.JSONDecoder().raw_decode(content)
            migrated, _ = json.JSONDecoder().raw_decode(content[offset:].lstrip())
            self.assertEqual(header, original_header)
            self.assertEqual(migrated["download_location"], "/data/downloads/incomplete")
            self.assertTrue(migrated["move_completed"])
            self.assertEqual(
                migrated["move_completed_path"], "/data/downloads/complete"
            )

    def test_preserves_config_with_unknown_serializer_format(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            core_path = config / "core.conf"
            settings = {
                "download_location": "/data/downloads/complete",
                "enabled_plugins": ["Label"],
                "move_completed": False,
                "move_completed_path": "/data/downloads/complete",
            }
            core_path.write_text(
                json.dumps({"file": 1, "format": 2}) + "\n"
                + json.dumps(settings) + "\n",
                encoding="utf-8",
            )
            before = core_path.read_bytes()

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("formato Deluge não reconhecido", result.stderr)
            self.assertEqual(core_path.read_bytes(), before)

    def test_migrates_pretty_printed_deluge_core_format(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            core_path = config / "core.conf"
            legacy_settings = {
                "download_location": "/data/downloads/complete",
                "enabled_plugins": ["Label"],
                "move_completed": False,
                "move_completed_path": "/data/downloads/complete",
                "max_active_downloading": 4,
            }
            core_path.write_text(
                json.dumps({"file": 1, "format": 1}, indent=2)
                + "\n"
                + json.dumps(legacy_settings, indent=4)
                + "\n",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            migrated_content = core_path.read_text(encoding="utf-8")
            header, offset = json.JSONDecoder().raw_decode(migrated_content)
            migrated, _ = json.JSONDecoder().raw_decode(migrated_content[offset:].lstrip())
            self.assertEqual(header, {"file": 1, "format": 1})
            self.assertEqual(migrated["download_location"], "/data/downloads/incomplete")
            self.assertTrue(migrated["move_completed"])
            self.assertEqual(migrated["move_completed_path"], "/data/downloads/complete")
            self.assertEqual(migrated["max_active_downloading"], 4)

    def test_preserves_custom_core_download_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)
            core_path = config / "core.conf"
            custom_settings = {
                "download_location": "/mnt/torrents/in-progress",
                "enabled_plugins": ["Label"],
                "move_completed": True,
                "move_completed_path": "/mnt/media/complete",
            }
            core_path.write_text(
                json.dumps({"file": 1, "format": 1}, indent=2)
                + "\n"
                + json.dumps(custom_settings, indent=4)
                + "\n",
                encoding="utf-8",
            )
            before = core_path.read_bytes()

            env = os.environ.copy()
            env["STACK_ADMIN_PASSWORD"] = "unit-test-password"
            env["PUID"] = str(os.getuid())
            env["PGID"] = str(os.getgid())
            env["DELUGE_CONFIG_DIR"] = str(config)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(core_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)

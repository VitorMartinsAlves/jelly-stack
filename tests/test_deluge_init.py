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


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Installer localization, safe creation and validation regression tests."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("jelly_setup", ROOT / "scripts/setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / ".env.example", self.root / ".env.example")
        shutil.copyfile(ROOT / "scripts/validate-env.sh", self.root / "scripts/validate-env.sh")

    def values(self):
        return dict(line.split("=", 1) for line in (self.root / ".env").read_text().splitlines()
                    if line and not line.startswith("#") and "=" in line)

    def test_portuguese_wizard(self):
        with patch("builtins.input", side_effect=["qbittorrent", "sim", "sim", "sim", "sim", "sim", "1000", "1000", "", "", ""]) as ask:
            self.assertEqual(setup.prepare(self.root, "pt-BR"), "pt-BR")
        self.assertIn("Cliente de downloads", ask.call_args_list[0].args[0])
        values = self.values()
        self.assertEqual(values["DOWNLOAD_CLIENT"], "qbittorrent")
        self.assertEqual(values["QBITTORRENT_AUTO_CONFIGURE"], "true")
        self.assertEqual(values["BAZARR_AUTO_CONFIGURE"], "true")
        self.assertEqual(values["DASHBOARD_ENABLED"], "true")
        self.assertEqual(values["RECYCLARR_ENABLED"], "true")
        self.assertEqual(values["SUGGESTARR_ENABLED"], "true")
        self.assertEqual(values["MAINTAINERR_ENABLED"], "true")
        self.assertEqual(values["MEDIA_LANGUAGE"], "pt-BR")
        self.assertEqual(values["TZ"], "America/Sao_Paulo")
        self.assertEqual((self.root / ".env").stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(values["STACK_ADMIN_PASSWORD"]), 64)

    def test_english_defaults(self):
        with patch("builtins.input", side_effect=["", "", "", "", "", "", "1000", "1000", "", "", ""]):
            setup.prepare(self.root, "en")
        values = self.values()
        self.assertEqual(values["DOWNLOAD_CLIENT"], "deluge")
        self.assertEqual(values["BAZARR_ENABLED"], "false")
        self.assertEqual(values["DASHBOARD_ENABLED"], "false")
        self.assertEqual(values["RECYCLARR_ENABLED"], "false")
        self.assertEqual(values["SUGGESTARR_ENABLED"], "false")
        self.assertEqual(values["MAINTAINERR_ENABLED"], "false")
        self.assertEqual(values["MEDIA_LANGUAGE"], "default")
        self.assertEqual(values["TZ"], "Etc/UTC")

    def test_existing_env_never_overwritten(self):
        path = self.root / ".env"
        path.write_text("existing")
        with self.assertRaisesRegex(FileExistsError, "não foi alterado"):
            setup.prepare(self.root, "pt-BR")
        self.assertEqual(path.read_text(), "existing")

    def test_validation_failure_leaves_no_file(self):
        with patch("builtins.input", side_effect=["", "", "", "", "", "", "not-an-id", "1000", "", "", ""]):
            with self.assertRaises(subprocess.CalledProcessError):
                setup.prepare(self.root, "en")
        self.assertFalse((self.root / ".env").exists())
        self.assertEqual(list(self.root.glob(".setup-*")), [])

    def test_invalid_answer_is_localized(self):
        with self.assertRaisesRegex(ValueError, "Escolha sim ou não"):
            setup.yes_no("maybe", setup.MESSAGES["pt-BR"])


if __name__ == "__main__":
    unittest.main()

"""Regression tests for safe Recyclarr provisioning and opt-in settings."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("init_recyclarr", ROOT / "scripts/init-recyclarr.py")
init = importlib.util.module_from_spec(spec)
spec.loader.exec_module(init)


class RecyclarrTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.uid, self.gid = os.getuid(), os.getgid()
        for service in ("radarr", "sonarr"):
            path = self.root / "config" / service
            path.mkdir(parents=True)
            (path / "config.xml").write_text("<Config><ApiKey>" + "a" * 32 + "</ApiKey></Config>")
        self.directory = self.root / "config/recyclarr"

    def prepare(self):
        init.prepare(self.root, self.uid, self.gid)

    def configure(self):
        return init.configure(self.root, self.uid, self.gid)

    def test_idempotent_private_configuration(self):
        self.prepare()
        key = (self.directory / "server-api-key").read_text()
        self.assertEqual(len(key.strip()), 64)
        self.assertTrue(self.configure())
        path = self.directory / "recyclarr.yml"
        config = json.loads(path.read_text())
        for service, kind in (("radarr", "movie"), ("sonarr", "series")):
            item = config[service]["jelly-stack-" + service]
            self.assertEqual(item["quality_definition"]["type"], kind)
            self.assertEqual(set(item), {"base_url", "api_key", "quality_definition"})
        path.write_text("# custom config\n")
        self.prepare()
        self.assertFalse(self.configure())
        self.assertEqual(path.read_text(), "# custom config\n")
        self.assertEqual((self.directory / "server-api-key").read_text(), key)
        for name in ("server-api-key", "settings.yml", "recyclarr.yml"):
            self.assertEqual((self.directory / name).stat().st_mode & 0o777, 0o600)

    def test_missing_key_does_not_write_partial_config(self):
        self.prepare()
        (self.root / "config/sonarr/config.xml").write_text("<Config/>")
        with self.assertRaises(ValueError):
            self.configure()
        self.assertFalse((self.directory / "recyclarr.yml").exists())

    def test_existing_split_config_is_preserved(self):
        self.prepare()
        extra = self.directory / "configs"
        extra.mkdir()
        (extra / "custom.yml").write_text("# custom\n")
        self.assertFalse(self.configure())
        self.assertFalse((self.directory / "recyclarr.yml").exists())

    def test_symlink_is_rejected(self):
        self.directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.prepare()


if __name__ == "__main__":
    unittest.main()

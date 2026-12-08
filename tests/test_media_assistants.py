"""Safety and idempotence regression tests for assistant setup."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("assistants", ROOT / "scripts/init-media-assistants.py")
assistants = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assistants)


class AssistantTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "config").mkdir()
        self.values = {"PUID": str(os.getuid()), "PGID": str(os.getgid())}

    def test_disabled(self):
        assistants.seed(self.root, self.values)
        self.assertEqual(list((self.root / "config").iterdir()), [])

    def test_fresh_and_repeated_setup(self):
        self.values.update(SUGGESTARR_ENABLED="true", MAINTAINERR_ENABLED="true")
        assistants.seed(self.root, self.values)
        path = self.root / "config/suggestarr/config.yaml"
        settings = json.loads(path.read_text())
        self.assertTrue(settings["REQUIRE_REQUEST_APPROVAL"])
        self.assertTrue(settings["PAUSE_JOBS_WITH_PENDING_APPROVALS"])
        self.assertFalse(settings["SETUP_COMPLETED"])
        self.assertFalse(settings["SEASON_FOLLOWUP_ENABLED"])
        self.assertEqual(settings["SEER_AUTO_DECLINE_DAYS"], 0)
        self.assertEqual(settings["AUTH_MODE"], "enabled")
        self.assertEqual(settings["REQUEST_BACKEND"], "seer")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        maintainerr = self.root / "config/maintainerr"
        self.assertEqual(list(maintainerr.iterdir()), [])
        self.assertEqual(maintainerr.stat().st_mode & 0o777, 0o700)
        path.write_text("operator settings")
        assistants.seed(self.root, self.values)
        self.assertEqual(path.read_text(), "operator settings")

    def test_opt_in_pending_and_finish(self):
        self.values.update(SUGGESTARR_ENABLED="true", SUGGESTARR_AUTO_CONFIGURE="true",
                           MAINTAINERR_ENABLED="true", MAINTAINERR_AUTO_CONFIGURE="true")
        assistants.seed(self.root, self.values)
        self.assertEqual(assistants.pending(self.root, self.values), ["suggestarr", "maintainerr"])
        result = {"completed": ["suggestarr", "maintainerr"],
                  "suggestarr": {"jellyfin": "test-jellyfin-key", "seerr": "test-seerr-key"}}
        output = self.root / "result"
        output.mkdir()
        (output / "connections.json").write_text(json.dumps(result))
        assistants.finish(self.root, self.values, output)
        self.assertEqual(assistants.pending(self.root, self.values), [])
        config = json.loads((self.root / "config/suggestarr/config.yaml").read_text())
        self.assertEqual(config["JELLYFIN_API_URL"], "http://jellyfin:8096")
        self.assertEqual(config["SEER_API_URL"], "http://seerr:5055")
        self.assertTrue(config["REQUIRE_REQUEST_APPROVAL"])
        self.assertFalse(config["SETUP_COMPLETED"])
        self.assertNotIn("TMDB_API_KEY", config)
        assistants.seed(self.root, self.values)
        self.assertEqual(assistants.pending(self.root, self.values), [])

    def test_changed_seed_not_overwritten(self):
        self.values.update(SUGGESTARR_ENABLED="true", SUGGESTARR_AUTO_CONFIGURE="true")
        assistants.seed(self.root, self.values)
        (self.root / "config/suggestarr/config.yaml").write_text('{"operator": true}')
        with self.assertRaises(ValueError):
            assistants.pending(self.root, self.values)

    def test_existing_database_not_seeded(self):
        directory = self.root / "config/suggestarr"
        directory.mkdir()
        (directory / "requests.db").touch()
        assistants.seed(self.root, dict(self.values, SUGGESTARR_ENABLED="true"))
        self.assertFalse((directory / "config.yaml").exists())

    def test_symlink_rejected(self):
        (self.root / "config/maintainerr").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            assistants.seed(self.root, dict(self.values, MAINTAINERR_ENABLED="true"))


if __name__ == "__main__":
    unittest.main()

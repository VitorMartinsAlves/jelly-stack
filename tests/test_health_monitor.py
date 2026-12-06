"""Offline tests for health state classification and notification deduplication."""
import importlib.util
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("health_monitor", Path(__file__).resolve().parents[1] / "scripts/check-health.py")
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


class HealthTests(unittest.TestCase):
    def test_status(self):
        for raw, expected in (("running healthy", None), ("running none", None),
                              ("running unhealthy", "unhealthy"), ("running starting", "starting"),
                              ("exited none", "exited"), ("malformed", "unknown")):
            with self.subTest(raw=raw):
                self.assertEqual(monitor.service_status(CompletedProcess([], 0, raw, "")), expected)
        self.assertEqual(monitor.service_status(CompletedProcess([], 1, "", "private error")), "missing or unavailable")

    def test_notification_transitions(self):
        self.assertIsNone(monitor.notification_message(None, {}))
        self.assertIsNone(monitor.notification_message({}, {}))
        failed = {"radarr": "unhealthy"}
        self.assertIn("radarr: unhealthy", monitor.notification_message({}, failed))
        self.assertIsNone(monitor.notification_message(failed, failed))
        self.assertIn("recovered", monitor.notification_message(failed, {}))

    def test_topic_validation(self):
        self.assertEqual(monitor.validate_topic("https://ntfy.example.org/private-topic"),
                         "https://ntfy.example.org/private-topic")
        for url in ("http://ntfy.example.org/topic", "https://example.org", "https://user:password@example.org/topic",
                    "https://example.org/topic?token=secret", "https://example.org/topic#fragment"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                monitor.validate_topic(url)

    def test_state_file_is_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "state.json"
            self.assertIsNone(monitor.previous_state(path))
            monitor.save_state(path, {"sonarr": "unhealthy"})
            self.assertEqual(monitor.previous_state(path), {"sonarr": "unhealthy"})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()

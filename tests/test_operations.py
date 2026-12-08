"""Offline operational diagnostics regression tests."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("operations", ROOT / "scripts/operations.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class OperationsTests(unittest.TestCase):
    def test_ports(self):
        item = ("radarr", "127.0.0.1", 7878, "tcp")
        self.assertFalse(ops.port_issues([item], [item], lambda _: False))
        self.assertTrue(ops.port_issues([item], [("external-container", "0.0.0.0", 7878, "tcp")]))
        self.assertTrue(ops.port_issues([item], [], lambda _: False))
        self.assertFalse(ops.port_issues([item], [], lambda _: True))
        self.assertTrue(ops.port_issues([item, ("sonarr", "0.0.0.0", 7878, "tcp")], [], lambda _: True))
        self.assertFalse(ops.port_issues([item, ("sonarr", "127.0.0.1", 7878, "udp")], [], lambda _: True))

    def test_queue(self):
        rows = [{"status": "downloading", "sizeleft": 20},
                {"status": "completed", "trackedDownloadState": "importBlocked",
                 "trackedDownloadStatus": "warning"}]
        self.assertEqual(ops.queue_summary(rows), {"total": 2, "warning_or_error": 1, "reported_stalled": 0,
                         "waiting_or_paused": 0, "missing_eta": 1, "import_blocked": 1})

    def test_api_reports_without_titles_or_keys(self):
        def get(service, route, _):
            if route == "health":
                return []
            if route == "indexer":
                return []
            if route == "downloadclient":
                return [{"enable": True, "password": "private"}]
            return {"records": [{"status": "stalled", "title": "private"}], "totalRecords": 1}
        apps, issues = ops.api_report({"radarr": {}, "prowlarr": {}}, get)
        self.assertIn("indexers", issues)
        self.assertIn("queue/radarr/reported_stalled", issues)
        self.assertNotIn("private", str(apps))
        self.assertNotIn("private", str(issues))

    def test_progress_history(self):
        rows = [{"id": 123, "downloadId": "private-torrent-hash", "status": "downloading", "sizeleft": 100}]
        state, stalled = ops.observe_queue(rows, "sonarr", {}, 0)
        self.assertEqual(stalled, 0)
        self.assertNotIn("private-torrent-hash", str(state))
        for now in range(300, 1801, 300):
            state, stalled = ops.observe_queue(rows, "sonarr", state, now)
        self.assertEqual(stalled, 1)
        rows[0]["sizeleft"] = 99
        state, stalled = ops.observe_queue(rows, "sonarr", state, 2100)
        self.assertEqual(stalled, 0)
        state, stalled = ops.observe_queue(rows, "sonarr", state, 10000)
        self.assertEqual(stalled, 0)
        rows[0]["status"] = "paused"
        state, stalled = ops.observe_queue(rows, "sonarr", state, 10300)
        self.assertEqual(state, {})
        self.assertEqual(stalled, 0)

    def test_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            service = {"radarr": {"volumes": [{"type": "bind", "source": directory, "target": "/data"}]}}
            report = ops.storage_report(service)
            self.assertTrue(report[directory]["exists"])
            self.assertGreater(report[directory]["total"], 0)
            with patch.object(ops, "api_report", return_value=({}, {})):
                self.assertTrue(ops.diagnose(service, minimum_free_gib=10**9)["issues"])


if __name__ == "__main__":
    unittest.main()

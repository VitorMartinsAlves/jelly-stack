"""Dashboard boundary, privacy, freshness and filesystem aggregation regression tests."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dashboard_snapshot as snapshot

spec = importlib.util.spec_from_file_location("dashboard_server", ROOT / "dashboard/server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class DashboardTests(unittest.TestCase):
    def test_sanitization_and_grouping(self):
        report = {"storage": {
            "/private/downloads": {"device": 1, "exists": True, "total": 1000, "free": 600},
            "/private/movies": {"device": 1, "exists": True, "total": 1000, "free": 500},
            "/private/tv": {"device": 2, "exists": True, "total": 2000, "free": 700},
            "/private/missing": {"exists": False}},
            "applications": {"radarr": {"queue": {"total": 3, "no_progress_30m": 1, "title": "private-title"},
                                         "api_key": "private-key"}, "unknown": {"token": "private-key"}},
            "issues": {"queue/radarr/no_progress_30m": "private-detail"}}
        result = snapshot.sanitize(report, {"cpu_percent": 10}, now=100)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(result["storage"]["filesystems"][0]["mounts"], 2)
        self.assertEqual(result["storage"]["filesystems"][0]["free"], 500)
        self.assertEqual(len(result["storage"]["filesystems"]), 2)
        self.assertEqual(result["storage"]["unavailable_mounts"], 1)
        self.assertFalse(result["storage"]["same_device_candidate"])
        self.assertEqual(result["alerts"]["downloads"], 1)

    def test_cpu_delta(self):
        self.assertEqual(snapshot.cpu_percent((100, 50), (200, 80)), 70)
        self.assertIsNone(snapshot.cpu_percent((100, 50), (100, 50)))

    def test_atomic_snapshot_and_age(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot.publish({}, root=root, host={}, now=100)
            path = root / snapshot.DIRECTORY / "snapshot.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertFalse(server.read_snapshot(path, now=700)["stale"])
            self.assertTrue(server.read_snapshot(path, now=701)["stale"])
            self.assertFalse(server.read_snapshot(path, now=0)["available"])
            path.write_bytes(b"x" * (server.MAX_BYTES + 1))
            self.assertFalse(server.read_snapshot(path)["available"])

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / snapshot.DIRECTORY).symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                snapshot.directory(root)

    def test_http_boundary(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        dist = Path(temp.name)
        (dist / "assets").mkdir()
        (dist / "index.html").write_text("<html></html>")
        (dist / "assets/index-test.js").write_text("export {};")
        (dist / "assets/index-test.css").write_text("body {}")
        patcher = patch.object(server, "DIST", dist)
        patcher.start()
        self.addCleanup(patcher.stop)
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{http.server_port}"
            def request(path, host="localhost:8780", method="GET", extra=None):
                req = urllib.request.Request(base+path, method=method,
                    headers={"Host": host, **(extra or {})})
                return urllib.request.urlopen(req, timeout=5)
            with patch.object(server, "read_snapshot", return_value={"available": True, "stale": False, "snapshot": {}}):
                with request("/api/overview") as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
                    self.assertNotIn("unsafe-inline", response.headers["Content-Security-Policy"])
            for path, host, method, extra, expected in (
                ("/api/overview", "evil.example:8780", "GET", {}, 403),
                ("/api/status", "localhost:8780", "GET", {"Origin": "http://evil.example"}, 403),
                ("/api/status", "localhost:8780", "GET", {"Sec-Fetch-Site": "cross-site"}, 403),
                ("/api/overview", "localhost:8780", "POST", {}, 405),
                ("/../.env", "localhost:8780", "GET", {}, 404),
                ("/assets/../package-lock.json", "localhost:8780", "GET", {}, 404),
                ("/assets/index-test.js.map", "localhost:8780", "GET", {}, 404)):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request(path, host, method, extra)
                self.assertEqual(error.exception.code, expected)
                error.exception.close()
            for path in ("/", "/assets/index-test.css", "/assets/index-test.js", "/healthz"):
                with request(path) as response:
                    self.assertEqual(response.status, 200)
        finally:
            http.shutdown()
            http.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

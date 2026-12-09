"""Session, credential rotation and actual FastAPI HTTP boundary tests."""
import json
from pathlib import Path
import socket
import sys
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import authentication as auth
import fastapi_server as server


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.verifier = auth.parse_verifier(auth.make_verifier("test-password-123"))

    def test_expiry_rotation_and_rate_limit(self):
        now = [0]
        manager = auth.Sessions(lambda: now[0])
        result, token, session = manager.login(self.verifier, "test-password-123")
        self.assertEqual(result, "ok")
        self.assertIsNotNone(manager.get(self.verifier, token))
        self.assertFalse(manager.logout(self.verifier, token, "wrong"))
        self.assertTrue(manager.logout(self.verifier, token, session.csrf))
        self.assertIsNone(manager.get(self.verifier, token))
        _, token, _ = manager.login(self.verifier, "test-password-123")
        now[0] = auth.SESSION_SECONDS + 1
        self.assertIsNone(manager.get(self.verifier, token))
        for _ in range(auth.MAX_ATTEMPTS):
            self.assertEqual(manager.login(self.verifier, "invalid-password")[0], "invalid")
        self.assertEqual(manager.login(self.verifier, "test-password-123")[0], "limited")
        now[0] += auth.ATTEMPT_WINDOW
        _, token, _ = manager.login(self.verifier, "test-password-123")
        rotated = auth.parse_verifier(auth.make_verifier("new-password-123"))
        self.assertIsNone(manager.get(rotated, token))

    def test_http_auth(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        http = uvicorn.Server(uvicorn.Config(server.app, access_log=False, log_level="error"))
        thread = threading.Thread(target=http.run, kwargs={"sockets": [sock]}, daemon=True)
        with patch.object(server, "AUTH_ENABLED", True), patch.object(server, "load_verifier", return_value=self.verifier) as verifier, patch.object(server, "SESSIONS", auth.Sessions()), patch.object(server.monitoring, "read_snapshot", return_value={"available": True, "stale": False, "snapshot": {}}):
            thread.start()
            try:
                deadline = time.monotonic() + 5
                while not http.started and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(http.started)
                base = f"http://127.0.0.1:{sock.getsockname()[1]}"
                def req(path, method="GET", body=None, headers=None):
                    h = {"Host": "localhost:8780", **(headers or {})}
                    if body is not None:
                        h["Content-Type"] = "application/json"
                    r = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h, method=method)
                    try:
                        response = urllib.request.urlopen(r, timeout=10)
                    except urllib.error.HTTPError as error:
                        response = error
                    with response:
                        return response.status, json.loads(response.read()) if response.headers.get("Content-Type", "").startswith("application/json") else None, response.headers
                self.assertEqual(req("/api/overview")[0], 401)
                self.assertEqual(req("/api/auth/login", "POST", {"password": "test-password-123"})[0], 403)
                origin = {"Origin": "http://localhost:8780"}
                self.assertEqual(req("/api/auth/login", "POST", {"password": "wrong-password"}, origin)[0], 401)
                status, data, headers = req("/api/auth/login", "POST", {"password": "test-password-123"}, origin)
                self.assertEqual(status, 200)
                cookie = headers["Set-Cookie"]
                self.assertIn("HttpOnly", cookie)
                self.assertIn("samesite=strict", cookie.lower())
                session = {"Cookie": cookie.split(";", 1)[0]}
                self.assertEqual(req("/api/overview", headers=session)[0], 200)
                self.assertEqual(req("/api/overview", headers={**session, "Host": "evil.example"})[0], 403)
                self.assertEqual(req("/api/auth/logout", "POST", headers={**session, **origin})[0], 403)
                self.assertEqual(req("/api/auth/logout", "POST", headers={**session, **origin, "X-CSRF-Token": data["csrf"]})[0], 200)
                self.assertEqual(req("/api/overview", headers=session)[0], 401)
                verifier.return_value = None
                self.assertEqual(req("/api/auth/session")[0], 503)
                self.assertEqual(req("/api/status")[0], 503)
            finally:
                http.should_exit = True
                thread.join(timeout=5)
                sock.close()


if __name__ == "__main__":
    unittest.main()

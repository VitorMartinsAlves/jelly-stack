"""Offline regression coverage for Jellyfin application API keys."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bootstrap"))
with patch.dict(os.environ, {"STACK_ADMIN_PASSWORD": "test-password"}):
    from assistant_setup import dedicated_key


class Jellyfin:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.creates = 0
        self.verified = []

    def request(self, path, method="GET", headers=None, params=None):
        if path == "/Auth/Keys" and method == "GET":
            return {"Items": list(self.rows)}
        if path == "/Auth/Keys" and method == "POST":
            self.creates += 1
            self.rows.append({"AppName": dict(params)["app"], "AccessToken": "test-key",
                              "IsActive": False, "DateRevoked": None})
            return None
        if path == "/System/Info":
            self.verified.append(headers["Authorization"])
            return {"Version": "12.4"}
        raise AssertionError("Unexpected endpoint")


class DedicatedKeyTests(unittest.TestCase):
    def test_create_and_reuse_inactive_flag(self):
        jf = Jellyfin()
        for _ in range(2):
            self.assertEqual(dedicated_key(jf, {}, "SuggestArr"), "test-key")
        self.assertEqual(jf.creates, 1)
        self.assertEqual(len(jf.verified), 2)
        self.assertTrue(all('Token="test-key"' in h for h in jf.verified))

    def test_duplicate_keys_refused(self):
        jf = Jellyfin([{"AppName": "SuggestArr", "AccessToken": str(i), "IsActive": False}
                       for i in (1, 2)])
        with self.assertRaises(ValueError):
            dedicated_key(jf, {}, "SuggestArr")
        self.assertEqual(jf.creates, 0)

    def test_revoked_key_not_used(self):
        jf = Jellyfin([{"AppName": "SuggestArr", "AccessToken": "old", "DateRevoked": "2026-01-01"}])
        self.assertEqual(dedicated_key(jf, {}, "SuggestArr"), "test-key")
        self.assertEqual(jf.creates, 1)


if __name__ == "__main__":
    unittest.main()

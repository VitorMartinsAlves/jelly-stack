"""Indexer wizard classification and credential-redaction tests."""
import importlib.util
import io
from pathlib import Path
import sys
import unittest
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("wizard", ROOT / "scripts/indexer-wizard.py")
wizard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wizard)


class WizardTests(unittest.TestCase):
    def test_inventory_and_explicit_test(self):
        rows = [{"id": 1, "protocol": "torrent", "enable": True, "apiKey": "private"},
                {"id": 2, "protocol": "usenet", "enable": False}]
        called = []
        get = lambda *_: rows
        def request(*args):
            called.append(args[1])
            raise urllib.error.HTTPError("http://private", 429, "secret", {}, io.BytesIO(b"secret"))
        inventory = wizard.run_checks({}, False, get, request)
        self.assertEqual(called, [])
        self.assertNotIn("private", str(inventory))
        results = wizard.run_checks({}, True, get, request)
        self.assertEqual(called, ["indexer/test"])
        self.assertEqual(results[0]["test"], "rate-limited")
        self.assertEqual(results[1]["test"], "not-run")
        self.assertNotIn("secret", str(results))

    def test_classification(self):
        for body, expected in ((b"Cloudflare challenge", "challenge-or-captcha"),
                               (b"Name does not resolve", "dns"),
                               (b"Invalid API key", "authentication"),
                               (b"Certificate error", "network-or-tls")):
            error = urllib.error.HTTPError("http://private", 400, "secret", {}, io.BytesIO(body))
            self.assertEqual(wizard.classify(error), expected)


if __name__ == "__main__":
    unittest.main()

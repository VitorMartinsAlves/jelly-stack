#!/usr/bin/env python3
"""Unit tests for bootstrap schema handling; no running containers required."""

import importlib.util
import os
import unittest
from pathlib import Path

os.environ.setdefault("STACK_ADMIN_PASSWORD", "unit-test-password")
MODULE_PATH = Path(__file__).resolve().parents[1] / "bootstrap" / "bootstrap.py"
SPEC = importlib.util.spec_from_file_location("jelly_bootstrap", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class SchemaTests(unittest.TestCase):
    def test_sets_known_fields_and_preserves_schema_metadata(self):
        schema = {
            "implementation": "Deluge",
            "fields": [
                {"name": "host", "value": "localhost", "type": "textbox"},
                {"name": "port", "value": 58846, "type": "number"},
                {"name": "password", "value": "", "type": "password"},
                {"name": "useSsl", "value": False, "type": "checkbox"},
            ],
        }
        result = MODULE.set_schema_fields(
            schema,
            {"host": "deluge", "port": 8112, "password": "test", "useSsl": False},
            required={"host", "port", "password"},
        )
        values = {field["name"]: field["value"] for field in result["fields"]}
        self.assertEqual(values["host"], "deluge")
        self.assertEqual(values["port"], 8112)
        self.assertEqual(values["password"], "test")
        self.assertEqual(result["fields"][0]["type"], "textbox")

    def test_rejects_missing_required_schema_field(self):
        schema = {"fields": [{"name": "host", "value": "localhost"}]}
        with self.assertRaises(MODULE.ApiError):
            MODULE.set_schema_fields(
                schema, {"host": "deluge", "password": "secret"},
                required={"host", "password"},
            )

    def test_optional_schema_fields_may_be_absent(self):
        schema = {"fields": [{"name": "baseUrl", "value": ""}, {"name": "apiKey", "value": ""}]}
        result = MODULE.set_schema_fields(
            schema,
            {"baseUrl": "http://radarr:7878", "prowlarrUrl": "http://prowlarr:9696", "apiKey": "x"},
            required={"baseUrl", "apiKey"},
        )
        values = {field["name"]: field["value"] for field in result["fields"]}
        self.assertEqual(values["baseUrl"], "http://radarr:7878")
        self.assertEqual(values["apiKey"], "x")



class LibraryProvisioningTests(unittest.TestCase):
    def test_syncs_and_enables_all_seerr_libraries(self):
        class FakeSeerr:
            def __init__(self):
                self.calls = []

            def request(self, path, method="GET", data=None, headers=None, params=None):
                self.calls.append((path, method, data))
                if path == "/settings/jellyfin/library":
                    return [
                        {"id": "movies-id", "name": "Movies", "enabled": False},
                        {"id": "tv-id", "name": "TV Shows", "enabled": True},
                    ]
                return {}

        fake = FakeSeerr()
        MODULE.configure_seerr_libraries(fake)
        self.assertEqual(
            fake.calls,
            [
                ("/settings/jellyfin/library/sync", "POST", {}),
                ("/settings/jellyfin/library", "GET", None),
                ("/settings/jellyfin/library/movies-id", "PUT", {"enabled": True}),
            ],
        )

    def test_fails_when_seerr_does_not_discover_libraries(self):
        class EmptySeerr:
            def request(self, path, method="GET", data=None, headers=None, params=None):
                return [] if path == "/settings/jellyfin/library" else {}

        with self.assertRaises(MODULE.ApiError):
            MODULE.configure_seerr_libraries(EmptySeerr())


if __name__ == "__main__":
    unittest.main(verbosity=2)

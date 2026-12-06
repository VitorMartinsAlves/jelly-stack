#!/usr/bin/env python3
"""Unit tests for bootstrap provisioning helpers; no running containers required."""

import copy
import importlib.util
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("STACK_ADMIN_PASSWORD", "unit-test-password")
MODULE_PATH = Path(__file__).resolve().parents[1] / "bootstrap" / "bootstrap.py"
sys.path.insert(0, str(MODULE_PATH.parent))
SPEC = importlib.util.spec_from_file_location("jelly_bootstrap", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ServarrApiConfigurationTests(unittest.TestCase):
    def test_each_service_uses_its_versioned_api_prefix(self):
        expected = {
            "radarr": "http://radarr:7878/api/v3",
            "sonarr": "http://sonarr:8989/api/v3",
            "prowlarr": "http://prowlarr:9696/api/v1",
        }
        for service, base_url in expected.items():
            with self.subTest(service=service):
                api = MODULE.arr_api(service, "test-api-key")
                self.assertEqual(api.base, base_url)
                self.assertEqual(api.headers, {"X-Api-Key": "test-api-key"})


class AppCredentialProvisioningTests(unittest.TestCase):
    class FakeApi:
        def __init__(self):
            self.calls = []
            self.host = {
                "id": 1,
                "port": 7878,
                "apiKey": "api-key",
                "authenticationMethod": "Forms",
                "authenticationRequired": "Enabled",
                "username": "old-user",
                "password": "old-hash-or-placeholder",
                "passwordConfirmation": "",
                "branch": "master",
                "allowedHosts": "*",
            }

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data, headers))
            if path == "/config/host" and method == "GET":
                return copy.deepcopy(self.host)
            if path == "/config/host/1" and method == "PUT":
                self.host = copy.deepcopy(data)
                return data
            return {}

    def test_syncs_login_credentials_through_supported_host_config_api(self):
        fake = self.FakeApi()
        MODULE.ensure_app_credentials(fake)
        path, method, payload, _headers = fake.calls[-1]
        self.assertEqual((path, method), ("/config/host/1", "PUT"))
        self.assertEqual(payload["username"], MODULE.USERNAME)
        self.assertEqual(payload["password"], MODULE.PASSWORD)
        self.assertEqual(payload["passwordConfirmation"], MODULE.PASSWORD)
        self.assertEqual(payload["authenticationMethod"], "Forms")
        self.assertEqual(payload["authenticationRequired"], "Enabled")
        self.assertEqual(payload["apiKey"], "api-key")
        self.assertEqual(payload["branch"], "master")

    def test_accepts_independent_service_password(self):
        fake = self.FakeApi()
        MODULE.ensure_app_credentials(fake, "isolated-service-password")
        self.assertEqual(fake.calls[-1][2]["password"], "isolated-service-password")
        self.assertEqual(fake.calls[-1][2]["passwordConfirmation"], "isolated-service-password")

    def test_rejects_invalid_host_config_response(self):
        class InvalidApi:
            def request(self, path, method="GET", data=None, headers=None, params=None):
                return None

        with self.assertRaises(MODULE.ApiError):
            MODULE.ensure_app_credentials(InvalidApi())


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

    def test_dictionary_schemas_reject_missing_required_fields(self):
        schema = {"fields": {"host": "localhost", "port": 58846}}
        with self.assertRaises(MODULE.ApiError):
            MODULE.set_schema_fields(
                schema, {"host": "deluge", "password": "secret"},
                required={"host", "password"},
            )

    def test_optional_schema_fields_may_be_absent(self):
        schema = {
            "fields": [
                {"name": "baseUrl", "value": ""},
                {"name": "apiKey", "value": ""},
            ]
        }
        result = MODULE.set_schema_fields(
            schema,
            {
                "baseUrl": "http://radarr:7878",
                "prowlarrUrl": "http://prowlarr:9696",
                "apiKey": "x",
            },
            required={"baseUrl", "apiKey"},
        )
        values = {field["name"]: field["value"] for field in result["fields"]}
        self.assertEqual(values["baseUrl"], "http://radarr:7878")
        self.assertEqual(values["apiKey"], "x")


class JellyfinStartupTests(unittest.TestCase):
    class FakeJellyfin:
        def __init__(self):
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/System/Info/Public":
                return {"StartupWizardCompleted": False}
            if path == "/Startup/User" and method == "GET":
                return {"Name": "User"}
            if path == "/Users/AuthenticateByName":
                return {"AccessToken": "token", "User": {"Id": "user-id"}}
            if path == "/Library/VirtualFolders":
                return []
            return None

    def test_uses_modern_jellyfin_12_authorization_header(self):
        headers = MODULE.jellyfin_auth_header("test-token")
        self.assertIn("Authorization", headers)
        self.assertNotIn("X-Emby-Authorization", headers)
        value = headers["Authorization"]
        self.assertTrue(value.startswith("MediaBrowser "))
        self.assertIn('App="Jelly Stack Bootstrap"', value)
        self.assertIn('DeviceName="Docker"', value)
        self.assertIn('Client="Jelly Stack Bootstrap"', value)
        self.assertIn('Device="Docker"', value)
        self.assertIn('Token="test-token"', value)

    def test_initializes_first_user_before_setting_password_and_completing_wizard(self):
        fake = self.FakeJellyfin()
        original_api = MODULE.Api
        try:
            MODULE.Api = lambda *_args, **_kwargs: fake
            MODULE.ensure_jellyfin()
        finally:
            MODULE.Api = original_api

        paths = [(path, method) for path, method, _ in fake.calls]
        self.assertLess(paths.index(("/Startup/User", "GET")), paths.index(("/Startup/User", "POST")))
        self.assertLess(paths.index(("/Startup/User", "POST")), paths.index(("/Startup/Complete", "POST")))
        configuration = next(
            data for path, method, data in fake.calls
            if path == "/Startup/Configuration" and method == "POST"
        )
        self.assertEqual(configuration["UICulture"], "pt-BR")
        self.assertEqual(configuration["MetadataCountryCode"], "BR")
        self.assertEqual(configuration["PreferredMetadataLanguage"], "pt-BR")


    def test_initialized_server_with_stale_wizard_flag_authenticates_without_reset(self):
        class ExistingJellyfin(self.FakeJellyfin):
            def request(self, path, method="GET", data=None, headers=None, params=None):
                if path == "/Startup/User":
                    self.calls.append((path, method, data))
                    raise MODULE.ApiError("startup endpoint closed", status=401)
                return super().request(path, method, data, headers, params)

        fake = ExistingJellyfin()
        original_api = MODULE.Api
        try:
            MODULE.Api = lambda *_args, **_kwargs: fake
            self.assertEqual(MODULE.ensure_jellyfin(), ("token", "user-id"))
        finally:
            MODULE.Api = original_api
        self.assertFalse(any(path.startswith("/Startup/") and method == "POST"
                             for path, method, _ in fake.calls))

    def test_initialized_server_skips_startup_endpoints(self):
        class ExistingJellyfin(self.FakeJellyfin):
            def request(self, path, method="GET", data=None, headers=None, params=None):
                if path == "/System/Info/Public":
                    return {"StartupWizardCompleted": True}
                return super().request(path, method, data, headers, params)

        fake = ExistingJellyfin()
        original_api = MODULE.Api
        try:
            MODULE.Api = lambda *_args, **_kwargs: fake
            MODULE.ensure_jellyfin()
        finally:
            MODULE.Api = original_api
        self.assertFalse(any(path.startswith("/Startup/") for path, _, _ in fake.calls))


class RadarrLanguageProfileTests(unittest.TestCase):
    class FakeRadarr:
        def __init__(self):
            self.created = []
            self.profiles = [{
                "id": 1,
                "name": "Any",
                "upgradeAllowed": True,
                "cutoff": 3,
                "language": {"id": -1, "name": "Any"},
                "items": [
                    {"id": 1, "quality": {"id": 1, "name": "HDTV-720p", "resolution": 720}, "allowed": True},
                    {"id": 2, "quality": {"id": 2, "name": "WEBDL-1080p", "resolution": 1080}, "allowed": True},
                    {"id": 3, "quality": {"id": 3, "name": "Bluray-2160p", "resolution": 2160}, "allowed": True},
                ],
                "formatItems": [],
            }]

        def request(self, path, method="GET", data=None, headers=None, params=None):
            if path == "/qualityprofile" and method == "GET":
                return self.profiles
            if path == "/qualityprofile" and method == "POST":
                created = {"id": len(self.profiles) + 1, **data}
                self.profiles.append(created)
                self.created.append(created)
                return created
            return {}

    def test_creates_portuguese_1080p_and_4k_profiles_without_changing_default(self):
        fake = self.FakeRadarr()
        MODULE.ensure_radarr_language_profiles(fake)

        self.assertEqual(
            [profile["name"] for profile in fake.created],
            ["Português (Brasil) - 1080p", "Português (Brasil) - 4K"],
        )
        hd, uhd = fake.created
        self.assertEqual(hd["language"]["id"], 30)
        self.assertEqual(uhd["language"]["id"], 30)
        self.assertEqual(
            [item["allowed"] for item in hd["items"]],
            [True, True, False],
        )
        self.assertTrue(all(item["allowed"] for item in uhd["items"]))
        self.assertEqual(fake.profiles[0]["name"], "Any")

    def test_does_not_duplicate_existing_portuguese_profiles(self):
        fake = self.FakeRadarr()
        fake.profiles.append({
            "id": 2,
            "name": "Português (Brasil) - 1080p",
            "items": copy.deepcopy(fake.profiles[0]["items"]),
        })
        MODULE.ensure_radarr_language_profiles(fake)
        names = [profile["name"] for profile in fake.created]
        self.assertEqual(names, ["Português (Brasil) - 4K"])


class SonarrPortugueseProfileTests(unittest.TestCase):
    class FakeSonarr:
        def __init__(self):
            self.profiles = [{
                "id": 1,
                "name": "Any",
                "upgradeAllowed": True,
                "cutoff": 3,
                "items": [
                    {"id": 1, "quality": {"id": 1, "name": "HDTV-720p", "resolution": 720}, "allowed": True},
                    {"id": 2, "quality": {"id": 2, "name": "WEBDL-1080p", "resolution": 1080}, "allowed": True},
                    {"id": 3, "quality": {"id": 3, "name": "Bluray-2160p", "resolution": 2160}, "allowed": True},
                ],
                "formatItems": [],
                "minFormatScore": 0,
                "cutoffFormatScore": 0,
                "minUpgradeFormatScore": 1,
            }]
            self.custom_formats = []
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/qualityprofile" and method == "GET":
                return self.profiles
            if path == "/qualityprofile" and method == "POST":
                created = {"id": len(self.profiles) + 1, **copy.deepcopy(data)}
                self.profiles.append(created)
                return created
            if path == "/customformat" and method == "GET":
                return self.custom_formats
            if path == "/customformat/schema" and method == "GET":
                return [{
                    "name": "Language",
                    "implementation": "LanguageSpecification",
                    "implementationName": "Language",
                    "fields": [
                        {"name": "value", "value": -1, "type": "select"},
                        {"name": "exceptLanguage", "value": False, "type": "checkbox"},
                    ],
                }]
            if path == "/customformat" and method == "POST":
                created = {**copy.deepcopy(data), "id": 10}
                self.custom_formats.append(created)
                return created
            return {}

    def test_creates_portuguese_profiles_and_reuses_custom_format_idempotently(self):
        fake = self.FakeSonarr()

        MODULE.ensure_sonarr_language_profiles(fake)
        MODULE.ensure_sonarr_language_profiles(fake)

        created_profiles = [
            item for item in fake.profiles
            if item["name"].startswith("Português (Brasil) - ")
        ]
        self.assertEqual(
            [item["name"] for item in created_profiles],
            ["Português (Brasil) - 1080p", "Português (Brasil) - 4K"],
        )
        self.assertEqual(len(fake.custom_formats), 1)

        custom_format = fake.custom_formats[0]
        self.assertEqual(custom_format["name"], "Jelly Stack - Portuguese Audio")
        language_ids = {
            next(field["value"] for field in item["fields"] if field["name"] == "value")
            for item in custom_format["specifications"]
        }
        self.assertEqual(language_ids, {18, 33})
        self.assertTrue(
            all(
                isinstance(item["fields"], list)
                and item["implementation"] == "LanguageSpecification"
                for item in custom_format["specifications"]
            )
        )

        hd, uhd = created_profiles
        for profile in created_profiles:
            self.assertEqual(profile["formatItems"], [{
                "format": 10,
                "name": "Jelly Stack - Portuguese Audio",
                "score": 100,
            }])
            self.assertEqual(profile["minFormatScore"], 100)
            self.assertEqual(profile["cutoffFormatScore"], 100)
        self.assertEqual(
            [item["allowed"] for item in hd["items"]],
            [True, True, False],
        )
        self.assertTrue(all(item["allowed"] for item in uhd["items"]))
        self.assertEqual(fake.profiles[0]["name"], "Any")


class LibraryProvisioningTests(unittest.TestCase):
    class FakeSeerr:
        def __init__(self, libraries):
            self.libraries = libraries
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/settings/jellyfin/library":
                return self.libraries
            return {}

    def test_enables_only_the_two_stack_libraries(self):
        fake = self.FakeSeerr(
            [
                {"id": "movies-id", "name": "Movies", "enabled": False},
                {"id": "tv-id", "name": "TV Shows", "enabled": False},
                {"id": "documentaries-id", "name": "Documentaries", "enabled": False},
            ]
        )

        MODULE.configure_seerr_libraries(fake)

        self.assertEqual(
            fake.calls,
            [
                ("/settings/jellyfin/library/sync", "POST", {}),
                ("/settings/jellyfin/library", "GET", None),
                ("/settings/jellyfin/library/movies-id", "PUT", {"enabled": True}),
                ("/settings/jellyfin/library/tv-id", "PUT", {"enabled": True}),
            ],
        )
        self.assertNotIn(
            ("/settings/jellyfin/library/documentaries-id", "PUT", {"enabled": True}),
            fake.calls,
        )

    def test_fails_when_stack_libraries_are_missing(self):
        fake = self.FakeSeerr(
            [{"id": "other-id", "name": "Documentaries", "enabled": False}]
        )
        with self.assertRaises(MODULE.ApiError):
            MODULE.configure_seerr_libraries(fake)


class SeerrIntegrationTests(unittest.TestCase):
    class FakeSeerr:
        def __init__(self, radarr_instances=None, sonarr_instances=None):
            self.radarr_instances = radarr_instances or []
            self.sonarr_instances = sonarr_instances or []
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/settings/jellyfin/library":
                return [
                    {"id": "movies-id", "name": "Movies", "enabled": True},
                    {"id": "tv-id", "name": "TV Shows", "enabled": True},
                    {"id": "archive-id", "name": "Archive", "enabled": False},
                ]
            if path == "/settings/radarr":
                if method == "GET":
                    return self.radarr_instances
                created = {"id": 20, **(data or {})}
                self.radarr_instances.append(created)
                return created
            if path.startswith("/settings/radarr/") and method == "PUT":
                instance_id = int(path.rsplit("/", 1)[1])
                index = next(i for i, item in enumerate(self.radarr_instances) if item["id"] == instance_id)
                self.radarr_instances[index] = {"id": instance_id, **copy.deepcopy(data)}
                return self.radarr_instances[index]
            if path == "/settings/sonarr":
                if method == "GET":
                    return self.sonarr_instances
                created = {"id": 30, **(data or {})}
                self.sonarr_instances.append(created)
                return created
            if path.startswith("/settings/sonarr/") and method == "PUT":
                instance_id = int(path.rsplit("/", 1)[1])
                index = next(i for i, item in enumerate(self.sonarr_instances) if item["id"] == instance_id)
                self.sonarr_instances[index] = {"id": instance_id, **copy.deepcopy(data)}
                return self.sonarr_instances[index]
            if path == "/settings/radarr/test":
                return {
                    "profiles": [{"id": 1, "name": "Any"}],
                    "rootFolders": [{"path": "/data/media/movies"}],
                }
            if path == "/settings/sonarr/test":
                return {
                    "profiles": [
                        {"id": 2, "name": "Any"},
                        {"id": 42, "name": "Português (Brasil) - 1080p"},
                    ],
                    "rootFolders": [{"path": "/data/media/tv"}],
                    "languageProfiles": [{"id": 1, "name": "English"}],
                }
            if path == "/settings/public":
                return {"initialized": True}
            return {}

    def test_adds_local_apps_without_replacing_existing_defaults(self):
        fake = self.FakeSeerr(
            radarr_instances=[
                {
                    "id": 1,
                    "name": "Radarr",
                    "hostname": "remote-radarr",
                    "port": 7878,
                    "isDefault": True,
                }
            ],
            sonarr_instances=[
                {
                    "id": 2,
                    "name": "Sonarr",
                    "hostname": "remote-sonarr",
                    "port": 8989,
                    "isDefault": True,
                }
            ],
        )

        MODULE.configure_seerr(fake, "radarr-key", "sonarr-key")

        radarr_create = next(
            call for call in fake.calls
            if call[0] == "/settings/radarr" and call[1] == "POST"
        )[2]
        sonarr_create = next(
            call for call in fake.calls
            if call[0] == "/settings/sonarr" and call[1] == "POST"
        )[2]

        self.assertEqual(radarr_create["hostname"], "radarr")
        self.assertEqual(radarr_create["activeDirectory"], "/data/media/movies")
        self.assertFalse(radarr_create["preventSearch"])
        self.assertEqual(radarr_create["name"], "Radarr (Jelly Stack)")
        self.assertFalse(radarr_create["isDefault"])

        self.assertEqual(sonarr_create["hostname"], "sonarr")
        self.assertEqual(sonarr_create["activeDirectory"], "/data/media/tv")
        self.assertFalse(sonarr_create["preventSearch"])
        self.assertEqual(sonarr_create["name"], "Sonarr (Jelly Stack)")
        self.assertEqual(sonarr_create["activeProfileId"], 42)
        self.assertEqual(sonarr_create["activeLanguageProfileId"], 1)
        self.assertFalse(sonarr_create["isDefault"])

    def test_does_not_duplicate_stack_apps_already_configured(self):
        fake = self.FakeSeerr(
            radarr_instances=[
                {
                    "id": 10, "hostname": "radarr", "port": 7878,
                    "apiKey": "radarr-key", "preventSearch": False,
                    "isDefault": True,
                }
            ],
            sonarr_instances=[
                {
                    "id": 11, "hostname": "sonarr", "port": 8989,
                    "apiKey": "sonarr-key", "preventSearch": False,
                    "isDefault": True,
                }
            ],
        )

        MODULE.configure_seerr(fake, "radarr-key", "sonarr-key")

        self.assertFalse(
            any(path.endswith("/test") for path, _, _ in fake.calls)
        )
        self.assertFalse(
            any(
                method == "POST" and path in {"/settings/radarr", "/settings/sonarr"}
                for path, method, _ in fake.calls
            )
        )

    def test_repairs_existing_instances_to_use_current_api_keys_and_automatic_search(self):
        fake = self.FakeSeerr(
            radarr_instances=[
                {
                    "id": 10, "name": "Radarr", "hostname": "radarr", "port": 7878,
                    "apiKey": "old-radarr-key", "preventSearch": True,
                    "activeProfileId": 7, "activeDirectory": "/custom/movies",
                    "isDefault": True,
                }
            ],
            sonarr_instances=[
                {
                    "id": 11, "name": "Sonarr", "hostname": "sonarr", "port": 8989,
                    "apiKey": "old-sonarr-key", "preventSearch": True,
                    "activeProfileId": 8, "activeDirectory": "/custom/tv",
                    "isDefault": True,
                }
            ],
        )

        MODULE.configure_seerr(fake, "radarr-key", "sonarr-key")

        radarr_update = next(
            call for call in fake.calls
            if call[0] == "/settings/radarr/10" and call[1] == "PUT"
        )[2]
        sonarr_update = next(
            call for call in fake.calls
            if call[0] == "/settings/sonarr/11" and call[1] == "PUT"
        )[2]
        self.assertNotIn("id", radarr_update)
        self.assertNotIn("id", sonarr_update)
        self.assertEqual(radarr_update["apiKey"], "radarr-key")
        self.assertEqual(sonarr_update["apiKey"], "sonarr-key")
        self.assertFalse(radarr_update["preventSearch"])
        self.assertFalse(sonarr_update["preventSearch"])
        self.assertEqual(radarr_update["activeDirectory"], "/custom/movies")
        self.assertEqual(sonarr_update["activeDirectory"], "/custom/tv")
        self.assertFalse(
            any(path.endswith("/test") for path, _, _ in fake.calls)
        )
        self.assertFalse(
            any(
                method == "POST" and path in {"/settings/radarr", "/settings/sonarr"}
                for path, method, _ in fake.calls
            )
        )

    def test_rejects_test_response_without_expected_root_folder(self):
        with self.assertRaises(MODULE.ApiError):
            MODULE.first_root_folder(
                {"rootFolders": [{"path": "/wrong/path"}]},
                "/data/media/movies",
            )


class ProwlarrIntegrationTests(unittest.TestCase):
    class FakeProwlarr:
        def __init__(self):
            self.calls = []
            self.existing = [
                {
                    "id": 5,
                    "name": "Radarr",
                    "implementation": "Radarr",
                    "fields": [
                        {"name": "baseUrl", "value": "http://remote-radarr:7878"},
                        {"name": "apiKey", "value": "remote-key"},
                    ],
                }
            ]
            self.schemas = [
                {
                    "implementation": implementation,
                    "fields": [
                        {"name": "baseUrl", "value": ""},
                        {"name": "prowlarrUrl", "value": ""},
                        {"name": "apiKey", "value": ""},
                        {"name": "authUsername", "value": ""},
                        {"name": "authPassword", "value": ""},
                    ],
                }
                for implementation in ("Radarr", "Sonarr")
            ]

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/applications":
                if method == "GET":
                    return self.existing
                self.existing.append(data)
                return data
            if path == "/applications/schema":
                return self.schemas
            return {}

    def test_adds_stack_apps_even_when_other_servers_exist(self):
        fake = self.FakeProwlarr()
        MODULE.ensure_prowlarr_apps(fake, "prowlarr-key", "radarr-key", "sonarr-key")

        created = [
            payload for path, method, payload in fake.calls
            if path == "/applications" and method == "POST"
        ]
        self.assertEqual(len(created), 2)
        radarr = next(item for item in created if item["implementation"] == "Radarr")
        sonarr = next(item for item in created if item["implementation"] == "Sonarr")
        self.assertEqual(radarr["name"], "Radarr (Jelly Stack)")
        self.assertEqual(radarr["syncLevel"], "fullSync")
        self.assertEqual(sonarr["syncLevel"], "fullSync")
        self.assertEqual(
            MODULE.schema_field_value(radarr, "baseUrl"),
            "http://radarr:7878",
        )
        self.assertEqual(
            MODULE.schema_field_value(sonarr, "baseUrl"),
            "http://sonarr:8989",
        )

    def test_repairs_existing_stack_app_and_enables_full_indexer_sync(self):
        fake = self.FakeProwlarr()
        fake.existing = [
            {
                "id": 18,
                "name": "Radarr",
                "implementation": "Radarr",
                "enable": False,
                "syncLevel": "disabled",
                "fields": [
                    {"name": "baseUrl", "value": "http://radarr:7878"},
                    {"name": "prowlarrUrl", "value": "http://old-prowlarr:9696"},
                    {"name": "apiKey", "value": "stale-key"},
                    {"name": "authUsername", "value": "old-user"},
                    {"name": "authPassword", "value": "old-password"},
                ],
            }
        ]
        MODULE.ensure_prowlarr_apps(fake, "prowlarr-key", "radarr-key", "sonarr-key")
        update = next(
            call for call in fake.calls
            if call[0] == "/applications/18" and call[1] == "PUT"
        )
        resource = update[2]
        values = {field["name"]: field["value"] for field in resource["fields"]}
        self.assertEqual(resource["syncLevel"], "fullSync")
        self.assertTrue(resource["enable"])
        self.assertEqual(values["apiKey"], "radarr-key")
        self.assertEqual(values["authUsername"], MODULE.USERNAME)
        self.assertEqual(values["authPassword"], MODULE.PASSWORD)
        self.assertEqual(values["prowlarrUrl"], "http://prowlarr:9696")
        self.assertTrue(
            any(call[0] == "/applications/test" and call[1] == "POST" for call in fake.calls)
        )

    def test_does_not_duplicate_existing_stack_apps(self):
        fake = self.FakeProwlarr()
        for implementation, base_url in (
            ("Radarr", "http://radarr:7878"),
            ("Sonarr", "http://sonarr:8989"),
        ):
            fake.existing.append(
                {
                    "id": len(fake.existing) + 1,
                    "name": implementation,
                    "implementation": implementation,
                    "enable": True,
                    "syncLevel": "fullSync",
                    "fields": [
                        {"name": "baseUrl", "value": base_url},
                        {"name": "prowlarrUrl", "value": "http://prowlarr:9696"},
                        {"name": "apiKey", "value": "radarr-key" if implementation == "Radarr" else "sonarr-key"},
                        {"name": "authUsername", "value": MODULE.USERNAME},
                        {"name": "authPassword", "value": MODULE.PASSWORD},
                    ],
                }
            )

        MODULE.ensure_prowlarr_apps(fake, "prowlarr-key", "radarr-key", "sonarr-key")
        creates = [
            call for call in fake.calls
            if call[0] == "/applications" and call[1] == "POST"
        ]
        updates = [
            call for call in fake.calls
            if call[0].startswith("/applications/") and call[1] == "PUT"
        ]
        self.assertEqual(creates, [])
        self.assertEqual(len(updates), 2)
        self.assertTrue(
            all(call[2]["syncLevel"] == "fullSync" for call in updates)
        )
        self.assertEqual(
            sum(1 for call in fake.calls if call[0] == "/applications/test"), 2
        )


class InternetArchiveIndexerTests(unittest.TestCase):
    class FakeProwlarr:
        def __init__(self, existing=None, test_error=False):
            self.existing = list(existing or [])
            self.test_error = test_error
            self.calls = []
            self.schemas = [{
                "name": "Internet Archive",
                "definitionName": "internetarchive",
                "implementation": "Cardigann",
                "enable": False,
                "fields": [{"name": "definitionFile", "value": "internetarchive"}],
            }]

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/indexer":
                if method == "GET":
                    return self.existing
                self.existing.append(data)
                return data
            if path == "/indexer/schema":
                return self.schemas
            if path == "/indexer/test" and self.test_error:
                raise MODULE.ApiError("POST /indexer/test returned HTTP 400")
            return {}

    def test_skips_optional_indexer_when_live_test_fails(self):
        fake = self.FakeProwlarr(test_error=True)
        MODULE.ensure_internet_archive_indexer(fake)

        test_calls = [
            call for call in fake.calls
            if call[0] == "/indexer/test" and call[1] == "POST"
        ]
        self.assertEqual(len(test_calls), 1)
        self.assertEqual(test_calls[0][2]["name"], "Internet Archive (Public Domain)")
        self.assertTrue(test_calls[0][2]["enable"])
        self.assertFalse(
            any(path == "/indexer" and method == "POST" for path, method, _ in fake.calls)
        )
        self.assertEqual(fake.existing, [])

    def test_adds_legal_internet_archive_indexer_once(self):
        fake = self.FakeProwlarr()
        MODULE.ensure_internet_archive_indexer(fake)
        MODULE.ensure_internet_archive_indexer(fake)

        created = [
            payload for path, method, payload in fake.calls
            if path == "/indexer" and method == "POST"
        ]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["name"], "Internet Archive (Public Domain)")
        self.assertTrue(created[0]["enable"])
        self.assertIn(("/indexer/test", "POST", created[0]), fake.calls)

class DownloadClientMigrationTests(unittest.TestCase):
    class FakeApi:
        headers = {"X-Api-Key": "test-key"}

        def __init__(self):
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            if path == "/downloadclient":
                return [
                    {
                        "id": 7,
                        "implementation": "Deluge",
                        "enable": False,
                        "fields": [
                            {"name": "host", "value": "deluge"},
                            {"name": "port", "value": 8112},
                            {"name": "password", "value": "stale-password"},
                            {"name": "useSsl", "value": False},
                            {"name": "urlBase", "value": ""},
                            {"name": "movieCategory", "value": "old-movies"},
                            {"name": "tvCategory", "value": "old-tv"},
                        ],
                    }
                ]
            return {}

    def test_updates_existing_local_client_when_vpn_mode_changes(self):
        fake = self.FakeApi()
        previous_host = MODULE.DELUGE_HOST
        try:
            MODULE.DELUGE_HOST = "gluetun"
            MODULE.ensure_download_client("radarr", fake, "test-password")
        finally:
            MODULE.DELUGE_HOST = previous_host

        update = next(call for call in fake.calls if call[0] == "/downloadclient/7")
        self.assertEqual(update[1], "PUT")
        values = {field["name"]: field["value"] for field in update[2]["fields"]}
        self.assertEqual(values["host"], "gluetun")
        self.assertEqual(values["password"], "test-password")
        self.assertEqual(values["movieCategory"], "radarr")
        self.assertEqual(values["port"], 8112)
        self.assertTrue(update[2]["enable"])
        self.assertTrue(any(call[0] == "/downloadclient/test" for call in fake.calls))


class DelugeLabelBootstrapTests(unittest.TestCase):
    class FakeDelugeApi:
        def __init__(self, enabled_plugins=None, labels=None, connected=False, hosts=None):
            self.enabled_plugins = list(enabled_plugins or [])
            self.labels = list(labels or [])
            self.connected = connected
            self.hosts = hosts if hosts is not None else [
                ["local-host-id", "127.0.0.1", 58846, "localclient"]
            ]
            self.calls = []

        def request(self, path, method="GET", data=None, headers=None, params=None):
            self.calls.append((path, method, data))
            rpc_method = data["method"]
            rpc_params = data.get("params", [])
            if rpc_method == "auth.login":
                return {"result": rpc_params[0] == "stack-password"}
            if rpc_method == "web.connected":
                return {"result": self.connected}
            if rpc_method == "web.get_hosts":
                return {"result": self.hosts}
            if rpc_method == "web.connect":
                self.connected = rpc_params[0] == "local-host-id"
                return {"result": ["core.get_enabled_plugins"] if self.connected else None}
            if rpc_method == "core.get_enabled_plugins":
                return {"result": self.enabled_plugins}
            if rpc_method == "core.enable_plugin":
                self.enabled_plugins.append(rpc_params[0])
                return {"result": True}
            if rpc_method == "label.get_labels":
                return {"result": self.labels}
            if rpc_method == "label.add":
                self.labels.append(rpc_params[0])
                return {"result": None}
            return {"result": True}

    def run_with_fake_api(self, fake):
        original_api = MODULE.Api
        try:
            MODULE.Api = lambda *_args, **_kwargs: fake
            MODULE.verify_deluge("stack-password")
        finally:
            MODULE.Api = original_api

    def test_connects_webui_to_local_daemon_before_core_rpc(self):
        fake = self.FakeDelugeApi()
        self.run_with_fake_api(fake)

        rpc_methods = [
            call[2]["method"] for call in fake.calls if call[2] is not None
        ]
        self.assertIn("web.connected", rpc_methods)
        self.assertIn("web.get_hosts", rpc_methods)
        self.assertIn("web.connect", rpc_methods)
        self.assertTrue(fake.connected)
        self.assertLess(
            rpc_methods.index("web.connect"),
            rpc_methods.index("core.get_enabled_plugins"),
        )

    def test_does_not_reconnect_when_webui_is_already_connected(self):
        fake = self.FakeDelugeApi(connected=True)
        self.run_with_fake_api(fake)

        rpc_methods = [
            call[2]["method"] for call in fake.calls if call[2] is not None
        ]
        self.assertNotIn("web.get_hosts", rpc_methods)
        self.assertNotIn("web.connect", rpc_methods)

    def test_reports_missing_local_daemon_host(self):
        fake = self.FakeDelugeApi(hosts=[])

        with self.assertRaisesRegex(MODULE.ApiError, "no configured daemon hosts"):
            self.run_with_fake_api(fake)

    def test_enables_label_plugin_and_creates_arr_categories(self):
        fake = self.FakeDelugeApi()
        self.run_with_fake_api(fake)

        self.assertIn("Label", fake.enabled_plugins)
        self.assertEqual(set(fake.labels), {"radarr", "tv-sonarr"})
        added = [
            call[2]["params"][0]
            for call in fake.calls
            if call[2]["method"] == "label.add"
        ]
        self.assertEqual(added, ["radarr", "tv-sonarr"])

    def test_preserves_custom_labels_and_adds_only_missing_arr_category(self):
        fake = self.FakeDelugeApi(
            enabled_plugins=["Label"],
            labels=["custom", "radarr"],
        )
        self.run_with_fake_api(fake)

        self.assertEqual(set(fake.labels), {"custom", "radarr", "tv-sonarr"})
        added = [
            call[2]["params"][0]
            for call in fake.calls
            if call[2]["method"] == "label.add"
        ]
        self.assertEqual(added, ["tv-sonarr"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

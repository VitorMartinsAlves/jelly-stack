#!/usr/bin/env python3
"""Idempotent first-boot provisioning for Jelly Stack."""

from __future__ import annotations

import copy
import http.cookiejar
import os
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from stack_api import Api, ApiError, arr_request
from stack_deluge import verify_deluge as provision_deluge
from stack_addons import configure_bazarr, configure_qbittorrent
from stack_profiles import ensure_radarr_language_profiles, ensure_sonarr_language_profiles


USERNAME = os.environ.get("STACK_ADMIN_USERNAME", "admin")
PASSWORD = os.environ["STACK_ADMIN_PASSWORD"]
RADARR_PASSWORD = os.environ.get("RADARR_ADMIN_PASSWORD") or PASSWORD
SONARR_PASSWORD = os.environ.get("SONARR_ADMIN_PASSWORD") or PASSWORD
PROWLARR_PASSWORD = os.environ.get("PROWLARR_ADMIN_PASSWORD") or PASSWORD
DELUGE_PASSWORD = os.environ.get("DELUGE_ADMIN_PASSWORD") or PASSWORD
SEERR_ADMIN_EMAIL = os.environ.get("SEERR_ADMIN_EMAIL", "admin@localhost")
JELLYFIN_UI_CULTURE = os.environ.get("JELLYFIN_UI_CULTURE", "pt-BR")
JELLYFIN_METADATA_COUNTRY = os.environ.get("JELLYFIN_METADATA_COUNTRY", "BR")
JELLYFIN_METADATA_LANGUAGE = os.environ.get("JELLYFIN_METADATA_LANGUAGE", "pt-BR")
MEDIA_LANGUAGE = os.environ.get("MEDIA_LANGUAGE", "pt-BR")
DEFAULT_QUALITY_PROFILE = os.environ.get("DEFAULT_QUALITY_PROFILE") or (
    "Português (Brasil) - 1080p" if MEDIA_LANGUAGE == "pt-BR" else "HD-1080p"
)
TIMEOUT = max(60, int(os.environ.get("BOOTSTRAP_TIMEOUT", "600")))
BOOTSTRAP_DEADLINE = time.monotonic() + TIMEOUT
VPN_ENABLED = os.environ.get("VPN_ENABLED", "false").lower() == "true"
DELUGE_HOST = "gluetun" if VPN_ENABLED else "deluge"
DELUGE_AUTO_CONFIGURE = os.environ.get("DELUGE_AUTO_CONFIGURE", "true") == "true"
DOWNLOAD_CLIENT = os.environ.get("DOWNLOAD_CLIENT", "deluge")
QBITTORRENT_PASSWORD = os.environ.get("QBITTORRENT_ADMIN_PASSWORD") or PASSWORD
BAZARR_PASSWORD = os.environ.get("BAZARR_ADMIN_PASSWORD") or PASSWORD
CONFIG = Path(os.environ.get("CONFIG_ROOT", "/config"))
SERVICES = {
    "radarr": ("http://radarr:7878", "radarr", 7878, "/api/v3"),
    "sonarr": ("http://sonarr:8989", "sonarr", 8989, "/api/v3"),
    "prowlarr": ("http://prowlarr:9696", "prowlarr", 9696, "/api/v1"),
}


def wait_until(label: str, callback, timeout: int = TIMEOUT):
    deadline = min(BOOTSTRAP_DEADLINE, time.monotonic() + timeout)
    last_error = "service did not become ready"
    while time.monotonic() < deadline:
        try:
            result = callback()
            if result is not None:
                return result
        except Exception as error:  # retry until a service is ready
            last_error = str(error)
        time.sleep(3)
    raise ApiError(f"Timeout waiting for {label}: {last_error}")


def read_api_key(service: str) -> str:
    xml_path = CONFIG / service / "config.xml"

    def load() -> str | None:
        if not xml_path.exists():
            return None
        root = ET.parse(xml_path).getroot()
        node = root.find("ApiKey")
        value = node.text.strip() if node is not None and node.text else ""
        return value or None

    return wait_until(f"{service} API key", load)


def arr_api(service: str, api_key: str) -> Api:
    base, _, _, api_path = SERVICES[service]
    api = Api(f"{base}{api_path}")
    api.headers = {"X-Api-Key": api_key}
    return api


def ensure_app_credentials(api: Api, password: str = PASSWORD) -> None:
    """Synchronize the UI account through the supported host-config API."""
    resource = arr_request(api, "/config/host")
    if not isinstance(resource, dict):
        raise ApiError("Servarr host configuration endpoint returned an invalid response")

    payload = copy.deepcopy(resource)
    payload.update(
        {
            "username": USERNAME,
            "password": password,
            "passwordConfirmation": password,
            "authenticationMethod": "Forms",
            "authenticationRequired": "Enabled",
        }
    )
    arr_request(api, "/config/host/1", "PUT", payload)


def preferred_profile(response: dict, name: str) -> dict:
    profiles = response.get("profiles") or []
    selected = next(
        (profile for profile in profiles
         if str(profile.get("name", "")).casefold() == name.casefold()),
        None,
    )
    if selected:
        return selected
    return first_profile(response)


def ensure_root_folder(api: Api, path: str) -> None:
    folders = arr_request(api, "/rootfolder")
    if any(item.get("path", "").rstrip("/") == path.rstrip("/") for item in folders):
        return
    arr_request(api, "/rootfolder", "POST", {"path": path})


def schema_object(api: Api, endpoint: str, implementation: str) -> dict:
    schemas = arr_request(api, endpoint)
    for item in schemas:
        if str(item.get("implementation", "")).lower() == implementation.lower():
            return copy.deepcopy(item)
    raise ApiError(f"API schema does not expose implementation {implementation} at {endpoint}")


def set_schema_fields(
    schema: dict, values: dict[str, Any], required: set[str] | None = None
) -> dict:
    fields = schema.get("fields")
    required_fields = required if required is not None else set(values)
    if isinstance(fields, list):
        found = set()
        for field in fields:
            name = str(field.get("name", ""))
            if name in values:
                field["value"] = values[name]
                found.add(name)
    elif isinstance(fields, dict):
        found = set(fields)
        fields.update({name: value for name, value in values.items() if name in found})
    else:
        raise ApiError("Application schema has no configurable fields")

    missing = required_fields - found
    if missing:
        raise ApiError(f"Schema is missing required fields: {', '.join(sorted(missing))}")
    return schema


def schema_field_value(resource: dict, field_name: str) -> Any:
    fields = resource.get("fields")
    if isinstance(fields, list):
        return next(
            (field.get("value") for field in fields if field.get("name") == field_name),
            None,
        )
    if isinstance(fields, dict):
        return fields.get(field_name)
    return None


def unique_resource_name(base_name: str, resources: list[dict]) -> str:
    existing_names = {
        str(resource.get("name", "")).casefold()
        for resource in resources
    }
    if base_name.casefold() not in existing_names:
        return base_name

    candidate = f"{base_name} (Jelly Stack)"
    suffix = 2
    while candidate.casefold() in existing_names:
        candidate = f"{base_name} (Jelly Stack {suffix})"
        suffix += 1
    return candidate


def has_instance(resources: list[dict], hostname: str, port: int) -> bool:
    return any(
        str(resource.get("hostname", "")).casefold() == hostname.casefold()
        and int(resource.get("port") or 0) == port
        for resource in resources
    )


def first_root_folder(response: dict, expected_path: str) -> str:
    folders = response.get("rootFolders") or []
    expected = expected_path.rstrip("/")
    for folder in folders:
        path = str(folder.get("path", "")).rstrip("/")
        if path == expected:
            return str(folder["path"])
    raise ApiError(f"Seerr did not return the expected root folder {expected_path}")


def ensure_download_client(service: str, api: Api, password: str) -> None:
    existing = arr_request(api, "/downloadclient")
    local_deluge = next(
        (
            item for item in existing
            if str(item.get("implementation", "")).casefold() == "deluge"
            and str(schema_field_value(item, "host") or "").casefold()
            in {"deluge", "gluetun"}
            and int(schema_field_value(item, "port") or 0) == 8112
        ),
        None,
    )

    category = "movieCategory" if service == "radarr" else "tvCategory"
    deluge_values = {
        "host": DELUGE_HOST,
        "port": 8112,
        "password": password,
        "useSsl": False,
        "urlBase": "",
        category: "radarr" if service == "radarr" else "tv-sonarr",
    }
    required = {"host", "port", "password", category}

    if local_deluge is not None:
        client_id = local_deluge.get("id")
        if not client_id:
            raise ApiError("Existing local Deluge client has no ID and cannot be repaired")
        resource = copy.deepcopy(local_deluge)
        resource["enable"] = True
        resource = set_schema_fields(resource, deluge_values, required=required)
        arr_request(api, "/downloadclient/test", "POST", resource)
        arr_request(api, f"/downloadclient/{client_id}", "PUT", resource)
        return

    resource = schema_object(api, "/downloadclient/schema", "Deluge")
    resource.update(
        {
            "name": unique_resource_name("Deluge", existing),
            "enable": True,
            "protocol": "torrent",
            "priority": 1,
        }
    )
    resource = set_schema_fields(resource, deluge_values, required=required)
    arr_request(api, "/downloadclient/test", "POST", resource)
    arr_request(api, "/downloadclient", "POST", resource)


def ensure_qbittorrent_client(service: str, api: Api, password: str) -> None:
    existing = arr_request(api, "/downloadclient")
    local = next((item for item in existing
                  if str(item.get("implementation", "")).casefold() == "qbittorrent"
                  and str(schema_field_value(item, "host") or "").casefold() in {"qbittorrent", "gluetun"}
                  and int(schema_field_value(item, "port") or 0) == 8080), None)
    category = "movieCategory" if service == "radarr" else "tvCategory"
    values = {"host": "gluetun" if VPN_ENABLED else "qbittorrent", "port": 8080,
              "username": "admin", "password": password, "useSsl": False, "urlBase": "",
              category: "radarr-qbit" if service == "radarr" else "sonarr-qbit"}
    resource = copy.deepcopy(local) if local else schema_object(api, "/downloadclient/schema", "QBittorrent")
    resource = set_schema_fields(resource, values, required={"host", "port", "username", "password", category})
    resource["enable"] = True
    if not local:
        resource.update({"name": unique_resource_name("qBittorrent (Jelly Stack)", existing),
                         "protocol": "torrent", "priority": 1})
    arr_request(api, "/downloadclient/test", "POST", resource)
    if local:
        arr_request(api, f"/downloadclient/{local['id']}", "PUT", resource)
    else:
        arr_request(api, "/downloadclient", "POST", resource)
    # Don't delete old clients or change third-party clients. Retain queued downloads.
    for item in existing:
        if (str(item.get("implementation", "")).casefold() == "deluge"
                and str(schema_field_value(item, "host") or "").casefold() in {"deluge", "gluetun"}
                and int(schema_field_value(item, "port") or 0) == 8112 and item.get("enable")):
            disabled = copy.deepcopy(item)
            disabled["enable"] = False
            arr_request(api, f"/downloadclient/{item['id']}", "PUT", disabled)


def ensure_internet_archive_indexer(prowlarr: Api) -> None:
    """Add the legal public-domain Internet Archive source when supported."""
    existing = arr_request(prowlarr, "/indexer")
    if any(
        str(item.get("definitionName", "")).casefold() == "internetarchive"
        or str(item.get("name", "")).casefold() == "internet archive (public domain)"
        for item in existing
    ):
        return

    schemas = arr_request(prowlarr, "/indexer/schema")
    schema = next(
        (
            copy.deepcopy(item)
            for item in schemas
            if str(item.get("definitionName", "")).casefold() == "internetarchive"
        ),
        None,
    )
    if schema is None:
        print("AVISO: definição opcional do Internet Archive indisponível no Prowlarr.", file=sys.stderr)
        return

    schema.update({
        "name": "Internet Archive (Public Domain)",
        "enable": True,
        "priority": 25,
    })
    # Indexer reachability depends on the remote service and the CI runner's
    # network. A failed live test must not block the rest of the media stack.
    try:
        arr_request(prowlarr, "/indexer/test", "POST", schema)
        arr_request(prowlarr, "/indexer", "POST", schema)
    except ApiError as error:
        print(
            "AVISO: Internet Archive não foi adicionado porque o teste do "
            f"Prowlarr ou a criação falhou: {error}",
            file=sys.stderr,
        )
        return



def ensure_prowlarr_apps(prowlarr: Api, prowlarr_key: str, radarr_key: str, sonarr_key: str):
    existing = arr_request(prowlarr, "/applications")
    schemas = arr_request(prowlarr, "/applications/schema")
    desired = (
        ("Radarr", "http://radarr:7878", radarr_key),
        ("Sonarr", "http://sonarr:8989", sonarr_key),
    )
    for implementation, base_url, key in desired:
        local_app = next(
            (
                item for item in existing
                if str(item.get("implementation", "")).casefold() == implementation.casefold()
                and str(schema_field_value(item, "baseUrl") or "").rstrip("/").casefold()
                == base_url.rstrip("/").casefold()
            ),
            None,
        )
        field_values = {
            "baseUrl": base_url,
            "prowlarrUrl": "http://prowlarr:9696",
            "apiKey": key,
            "authUsername": USERNAME,
            "authPassword": RADARR_PASSWORD if implementation == "Radarr" else SONARR_PASSWORD,
        }
        required = {
            "baseUrl", "prowlarrUrl", "apiKey",
            "authUsername", "authPassword",
        }

        if local_app is not None:
            app_id = local_app.get("id")
            if not app_id:
                raise ApiError(f"Existing local {implementation} application has no ID")
            resource = copy.deepcopy(local_app)
            resource = set_schema_fields(resource, field_values, required=required)
            resource.update({"enable": True, "syncLevel": "fullSync"})
            arr_request(prowlarr, "/applications/test", "POST", resource)
            arr_request(prowlarr, f"/applications/{app_id}", "PUT", resource)
            continue

        schema = next(
            (copy.deepcopy(item) for item in schemas
             if str(item.get("implementation", "")).lower() == implementation.lower()),
            None,
        )
        if schema is None:
            raise ApiError(f"Prowlarr schema does not expose {implementation}")
        schema = set_schema_fields(schema, field_values, required=required)
        schema.update(
            {
                "name": unique_resource_name(implementation, existing),
                "implementation": implementation,
                "enable": True,
                "syncLevel": "fullSync",
            }
        )
        arr_request(prowlarr, "/applications/test", "POST", schema)
        created = arr_request(prowlarr, "/applications", "POST", schema)
        existing.append(created if isinstance(created, dict) else schema)


def jellyfin_auth_header(token: str = "") -> dict[str, str]:
    # Jellyfin 12 disables legacy X-Emby-Authorization by default and
    # requires App/DeviceName in the standard Authorization header.
    # Keep Client/Device aliases too for compatibility with older servers.
    auth = (
        'MediaBrowser App="Jelly Stack Bootstrap", '
        'DeviceName="Docker", DeviceId="jelly-stack-bootstrap", Version="1.0.0", '
        'Client="Jelly Stack Bootstrap", Device="Docker"'
    )
    if token:
        auth += f', Token="{token}"'
    return {"Authorization": auth}


def ensure_jellyfin() -> tuple[str, str]:
    jellyfin = Api("http://jellyfin:8096")
    def login():
        return jellyfin.request(
            "/Users/AuthenticateByName",
            "POST",
            {"Username": USERNAME, "Pw": PASSWORD},
            jellyfin_auth_header(),
        )

    def initialize_or_login():
        public = jellyfin.request("/System/Info/Public")
        if not isinstance(public, dict):
            return None
        # Some versions expose a stale or absent wizard flag while loading.
        # Never reset an existing account merely because the public flag is false.
        if public.get("StartupWizardCompleted") is True:
            return login()
        try:
            jellyfin.request("/Startup/User")
        except ApiError as error:
            if error.status not in (401, 403, 404):
                raise
            # The startup endpoints are closed on an initialized server.
            return login()

        # The startup endpoint is open. Verify the account before completing
        # the wizard; an interrupted setup may already have created the user.
        try:
            jellyfin.request(
                "/Startup/User", "POST",
                {"Name": USERNAME, "Password": PASSWORD},
            )
        except ApiError as error:
            if error.status not in (400, 401, 403, 404, 409):
                raise
        try:
            jellyfin.request(
                "/Startup/Configuration", "POST",
                {
                    "ServerName": "Jelly Stack",
                    "UICulture": JELLYFIN_UI_CULTURE,
                    "MetadataCountryCode": JELLYFIN_METADATA_COUNTRY,
                    "PreferredMetadataLanguage": JELLYFIN_METADATA_LANGUAGE,
                },
            )
            jellyfin.request("/Startup/Complete", "POST", {})
        except ApiError as error:
            if error.status not in (401, 403, 404):
                raise
        return login()

    authenticated = wait_until("Jellyfin initialization or administrator login", initialize_or_login)
    token = authenticated.get("AccessToken")
    user_id = (authenticated.get("User") or {}).get("Id")
    if not token or not user_id:
        raise ApiError("Jellyfin authentication did not return an administrator token")

    headers = jellyfin_auth_header(token)
    folders = jellyfin.request("/Library/VirtualFolders", headers=headers)
    existing_names = {str(folder.get("Name", "")).casefold() for folder in folders}
    for name, kind, path in (
        ("Movies", "movies", "/media/movies"),
        ("TV Shows", "tvshows", "/media/tv"),
    ):
        if name.casefold() in existing_names:
            continue
        jellyfin.request(
            "/Library/VirtualFolders",
            "POST",
            {},
            headers,
            [
                ("name", name),
                ("collectionType", kind),
                ("paths", path),
                ("refreshLibrary", "false"),
            ],
        )
    return token, user_id


def seerr_login() -> tuple[Api, http.cookiejar.CookieJar]:
    jar = http.cookiejar.CookieJar()
    seerr = Api("http://seerr:5055/api/v1", jar)

    def get_public():
        return seerr.request("/settings/public")

    public = wait_until("Seerr", get_public)
    payload: dict[str, Any] = {"username": USERNAME, "password": PASSWORD}
    if not public.get("initialized", False):
        payload.update(
            {
                "hostname": "jellyfin",
                "port": 8096,
                "useSsl": False,
                "urlBase": "",
                "email": SEERR_ADMIN_EMAIL,
                "serverType": 2,
            }
        )
    seerr.request("/auth/jellyfin", "POST", payload)
    return seerr, jar


def first_profile(response: dict, key: str = "profiles") -> dict:
    values = response.get(key) or []
    if not values:
        raise ApiError(f"Seerr did not receive any {key} from the service")
    return values[0]


def configure_seerr_libraries(seerr: Api) -> None:
    # Only enable the two libraries created by this stack. A user's other
    # disabled Jellyfin libraries must remain disabled across repeated deploys.
    seerr.request("/settings/jellyfin/library/sync", "POST", {})
    libraries = seerr.request("/settings/jellyfin/library")
    if not libraries:
        raise ApiError("Seerr did not discover any Jellyfin libraries")

    desired_names = {"movies", "tv shows"}
    found_names = {
        str(library.get("name", "")).strip().casefold()
        for library in libraries
    }
    missing_names = desired_names - found_names
    if missing_names:
        raise ApiError(
            "Seerr did not discover the stack libraries: "
            + ", ".join(sorted(missing_names))
        )

    for library in libraries:
        name = str(library.get("name", "")).strip().casefold()
        library_id = library.get("id")
        if name not in desired_names or library.get("enabled", False):
            continue
        if not library_id:
            raise ApiError(f"Seerr library {library.get('name', '<unnamed>')} has no ID")
        encoded_id = urllib.parse.quote(str(library_id), safe="")
        seerr.request(
            f"/settings/jellyfin/library/{encoded_id}",
            "PUT",
            {"enabled": True},
        )


def seerr_update_payload(instance: dict[str, Any]) -> dict[str, Any]:
    """Build a Seerr PUT body without the read-only ID supplied in the URL."""
    payload = copy.deepcopy(instance)
    payload.pop("id", None)
    return payload


def configure_seerr(seerr: Api, radarr_key: str, sonarr_key: str) -> None:
    configure_seerr_libraries(seerr)
    radarr_instances = seerr.request("/settings/radarr")
    local_radarr = next(
        (item for item in radarr_instances
         if str(item.get("hostname", "")).casefold() == "radarr"
         and int(item.get("port") or 0) == 7878),
        None,
    )
    if local_radarr is not None:
        instance_id = local_radarr.get("id")
        if instance_id is None:
            raise ApiError("Existing local Seerr Radarr instance has no ID")
        if (
            local_radarr.get("apiKey") != radarr_key
            or local_radarr.get("preventSearch") is not False
        ):
            updated = seerr_update_payload(local_radarr)
            updated["apiKey"] = radarr_key
            updated["preventSearch"] = False
            seerr.request(f"/settings/radarr/{instance_id}", "PUT", updated)
    else:
        test = seerr.request(
            "/settings/radarr/test",
            "POST",
            {"hostname": "radarr", "port": 7878, "apiKey": radarr_key, "useSsl": False, "baseUrl": ""},
        )
        profile = preferred_profile(test, DEFAULT_QUALITY_PROFILE)
        active_directory = first_root_folder(test, "/data/media/movies")
        seerr.request(
            "/settings/radarr",
            "POST",
            {
                "name": unique_resource_name("Radarr", radarr_instances),
                "hostname": "radarr",
                "port": 7878,
                "apiKey": radarr_key,
                "useSsl": False,
                "baseUrl": "",
                "activeProfileId": profile["id"],
                "activeProfileName": profile["name"],
                "activeDirectory": active_directory,
                "is4k": False,
                "minimumAvailability": "released",
                "isDefault": not any(item.get("isDefault", False) for item in radarr_instances),
                "syncEnabled": True,
                "preventSearch": False,
            },
        )

    sonarr_instances = seerr.request("/settings/sonarr")
    local_sonarr = next(
        (item for item in sonarr_instances
         if str(item.get("hostname", "")).casefold() == "sonarr"
         and int(item.get("port") or 0) == 8989),
        None,
    )
    if local_sonarr is not None:
        instance_id = local_sonarr.get("id")
        if instance_id is None:
            raise ApiError("Existing local Seerr Sonarr instance has no ID")
        if (
            local_sonarr.get("apiKey") != sonarr_key
            or local_sonarr.get("preventSearch") is not False
        ):
            updated = seerr_update_payload(local_sonarr)
            updated["apiKey"] = sonarr_key
            updated["preventSearch"] = False
            seerr.request(f"/settings/sonarr/{instance_id}", "PUT", updated)
    else:
        test = seerr.request(
            "/settings/sonarr/test",
            "POST",
            {"hostname": "sonarr", "port": 8989, "apiKey": sonarr_key, "useSsl": False, "baseUrl": ""},
        )
        profile = preferred_profile(test, DEFAULT_QUALITY_PROFILE)
        active_directory = first_root_folder(test, "/data/media/tv")
        payload: dict[str, Any] = {
            "name": unique_resource_name("Sonarr", sonarr_instances),
            "hostname": "sonarr",
            "port": 8989,
            "apiKey": sonarr_key,
            "useSsl": False,
            "baseUrl": "",
            "activeProfileId": profile["id"],
            "activeProfileName": profile["name"],
            "activeDirectory": active_directory,
            "is4k": False,
            "enableSeasonFolders": True,
            "isDefault": not any(item.get("isDefault", False) for item in sonarr_instances),
            "syncEnabled": True,
            "preventSearch": False,
        }
        languages = test.get("languageProfiles") or []
        if languages:
            payload["activeLanguageProfileId"] = languages[0]["id"]
        seerr.request("/settings/sonarr", "POST", payload)

    public = seerr.request("/settings/public")
    if not public.get("initialized", False):
        seerr.request("/settings/initialize", "POST", {})


def verify_deluge(password: str) -> None:
    provision_deluge(password, DELUGE_HOST, Api, wait_until)


def main() -> None:
    ensure_jellyfin()

    radarr_key = read_api_key("radarr")
    sonarr_key = read_api_key("sonarr")
    prowlarr_key = read_api_key("prowlarr")

    radarr = arr_api("radarr", radarr_key)
    sonarr = arr_api("sonarr", sonarr_key)
    prowlarr = arr_api("prowlarr", prowlarr_key)

    wait_until("Radarr API", lambda: arr_request(radarr, "/system/status"))
    wait_until("Sonarr API", lambda: arr_request(sonarr, "/system/status"))
    wait_until("Prowlarr API", lambda: arr_request(prowlarr, "/system/status"))

    # The AUTH__USERNAME/PASSWORD environment keys are not supported by
    # these apps. Their account is configured using the authenticated host API.
    ensure_app_credentials(radarr, RADARR_PASSWORD)
    ensure_app_credentials(sonarr, SONARR_PASSWORD)
    ensure_app_credentials(prowlarr, PROWLARR_PASSWORD)

    ensure_root_folder(radarr, "/data/media/movies")
    ensure_root_folder(sonarr, "/data/media/tv")
    if MEDIA_LANGUAGE == "pt-BR":
        ensure_radarr_language_profiles(radarr)
        ensure_sonarr_language_profiles(sonarr)
    wait_until("Deluge WebUI and download labels", lambda: verify_deluge(DELUGE_PASSWORD) or True)
    if os.environ.get("QBITTORRENT_AUTO_CONFIGURE") == "true":
        configure_qbittorrent(QBITTORRENT_PASSWORD, "gluetun" if VPN_ENABLED else "qbittorrent", wait_until)
    if DOWNLOAD_CLIENT == "qbittorrent":
        ensure_qbittorrent_client("radarr", radarr, QBITTORRENT_PASSWORD)
        ensure_qbittorrent_client("sonarr", sonarr, QBITTORRENT_PASSWORD)
    elif DOWNLOAD_CLIENT == "deluge" and DELUGE_AUTO_CONFIGURE:
        ensure_download_client("radarr", radarr, DELUGE_PASSWORD)
        ensure_download_client("sonarr", sonarr, DELUGE_PASSWORD)
        for api in (radarr, sonarr):
            for item in arr_request(api, "/downloadclient"):
                if (str(item.get("name", "")).startswith("qBittorrent (Jelly Stack)")
                        and str(item.get("implementation", "")).casefold() == "qbittorrent"
                        and item.get("enable")):
                    disabled = copy.deepcopy(item)
                    disabled["enable"] = False
                    arr_request(api, f"/downloadclient/{item['id']}", "PUT", disabled)
    if os.environ.get("BAZARR_AUTO_CONFIGURE") == "true":
        configure_bazarr(BAZARR_PASSWORD, os.environ.get("BAZARR_API_KEY"), radarr_key, sonarr_key, wait_until)
    ensure_prowlarr_apps(prowlarr, prowlarr_key, radarr_key, sonarr_key)
    ensure_internet_archive_indexer(prowlarr)
    active_indexers = [
        item for item in arr_request(prowlarr, "/indexer")
        if item.get("enable", False)
    ]
    torrent_indexers = [
        item for item in active_indexers
        if str(item.get("protocol", "")).casefold() == "torrent"
    ]
    if not torrent_indexers:
        print(
            "AVISO: nenhum indexador de torrents está ativo no Prowlarr. "
            "Solicitações do Seerr podem chegar ao Radarr/Sonarr, mas não haverá "
            "releases para enviar ao Deluge. Adicione indexadores compatíveis no Prowlarr.",
            file=sys.stderr,
        )
    seerr, _ = seerr_login()
    configure_seerr(seerr, radarr_key, sonarr_key)

    # Output is intentionally restricted to the credentials summary. Never log
    # API keys, tokens, request payloads, or service response bodies here.
    print(f"Jellyfin: {USERNAME} / {PASSWORD}")
    print(f"Radarr: {USERNAME} / {RADARR_PASSWORD}")
    print(f"Sonarr: {USERNAME} / {SONARR_PASSWORD}")
    print(f"Prowlarr: {USERNAME} / {PROWLARR_PASSWORD}")
    print(f"Seerr: {USERNAME} / {PASSWORD} (conta Jellyfin)")
    print(f"Deluge: admin / {DELUGE_PASSWORD}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"BOOTSTRAP ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)

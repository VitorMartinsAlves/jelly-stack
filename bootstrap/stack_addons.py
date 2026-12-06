"""Optional add-on API provisioning; no external credentials or logs are emitted."""
import hashlib
import hmac
import http.cookiejar
import json
import urllib.parse
from stack_api import Api, ApiError, arr_request


def bazarr_key(password):
    return hmac.new(password.encode(), b"jelly-stack/bazarr/api/v1", hashlib.sha256).hexdigest()[:32]


def configure_bazarr(password, explicit_key, radarr_key, sonarr_key, wait_until):
    api = Api("http://bazarr:6767/api")
    headers = {"X-API-KEY": explicit_key or bazarr_key(password)}
    settings = wait_until("Bazarr authenticated settings", lambda: api.request("/system/settings", headers=headers))
    if not isinstance(settings, dict):
        raise ApiError("Unexpected Bazarr settings response")
    values = {}
    for app, port, key in (("radarr", 7878, radarr_key), ("sonarr", 8989, sonarr_key)):
        section = settings.get(app) or {}
        # Preserve external/custom connections; refuse silently overwriting them.
        if section.get("ip") not in (None, app, "127.0.0.1", ""):
            raise ApiError(f"Bazarr has an existing external {app} connection; configure it manually")
        values.update({f"settings-general-use_{app}": "true", f"settings-{app}-ip": app,
                       f"settings-{app}-port": str(port), f"settings-{app}-base_url": "/",
                       f"settings-{app}-ssl": "false", f"settings-{app}-apikey": key})
    api.form("/system/settings", values, headers)
    result = api.request("/system/settings", headers=headers)
    for app in ("radarr", "sonarr"):
        if (result.get(app) or {}).get("ip") != app or not (result.get("general") or {}).get("use_" + app):
            raise ApiError(f"Bazarr {app} settings did not persist")


def configure_qbittorrent(password, host, wait_until):
    api = Api(f"http://{host}:8080/api/v2", http.cookiejar.CookieJar())
    headers = {"Referer": f"http://{host}:8080/"}

    def login():
        # Older qBittorrent returns "Ok."; newer releases may return an empty
        # successful body. Verify access to the protected endpoint instead.
        try:
            response = api.form("/auth/login", {"username": "admin", "password": password}, headers)
            if isinstance(response, str) and response.strip().lower() == "fails.":
                return False
            return api.request("/app/preferences", headers=headers)
        except ApiError as error:
            if error.status in (401, 403):
                return False
            raise

    preferences = wait_until("qBittorrent authenticated Web API", login)
    if preferences is False:
        raise ApiError("qBittorrent authentication failed. Verify the existing admin password before retrying.")
    if not isinstance(preferences, dict):
        raise ApiError("Unexpected qBittorrent preferences response")
    expected = {"save_path": "/data/downloads/complete", "temp_path": "/data/downloads/incomplete",
                "temp_path_enabled": True}
    if any(str(preferences.get(key)).rstrip("/") != str(value).rstrip("/") for key, value in expected.items()):
        api.form("/app/setPreferences", {"json": json.dumps(expected)}, headers)
    categories = api.request("/torrents/categories", headers=headers)
    for category in ("radarr-qbit", "sonarr-qbit"):
        if category not in categories:
            api.form("/torrents/createCategory", {"category": category, "savePath": ""}, headers)
    return True

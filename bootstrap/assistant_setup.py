"""One-off internal-network provisioning. Never print credentials or API bodies."""
import json
import os
from pathlib import Path
import sys
import urllib.request

from bootstrap import CONFIG, USERNAME, PASSWORD, jellyfin_auth_header, read_api_key, wait_until
from stack_api import Api, ApiError

STAGE = "initialization"


def stage(label):
    global STAGE
    STAGE = label


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(url):
    client = Api(url)
    client.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    return client


def dedicated_key(jellyfin, headers, name):
    def existing():
        result = jellyfin.request("/Auth/Keys", headers=headers)
        rows = result.get("Items")
        if not isinstance(rows, list):
            raise ValueError("Invalid API key inventory")
        # Jellyfin 12.4 projects API keys into AuthenticationInfo without
        # populating IsActive (a bool that consequently defaults to false).
        # API keys are removed on revocation; verify the token via an actual
        # authenticated request instead of treating IsActive as authoritative.
        matches = [r["AccessToken"] for r in rows if r.get("AppName") == name
                   and r.get("AccessToken") and not r.get("DateRevoked")]
        if len(matches) > 1:
            raise ValueError("Duplicate dedicated key")
        return matches[0] if matches else None
    key = existing()
    if not key:
        jellyfin.request("/Auth/Keys", "POST", headers=headers, params=[("app", name)])
        key = existing()
    if not key:
        raise ValueError("Key unavailable")
    # Exercise the new key, not the administrator session.
    jellyfin.request("/System/Info", headers=jellyfin_auth_header(key))
    return key


def success(result):
    if not isinstance(result, dict) or result.get("code") != 1:
        raise ValueError("Assistant connection operation rejected")


def configure_maintainerr(client, jellyfin_key, user_id, seerr_key, arr_keys):
    stage("Maintainerr existing settings")
    current = client.request("/api/settings")
    if not isinstance(current, dict) or current.get("media_server_type") not in (None, "", "jellyfin", "Jellyfin"):
        raise ValueError("Existing media-server configuration")
    if current.get("download_client_type"):
        raise ValueError("Existing download-client configuration")
    jf = {"jellyfin_url": "http://jellyfin:8096", "jellyfin_api_key": jellyfin_key,
          "jellyfin_user_id": user_id}
    old = client.request("/api/settings/jellyfin")
    if old.get("jellyfin_url") and any(old.get(k) != v for k, v in jf.items()):
        raise ValueError("Existing Jellyfin configuration")
    seerr = {"url": "http://seerr:5055", "api_key": seerr_key}
    old_seerr = client.request("/api/settings/seerr")
    if old_seerr.get("url") and old_seerr != seerr:
        raise ValueError("Existing Seerr configuration")
    planned = {}
    for service, port in (("radarr", 7878), ("sonarr", 8989)):
        desired = {"serverName": "Jelly Stack - " + service.capitalize(),
                   "url": f"http://{service}:{port}", "apiKey": arr_keys[service],
                   "tagExclusions": False}
        rows = client.request("/api/settings/" + service)
        if not isinstance(rows, list) or (rows and (
                len(rows) != 1 or any(rows[0].get(k) != v for k, v in desired.items()))):
            raise ValueError("Existing Arr configuration")
        planned[service] = (desired, bool(rows))
    # All conflicts checked before writes. No rule, collection, deletion or media APIs.
    stage("Maintainerr Jellyfin test/save")
    success(client.request("/api/settings/jellyfin/test", "POST", jf))
    if not old.get("jellyfin_url"):
        success(client.request("/api/settings/jellyfin", "POST", jf))
    for service, (desired, exists) in planned.items():
        stage("Maintainerr " + service + " test/save")
        success(client.request("/api/settings/test/" + service, "POST", desired))
        if not exists:
            success(client.request("/api/settings/" + service, "POST", desired))
    stage("Maintainerr Seerr test/save")
    success(client.request("/api/settings/test/seerr", "POST", seerr))
    if not old_seerr.get("url"):
        success(client.request("/api/settings/seerr", "POST", seerr))
    stage("Maintainerr safe settings")
    success(client.request("/api/settings", "PATCH", {"download_client_delete_data": False}))
    if client.request("/api/settings").get("download_client_delete_data") is not False:
        raise ValueError("Unsafe download-client setting")


def main(services):
    if not services or set(services) - {"suggestarr", "maintainerr"}:
        raise ValueError("Invalid assistant request")
    stage("Jellyfin administrator login")
    jellyfin = api("http://jellyfin:8096")
    login = jellyfin.request("/Users/AuthenticateByName", "POST",
                             {"Username": USERNAME, "Pw": PASSWORD}, jellyfin_auth_header())
    headers = jellyfin_auth_header(login["AccessToken"])
    user_id = login["User"]["Id"]
    stage("Seerr API key and status")
    seerr_key = json.loads((CONFIG / "seerr/settings.json").read_text())["main"]["apiKey"]
    if not seerr_key:
        raise ValueError("Missing Seerr key")
    api("http://seerr:5055/api/v1").request("/status", headers={"X-Api-Key": seerr_key})
    result = {"completed": []}
    if "suggestarr" in services:
        stage("SuggestArr dedicated Jellyfin key")
        key = dedicated_key(jellyfin, headers, "Jelly Stack SuggestArr")
        result["suggestarr"] = {"jellyfin": key, "seerr": seerr_key}
        result["completed"].append("suggestarr")
    if "maintainerr" in services:
        stage("Maintainerr dedicated Jellyfin key")
        key = dedicated_key(jellyfin, headers, "Jelly Stack Maintainerr")
        client = api("http://maintainerr:6246")
        stage("Maintainerr readiness")
        wait_until("Maintainerr readiness", lambda: client.request("/api/health/ready"))
        configure_maintainerr(client, key, user_id, seerr_key,
                             {name: read_api_key(name) for name in ("radarr", "sonarr")})
        result["completed"].append("maintainerr")
    stage("Private connection result")
    os.umask(0o077)
    with Path("/assistant-output/connections.json").open("x") as stream:
        json.dump(result, stream)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as error:
        # Never echo upstream replies or exception text; stage and HTTP code are safe.
        status = f", HTTP {error.status}" if isinstance(error, ApiError) and error.status else ""
        raise SystemExit(f"Assistant connection provisioning failed at {STAGE} ({type(error).__name__}{status}).") from None

"""Deluge WebUI authentication, daemon connection and label provisioning."""
from __future__ import annotations

import http.cookiejar
from typing import Any

from stack_api import ApiError


def verify_deluge(password: str, host: str, api_factory, wait_until) -> None:
    jar = http.cookiejar.CookieJar()
    api = api_factory(f"http://{host}:8112", jar)
    request_id = 1

    def login(candidate: str) -> bool:
        result = api.request(
            "/json",
            "POST",
            {"method": "auth.login", "params": [candidate], "id": 1},
            {"X-Requested-With": "XMLHttpRequest"},
        )
        return isinstance(result, dict) and result.get("result") is True

    def rpc(method: str, params: list[Any] | None = None) -> Any:
        nonlocal request_id
        request_id += 1
        response = api.request(
            "/json",
            "POST",
            {
                "method": method,
                "params": params or [],
                "id": request_id,
            },
            {"X-Requested-With": "XMLHttpRequest"},
        )
        error = response.get("error") if isinstance(response, dict) else None
        if error:
            detail = (
                str(error.get("message") or f"error code {error.get('code', 'unknown')}")
                if isinstance(error, dict)
                else "unknown RPC error"
            )
            raise ApiError(f"Deluge RPC method {method} failed: {detail[:200]}")
        if not isinstance(response, dict):
            raise ApiError(f"Deluge RPC method {method} returned an invalid response")
        return response.get("result")

    def ensure_daemon_connected() -> None:
        if rpc("web.connected") is True:
            return

        hosts = rpc("web.get_hosts")
        if not isinstance(hosts, list) or not hosts:
            raise ApiError("Deluge WebUI has no configured daemon hosts")

        local_host = next(
            (
                host for host in hosts
                if isinstance(host, (list, tuple))
                and len(host) >= 3
                and str(host[1]).strip("[]").casefold()
                in {"127.0.0.1", "localhost", "::1"}
                and int(host[2]) == 58846
            ),
            None,
        )
        if local_host is None or not local_host[0]:
            raise ApiError(
                "Deluge WebUI has no local daemon host at 127.0.0.1:58846"
            )

        methods = rpc("web.connect", [str(local_host[0])])
        if not isinstance(methods, list) or not methods:
            raise ApiError("Deluge WebUI could not connect to its local daemon")
        if rpc("web.connected") is not True:
            raise ApiError("Deluge WebUI did not remain connected to its daemon")

    def ensure_download_labels() -> None:
        ensure_daemon_connected()

        def label_plugin_enabled() -> bool | None:
            plugins = rpc("core.get_enabled_plugins")
            if not isinstance(plugins, list):
                raise ApiError("Deluge did not return its enabled plugins")
            return True if any(str(plugin).casefold() == "label" for plugin in plugins) else None

        if label_plugin_enabled() is None:
            rpc("core.enable_plugin", ["Label"])
            wait_until(
                "Deluge Label plugin",
                label_plugin_enabled,
                timeout=60,
            )

        labels = wait_until(
            "Deluge Label plugin API",
            lambda: rpc("label.get_labels"),
            timeout=60,
        )
        if not isinstance(labels, list):
            raise ApiError("Deluge did not return its labels")

        existing = {str(label).casefold() for label in labels}
        for label in ("radarr", "tv-sonarr"):
            if label not in existing:
                # Deluge's Label plugin rejects label.set_torrent for unknown labels.
                rpc("label.add", [label])
                existing.add(label)

    if login(password):
        ensure_download_labels()
        return

    # Migrate only Deluge's documented first-run password. Any custom password
    # is preserved and must be aligned by the operator instead of being reset.
    if login("deluge"):
        changed = api.request(
            "/json",
            "POST",
            {
                "method": "auth.change_password",
                "params": ["deluge", password],
                "id": 2,
            },
            {"X-Requested-With": "XMLHttpRequest"},
        )
        if isinstance(changed, dict) and changed.get("result") is True and login(password):
            ensure_download_labels()
            return

    raise ApiError(
        "Deluge WebUI password does not match STACK_ADMIN_PASSWORD "
        "and is not the untouched default password"
    )



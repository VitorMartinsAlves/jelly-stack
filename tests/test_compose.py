#!/usr/bin/env python3
"""Structural tests for the rendered Docker Compose configuration."""

import json
import sys
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def find_mount(service: dict, target: str) -> dict | None:
    for mount in service.get("volumes", []):
        if mount.get("target") == target:
            return mount
    return None


def main() -> None:
    if len(sys.argv) != 2:
        fail("usage: test_compose.py <rendered-compose.json>")

    compose_path = Path(sys.argv[1])
    with compose_path.open(encoding="utf-8") as handle:
        config = json.load(handle)

    services = config.get("services", {})
    required_services = {
        "gluetun", "deluge", "prowlarr", "radarr", "sonarr", "jellyfin", "seerr"
    }
    require(required_services.issubset(services), "one or more required services are missing")

    gluetun = services["gluetun"]
    deluge = services["deluge"]

    gluetun_healthcheck = gluetun.get("healthcheck", {})
    require(
        gluetun_healthcheck.get("test") == ["CMD", "/gluetun-entrypoint", "healthcheck"],
        "Gluetun must expose its native VPN healthcheck explicitly",
    )
    require(gluetun_healthcheck.get("retries", 0) >= 3, "Gluetun healthcheck needs retry tolerance")
    require(
        gluetun_healthcheck.get("start_period") == "20s",
        "Gluetun healthcheck must allow VPN startup time",
    )
    require("NET_ADMIN" in gluetun.get("cap_add", []), "Gluetun must have NET_ADMIN")
    require(
        any("/dev/net/tun" in str(device) for device in gluetun.get("devices", [])),
        "Gluetun must have /dev/net/tun",
    )

    gluetun_ports = gluetun.get("ports", [])
    require(len(gluetun_ports) == 1, "only the Deluge WebUI port may be published through Gluetun")
    require(
        gluetun_ports[0].get("target") == 8112
        and str(gluetun_ports[0].get("published")) == "8112",
        "Gluetun must publish only Deluge WebUI port 8112",
    )
    require(
        gluetun.get("environment", {}).get("FIREWALL_INPUT_PORTS") == "8112",
        "Gluetun firewall must allow the Deluge WebUI port",
    )

    require(
        deluge.get("network_mode") == "service:gluetun",
        "Deluge must share Gluetun's network namespace",
    )
    require(not deluge.get("ports"), "Deluge must not publish ports independently")
    require(
        deluge.get("depends_on", {}).get("gluetun", {}).get("condition") == "service_healthy",
        "Deluge must wait for Gluetun healthcheck",
    )

    for service_name in ("deluge", "radarr", "sonarr"):
        require(
            find_mount(services[service_name], "/data") is not None,
            f"{service_name} must share the /data mount",
        )

    jellyfin_media = find_mount(services["jellyfin"], "/media")
    require(jellyfin_media is not None, "Jellyfin must mount the media library")
    require(jellyfin_media.get("read_only") is True, "Jellyfin media mount must be read-only")

    for service_name, service in services.items():
        require(
            service.get("restart") == "unless-stopped",
            f"{service_name} must use restart: unless-stopped",
        )
        for port in service.get("ports", []):
            require(
                port.get("host_ip") == "127.0.0.1",
                f"{service_name} port {port.get('target')} is not bound to loopback",
            )

    seerr = services["seerr"]
    require(bool(seerr.get("healthcheck", {}).get("test")), "Seerr healthcheck is missing")
    require(seerr.get("user") == "1000:1000", "Seerr must run explicitly as UID/GID 1000")
    seerr_config = find_mount(seerr, "/app/config")
    require(seerr_config is not None, "Seerr config mount is missing")
    print("Compose structural tests passed.")


if __name__ == "__main__":
    main()

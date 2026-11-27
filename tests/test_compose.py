#!/usr/bin/env python3
"""Structural tests for both direct and optional VPN Compose configurations."""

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
    if len(sys.argv) != 3:
        fail("usage: test_compose.py <rendered-compose.json> <direct|vpn>")

    compose_path = Path(sys.argv[1])
    mode = sys.argv[2]
    require(mode in {"direct", "vpn"}, "mode must be direct or vpn")

    with compose_path.open(encoding="utf-8") as handle:
        config = json.load(handle)

    services = config.get("services", {})
    required_services = {
        "deluge", "deluge-init", "prowlarr", "radarr", "sonarr",
        "jellyfin", "seerr", "bootstrap",
    }
    require(required_services.issubset(services), "one or more required services are missing")

    deluge_init = services["deluge-init"]
    require(deluge_init.get("restart") == "no", "Deluge initializer must be one-shot")
    require(
        deluge_init.get("entrypoint") == ["python3", "/bootstrap/init_deluge.py"],
        "Deluge initializer entrypoint is incorrect",
    )
    require(
        services["deluge"].get("depends_on", {}).get("deluge-init", {}).get("condition")
        == "service_completed_successfully",
        "Deluge must wait for its config initializer",
    )
    bootstrap = services["bootstrap"]
    require(bootstrap.get("restart") == "no", "bootstrap must be one-shot")
    require(
        "bootstrap" in bootstrap.get("profiles", []),
        "bootstrap must be opt-in so compose up does not run it twice",
    )
    require(
        bootstrap.get("entrypoint") == ["python3", "/bootstrap/bootstrap.py"],
        "bootstrap entrypoint is incorrect",
    )
    require(
        bootstrap.get("environment", {}).get("SEERR_ADMIN_EMAIL") == "admin@localhost",
        "bootstrap must receive the Seerr owner email",
    )
    require(
        find_mount(bootstrap, "/config").get("read_only") is True,
        "bootstrap must not modify persistent application config directly",
    )
    for service_name, prefix in (
        ("radarr", "RADARR"), ("sonarr", "SONARR"), ("prowlarr", "PROWLARR")
    ):
        environment = services[service_name].get("environment", {})
        require(environment.get(f"{prefix}__AUTH__METHOD") == "Forms",
                f"{service_name} must enable Forms authentication")
        require(environment.get(f"{prefix}__AUTH__REQUIRED") == "Enabled",
                f"{service_name} must require authentication")
        require(f"{prefix}__AUTH__USERNAME" not in environment,
                f"{service_name} must not use unsupported AUTH__USERNAME environment setting")
        require(f"{prefix}__AUTH__PASSWORD" not in environment,
                f"{service_name} must provision accounts through the host-config API")

    # LinuxServer images use s6-overlay as PID 1. Docker's init wrapper
    # (tini) must not be inserted in front of s6-overlay.
    for service_name in ("deluge", "prowlarr", "radarr", "sonarr"):
        require(
            services[service_name].get("init") is not True,
            f"{service_name} must let the LinuxServer s6 init run as PID 1",
        )

    deluge = services["deluge"]

    for service_name in ("deluge", "radarr", "sonarr"):
        require(
            find_mount(services[service_name], "/data/downloads") is not None,
            f"{service_name} must mount the shared downloads path",
        )

    require(
        find_mount(services["radarr"], "/data/media/movies") is not None,
        "Radarr must mount its configured movie library path",
    )
    require(
        find_mount(services["sonarr"], "/data/media/tv") is not None,
        "Sonarr must mount its configured series library path",
    )

    expected_sources = {
        ("deluge", "/data/downloads"): "/mnt/jelly-downloads",
        ("radarr", "/data/downloads"): "/mnt/jelly-downloads",
        ("sonarr", "/data/downloads"): "/mnt/jelly-downloads",
        ("radarr", "/data/media/movies"): "/mnt/jelly-movies",
        ("sonarr", "/data/media/tv"): "/mnt/jelly-tv",
        ("jellyfin", "/media/movies"): "/mnt/jelly-movies",
        ("jellyfin", "/media/tv"): "/mnt/jelly-tv",
    }
    for (service_name, target), expected_source in expected_sources.items():
        mount = find_mount(services[service_name], target)
        require(
            mount.get("source") == expected_source,
            f"{service_name} {target} must use {expected_source}",
        )
    for target in ("/media/movies", "/media/tv"):
        jellyfin_media = find_mount(services["jellyfin"], target)
        require(jellyfin_media is not None, f"Jellyfin must mount {target}")
        require(jellyfin_media.get("read_only") is True, f"Jellyfin {target} mount must be read-only")

    if mode == "direct":
        require("gluetun" not in services, "Gluetun must not start in direct mode")
        require(not deluge.get("network_mode"), "direct Deluge must use the normal Docker network")
        require(
            "media" in deluge.get("networks", {}),
            "direct Deluge must join the shared media network",
        )
        deluge_ports = deluge.get("ports", [])
        require(len(deluge_ports) == 1, "direct Deluge must publish only its WebUI port")
        require(
            deluge_ports[0].get("target") == 8112
            and str(deluge_ports[0].get("published")) == "8112",
            "direct Deluge WebUI must be published on host port 8112",
        )
        require(
            deluge_ports[0].get("host_ip") == "127.0.0.1",
            "direct Deluge WebUI must be bound to loopback",
        )
    else:
        require("gluetun" in services, "Gluetun must exist in VPN mode")
        gluetun = services["gluetun"]
        gluetun_healthcheck = gluetun.get("healthcheck", {})
        require(
            gluetun_healthcheck.get("test") == ["CMD", "/gluetun-entrypoint", "healthcheck"],
            "Gluetun must expose its native VPN healthcheck explicitly",
        )
        require(gluetun_healthcheck.get("retries", 0) >= 3, "Gluetun healthcheck needs retry tolerance")
        require(gluetun_healthcheck.get("start_period") == "20s", "Gluetun needs VPN startup grace")
        require("NET_ADMIN" in gluetun.get("cap_add", []), "Gluetun must have NET_ADMIN")
        require(
            any("/dev/net/tun" in str(device) for device in gluetun.get("devices", [])),
            "Gluetun must have /dev/net/tun",
        )
        require(
            gluetun.get("environment", {}).get("FIREWALL_INPUT_PORTS") == "8112",
            "Gluetun firewall must allow the Deluge WebUI port",
        )
        require("service:gluetun" == deluge.get("network_mode"), "Deluge must share Gluetun's network namespace")
        require(not deluge.get("ports"), "VPN-mode Deluge must not publish ports independently")
        require(not deluge.get("networks"), "VPN-mode Deluge must not attach to a separate network")
        require(
            deluge.get("depends_on", {}).get("gluetun", {}).get("condition") == "service_healthy",
            "Deluge must wait for Gluetun healthcheck",
        )
        gluetun_ports = gluetun.get("ports", [])
        require(len(gluetun_ports) == 1, "only the Deluge WebUI port may be published through Gluetun")
        require(
            gluetun_ports[0].get("target") == 8112
            and str(gluetun_ports[0].get("published")) == "8112",
            "Gluetun must publish only Deluge WebUI port 8112",
        )
        require("media" in gluetun.get("networks", {}), "Gluetun must join the media network")

    for service_name in ("deluge", "prowlarr", "radarr", "sonarr", "jellyfin", "seerr"):
        require(
            services[service_name].get("restart") == "unless-stopped",
            f"{service_name} must use restart: unless-stopped",
        )

    for service_name, service in services.items():
        for port in service.get("ports", []):
            require(
                port.get("host_ip") == "127.0.0.1",
                f"{service_name} port {port.get('target')} is not bound to loopback",
            )

    seerr = services["seerr"]
    require(bool(seerr.get("healthcheck", {}).get("test")), "Seerr healthcheck is missing")
    require(seerr.get("user") == "1000:1000", "Seerr must run explicitly as UID/GID 1000")
    require(find_mount(seerr, "/app/config") is not None, "Seerr config mount is missing")
    print(f"Compose {mode} structural tests passed.")


if __name__ == "__main__":
    main()

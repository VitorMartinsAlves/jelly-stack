"""Check isolation, storage paths and optional topology in rendered Compose."""
import json
import sys

services = json.load(open(sys.argv[1]))["services"]
vpn = sys.argv[2] == "vpn"
bazarr, qbit, dashboard = (services[name] for name in ("bazarr", "qbittorrent", "dashboard"))
assert {v["target"] for v in bazarr["volumes"]} == {"/config", "/data/media/movies", "/data/media/tv"}
assert {v["target"] for v in qbit["volumes"]} == {"/config", "/data/downloads"}
assert {v["target"] for v in dashboard["volumes"]} == {"/app", "/state"}
assert all(v["read_only"] for v in dashboard["volumes"])
assert not dashboard.get("privileged")
assert all("/var/run/docker.sock" not in v["source"] for v in dashboard["volumes"])
assert dashboard["read_only"] and dashboard["user"] == "65534:65534"
assert all(str(p["host_ip"]) == "127.0.0.1" for p in bazarr["ports"] + dashboard["ports"])
if vpn:
    assert qbit["network_mode"] == "service:gluetun"
    assert not qbit.get("ports") and not qbit.get("networks")
    gateway = services["gluetun"]
    assert any(p["target"] == 8080 and p["host_ip"] == "127.0.0.1" for p in gateway["ports"])
    assert "8080" in gateway["environment"]["FIREWALL_INPUT_PORTS"].split(",")
else:
    assert "media" in qbit["networks"]
    assert qbit["ports"][0]["host_ip"] == "127.0.0.1"
print("Optional add-on topology validated:", sys.argv[2])

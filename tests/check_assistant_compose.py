"""Check optional assistant network isolation and storage."""
import json
import sys

with open(sys.argv[1]) as stream:
    services = json.load(stream)["services"]
for name, port, target in (("suggestarr", 5000, "/app/config/config_files"),
                           ("maintainerr", 6246, "/opt/data")):
    service = services[name]
    assert service["container_name"] == "jelly-" + name
    assert len(service["volumes"]) == 1
    assert service["volumes"][0]["target"] == target
    assert service["ports"][0]["host_ip"] == "127.0.0.1"
    assert service["ports"][0]["target"] == port
    assert "media" in service["networks"]
    assert service["cap_drop"] == ["ALL"]
    assert service.get("healthcheck", {}).get("test")
    assert service["user"] == "1000:1000"
    assert not service.get("privileged")
print("Assistant Compose topology validated.")

"""Fixed local protocol for explicitly authorized host operations."""
import json
import socket
import re
import time

RESTART_SERVICES = {
    "jellyfin": "Jellyfin", "seerr": "Seerr", "radarr": "Radarr",
    "sonarr": "Sonarr", "prowlarr": "Prowlarr", "bazarr": "Bazarr",
    "recyclarr": "Recyclarr", "suggestarr": "SuggestArr", "maintainerr": "Maintainerr",
}
RESULTS = frozenset(("ok", "disabled", "invalid", "denied", "limited", "busy",
                     "unavailable", "failed", "unknown", "accepted"))
MAX_MESSAGE = 2048


def encode(value):
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"
    if len(data) > MAX_MESSAGE:
        raise ValueError("Message too large")
    return data


def receive(sock, seconds=5):
    deadline = time.monotonic() + seconds
    data = bytearray()
    while len(data) < MAX_MESSAGE:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Message deadline")
        sock.settimeout(remaining)
        chunk = sock.recv(MAX_MESSAGE - len(data))
        if not chunk:
            raise ValueError("Incomplete message")
        data.extend(chunk)
        if b"\n" in data:
            line, _, extra = data.partition(b"\n")
            if extra:
                raise ValueError("Unexpected trailing data")
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError("Invalid message")
            return value
    raise ValueError("Message too large")


def valid_restart(value):
    return (isinstance(value, dict) and set(value) == {"action", "service", "password", "confirm"}
            and value["action"] == "restart" and isinstance(value["service"], str)
            and value["service"] in RESTART_SERVICES and value["confirm"] is True
            and isinstance(value["password"], str) and 12 <= len(value["password"]) <= 512)


def request_restart(path, value):
    if not (valid_restart(value) or valid_recovery(value)):
        return "invalid"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3)
        try:
            client.connect(str(path))
        except OSError:
            return "unavailable"
        # Once sent, a lost response cannot prove the operation did not run.
        try:
            client.sendall(encode(value))
            result = receive(client, seconds=80).get("result")
            return result if isinstance(result, str) and result in RESULTS else "unknown"
        except (OSError, ValueError, TypeError):
            return "unknown"


def valid_recovery(value):
    return (isinstance(value, dict) and set(value) == {"action", "service", "password", "confirm"}
            and isinstance(value["service"], str) and value["confirm"] is True
            and isinstance(value["password"], str) and 12 <= len(value["password"]) <= 512
            and ((value["action"] in ("backup", "update") and value["service"] == "")
                 or (value["action"] == "restore" and re.fullmatch(r"snapshot-\d{8}T\d{6}Z-\d+", value["service"]) is not None)))

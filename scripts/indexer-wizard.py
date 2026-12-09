#!/usr/bin/env python3
"""Guide authorized indexer setup and explicitly test configured Prowlarr sources."""
import argparse
import json
import sys
import urllib.error

import operations


def classify(error):
    if isinstance(error, urllib.error.HTTPError):
        try:
            body = error.read(8192).decode(errors="replace").lower()
        finally:
            error.close()
        if error.code == 429 or "too many requests" in body or "rate limit" in body:
            return "rate-limited"
        if "cloudflare" in body or "captcha" in body:
            return "challenge-or-captcha"
        if error.code in (401, 403) or "invalid api key" in body or "unauthorized" in body:
            return "authentication"
        if any(term in body for term in ("name resolution", "name does not resolve", "dns", "host not found")):
            return "dns"
        if any(term in body for term in ("timed out", "timeout", "connection refused", "certificate", "ssl", "tls")):
            return "network-or-tls"
        if 400 <= error.code < 500:
            return "configuration-or-upstream-validation"
        return "upstream-or-server-error"
    return "network-or-invalid-response"


def run_checks(services, test=False, get=operations.arr_get, request=operations.arr_request):
    rows = get("prowlarr", "indexer", services)
    result = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), int):
            raise ValueError("Invalid indexer response")
        protocol = str(row.get("protocol", "")).lower()
        item = {"id": row["id"], "protocol": protocol if protocol in ("torrent", "usenet") else "other",
                "enabled": bool(row.get("enable")), "test": "not-run"}
        if test and item["enabled"]:
            try:
                request("prowlarr", "indexer/test", services, "POST", row)
                item["test"] = "passed"
            except (OSError, ValueError, KeyError) as error:
                item["test"] = classify(error)
        result.append(item)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test", action="store_true", help="Run upstream tests on enabled, already configured sources")
    p.add_argument("--json", action="store_true", help="Return machine-readable inventory without credentials")
    args = p.parse_args()
    try:
        services = operations.model()["services"]
        rows = run_checks(services, args.test)
    except (OSError, ValueError, KeyError, TypeError):
        print("Indexer inventory unavailable; verify Prowlarr and its API key.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print("1. Open Prowlarr on the server's configured web address (port 9696).")
        print("2. Indexers > Add Indexer: choose an authorized provider and enter your own credentials in the UI.")
        print("3. Settings > Apps: verify Radarr/Sonarr and synchronize compatible categories.")
        print("4. Run this command with --test to test enabled sources; no searches or downloads are started.")
        for row in rows:
            print(f"Indexer #{row['id']}: {row['protocol']}, enabled={row['enabled']}, test={row['test']}")
        if not any(row["enabled"] for row in rows):
            print("No enabled indexers. Add an authorized source in Prowlarr before requesting media.")
    return int(args.test and any(row["test"] not in ("passed", "not-run") for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())

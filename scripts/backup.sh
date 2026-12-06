#!/usr/bin/env bash
# Create a consistent configuration-only snapshot without pulling images.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[[ "$(id -u)" -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || { echo "Another stack operation is running." >&2; exit 1; }
bash scripts/compose.sh config -q
python3 scripts/snapshot_guard.py prepare
stamp="$(date -u +%Y%m%dT%H%M%SZ)-$$"
snapshot="$ROOT/backups/snapshot-$stamp"
mkdir -m 700 "$snapshot"
bash scripts/compose.sh --profile bootstrap config --format json > "$snapshot/compose.json"
python3 scripts/snapshot-images.py "$snapshot/compose.json" "$stamp"
# Resume the previous running services even if archiving fails.
running_services="$(docker ps --filter label=com.docker.compose.project=jelly-stack --format '{{.Label "com.docker.compose.service"}}')"
mapfile -t running <<< "$running_services"
[[ -n "$running_services" ]] || { echo "No running services; start the stack first." >&2; exit 1; }
resume() {
  local rc=$?
  trap - EXIT
  bash scripts/compose.sh start "${running[@]}" >&2 || rc=1
  exit "$rc"
}
trap resume EXIT
bash scripts/compose.sh stop "${running[@]}" >&2
tar -czf "$snapshot/config.tar.gz" --exclude='config/jellyfin/cache' -C "$ROOT" config .env
python3 scripts/snapshot_guard.py archive "$snapshot/config.tar.gz"
(cd "$snapshot" && sha256sum config.tar.gz compose.json > SHA256SUMS)
bash scripts/compose.sh start "${running[@]}" >&2
trap - EXIT
printf '%s\n' "$snapshot"

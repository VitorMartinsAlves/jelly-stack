#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
bash scripts/compose.sh ps --all
printf '\n=== Disk space ===\n'
df -h -- "$ROOT"
printf '\n=== Container status ===\n'
containers="$(docker ps -aq --filter label=com.docker.compose.project=jelly-stack)"
if [[ -n "$containers" ]]; then
  mapfile -t ids <<< "$containers"
  docker inspect --format '{{.Name}} status={{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}n/a{{end}} restarts={{.RestartCount}}' "${ids[@]}"
fi
printf '\n=== Docker storage ===\n'
docker system df
printf '\n=== Indexers, download queue and storage ===\n'
python3 scripts/operations.py report || true
printf '\nLogs: sudo bash scripts/compose.sh logs --tail=100 SERVICE (may contain sensitive data).\n'

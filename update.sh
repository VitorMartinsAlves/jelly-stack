#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
[[ "$(id -u)" -eq 0 ]] || { echo "Execute: sudo bash ./update.sh" >&2; exit 1; }
[[ -f .env ]] || { echo "Arquivo .env não encontrado." >&2; exit 1; }
mkdir -p backups
STAMP="$(date +%Y%m%d-%H%M%S)"
# Para os serviços antes do backup para evitar cópias inconsistentes dos bancos SQLite.
docker compose --env-file .env stop
if tar -czf "backups/config-${STAMP}.tar.gz" config; then
  docker compose --env-file .env start
else
  docker compose --env-file .env start
  echo "Backup falhou; atualização cancelada." >&2
  exit 1
fi
find backups -type f -name 'config-*.tar.gz' -mtime +21 -delete
docker compose --env-file .env pull
docker compose --env-file .env up -d
docker image prune -f >/dev/null

docker compose --env-file .env ps

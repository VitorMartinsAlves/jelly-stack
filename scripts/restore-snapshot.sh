#!/usr/bin/env bash
# Internal helper. The caller must hold the deployment lock.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
fail() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || fail "Execute como root."
[[ $# -eq 1 ]] || fail "Informe o diretório do snapshot."
SNAPSHOT="$(realpath -e -- "$1")"
[[ "$SNAPSHOT" == "$ROOT/backups/snapshot-"* && -d "$SNAPSHOT" ]] ||
  fail "Use somente snapshots locais gerados por update.sh."
[[ -f "$SNAPSHOT/SHA256SUMS" && -f "$SNAPSHOT/config.tar.gz" && -f "$SNAPSHOT/compose.json" ]] ||
  fail "Snapshot incompleto."
(cd "$SNAPSHOT" && sha256sum --check --strict SHA256SUMS)
# Validate and unpack before stopping any services.
staging="$(mktemp -d "$ROOT/backups/.restore.XXXXXX")"
trap 'rm -rf -- "$staging"' EXIT
tar -xzf "$SNAPSHOT/config.tar.gz" -C "$staging" config .env
[[ -d "$staging/config" && -f "$staging/.env" ]] || fail "Arquivo de configuração incompleto."
# Ensure all old images still exist before touching the live configuration.
images="$(docker compose --project-name jelly-stack --project-directory "$ROOT" --env-file "$staging/.env" -f "$SNAPSHOT/compose.json" --profile bootstrap config --images)"
while IFS= read -r image; do
  [[ -n "$image" ]] || continue
  docker image inspect "$image" >/dev/null || fail "Imagem de rollback ausente: $image"
done <<< "$images"

# Stop every running service in this project's namespace, even if VPN mode changed.
containers="$(docker ps -q --filter label=com.docker.compose.project=jelly-stack)"
if [[ -n "$containers" ]]; then
  mapfile -t ids <<< "$containers"
  docker stop "${ids[@]}"
fi
quarantine="$(mktemp -d "$ROOT/backups/pre-restore.XXXXXX")"
# Preserve the failed/new configuration rather than deleting it.
if [[ -e config ]]; then mv -- config "$quarantine/config"; fi
if [[ -e .env ]]; then mv -- .env "$quarantine/.env"; fi
if ! mv -- "$staging/config" config || ! mv -- "$staging/.env" .env; then
  fail "Não foi possível instalar o snapshot. Configuração anterior preservada em $quarantine."
fi
mkdir -p config/jellyfin/cache
# Jellyfin is non-root; cache was intentionally excluded from backup.
chown --reference=config/jellyfin config/jellyfin/cache
chmod 600 .env
docker compose --project-name jelly-stack --project-directory "$ROOT" --env-file "$ROOT/.env" -f "$SNAPSHOT/compose.json" up -d --pull never --remove-orphans --wait --wait-timeout 300
printf 'Snapshot restaurado. Configuração substituída preservada em %s\n' "$quarantine"

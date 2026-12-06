#!/usr/bin/env bash
# Internal helper. The caller must hold the deployment lock.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || fail "Run as root."
[[ $# -eq 1 ]] || fail "Specify the snapshot directory."
# Reject symlink aliases, nested snapshots, tampered manifests and unsafe archives
# before extracting or stopping live services.
python3 scripts/snapshot_guard.py snapshot "$1"
SNAPSHOT="$(realpath -e -- "$1")"
# Validate and unpack before stopping any services.
staging="$(mktemp -d "$ROOT/backups/.restore.XXXXXX")"
trap 'rm -rf -- "$staging"' EXIT
tar -xzf "$SNAPSHOT/config.tar.gz" -C "$staging" config .env
[[ -d "$staging/config" && -f "$staging/.env" ]] || fail "Incomplete configuration archive."
# Never silently traverse symlinked live configuration roots.
[[ ! -L config && ! -L .env ]] || fail "Live configuration roots must not be symlinks."
[[ ! -L "$staging/config/jellyfin" && -d "$staging/config/jellyfin" ]] || fail "Missing or unsafe Jellyfin configuration."
# Ensure all old images still exist before touching the live configuration.
images="$(docker compose --project-name jelly-stack --project-directory "$ROOT" --env-file "$staging/.env" -f "$SNAPSHOT/compose.json" --profile bootstrap config --images)"
while IFS= read -r image; do
  [[ -n "$image" ]] || continue
  docker image inspect "$image" >/dev/null || fail "Missing rollback image: $image"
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
  fail "Could not install snapshot. Previous configuration retained at $quarantine."
fi
mkdir -p config/jellyfin/cache
# Jellyfin is non-root; cache was intentionally excluded from backup.
chown --reference=config/jellyfin config/jellyfin/cache
chmod 600 .env
docker compose --project-name jelly-stack --project-directory "$ROOT" --env-file "$ROOT/.env" -f "$SNAPSHOT/compose.json" up -d --pull never --remove-orphans --wait --wait-timeout 300
printf 'Snapshot restored. Replaced configuration retained at %s\n' "$quarantine"

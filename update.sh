#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -eq 0 ]] || fail "Run: sudo bash ./update.sh"
command -v flock >/dev/null || fail "Install util-linux (flock)."
command -v python3 >/dev/null || fail "Install Python 3."
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || fail "Another operation is running."
docker info >/dev/null 2>&1 || fail "Docker unavailable."
bash scripts/validate-env.sh .env >/dev/null
bash scripts/compose.sh config -q
# Compile the optional dashboard before interrupting running services.
if awk '{sub(/\r$/, "")} $0 == "DASHBOARD_ENABLED=true" {found=1} END {exit !found}' .env; then
  python3 scripts/build-dashboard.py
  python3 scripts/build-dashboard-backend.py
fi

python3 scripts/snapshot_guard.py prepare
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
SNAPSHOT="$ROOT/backups/snapshot-$STAMP"
mkdir -m 700 "$SNAPSHOT"
printf 'Recording previous images and effective configuration...\n'
# Render before pulling: local tags retain the exact image IDs used by containers.
bash scripts/compose.sh --profile bootstrap config --format json > "$SNAPSHOT/compose.json"
python3 scripts/snapshot-images.py "$SNAPSHOT/compose.json" "$STAMP" ||
  fail "Could not record previous images. Deploy new services before updating."
# Pull bootstrap too; otherwise the mutable Python base may change during provisioning.
python3 scripts/pull-images.py

phase=backup
recover() {
  local rc=$?
  trap - EXIT
  if (( rc != 0 )); then
    if [[ "$phase" == update ]]; then
      printf 'Update failed; restoring snapshot %s.\n' "$SNAPSHOT" >&2
      if ! bash "$ROOT/scripts/restore-snapshot.sh" "$SNAPSHOT"; then
        printf 'ERROR: rollback failed. Snapshot retained at %s.\n' "$SNAPSHOT" >&2
      fi
    else
      bash "$ROOT/scripts/compose.sh" start >&2 || true
      printf 'Backup incomplete; update canceled.\n' >&2
    fi
  fi
  exit "$rc"
}
trap recover EXIT
bash scripts/compose.sh stop
tar -czf "$SNAPSHOT/config.tar.gz" --exclude='config/jellyfin/cache' -C "$ROOT" config .env
python3 scripts/snapshot_guard.py archive "$SNAPSHOT/config.tar.gz"
(cd "$SNAPSHOT" && sha256sum config.tar.gz compose.json > SHA256SUMS)
phase=update
# Avoid restarting old containers between the snapshot and recreation.
bash scripts/compose.sh up -d --remove-orphans --pull never --wait --wait-timeout 300
bash scripts/compose.sh --profile bootstrap run --rm --no-deps --pull never bootstrap >/dev/null
bash scripts/compose.sh ps
trap - EXIT
printf '\nUpdate completed. Snapshot: %s\n' "$SNAPSHOT"
printf 'The snapshot excludes media. Retain jelly-stack-rollback images while recovery is needed.\n'

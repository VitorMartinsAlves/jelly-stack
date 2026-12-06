#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ "$(id -u)" -eq 0 ]] || { echo "Execute: sudo bash ./restore.sh backups/snapshot-..." >&2; exit 1; }
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || { echo "Outra operação já está em andamento." >&2; exit 1; }
exec bash "$ROOT/scripts/restore-snapshot.sh" "$@"

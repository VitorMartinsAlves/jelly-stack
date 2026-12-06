#!/usr/bin/env bash
# Resolve exact registry digests without pulling or restarting containers.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[[ "$(id -u)" -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || { echo "Another operation is running." >&2; exit 1; }
bash scripts/validate-env.sh .env >/dev/null
target="$(bash scripts/compose.sh --jelly-image-lock-path)"
temporary="$(mktemp "$ROOT/.image-lock.XXXXXX")"
trap 'rm -f -- "$temporary"' EXIT
JELLY_SKIP_IMAGE_LOCK=1 bash scripts/compose.sh --profile bootstrap config --lock-image-digests > "$temporary"
[[ -s "$temporary" ]] || { echo "Empty image lock." >&2; exit 1; }
JELLY_SKIP_IMAGE_LOCK=1 bash scripts/compose.sh -f "$temporary" --profile bootstrap config -q
mv -- "$temporary" "$target"
printf 'Images locked in %s. Run deploy/update to apply.\n' "$target"

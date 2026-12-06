#!/usr/bin/env bash
# Resolve exact registry digests without pulling or restarting containers.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[[ "$(id -u)" -eq 0 ]] || { echo "Execute com sudo." >&2; exit 1; }
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || { echo "Outra operação já está em andamento." >&2; exit 1; }
bash scripts/validate-env.sh .env >/dev/null
mode=direct
if grep -Eq '^VPN_ENABLED=true[[:space:]]*$' .env; then mode=vpn; fi
target="compose.images.$mode.yaml"
temporary="$(mktemp "$ROOT/.image-lock.XXXXXX")"
trap 'rm -f -- "$temporary"' EXIT
JELLY_SKIP_IMAGE_LOCK=1 bash scripts/compose.sh --profile bootstrap config --lock-image-digests > "$temporary"
[[ -s "$temporary" ]] || { echo "Lock vazio." >&2; exit 1; }
JELLY_SKIP_IMAGE_LOCK=1 bash scripts/compose.sh -f "$temporary" --profile bootstrap config -q
mv -- "$temporary" "$target"
printf 'Imagens travadas em %s. Execute deploy/update para aplicar.\n' "$target"

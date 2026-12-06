#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
fail() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -eq 0 ]] || fail "Execute: sudo bash ./update.sh"
command -v flock >/dev/null || fail "Instale util-linux (flock)."
command -v python3 >/dev/null || fail "Instale Python 3."
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || fail "Outra operação já está em andamento."
docker info >/dev/null 2>&1 || fail "Docker indisponível."
bash scripts/validate-env.sh .env >/dev/null
bash scripts/compose.sh config -q

mkdir -p backups
chmod 700 backups
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
SNAPSHOT="$ROOT/backups/snapshot-$STAMP"
mkdir -m 700 "$SNAPSHOT"
printf 'Registrando imagens anteriores e configuração efetiva...\n'
# Render before pulling: local tags retain the exact image IDs used by containers.
bash scripts/compose.sh --profile bootstrap config --format json > "$SNAPSHOT/compose.json"
python3 scripts/snapshot-images.py "$SNAPSHOT/compose.json" "$STAMP" ||
  fail "Não foi possível registrar as imagens anteriores. Execute deploy antes de atualizar serviços novos."
# Pull bootstrap too; otherwise the mutable Python base may change during provisioning.
bash scripts/compose.sh --profile bootstrap --parallel 1 pull

phase=backup
recover() {
  local rc=$?
  trap - EXIT
  if (( rc != 0 )); then
    if [[ "$phase" == update ]]; then
      printf 'Atualização falhou; restaurando snapshot %s.\n' "$SNAPSHOT" >&2
      if ! bash "$ROOT/scripts/restore-snapshot.sh" "$SNAPSHOT"; then
        printf 'ERRO: rollback falhou. Snapshot preservado em %s.\n' "$SNAPSHOT" >&2
      fi
    else
      bash "$ROOT/scripts/compose.sh" start >&2 || true
      printf 'Backup incompleto; atualização cancelada.\n' >&2
    fi
  fi
  exit "$rc"
}
trap recover EXIT
bash scripts/compose.sh stop
tar -czf "$SNAPSHOT/config.tar.gz" --exclude='config/jellyfin/cache' -C "$ROOT" config .env
tar -tzf "$SNAPSHOT/config.tar.gz" >/dev/null
(cd "$SNAPSHOT" && sha256sum config.tar.gz compose.json > SHA256SUMS)
phase=update
# Avoid restarting old containers between the snapshot and recreation.
bash scripts/compose.sh up -d --remove-orphans --pull never --wait --wait-timeout 300
bash scripts/compose.sh --profile bootstrap run --rm --no-deps --pull never bootstrap >/dev/null
bash scripts/compose.sh ps
trap - EXIT
printf '\nAtualização concluída. Snapshot: %s\n' "$SNAPSHOT"
printf 'O snapshot não contém mídia. Não remova as imagens jelly-stack-rollback enquanto precisar restaurá-lo.\n'

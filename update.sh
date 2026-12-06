#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ "$(id -u)" -eq 0 ]] || fail "Execute: sudo bash ./update.sh"
command -v flock >/dev/null 2>&1 || fail "flock não encontrado. Instale o pacote util-linux."
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || fail "Outra operação do Jelly Stack já está em andamento."
command -v docker >/dev/null 2>&1 || fail "Docker não está instalado."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin não encontrado."
docker info >/dev/null 2>&1 || fail "O daemon Docker não está ativo ou o usuário não tem acesso."
[[ -f .env ]] || fail "Arquivo .env não encontrado."

bash "$ROOT/scripts/validate-env.sh" "$ROOT/.env"

# Impede que variáveis exportadas no shell sobreponham os valores do arquivo .env.
unset TZ PUID PGID DATA_ROOT DOWNLOADS_PATH MOVIES_PATH TV_PATH WEB_BIND_IP VPN_ENABLED VPN_SERVICE_PROVIDER VPN_TYPE VPN_SERVER_COUNTRIES \
  WIREGUARD_PRIVATE_KEY WIREGUARD_ADDRESSES OPENVPN_USER OPENVPN_PASSWORD OPENVPN_PROTOCOL \
  STACK_ADMIN_USERNAME STACK_ADMIN_PASSWORD BOOTSTRAP_TIMEOUT \
  COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES

read_env() {
  local key="$1"
  sed -n "s/^${key}=//p" .env | head -n 1 | tr -d '\r'
}

DATA_ROOT="$(read_env DATA_ROOT)"
DATA_ROOT="${DATA_ROOT:-./data}"
if [[ "$DATA_ROOT" = /* ]]; then
  DATA_PATH="$DATA_ROOT"
else
  DATA_PATH="$ROOT/$DATA_ROOT"
fi
DATA_PATH="$(realpath -m -- "$DATA_PATH")"
[[ "$DATA_PATH" != "/" ]] || fail "DATA_ROOT não pode ser o diretório raiz do sistema."

bash "$ROOT/scripts/compose.sh" config -q
# Pull before downtime; registry failures leave running services untouched.
bash "$ROOT/scripts/compose.sh" --parallel 1 pull
mkdir -p backups
chmod 700 backups

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$ROOT/backups/config-$STAMP.tar.gz"
BACKUP_TMP="$BACKUP.tmp"

restart_stack() {
  bash "$ROOT/scripts/compose.sh" start >/dev/null 2>&1 || true
  rm -f "$BACKUP_TMP"
}

# Interrompe os serviços somente durante o backup dos bancos/configurações.
# O trap tenta reativá-los mesmo se o tar falhar.
trap restart_stack EXIT
bash "$ROOT/scripts/compose.sh" stop
tar -czf "$BACKUP_TMP" --exclude='config/jellyfin/cache' -C "$ROOT" config .env
tar -tzf "$BACKUP_TMP" >/dev/null
chmod 600 "$BACKUP_TMP"
mv "$BACKUP_TMP" "$BACKUP"
bash "$ROOT/scripts/compose.sh" start
trap - EXIT

find backups -type f -name 'config-*.tar.gz' -mtime +21 -delete

bash "$ROOT/scripts/compose.sh" up -d --remove-orphans

# Reconcile service integrations after image or environment updates. Credentials
# are intentionally discarded here; only failures are surfaced.
bootstrap_stderr="$(mktemp)"
trap 'rm -f "$bootstrap_stderr"' EXIT
if ! bash "$ROOT/scripts/compose.sh" --profile bootstrap run --rm --no-deps bootstrap \
  >/dev/null 2>"$bootstrap_stderr"; then
  cat "$bootstrap_stderr" >&2
  fail "A stack foi atualizada, mas o bootstrap de integrações falhou. O backup está em $BACKUP."
fi
cat "$bootstrap_stderr" >&2

bash "$ROOT/scripts/compose.sh" ps

printf '\nAtualização concluída. Backup salvo em %s\n' "$BACKUP"
printf 'O backup inclui config e .env; a mídia em DATA_ROOT não é copiada.\n'

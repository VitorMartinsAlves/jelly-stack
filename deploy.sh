#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ "$(id -u)" -eq 0 ]] || fail "Execute como root: sudo bash ./deploy.sh"
command -v flock >/dev/null 2>&1 || fail "flock não encontrado. Instale o pacote util-linux."
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || fail "Outra operação do Jelly Stack já está em andamento."
command -v docker >/dev/null 2>&1 || fail "Docker não está instalado."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin não encontrado."

# Habilita/inicia o Docker antes de testar a conexão com o daemon.
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  systemctl enable --now docker >/dev/null
fi
docker info >/dev/null 2>&1 || fail "O daemon Docker não está ativo ou o usuário não tem acesso."
[[ -f .env ]] || fail "Arquivo .env não existe. Copie .env.example para .env e configure o ambiente."

bash "$ROOT/scripts/validate-env.sh" "$ROOT/.env" >/dev/null

# Impede que variáveis exportadas no shell sobreponham os valores do arquivo .env.
unset TZ PUID PGID DATA_ROOT WEB_BIND_IP VPN_ENABLED VPN_SERVICE_PROVIDER VPN_TYPE VPN_SERVER_COUNTRIES \
  WIREGUARD_PRIVATE_KEY WIREGUARD_ADDRESSES OPENVPN_USER OPENVPN_PASSWORD OPENVPN_PROTOCOL \
  STACK_ADMIN_USERNAME STACK_ADMIN_PASSWORD BOOTSTRAP_TIMEOUT \
  COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES

read_env() {
  local key="$1"
  sed -n "s/^${key}=//p" .env | head -n 1 | tr -d '\r'
}

PUID="$(read_env PUID)"
PGID="$(read_env PGID)"
DATA_ROOT="$(read_env DATA_ROOT)"
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
DATA_ROOT="${DATA_ROOT:-./data}"

if [[ "$DATA_ROOT" = /* ]]; then
  DATA_PATH="$DATA_ROOT"
else
  DATA_PATH="$ROOT/$DATA_ROOT"
fi
DATA_PATH="$(realpath -m -- "$DATA_PATH")"
[[ "$DATA_PATH" != "/" ]] || fail "DATA_ROOT não pode ser o diretório raiz do sistema."

# Faça a validação do Compose antes de criar diretórios ou alterar permissões.
bash "$ROOT/scripts/compose.sh" config -q >/dev/null

mkdir -p \
  "$ROOT/config/seerr" \
  "$ROOT/config/radarr" \
  "$ROOT/config/sonarr" \
  "$ROOT/config/prowlarr" \
  "$ROOT/config/deluge" \
  "$ROOT/config/jellyfin/cache" \
  "$ROOT/backups"

# Cria e ajusta somente os diretórios usados pela stack. Não faz chown recursivo
# na biblioteca: DATA_ROOT pode apontar para um disco com arquivos existentes.
for dir in \
  "$DATA_PATH/downloads" \
  "$DATA_PATH/downloads/incomplete" \
  "$DATA_PATH/downloads/complete" \
  "$DATA_PATH/media" \
  "$DATA_PATH/media/movies" \
  "$DATA_PATH/media/tv"; do
  install -d -o "$PUID" -g "$PGID" -m 2775 "$dir"
done

# LinuxServer containers and Jellyfin use PUID/PGID.
for service in deluge prowlarr radarr sonarr jellyfin; do
  chown -R "$PUID:$PGID" "$ROOT/config/$service"
done

# Seerr's official image runs explicitly as UID/GID 1000.
chown -R "1000:1000" "$ROOT/config/seerr"
chmod 600 .env

bash "$ROOT/scripts/compose.sh" pull >/dev/null
bash "$ROOT/scripts/compose.sh" up -d --remove-orphans >/dev/null
# The one-shot job is recreated on every deploy so current credentials/config are verified.
bash "$ROOT/scripts/compose.sh" up -d --force-recreate bootstrap >/dev/null

# Bootstrap is a one-shot container. Wait for provisioning and expose only its
# final credentials summary; service progress and API details stay out of stdout.
docker wait jelly-bootstrap >/dev/null
bootstrap_status="$(docker inspect --format '{{.State.ExitCode}}' jelly-bootstrap)"
if [[ "$bootstrap_status" != "0" ]]; then
  docker logs jelly-bootstrap >&2 || true
  fail "A configuração automática falhou. Veja os detalhes acima; nenhuma credencial foi exibida."
fi

docker logs jelly-bootstrap 2>/dev/null

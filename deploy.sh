#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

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
  systemctl enable --now docker >/dev/null 2>&1
fi
docker info >/dev/null 2>&1 || fail "O daemon Docker não está ativo ou o usuário não tem acesso."
[[ -f .env ]] || fail "Arquivo .env não existe. Copie .env.example para .env."

bash "$ROOT/scripts/ensure-admin-password.sh" "$ROOT/.env" "$ROOT/config"
bash "$ROOT/scripts/validate-env.sh" "$ROOT/.env" >/dev/null

# Impede que variáveis exportadas no shell sobreponham os valores do arquivo .env.
unset TZ PUID PGID DATA_ROOT DOWNLOADS_PATH MOVIES_PATH TV_PATH WEB_BIND_IP VPN_ENABLED VPN_SERVICE_PROVIDER VPN_TYPE VPN_SERVER_COUNTRIES \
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
DOWNLOADS_PATH="$(read_env DOWNLOADS_PATH)"
MOVIES_PATH="$(read_env MOVIES_PATH)"
TV_PATH="$(read_env TV_PATH)"
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
DATA_ROOT="${DATA_ROOT:-./data}"

resolve_media_path() {
  local configured="$1" fallback="$2" resolved
  configured="${configured:-$fallback}"
  if [[ "$configured" = /* ]]; then
    resolved="$configured"
  else
    resolved="$ROOT/$configured"
  fi
  resolved="$(realpath -m -- "$resolved")"
  [[ "$resolved" != "/" ]] || fail "Os caminhos de mídia não podem resolver para o diretório raiz."
  printf '%s' "$resolved"
}

DOWNLOADS_PATH="$(resolve_media_path "$DOWNLOADS_PATH" "$DATA_ROOT/downloads")"
MOVIES_PATH="$(resolve_media_path "$MOVIES_PATH" "$DATA_ROOT/media/movies")"
TV_PATH="$(resolve_media_path "$TV_PATH" "$DATA_ROOT/media/tv")"

# Check optional hardware before creating or changing persistent directories.
if [[ "$(read_env JELLYFIN_GPU)" == vaapi ]]; then
  render_device="$(read_env JELLYFIN_RENDER_DEVICE)"
  render_device="${render_device:-/dev/dri/renderD128}"
  [[ -c "$render_device" ]] || fail "GPU render device does not exist: $render_device"
  [[ "$(stat -c '%g' "$render_device")" == "$(read_env JELLYFIN_RENDER_GID)" ]] ||
    fail "JELLYFIN_RENDER_GID does not match the host render device group."
fi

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
chmod 700 "$ROOT/backups"
for service in bazarr qbittorrent; do
  case "$service" in
    bazarr) enabled="$(read_env BAZARR_ENABLED)" ;;
    qbittorrent) enabled="$(read_env QBITTORRENT_ENABLED)" ;;
  esac
  if [[ "$enabled" == true ]]; then
    install -d -o "$PUID" -g "$PGID" -m 0700 "$ROOT/config/$service"
  fi
done

# umask 077 protects secrets, but newly created shared data parents must
# be traversable by the container UID/GID. Do not chmod custom existing disks.
if [[ -z "$(read_env DOWNLOADS_PATH)$(read_env MOVIES_PATH)$(read_env TV_PATH)" ]]; then
  for parent in "$(dirname "$DOWNLOADS_PATH")" "$(dirname "$MOVIES_PATH")"; do
    if [[ ! -d "$parent" ]]; then
      install -d -o 0 -g "$PGID" -m 0750 -- "$parent"
    elif [[ "$parent" == "$ROOT/data" || "$parent" == "$ROOT/data/media" ]] &&
         [[ "$(stat -c '%u:%g:%a' -- "$parent")" == 0:0:700 ]]; then
      # Migrate the exact private parent permissions created by old deploys
      # only inside the default stack-managed data directory.
      chgrp -- "$PGID" "$parent"
      chmod g+rx -- "$parent"
    fi
  done
fi

# Cria e ajusta somente os diretórios usados pela stack. Não faz chown recursivo
# na biblioteca: os caminhos configuráveis podem apontar para discos com arquivos existentes.
for dir in \
  "$DOWNLOADS_PATH" \
  "$DOWNLOADS_PATH/incomplete" \
  "$DOWNLOADS_PATH/complete" \
  "$MOVIES_PATH" \
  "$TV_PATH"; do
  install -d -o "$PUID" -g "$PGID" -m 2775 "$dir"
done

# Seed only missing add-on configuration, before starting containers.
if [[ "$(read_env QBITTORRENT_AUTO_CONFIGURE)" == true || "$(read_env BAZARR_AUTO_CONFIGURE)" == true ]]; then
  command -v python3 >/dev/null || fail "Install Python 3 for automatic add-on configuration."
  python3 scripts/init-addons.py
fi

# LinuxServer containers and Jellyfin use PUID/PGID.
for service in deluge prowlarr radarr sonarr jellyfin; do
  chown -R "$PUID:$PGID" "$ROOT/config/$service"
done

# Seerr's official image runs explicitly as UID/GID 1000.
chown -R "1000:1000" "$ROOT/config/seerr"
chmod 600 .env

# Keep successful deploy output limited to credentials, but retain actionable
# Docker diagnostics whenever image pulling or container startup fails.
compose_stderr="$(mktemp)"
bootstrap_stdout="$(mktemp)"
bootstrap_stderr="$(mktemp)"
credentials_output="$(mktemp)"
cleanup() {
  rm -f "$compose_stderr" "$bootstrap_stdout" "$bootstrap_stderr" "$credentials_output"
}
trap cleanup EXIT

pull_images_with_retry() {
  local attempt=1 max_attempts=4 delay=5

  while (( attempt <= max_attempts )); do
    : >"$compose_stderr"

    # Pull one image at a time to avoid saturating or overwhelming the registry.
    if bash "$ROOT/scripts/compose.sh" --parallel 1 pull >/dev/null 2>"$compose_stderr"; then
      return 0
    fi

    # Retry only errors that are normally transient at the registry/network layer.
    if ! grep -Eiq \
      'timeout awaiting response headers|i/o timeout|tls handshake timeout|context deadline exceeded|request canceled|connection reset by peer|unexpected eof|temporary failure in name resolution|no such host|connection refused|429 too many requests|502 bad gateway|503 service unavailable|504 gateway timeout' \
      "$compose_stderr"; then
      return 1
    fi

    if (( attempt >= max_attempts )); then
      return 1
    fi

    printf 'AVISO: registry temporariamente indisponível (tentativa %d/%d). Nova tentativa em %ds.\n' \
      "$attempt" "$max_attempts" "$delay" >&2
    sleep "$delay"
    attempt=$((attempt + 1))
    delay=$((delay * 2))
  done

  return 1
}

if ! pull_images_with_retry; then
  cat "$compose_stderr" >&2
  fail "Falha ao baixar as imagens Docker após as tentativas automáticas."
fi

: >"$compose_stderr"
if ! bash "$ROOT/scripts/compose.sh" up -d --remove-orphans >/dev/null 2>"$compose_stderr"; then
  cat "$compose_stderr" >&2
  printf '\n=== Diagnóstico do Deluge init ===\n' >&2
  bash "$ROOT/scripts/compose.sh" ps --all >&2 || true
  bash "$ROOT/scripts/compose.sh" logs --no-color --tail=100 deluge-init >&2 || true
  fail "Falha ao iniciar os serviços Docker. O log do deluge-init foi exibido acima."
fi

# Verify the real mount paths from the app user before issuing API writes.
for service in radarr sonarr; do
  if [[ "$service" == radarr ]]; then library=/data/media/movies; else library=/data/media/tv; fi
  if ! bash "$ROOT/scripts/compose.sh" exec -T --user "$PUID:$PGID" "$service" sh -c 'test -d "$1" && test -w "$1" && test -d /data/downloads && test -w /data/downloads' sh "$library"; then
    bash "$ROOT/scripts/compose.sh" exec -T "$service" ls -ld /data /data/media "$library" /data/downloads >&2 || true
    fail "Mount ou permissão inválida em $service: $library. Verifique leitura/travessia de DATA_ROOT e DATA_ROOT/media pelo PUID/PGID; discos existentes não são alterados automaticamente."
  fi
done

if ! bash "$ROOT/scripts/compose.sh" --profile bootstrap run --rm --no-deps bootstrap \
  >"$bootstrap_stdout" 2>"$bootstrap_stderr"; then
  cat "$bootstrap_stderr" >&2
  fail "A configuração automática falhou. Consulte os erros acima."
fi

# Preserve warnings even when provisioning succeeds (stdout remains credentials only).
cat "$bootstrap_stderr" >&2

grep -E '^(Jellyfin|Radarr|Sonarr|Prowlarr|Seerr|Deluge): ' \
  "$bootstrap_stdout" >"$credentials_output" || true

for platform in Jellyfin Radarr Sonarr Prowlarr Seerr Deluge; do
  count="$(grep -c "^${platform}: " "$credentials_output" || true)"
  [[ "$count" -eq 1 ]] || {
    cat "$bootstrap_stderr" >&2
    fail "O bootstrap não retornou exatamente uma credencial para ${platform}."
  }
done

credential_count="$(wc -l <"$credentials_output")"
[[ "$credential_count" -eq 6 ]] || {
  cat "$bootstrap_stderr" >&2
  fail "O bootstrap retornou linhas de credenciais inesperadas."
}

cat "$credentials_output"

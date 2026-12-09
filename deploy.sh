#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

[[ "$(id -u)" -eq 0 ]] || fail "Run as root: sudo bash ./deploy.sh"
command -v flock >/dev/null 2>&1 || fail "flock not found. Install util-linux."
exec 9>/run/lock/jelly-stack.lock
flock -n 9 || fail "Another Jelly Stack operation is running."
command -v docker >/dev/null 2>&1 || fail "Docker is not installed."
command -v python3 >/dev/null 2>&1 || fail "Install Python 3."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin not found."

# Habilita/inicia o Docker antes de testar a conexão com o daemon.
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  systemctl enable --now docker >/dev/null 2>&1
fi
docker info >/dev/null 2>&1 || fail "Docker daemon is not running or is inaccessible."
[[ -f .env ]] || fail ".env is missing. Copy .env.example to .env."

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
  [[ "$resolved" != "/" ]] || fail "Media paths must not resolve to the filesystem root."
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
python3 scripts/operations.py ports >&2 || fail "Port preflight failed; resolve conflicts before deploying."

# Refuse unsafe or public backup directories before touching application data.
python3 scripts/snapshot_guard.py prepare
mkdir -p \
  "$ROOT/config/seerr" \
  "$ROOT/config/radarr" \
  "$ROOT/config/sonarr" \
  "$ROOT/config/prowlarr" \
  "$ROOT/config/deluge" \
  "$ROOT/config/jellyfin/cache"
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

# Prepare the dashboard's separate read-only aggregate snapshot mount.
if [[ "$(read_env DASHBOARD_ENABLED)" == true ]]; then
  python3 scripts/dashboard_snapshot.py prepare
  python3 scripts/build-dashboard.py >&2
  python3 scripts/build-dashboard-backend.py >&2
fi

# Seed optional media assistants before starting containers; never replace user settings.
if [[ "$(read_env SUGGESTARR_ENABLED)" == true || "$(read_env MAINTAINERR_ENABLED)" == true ]]; then
  python3 scripts/init-media-assistants.py
fi

assistant_pending="$(python3 scripts/init-media-assistants.py pending)"
read -r -a pending_assistants <<< "$assistant_pending"
start_services=()
if [[ " $assistant_pending " == *' suggestarr '* ]]; then
  # Keep fresh SuggestArr offline until its generated settings are complete.
  configured_services="$(bash "$ROOT/scripts/compose.sh" config --services)"
  while IFS= read -r service; do
    [[ "$service" == suggestarr || "$service" == bootstrap || -z "$service" ]] || start_services+=("$service")
  done <<< "$configured_services"
  if [[ "$(docker inspect -f '{{.State.Running}}' jelly-suggestarr 2>/dev/null || true)" == true ]]; then
    fail "Fresh SuggestArr setup is pending but its container is already running; stop it before redeploying."
  fi
fi

# Generate the private Recyclarr server key before starting the container.
if [[ "$(read_env RECYCLARR_ENABLED)" == true ]]; then
  python3 scripts/init-recyclarr.py prepare
fi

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
assistant_output="$(mktemp -d)"
cleanup() {
  rm -f "$compose_stderr" "$bootstrap_stdout" "$bootstrap_stderr" "$credentials_output"
  rm -rf -- "$assistant_output"
}
trap cleanup EXIT

if ! python3 "$ROOT/scripts/pull-images.py" >/dev/null 2>"$compose_stderr"; then
  cat "$compose_stderr" >&2
  fail "Docker image pulls failed after retries."
fi

: >"$compose_stderr"
if ! bash "$ROOT/scripts/compose.sh" up -d --remove-orphans --pull never "${start_services[@]}" >/dev/null 2>"$compose_stderr"; then
  cat "$compose_stderr" >&2
  printf '\n=== Deluge initializer diagnostics ===\n' >&2
  bash "$ROOT/scripts/compose.sh" ps --all >&2 || true
  bash "$ROOT/scripts/compose.sh" logs --no-color --tail=100 deluge-init >&2 || true
  fail "Docker services failed to start. The deluge-init log is shown above."
fi

# Verify the real mount paths from the app user before issuing API writes.
for service in radarr sonarr; do
  if [[ "$service" == radarr ]]; then library=/data/media/movies; else library=/data/media/tv; fi
  if ! bash "$ROOT/scripts/compose.sh" exec -T --user "$PUID:$PGID" "$service" sh -c 'test -d "$1" && test -w "$1" && test -d /data/downloads && test -w /data/downloads' sh "$library"; then
    bash "$ROOT/scripts/compose.sh" exec -T "$service" ls -ld /data /data/media "$library" /data/downloads >&2 || true
    fail "Invalid mount or permissions for $service: $library. Check PUID/PGID traversal access to DATA_ROOT and DATA_ROOT/media; existing disks are not changed automatically."
  fi
done

if ! bash "$ROOT/scripts/compose.sh" --profile bootstrap run --rm --no-deps --pull never bootstrap \
  >"$bootstrap_stdout" 2>"$bootstrap_stderr"; then
  cat "$bootstrap_stderr" >&2
  fail "Automatic configuration failed. See errors above."
fi

# Fresh assistant connections are configured only after the core bootstrap.
if (( ${#pending_assistants[@]} )); then
  if ! bash "$ROOT/scripts/compose.sh" --profile bootstrap run --rm --no-deps --pull never \
      --volume "$assistant_output:/assistant-output" --entrypoint python3 bootstrap \
      /bootstrap/assistant_setup.py "${pending_assistants[@]}" >/dev/null 2>"$compose_stderr"; then
    cat "$compose_stderr" >&2
    fail "Automatic assistant setup failed; existing settings are preserved. Check the stage above."
  fi
  python3 scripts/init-media-assistants.py finish "$assistant_output"
  if [[ " $assistant_pending " == *' suggestarr '* ]]; then
    bash "$ROOT/scripts/compose.sh" up -d --no-deps --pull never --wait --wait-timeout 180 suggestarr >/dev/null 2>"$compose_stderr" || fail "SuggestArr startup failed."
  fi
fi

# Arr API keys are available only after the core services have started.
# Recyclarr v9 reloads YAML only on its periodic guide check. Restart after
# provisioning so the persistent server loads the configuration immediately.
if [[ "$(read_env RECYCLARR_ENABLED)" == true ]]; then
  if [[ "$(read_env RECYCLARR_PTBR_ENABLED)" == true ]]; then
    # Prevent a scheduled sync while the config/provider files are changed.
    bash "$ROOT/scripts/compose.sh" stop recyclarr >/dev/null 2>"$compose_stderr" || fail "Could not stop Recyclarr safely."
  fi
  python3 scripts/init-recyclarr.py configure
  if ! bash "$ROOT/scripts/compose.sh" restart recyclarr >/dev/null 2>"$compose_stderr" ||
     ! bash "$ROOT/scripts/compose.sh" up -d --no-deps --no-recreate --pull never --wait --wait-timeout 180 recyclarr >/dev/null 2>>"$compose_stderr"; then
    cat "$compose_stderr" >&2
    fail "Recyclarr failed to start with its provisioned configuration."
  fi
fi

# Initial aggregate snapshot; a reporting failure must not break media provisioning.
if [[ "$(read_env DASHBOARD_ENABLED)" == true ]]; then
  python3 scripts/dashboard_snapshot.py collect >&2 || printf 'WARNING: dashboard metrics unavailable; run the diagnostics monitor.\n' >&2
fi

# Preserve warnings even when provisioning succeeds (stdout remains credentials only).
cat "$bootstrap_stderr" >&2

grep -E '^(Jellyfin|Radarr|Sonarr|Prowlarr|Seerr|Deluge): ' \
  "$bootstrap_stdout" >"$credentials_output" || true

for platform in Jellyfin Radarr Sonarr Prowlarr Seerr Deluge; do
  count="$(grep -c "^${platform}: " "$credentials_output" || true)"
  [[ "$count" -eq 1 ]] || {
    cat "$bootstrap_stderr" >&2
    fail "Bootstrap did not return exactly one credential for ${platform}."
  }
done

credential_count="$(wc -l <"$credentials_output")"
[[ "$credential_count" -eq 6 ]] || {
  cat "$bootstrap_stderr" >&2
  fail "Bootstrap returned unexpected credential lines."
}

cat "$credentials_output"

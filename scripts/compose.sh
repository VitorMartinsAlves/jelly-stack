#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ROOT/.env" ]] || fail ".env not found."
bash "$ROOT/scripts/validate-env.sh" "$ROOT/.env" >/dev/null

read_env() {
  local key="$1"
  awk -v wanted="$key" '
    BEGIN { FS = "=" }
    $1 == wanted {
      sub(/^[^=]*=/, "")
      sub(/\r$/, "")
      print
      exit
    }
  ' "$ROOT/.env"
}

vpn_enabled="$(read_env VPN_ENABLED)"
bazarr_enabled="$(read_env BAZARR_ENABLED)"
qbittorrent_enabled="$(read_env QBITTORRENT_ENABLED)"
dashboard_enabled="$(read_env DASHBOARD_ENABLED)"
recyclarr_enabled="$(read_env RECYCLARR_ENABLED)"
suggestarr_enabled="$(read_env SUGGESTARR_ENABLED)"
maintainerr_enabled="$(read_env MAINTAINERR_ENABLED)"
gpu_mode="$(read_env JELLYFIN_GPU)"
gpu_mode="${gpu_mode:-none}"
storage_mode="$(read_env STORAGE_MODE)"
storage_mode="${storage_mode:-auto}"
if [[ "$storage_mode" == auto ]]; then
  if [[ -z "$(read_env DOWNLOADS_PATH)$(read_env MOVIES_PATH)$(read_env TV_PATH)" ]]; then
    storage_mode="shared"
  else
    storage_mode="split"
  fi
fi
vpn_enabled="${vpn_enabled:-false}"

# O arquivo .env do projeto é a fonte de verdade. Não permita que variáveis
# exportadas no shell sobrescrevam caminhos, portas ou credenciais da stack.
unset TZ PUID PGID STORAGE_MODE DATA_ROOT DOWNLOADS_PATH MOVIES_PATH TV_PATH WEB_BIND_IP VPN_ENABLED VPN_SERVICE_PROVIDER VPN_TYPE VPN_SERVER_COUNTRIES \
  WIREGUARD_PRIVATE_KEY WIREGUARD_ADDRESSES OPENVPN_USER OPENVPN_PASSWORD OPENVPN_PROTOCOL \
  STACK_ADMIN_USERNAME STACK_ADMIN_PASSWORD SEERR_ADMIN_EMAIL BOOTSTRAP_TIMEOUT \
  RADARR_ADMIN_PASSWORD SONARR_ADMIN_PASSWORD PROWLARR_ADMIN_PASSWORD DELUGE_ADMIN_PASSWORD \
  JELLYFIN_UI_CULTURE JELLYFIN_METADATA_COUNTRY JELLYFIN_METADATA_LANGUAGE MEDIA_LANGUAGE DEFAULT_QUALITY_PROFILE \
  JELLYFIN_GPU JELLYFIN_RENDER_DEVICE JELLYFIN_RENDER_GID \
  BAZARR_ENABLED QBITTORRENT_ENABLED DASHBOARD_ENABLED DASHBOARD_AUTH_ENABLED DASHBOARD_ADMIN_ENABLED RECYCLARR_ENABLED SUGGESTARR_ENABLED MAINTAINERR_ENABLED DELUGE_AUTO_CONFIGURE \
  DOWNLOAD_CLIENT QBITTORRENT_AUTO_CONFIGURE QBITTORRENT_ADMIN_PASSWORD BAZARR_AUTO_CONFIGURE BAZARR_ADMIN_PASSWORD BAZARR_API_KEY \
  COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES COMPOSE_ENV_FILES COMPOSE_DISABLE_ENV_FILE

compose_args=(--env-file "$ROOT/.env" -f "$ROOT/compose.yaml")
if [[ "$vpn_enabled" == true || "$storage_mode" == shared ]]; then
  compose_version="$(docker compose version --short 2>/dev/null)"
  if [[ "$compose_version" =~ ^v?([0-9]+)\.([0-9]+)\.([0-9]+) ]]; then
    major="${BASH_REMATCH[1]}"
    minor="${BASH_REMATCH[2]}"
    patch="${BASH_REMATCH[3]}"
  else
    fail "Could not identify the Docker Compose version."
  fi
  (( major > 2 || (major == 2 && (minor > 24 || (minor == 24 && patch >= 4))) )) ||
    fail "Shared storage and VPN modes require Docker Compose 2.24.4 or newer."
fi
if [[ "$storage_mode" == shared ]]; then
  [[ -f "$ROOT/compose.shared.yaml" ]] || fail "compose.shared.yaml not found."
  compose_args+=(-f "$ROOT/compose.shared.yaml")
fi
if [[ "$vpn_enabled" == true ]]; then
  [[ -f "$ROOT/compose.vpn.yaml" ]] || fail "compose.vpn.yaml not found."
  compose_args+=(-f "$ROOT/compose.vpn.yaml")
fi

case "$gpu_mode" in
  none) ;;
  vaapi|nvidia) compose_args+=(-f "$ROOT/compose.gpu.$gpu_mode.yaml") ;;
  *) fail "JELLYFIN_GPU must be none, vaapi or nvidia." ;;
esac

mode=direct
[[ "$vpn_enabled" != true ]] || mode=vpn
if [[ "$bazarr_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.bazarr.yaml")
  mode+="-bazarr"
fi
if [[ "$qbittorrent_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.qbittorrent.yaml")
  if [[ "$vpn_enabled" == true ]]; then
    compose_args+=(-f "$ROOT/compose.qbittorrent.vpn.yaml")
  fi
  mode+="-qbittorrent"
fi
if [[ "$dashboard_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.dashboard.yaml")
  mode+="-dashboard"
fi

if [[ "$recyclarr_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.recyclarr.yaml")
  mode+="-recyclarr"
fi

if [[ "$suggestarr_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.suggestarr.yaml")
  mode+="-suggestarr"
fi
if [[ "$maintainerr_enabled" == true ]]; then
  compose_args+=(-f "$ROOT/compose.maintainerr.yaml")
  mode+="-maintainerr"
fi

lock="$ROOT/compose.images.$mode.yaml"
# Internal query used by lock-images.sh so the filename always matches the topology.
if [[ $# -eq 1 && "$1" == --jelly-image-lock-path ]]; then
  printf '%s\n' "$lock"
  exit 0
fi
if [[ "${JELLY_SKIP_IMAGE_LOCK:-0}" != 1 && -f "$lock" ]]; then
  compose_args+=(-f "$lock")
fi

exec docker compose "${compose_args[@]}" "$@"

#!/usr/bin/env bash
set -Eeuo pipefail

ENV_FILE="${1:-.env}"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ENV_FILE" ]] || fail "Environment file not found: $ENV_FILE"
command -v realpath >/dev/null 2>&1 || fail "realpath not found. Install coreutils."

# Não use "source" em .env: o arquivo contém segredos e não deve executar shell.
# Também rejeitamos chaves duplicadas para evitar divergência entre este validador
# e a interpretação do Docker Compose.
if ! awk '
  {
    sub(/\r$/, "")
    if ($0 ~ /^[[:space:]]*$/ || $0 ~ /^[[:space:]]*#/) next
    if ($0 !~ /^[A-Za-z_][A-Za-z0-9_]*=/) {
      printf "ERROR: invalid format on environment line %d. Use KEY=VALUE.\n", NR > "/dev/stderr"
      exit 1
    }
    key = $0
    sub(/=.*/, "", key)
    value = substr($0, length(key) + 2)
    # The shell scripts read literal values, whereas Compose interprets quotes,
    # interpolation, whitespace and inline comments. Reject ambiguous input.
    if (key ~ /^COMPOSE_/) {
      printf "ERROR: line %d: COMPOSE_* variables are not allowed.\n", NR > "/dev/stderr"
      exit 1
    }
    if (value ~ /^[[:space:]"\047]/ || value ~ /[[:space:]]$/ || value ~ /[[:space:]]#/ || index(value, "$")) {
      printf "ERROR: line %d: use a literal value without leading quotes, interpolation, surrounding whitespace or inline comments.\n", NR > "/dev/stderr"
      exit 1
    }
    if (seen[key]++) {
      printf "ERROR: duplicate environment key: %s\n", key > "/dev/stderr"
      exit 1
    }
  }
' "$ENV_FILE"; then
  fail "Correct the environment file format."
fi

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
  ' "$ENV_FILE"
}

valid_id() {
  local value="$1"
  [[ "$value" =~ ^(0|[1-9][0-9]*)$ ]] || return 1
  (("${#value}" <= 10)) || return 1
  (( 10#$value <= 2147483647 ))
}

vpn_enabled="$(read_env VPN_ENABLED)"
vpn_enabled="${vpn_enabled:-false}"
case "$vpn_enabled" in
  false)
    ;;
  true)
    provider="$(read_env VPN_SERVICE_PROVIDER)"
    vpn_type="$(read_env VPN_TYPE)"
    wg_key="$(read_env WIREGUARD_PRIVATE_KEY)"
    openvpn_user="$(read_env OPENVPN_USER)"
    openvpn_password="$(read_env OPENVPN_PASSWORD)"
    openvpn_protocol="$(read_env OPENVPN_PROTOCOL)"

    [[ -n "$provider" && "$provider" != "CHANGE_ME" ]] || fail "Set VPN_SERVICE_PROVIDER when VPN_ENABLED=true."

    case "${vpn_type:-wireguard}" in
      wireguard)
        [[ -n "$wg_key" && "$wg_key" != "CHANGE_ME" ]] || fail "Set WIREGUARD_PRIVATE_KEY for WireGuard."
        ;;
      openvpn)
        [[ -n "$openvpn_user" && -n "$openvpn_password" ]] || fail "Set OPENVPN_USER and OPENVPN_PASSWORD for OpenVPN."
        case "${openvpn_protocol:-udp}" in
          udp|tcp) ;;
          *) fail "OPENVPN_PROTOCOL must be udp or tcp." ;;
        esac
        ;;
      *)
        fail "VPN_TYPE must be wireguard or openvpn."
        ;;
    esac
    ;;
  *)
    fail "VPN_ENABLED must be true or false."
    ;;
esac

for key in BAZARR_ENABLED QBITTORRENT_ENABLED DASHBOARD_ENABLED DASHBOARD_AUTH_ENABLED DASHBOARD_ADMIN_ENABLED RECYCLARR_ENABLED RECYCLARR_PTBR_ENABLED SUGGESTARR_ENABLED MAINTAINERR_ENABLED SUGGESTARR_AUTO_CONFIGURE MAINTAINERR_AUTO_CONFIGURE DELUGE_AUTO_CONFIGURE QBITTORRENT_AUTO_CONFIGURE BAZARR_AUTO_CONFIGURE; do
  value="$(read_env "$key")"
  case "${value:-false}" in
    true|false) ;;
    *) fail "$key must be true or false." ;;
  esac
done

if [[ "$(read_env DASHBOARD_ADMIN_ENABLED)" == true && "$(read_env DASHBOARD_AUTH_ENABLED)" != true ]]; then
  fail "DASHBOARD_ADMIN_ENABLED requires DASHBOARD_AUTH_ENABLED=true."
fi

if [[ "$(read_env DASHBOARD_AUTH_ENABLED)" == true && "$(read_env DASHBOARD_ENABLED)" != true ]]; then
  fail "DASHBOARD_AUTH_ENABLED requires DASHBOARD_ENABLED=true."
fi

if [[ "$(read_env RECYCLARR_PTBR_ENABLED)" == true && "$(read_env RECYCLARR_ENABLED)" != true ]]; then
  fail "RECYCLARR_PTBR_ENABLED requires RECYCLARR_ENABLED=true."
fi

client="$(read_env DOWNLOAD_CLIENT)"
case "${client:-deluge}" in
  deluge|manual) ;;
  qbittorrent)
    [[ "$(read_env QBITTORRENT_ENABLED)" == true && "$(read_env QBITTORRENT_AUTO_CONFIGURE)" == true ]] ||
      fail "DOWNLOAD_CLIENT=qbittorrent requires QBITTORRENT_ENABLED=true and QBITTORRENT_AUTO_CONFIGURE=true."
    ;;
  *) fail "DOWNLOAD_CLIENT must be deluge, qbittorrent or manual." ;;
esac
for pair in BAZARR QBITTORRENT SUGGESTARR MAINTAINERR; do
  if [[ "$(read_env "${pair}_AUTO_CONFIGURE")" == true ]]; then
    [[ "$(read_env "${pair}_ENABLED")" == true ]] ||
      fail "$pair automatic configuration requires the add-on to be enabled."
  fi
done

stack_username="$(read_env STACK_ADMIN_USERNAME)"
stack_password="$(read_env STACK_ADMIN_PASSWORD)"
bootstrap_timeout="$(read_env BOOTSTRAP_TIMEOUT)"
pu_id="$(read_env PUID)"
pg_id="$(read_env PGID)"
bind_ip="$(read_env WEB_BIND_IP)"
data_root="$(read_env DATA_ROOT)"
downloads_path="$(read_env DOWNLOADS_PATH)"
movies_path="$(read_env MOVIES_PATH)"
tv_path="$(read_env TV_PATH)"
storage_mode="$(read_env STORAGE_MODE)"
storage_mode="${storage_mode:-auto}"
case "$storage_mode" in
  auto) if [[ -z "$downloads_path$movies_path$tv_path" ]]; then storage_mode="shared"; else storage_mode="split"; fi ;;
  shared) [[ -z "$downloads_path$movies_path$tv_path" ]] || fail "STORAGE_MODE=shared requires empty individual paths." ;;
  split) ;;
  *) fail "STORAGE_MODE must be auto, shared or split." ;;
esac

stack_username="${stack_username:-admin}"
[[ -n "$stack_username" && "$stack_username" != *[[:space:]]* ]] || fail "STACK_ADMIN_USERNAME must not contain spaces."
[[ -n "$stack_password" && "$stack_password" != "CHANGE_ME" && ${#stack_password} -ge 10 ]] || fail "STACK_ADMIN_PASSWORD must be at least 10 characters and not CHANGE_ME."
for key in RADARR_ADMIN_PASSWORD SONARR_ADMIN_PASSWORD PROWLARR_ADMIN_PASSWORD DELUGE_ADMIN_PASSWORD QBITTORRENT_ADMIN_PASSWORD BAZARR_ADMIN_PASSWORD; do
  value="$(read_env "$key")"
  [[ -z "$value" || ( "$value" != CHANGE_ME && "${#value}" -ge 10 ) ]] ||
    fail "$key must be empty or at least 10 characters."
done
gpu_mode="$(read_env JELLYFIN_GPU)"
gpu_mode="${gpu_mode:-none}"
case "$gpu_mode" in
  none|nvidia) ;;
  vaapi)
    render_device="$(read_env JELLYFIN_RENDER_DEVICE)"
    render_device="${render_device:-/dev/dri/renderD128}"
    [[ "$render_device" =~ ^/dev/dri/renderD[0-9]+$ ]] ||
      fail "JELLYFIN_RENDER_DEVICE must be a DRM render node."
    render_gid="$(read_env JELLYFIN_RENDER_GID)"
    valid_id "$render_gid" || fail "JELLYFIN_RENDER_GID must be the numeric host device group."
    ;;
  *) fail "JELLYFIN_GPU must be none, vaapi or nvidia." ;;
esac
media_language="$(read_env MEDIA_LANGUAGE)"
case "${media_language:-pt-BR}" in
  pt-BR|default) ;;
  *) fail "MEDIA_LANGUAGE must be pt-BR or default." ;;
esac
for key in JELLYFIN_UI_CULTURE JELLYFIN_METADATA_LANGUAGE; do
  value="$(read_env "$key")"
  [[ -z "$value" || "$value" =~ ^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$ ]] ||
    fail "$key must be a language tag."
done
value="$(read_env JELLYFIN_METADATA_COUNTRY)"
[[ -z "$value" || "$value" =~ ^[A-Z]{2}$ ]] ||
  fail "JELLYFIN_METADATA_COUNTRY must be a two-letter uppercase country code."
bootstrap_timeout="${bootstrap_timeout:-600}"
if [[ ! "$bootstrap_timeout" =~ ^[1-9][0-9]{1,3}$ ]] ||
   (( 10#$bootstrap_timeout < 60 || 10#$bootstrap_timeout > 3600 )); then
  fail "BOOTSTRAP_TIMEOUT must be an integer from 60 to 3600 seconds."
fi

pu_id="${pu_id:-1000}"
pg_id="${pg_id:-1000}"
valid_id "$pu_id" || fail "PUID must be an integer from 0 to 2147483647 without leading zeros."
valid_id "$pg_id" || fail "PGID must be an integer from 0 to 2147483647 without leading zeros."

bind_ip="${bind_ip:-127.0.0.1}"
[[ "$bind_ip" =~ ^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$ ]] || fail "WEB_BIND_IP must be a valid IPv4 address."
IFS='.' read -r -a octets <<< "$bind_ip"
for octet in "${octets[@]}"; do
  (( octet <= 255 )) || fail "WEB_BIND_IP contains an octet greater than 255."
done

# Evita que uma configuração acidental monte todo o filesystem do host em /data.
data_root="${data_root:-./data}"
case "$data_root" in
  \"*|\'*) fail "DATA_ROOT must be unquoted in .env." ;;
esac
env_dir="$(cd "$(dirname "$ENV_FILE")" && pwd -P)"
if [[ "$data_root" = /* ]]; then
  data_path="$data_root"
else
  data_path="$env_dir/$data_root"
fi
data_path="$(realpath -m -- "$data_path")"
[[ "$data_path" != "/" ]] || fail "DATA_ROOT must not resolve to the filesystem root."

validate_optional_path() {
  local key="$1" configured="$2" fallback="$3" resolved
  configured="${configured:-$fallback}"
  case "$configured" in
    \"*|\'*) fail "$key must be unquoted in .env." ;;
  esac
  if [[ "$configured" = /* ]]; then
    resolved="$configured"
  else
    resolved="$env_dir/$configured"
  fi
  resolved="$(realpath -m -- "$resolved")"
  [[ "$resolved" != "/" ]] || fail "$key must not resolve to the filesystem root."
  printf '%s' "$resolved"
}

downloads_resolved="$(validate_optional_path DOWNLOADS_PATH "$downloads_path" "$data_root/downloads")"
movies_resolved="$(validate_optional_path MOVIES_PATH "$movies_path" "$data_root/media/movies")"
tv_resolved="$(validate_optional_path TV_PATH "$tv_path" "$data_root/media/tv")"

overlap() {
  [[ "$1" == "$2" || "$1" == "$2/"* || "$2" == "$1/"* ]]
}

if overlap "$downloads_resolved" "$movies_resolved" ||
   overlap "$downloads_resolved" "$tv_resolved" ||
   overlap "$movies_resolved" "$tv_resolved"; then
  fail "Download, movie and TV directories must be distinct and must not overlap."
fi
for media_path in "$downloads_resolved" "$movies_resolved" "$tv_resolved"; do
  for protected in config backups bootstrap scripts tests docs dashboard .git .github; do
    if overlap "$media_path" "$(realpath -m -- "$env_dir/$protected")"; then
      fail "Media path conflicts with an internal stack directory."
    fi
  done
done

if [[ "$storage_mode" == shared ]]; then
  # The entire root becomes visible to Radarr/Sonarr. Do not expose config,
  # repository files or symlinked libraries outside that root.
  for protected in config backups bootstrap scripts tests docs dashboard .git .github; do
    if overlap "$data_path" "$(realpath -m -- "$env_dir/$protected")"; then
      fail "Shared DATA_ROOT conflicts with an internal stack directory."
    fi
  done
  [[ "$downloads_resolved" == "$data_path/downloads" &&
     "$movies_resolved" == "$data_path/media/movies" &&
     "$tv_resolved" == "$data_path/media/tv" ]] ||
    fail "Shared mode requires real directories under DATA_ROOT without symlink redirection."
fi

printf 'Environment configuration valid. VPN_ENABLED=%s STORAGE_MODE=%s\n' "$vpn_enabled" "$storage_mode"

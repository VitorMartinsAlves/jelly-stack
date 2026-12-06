#!/usr/bin/env bash
set -Eeuo pipefail

ENV_FILE="${1:-.env}"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ENV_FILE" ]] || fail "Arquivo de ambiente não encontrado: $ENV_FILE"
command -v realpath >/dev/null 2>&1 || fail "realpath não encontrado. Instale o pacote coreutils."

# Não use "source" em .env: o arquivo contém segredos e não deve executar shell.
# Também rejeitamos chaves duplicadas para evitar divergência entre este validador
# e a interpretação do Docker Compose.
if ! awk '
  {
    sub(/\r$/, "")
    if ($0 ~ /^[[:space:]]*$/ || $0 ~ /^[[:space:]]*#/) next
    if ($0 !~ /^[A-Za-z_][A-Za-z0-9_]*=/) {
      printf "ERRO: linha %d do arquivo de ambiente tem formato inválido. Use CHAVE=VALOR.\n", NR > "/dev/stderr"
      exit 1
    }
    key = $0
    sub(/=.*/, "", key)
    value = substr($0, length(key) + 2)
    # The shell scripts read literal values, whereas Compose interprets quotes,
    # interpolation, whitespace and inline comments. Reject ambiguous input.
    if (key ~ /^COMPOSE_/) {
      printf "ERRO: linha %d: variáveis COMPOSE_* não são permitidas.\n", NR > "/dev/stderr"
      exit 1
    }
    if (value ~ /^[[:space:]"\047]/ || value ~ /[[:space:]]$/ || value ~ /[[:space:]]#/ || index(value, "$")) {
      printf "ERRO: linha %d: use valor literal sem aspas iniciais, interpolação, espaços nas bordas ou comentário inline.\n", NR > "/dev/stderr"
      exit 1
    }
    if (seen[key]++) {
      printf "ERRO: chave duplicada no arquivo de ambiente: %s\n", key > "/dev/stderr"
      exit 1
    }
  }
' "$ENV_FILE"; then
  fail "Corrija o formato do arquivo de ambiente."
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

    [[ -n "$provider" && "$provider" != "CHANGE_ME" ]] || fail "Preencha VPN_SERVICE_PROVIDER quando VPN_ENABLED=true."

    case "${vpn_type:-wireguard}" in
      wireguard)
        [[ -n "$wg_key" && "$wg_key" != "CHANGE_ME" ]] || fail "Preencha WIREGUARD_PRIVATE_KEY para WireGuard."
        ;;
      openvpn)
        [[ -n "$openvpn_user" && -n "$openvpn_password" ]] || fail "Preencha OPENVPN_USER e OPENVPN_PASSWORD para OpenVPN."
        case "${openvpn_protocol:-udp}" in
          udp|tcp) ;;
          *) fail "OPENVPN_PROTOCOL deve ser udp ou tcp." ;;
        esac
        ;;
      *)
        fail "VPN_TYPE deve ser wireguard ou openvpn."
        ;;
    esac
    ;;
  *)
    fail "VPN_ENABLED deve ser true ou false."
    ;;
esac

for key in BAZARR_ENABLED QBITTORRENT_ENABLED DASHBOARD_ENABLED DELUGE_AUTO_CONFIGURE QBITTORRENT_AUTO_CONFIGURE BAZARR_AUTO_CONFIGURE; do
  value="$(read_env "$key")"
  case "${value:-false}" in
    true|false) ;;
    *) fail "$key must be true or false." ;;
  esac
done

client="$(read_env DOWNLOAD_CLIENT)"
case "${client:-deluge}" in
  deluge|manual) ;;
  qbittorrent)
    [[ "$(read_env QBITTORRENT_ENABLED)" == true && "$(read_env QBITTORRENT_AUTO_CONFIGURE)" == true ]] ||
      fail "DOWNLOAD_CLIENT=qbittorrent requires QBITTORRENT_ENABLED=true and QBITTORRENT_AUTO_CONFIGURE=true."
    ;;
  *) fail "DOWNLOAD_CLIENT must be deluge, qbittorrent or manual." ;;
esac
for pair in BAZARR QBITTORRENT; do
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
  shared) [[ -z "$downloads_path$movies_path$tv_path" ]] || fail "STORAGE_MODE=shared exige caminhos individuais vazios." ;;
  split) ;;
  *) fail "STORAGE_MODE deve ser auto, shared ou split." ;;
esac

stack_username="${stack_username:-admin}"
[[ -n "$stack_username" && "$stack_username" != *[[:space:]]* ]] || fail "STACK_ADMIN_USERNAME deve ser um nome sem espaços."
[[ -n "$stack_password" && "$stack_password" != "CHANGE_ME" && ${#stack_password} -ge 10 ]] || fail "STACK_ADMIN_PASSWORD deve conter pelo menos 10 caracteres e não pode ser CHANGE_ME."
for key in RADARR_ADMIN_PASSWORD SONARR_ADMIN_PASSWORD PROWLARR_ADMIN_PASSWORD DELUGE_ADMIN_PASSWORD QBITTORRENT_ADMIN_PASSWORD BAZARR_ADMIN_PASSWORD; do
  value="$(read_env "$key")"
  [[ -z "$value" || ( "$value" != CHANGE_ME && "${#value}" -ge 10 ) ]] ||
    fail "$key deve ficar vazia ou ter pelo menos 10 caracteres."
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
  fail "BOOTSTRAP_TIMEOUT deve ser um inteiro entre 60 e 3600 segundos."
fi

pu_id="${pu_id:-1000}"
pg_id="${pg_id:-1000}"
valid_id "$pu_id" || fail "PUID deve ser um inteiro entre 0 e 2147483647, sem zeros à esquerda."
valid_id "$pg_id" || fail "PGID deve ser um inteiro entre 0 e 2147483647, sem zeros à esquerda."

bind_ip="${bind_ip:-127.0.0.1}"
[[ "$bind_ip" =~ ^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$ ]] || fail "WEB_BIND_IP deve ser um endereço IPv4 válido."
IFS='.' read -r -a octets <<< "$bind_ip"
for octet in "${octets[@]}"; do
  (( octet <= 255 )) || fail "WEB_BIND_IP contém um octeto maior que 255."
done

# Evita que uma configuração acidental monte todo o filesystem do host em /data.
data_root="${data_root:-./data}"
case "$data_root" in
  \"*|\'*) fail "DATA_ROOT deve ser informado sem aspas no arquivo .env." ;;
esac
env_dir="$(cd "$(dirname "$ENV_FILE")" && pwd -P)"
if [[ "$data_root" = /* ]]; then
  data_path="$data_root"
else
  data_path="$env_dir/$data_root"
fi
data_path="$(realpath -m -- "$data_path")"
[[ "$data_path" != "/" ]] || fail "DATA_ROOT não pode resolver para o diretório raiz do sistema."

validate_optional_path() {
  local key="$1" configured="$2" fallback="$3" resolved
  configured="${configured:-$fallback}"
  case "$configured" in
    \"*|\'*) fail "$key deve ser informado sem aspas no arquivo .env." ;;
  esac
  if [[ "$configured" = /* ]]; then
    resolved="$configured"
  else
    resolved="$env_dir/$configured"
  fi
  resolved="$(realpath -m -- "$resolved")"
  [[ "$resolved" != "/" ]] || fail "$key não pode resolver para o diretório raiz do sistema."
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
  fail "As pastas de downloads, filmes e séries devem ser distintas e não podem estar contidas umas nas outras."
fi
for media_path in "$downloads_resolved" "$movies_resolved" "$tv_resolved"; do
  for protected in config backups bootstrap scripts tests docs dashboard .git .github; do
    if overlap "$media_path" "$(realpath -m -- "$env_dir/$protected")"; then
      fail "Caminho de mídia conflita com um diretório interno da stack."
    fi
  done
done

if [[ "$storage_mode" == shared ]]; then
  # The entire root becomes visible to Radarr/Sonarr. Do not expose config,
  # repository files or symlinked libraries outside that root.
  for protected in config backups bootstrap scripts tests docs dashboard .git .github; do
    if overlap "$data_path" "$(realpath -m -- "$env_dir/$protected")"; then
      fail "DATA_ROOT compartilhado conflita com diretório interno da stack."
    fi
  done
  [[ "$downloads_resolved" == "$data_path/downloads" &&
     "$movies_resolved" == "$data_path/media/movies" &&
     "$tv_resolved" == "$data_path/media/tv" ]] ||
    fail "Modo shared exige pastas reais dentro de DATA_ROOT, sem redirecionamento por symlink."
fi

printf 'Configuração de ambiente válida. VPN_ENABLED=%s STORAGE_MODE=%s\n' "$vpn_enabled" "$storage_mode"

#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ROOT/.env" ]] || fail "Arquivo .env não encontrado."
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
vpn_enabled="${vpn_enabled:-false}"

# O arquivo .env do projeto é a fonte de verdade. Não permita que variáveis
# exportadas no shell sobrescrevam caminhos, portas ou credenciais da stack.
unset TZ PUID PGID DATA_ROOT DOWNLOADS_PATH MOVIES_PATH TV_PATH WEB_BIND_IP VPN_ENABLED VPN_SERVICE_PROVIDER VPN_TYPE VPN_SERVER_COUNTRIES \
  WIREGUARD_PRIVATE_KEY WIREGUARD_ADDRESSES OPENVPN_USER OPENVPN_PASSWORD OPENVPN_PROTOCOL \
  STACK_ADMIN_USERNAME STACK_ADMIN_PASSWORD SEERR_ADMIN_EMAIL BOOTSTRAP_TIMEOUT \
  COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES COMPOSE_ENV_FILES COMPOSE_DISABLE_ENV_FILE

compose_args=(--env-file "$ROOT/.env" -f "$ROOT/compose.yaml")
if [[ "$vpn_enabled" == true ]]; then
  [[ -f "$ROOT/compose.vpn.yaml" ]] || fail "compose.vpn.yaml não encontrado."

  compose_version="$(docker compose version --short 2>/dev/null)"
  compose_version="${compose_version#v}"
  compose_major="${compose_version%%.*}"
  compose_rest="${compose_version#*.}"
  compose_minor="${compose_rest%%.*}"
  [[ "$compose_major" =~ ^[0-9]+$ && "$compose_minor" =~ ^[0-9]+$ ]] || fail "Não foi possível identificar a versão do Docker Compose."
  (( compose_major > 2 || (compose_major == 2 && compose_minor >= 24) )) || fail "O modo VPN exige Docker Compose v2.24.0 ou superior (suporte a !reset)."

  compose_args+=(-f "$ROOT/compose.vpn.yaml")
fi

exec docker compose "${compose_args[@]}" "$@"

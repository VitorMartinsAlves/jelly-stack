#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

fail() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -eq 0 ]] || fail "Execute como root: sudo bash ./deploy.sh"
command -v docker >/dev/null 2>&1 || fail "Docker não está instalado. Instale Docker Engine + Docker Compose plugin primeiro."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin não encontrado. Instale o plugin 'docker-compose-plugin'."
[[ -f .env ]] || fail "Arquivo .env não existe. Copie .env.example para .env e configure as credenciais da VPN."

get_env() {
  local key="$1"
  sed -n "s/^${key}=//p" .env | head -n1 | tr -d '\r'
}

provider="$(get_env VPN_SERVICE_PROVIDER)"
vpn_type="$(get_env VPN_TYPE)"
wg_key="$(get_env WIREGUARD_PRIVATE_KEY)"
openvpn_user="$(get_env OPENVPN_USER)"
openvpn_password="$(get_env OPENVPN_PASSWORD)"

[[ -n "$provider" && "$provider" != "CHANGE_ME" ]] || fail "Preencha VPN_SERVICE_PROVIDER no .env."
case "${vpn_type:-wireguard}" in
  wireguard)
    [[ -n "$wg_key" && "$wg_key" != "CHANGE_ME" ]] || fail "Preencha WIREGUARD_PRIVATE_KEY no .env."
    ;;
  openvpn)
    [[ -n "$openvpn_user" && -n "$openvpn_password" ]] || fail "Preencha OPENVPN_USER e OPENVPN_PASSWORD no .env."
    ;;
  *) fail "VPN_TYPE deve ser wireguard ou openvpn." ;;
esac

PUID="$(get_env PUID)"; PUID="${PUID:-1000}"
PGID="$(get_env PGID)"; PGID="${PGID:-1000}"
DATA_ROOT="$(get_env DATA_ROOT)"; DATA_ROOT="${DATA_ROOT:-./data}"
if [[ "$DATA_ROOT" = /* ]]; then DATA_PATH="$DATA_ROOT"; else DATA_PATH="$ROOT/$DATA_ROOT"; fi

mkdir -p \
  config/{seerr,radarr,sonarr,prowlarr,deluge,jellyfin/cache} \
  "$DATA_PATH"/{downloads/incomplete,downloads/complete,media/movies,media/tv} \
  backups
chown -R "$PUID:$PGID" config "$DATA_PATH"
chmod 600 .env

# Habilita o Docker no boot quando systemd está disponível.
if command -v systemctl >/dev/null 2>&1; then
  systemctl enable --now docker >/dev/null 2>&1 || true
fi

docker compose --env-file .env config -q
docker compose --env-file .env pull
docker compose --env-file .env up -d
docker compose --env-file .env ps

printf '\nStack iniciado. Consulte README.md para acesso, integração e configuração inicial.\n'
printf 'Atenção: mantenha WEB_BIND_IP em 127.0.0.1 ou use o IP Tailscale do VPS.\n'

#!/usr/bin/env bash
set -Eeuo pipefail

ENV_FILE="${1:-.env}"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ENV_FILE" ]] || fail "Arquivo de ambiente não encontrado: $ENV_FILE"

read_env() {
  local key="$1"
  sed -n "s/^${key}=//p" "$ENV_FILE" | head -n 1 | tr -d '\r'
}

provider="$(read_env VPN_SERVICE_PROVIDER)"
vpn_type="$(read_env VPN_TYPE)"
wg_key="$(read_env WIREGUARD_PRIVATE_KEY)"
openvpn_user="$(read_env OPENVPN_USER)"
openvpn_password="$(read_env OPENVPN_PASSWORD)"
pu_id="$(read_env PUID)"
pg_id="$(read_env PGID)"
bind_ip="$(read_env WEB_BIND_IP)"

[[ -n "$provider" && "$provider" != "CHANGE_ME" ]] || fail "Preencha VPN_SERVICE_PROVIDER."
case "${vpn_type:-wireguard}" in
  wireguard)
    [[ -n "$wg_key" && "$wg_key" != "CHANGE_ME" ]] || fail "Preencha WIREGUARD_PRIVATE_KEY para WireGuard."
    ;;
  openvpn)
    [[ -n "$openvpn_user" && -n "$openvpn_password" ]] || fail "Preencha OPENVPN_USER e OPENVPN_PASSWORD para OpenVPN."
    ;;
  *)
    fail "VPN_TYPE deve ser wireguard ou openvpn."
    ;;
esac

pu_id="${pu_id:-1000}"
pg_id="${pg_id:-1000}"
[[ "$pu_id" =~ ^[0-9]+$ ]] || fail "PUID deve ser um número inteiro não negativo."
[[ "$pg_id" =~ ^[0-9]+$ ]] || fail "PGID deve ser um número inteiro não negativo."

bind_ip="${bind_ip:-127.0.0.1}"
[[ "$bind_ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || fail "WEB_BIND_IP deve ser um endereço IPv4."
IFS='.' read -r -a octets <<< "$bind_ip"
for octet in "${octets[@]}"; do
  (( 10#$octet <= 255 )) || fail "WEB_BIND_IP contém um octeto maior que 255."
done

printf 'Configuração de ambiente válida.\n'

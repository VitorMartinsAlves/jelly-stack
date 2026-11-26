#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HELPER="$ROOT/scripts/ensure-admin-password.sh"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

write_env() {
  cat > "$1" <<'EOF'
STACK_ADMIN_USERNAME=admin
STACK_ADMIN_PASSWORD=CHANGE_ME
VPN_ENABLED=false
EOF
}

write_env "$TMP_DIR/new.env"
chmod 644 "$TMP_DIR/new.env"
mkdir -p "$TMP_DIR/new-config"
bash "$HELPER" "$TMP_DIR/new.env" "$TMP_DIR/new-config" >/dev/null
password="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { print $2 }' "$TMP_DIR/new.env")"
[[ "$password" =~ ^[a-f0-9]{64}$ ]] || {
  printf 'ERRO: a senha gerada não tem o formato aleatório esperado.\n' >&2
  exit 1
}
[[ "$(stat -c '%a' "$TMP_DIR/new.env")" == "600" ]] || {
  printf 'ERRO: o arquivo .env não recebeu permissão 600.\n' >&2
  exit 1
}

bash "$HELPER" "$TMP_DIR/new.env" "$TMP_DIR/new-config" >/dev/null
second_password="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { print $2 }' "$TMP_DIR/new.env")"
[[ "$second_password" == "$password" ]] || {
  printf 'ERRO: a senha mudou em uma segunda execução.\n' >&2
  exit 1
}

write_env "$TMP_DIR/existing.env"
mkdir -p "$TMP_DIR/existing-config"
printf 'existing database\n' > "$TMP_DIR/existing-config/radarr.db"
if bash "$HELPER" "$TMP_DIR/existing.env" "$TMP_DIR/existing-config" >/dev/null 2>&1; then
  printf 'ERRO: esperava bloqueio ao encontrar configurações persistentes.\n' >&2
  exit 1
fi
[[ "$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { print $2 }' "$TMP_DIR/existing.env")" == "CHANGE_ME" ]] || {
  printf 'ERRO: a senha de uma instalação existente foi alterada.\n' >&2
  exit 1
}

cat > "$TMP_DIR/custom.env" <<'EOF'
STACK_ADMIN_USERNAME=admin
STACK_ADMIN_PASSWORD=custom-password-123
VPN_ENABLED=false
EOF
bash "$HELPER" "$TMP_DIR/custom.env" "$TMP_DIR/missing-config" >/dev/null
[[ "$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { print $2 }' "$TMP_DIR/custom.env")" == "custom-password-123" ]] || {
  printf 'ERRO: a senha definida pelo usuário foi alterada.\n' >&2
  exit 1
}

printf 'Todos os testes de geração de senha passaram.\n'

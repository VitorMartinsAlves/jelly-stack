#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VALIDATOR="$ROOT/scripts/validate-env.sh"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

write_direct_env() {
  cat > "$1" <<'EOF'
VPN_ENABLED=false
STACK_ADMIN_USERNAME=admin
STACK_ADMIN_PASSWORD=unit-test-password
BOOTSTRAP_TIMEOUT=600
PUID=1000
PGID=1000
WEB_BIND_IP=127.0.0.1
DATA_ROOT=./data
EOF
}

write_wireguard_env() {
  cat > "$1" <<'EOF'
VPN_ENABLED=true
STACK_ADMIN_USERNAME=admin
STACK_ADMIN_PASSWORD=unit-test-password
BOOTSTRAP_TIMEOUT=600
VPN_SERVICE_PROVIDER=protonvpn
VPN_TYPE=wireguard
WIREGUARD_PRIVATE_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
WIREGUARD_ADDRESSES=10.2.0.2/32
PUID=1000
PGID=1000
WEB_BIND_IP=127.0.0.1
DATA_ROOT=./data
EOF
}

expect_pass() {
  local name="$1"
  local file="$2"
  if ! bash "$VALIDATOR" "$file" >/dev/null; then
    printf 'FALHOU: esperava configuração válida: %s\n' "$name" >&2
    exit 1
  fi
}

expect_fail() {
  local name="$1"
  local file="$2"
  if bash "$VALIDATOR" "$file" >/dev/null 2>&1; then
    printf 'FALHOU: esperava configuração inválida: %s\n' "$name" >&2
    exit 1
  fi
}

write_direct_env "$TMP_DIR/direct.env"
expect_pass "modo direto sem credenciais VPN" "$TMP_DIR/direct.env"

cat >> "$TMP_DIR/direct.env" <<'EOF'
DOWNLOADS_PATH=/mnt/torrents
MOVIES_PATH=/mnt/media/Movies
TV_PATH=/mnt/media/Series
EOF
expect_pass "caminhos absolutos independentes para downloads e biblioteca" "$TMP_DIR/direct.env"

write_direct_env "$TMP_DIR/root-media-path.env"
cat >> "$TMP_DIR/root-media-path.env" <<'EOF'
MOVIES_PATH=/
EOF
expect_fail "caminho de filmes não pode apontar para /" "$TMP_DIR/root-media-path.env"

write_direct_env "$TMP_DIR/root-download-path.env"
cat >> "$TMP_DIR/root-download-path.env" <<'EOF'
DOWNLOADS_PATH=/
EOF
expect_fail "caminho de downloads não pode apontar para /" "$TMP_DIR/root-download-path.env"

write_wireguard_env "$TMP_DIR/valid.env"
expect_pass "WireGuard válido quando ativado" "$TMP_DIR/valid.env"

sed 's/^WIREGUARD_PRIVATE_KEY=.*/WIREGUARD_PRIVATE_KEY=CHANGE_ME/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/missing-key.env"
expect_fail "chave WireGuard ausente" "$TMP_DIR/missing-key.env"

sed 's/^VPN_TYPE=.*/VPN_TYPE=invalid/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/invalid-type.env"
expect_fail "tipo de VPN inválido" "$TMP_DIR/invalid-type.env"

sed 's/^PUID=.*/PUID=not-a-number/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/invalid-puid.env"
expect_fail "PUID não numérico" "$TMP_DIR/invalid-puid.env"

sed 's/^PUID=.*/PUID=2147483648/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/out-of-range-puid.env"
expect_fail "PUID fora do intervalo aceito" "$TMP_DIR/out-of-range-puid.env"

sed 's/^WEB_BIND_IP=.*/WEB_BIND_IP=999.1.1.1/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/invalid-ip.env"
expect_fail "IP fora do intervalo" "$TMP_DIR/invalid-ip.env"

sed 's/^WEB_BIND_IP=.*/WEB_BIND_IP=127.000.0.1/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/leading-zero-ip.env"
expect_fail "IP com zeros à esquerda" "$TMP_DIR/leading-zero-ip.env"

sed 's/^VPN_SERVICE_PROVIDER=.*/VPN_SERVICE_PROVIDER=/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/missing-provider.env"
expect_fail "provedor VPN não configurado quando VPN ativada" "$TMP_DIR/missing-provider.env"

sed 's/^PGID=.*/PGID=not-a-number/' \
  "$TMP_DIR/valid.env" > "$TMP_DIR/invalid-pgid.env"
expect_fail "PGID não numérico" "$TMP_DIR/invalid-pgid.env"

cat >> "$TMP_DIR/valid.env" <<'EOF'
VPN_ENABLED=false
EOF
expect_fail "chave duplicada" "$TMP_DIR/valid.env"

write_direct_env "$TMP_DIR/malformed.env"
printf 'linha sem sinal de igualdade\n' >> "$TMP_DIR/malformed.env"
expect_fail "linha malformada" "$TMP_DIR/malformed.env"

write_direct_env "$TMP_DIR/root-data.env"
sed -i 's|^DATA_ROOT=.*|DATA_ROOT=/|' "$TMP_DIR/root-data.env"
expect_fail "DATA_ROOT apontando para /" "$TMP_DIR/root-data.env"

write_direct_env "$TMP_DIR/quoted-root-data.env"
sed 's|^DATA_ROOT=.*|DATA_ROOT="/"|' "$TMP_DIR/quoted-root-data.env" > "$TMP_DIR/quoted-root-data-double.env"
expect_fail "DATA_ROOT raiz entre aspas duplas" "$TMP_DIR/quoted-root-data-double.env"
sed "s|^DATA_ROOT=.*|DATA_ROOT='/'|" "$TMP_DIR/quoted-root-data.env" > "$TMP_DIR/quoted-root-data-single.env"
expect_fail "DATA_ROOT raiz entre aspas simples" "$TMP_DIR/quoted-root-data-single.env"

cat > "$TMP_DIR/valid-openvpn.env" <<'EOF'
VPN_ENABLED=true
VPN_SERVICE_PROVIDER=protonvpn
VPN_TYPE=openvpn
OPENVPN_USER=test-user
OPENVPN_PASSWORD=test-password
OPENVPN_PROTOCOL=tcp
STACK_ADMIN_USERNAME=admin
STACK_ADMIN_PASSWORD=unit-test-password
BOOTSTRAP_TIMEOUT=600
PUID=1000
PGID=1000
WEB_BIND_IP=127.0.0.1
DATA_ROOT=./data
EOF
expect_pass "OpenVPN válido com TCP" "$TMP_DIR/valid-openvpn.env"

sed 's/^OPENVPN_PROTOCOL=.*/OPENVPN_PROTOCOL=sctp/' \
  "$TMP_DIR/valid-openvpn.env" > "$TMP_DIR/invalid-openvpn-protocol.env"
expect_fail "protocolo OpenVPN inválido" "$TMP_DIR/invalid-openvpn-protocol.env"

cat > "$TMP_DIR/invalid-vpn-enabled.env" <<'EOF'
VPN_ENABLED=yes
EOF
expect_fail "VPN_ENABLED inválido" "$TMP_DIR/invalid-vpn-enabled.env"

write_direct_env "$TMP_DIR/short-password.env"
sed 's/^STACK_ADMIN_PASSWORD=.*/STACK_ADMIN_PASSWORD=short/' "$TMP_DIR/short-password.env" > "$TMP_DIR/short-password2.env"
expect_fail "senha administrativa muito curta" "$TMP_DIR/short-password2.env"

write_direct_env "$TMP_DIR/placeholder-password.env"
sed 's/^STACK_ADMIN_PASSWORD=.*/STACK_ADMIN_PASSWORD=CHANGE_ME/' "$TMP_DIR/placeholder-password.env" > "$TMP_DIR/placeholder-password2.env"
expect_fail "marcador de senha não substituído" "$TMP_DIR/placeholder-password2.env"

write_direct_env "$TMP_DIR/invalid-timeout.env"
sed 's/^BOOTSTRAP_TIMEOUT=.*/BOOTSTRAP_TIMEOUT=10/' "$TMP_DIR/invalid-timeout.env" > "$TMP_DIR/invalid-timeout2.env"
expect_fail "timeout de bootstrap abaixo do mínimo" "$TMP_DIR/invalid-timeout2.env"

for timeout in 060 089 999999999999999999999999999999; do
  sed "s/^BOOTSTRAP_TIMEOUT=.*/BOOTSTRAP_TIMEOUT=$timeout/" "$TMP_DIR/direct.env" > "$TMP_DIR/timeout.env"
  expect_fail "timeout ambíguo ou fora do intervalo" "$TMP_DIR/timeout.env"
done

for value in '/mnt/media # comment' ' /mnt/media' "\$HOME/media"; do
  write_direct_env "$TMP_DIR/ambiguous.env"
  printf 'MOVIES_PATH=%s\n' "$value" >> "$TMP_DIR/ambiguous.env"
  expect_fail "valor ambíguo no Compose" "$TMP_DIR/ambiguous.env"
done
write_direct_env "$TMP_DIR/overlap.env"
printf 'MOVIES_PATH=./data/downloads/films\n' >> "$TMP_DIR/overlap.env"
expect_fail "pastas de mídia sobrepostas" "$TMP_DIR/overlap.env"

write_direct_env "$TMP_DIR/protected.env"
printf 'TV_PATH=./config/jellyfin\n' >> "$TMP_DIR/protected.env"
expect_fail "pasta de mídia dentro da configuração" "$TMP_DIR/protected.env"

write_direct_env "$TMP_DIR/compose-override.env"
printf 'COMPOSE_FILE=/tmp/other.yaml\n' >> "$TMP_DIR/compose-override.env"
expect_fail "variável de controle do Compose no .env" "$TMP_DIR/compose-override.env"

# Exercise the actual wrapper with a fake Docker executable.
mkdir -p "$TMP_DIR/wrapper/scripts" "$TMP_DIR/bin"
cp "$ROOT/scripts/compose.sh" "$VALIDATOR" "$TMP_DIR/wrapper/scripts/"
write_direct_env "$TMP_DIR/wrapper/.env"
printf 'STORAGE_MODE=split\n' >> "$TMP_DIR/wrapper/.env"
cat > "$TMP_DIR/bin/docker" <<'EOF'
#!/usr/bin/env bash
set -eu
[[ -z "${DOWNLOADS_PATH+x}${MOVIES_PATH+x}${TV_PATH+x}${COMPOSE_ENV_FILES+x}" ]]
EOF
chmod +x "$TMP_DIR/bin/docker"
PATH="$TMP_DIR/bin:$PATH" DOWNLOADS_PATH=/wrong MOVIES_PATH=/wrong TV_PATH=/wrong COMPOSE_ENV_FILES=/wrong \
  bash "$TMP_DIR/wrapper/scripts/compose.sh" config -q

write_direct_env "$TMP_DIR/shared.env"
printf 'STORAGE_MODE=shared\n' >> "$TMP_DIR/shared.env"
expect_pass "mount compartilhado com caminhos padrão" "$TMP_DIR/shared.env"
printf 'MOVIES_PATH=/mnt/other\n' >> "$TMP_DIR/shared.env"
expect_fail "shared com override individual" "$TMP_DIR/shared.env"
write_direct_env "$TMP_DIR/invalid-storage.env"
printf 'STORAGE_MODE=invalid\n' >> "$TMP_DIR/invalid-storage.env"
expect_fail "modo de storage desconhecido" "$TMP_DIR/invalid-storage.env"
write_direct_env "$TMP_DIR/unsafe-shared.env"
sed -i 's|^DATA_ROOT=.*|DATA_ROOT=.|' "$TMP_DIR/unsafe-shared.env"
expect_fail "shared expõe raiz do repositório" "$TMP_DIR/unsafe-shared.env"
mkdir -p "$TMP_DIR/symlink-root" "$TMP_DIR/outside"
ln -s "$TMP_DIR/outside" "$TMP_DIR/symlink-root/downloads"
write_direct_env "$TMP_DIR/symlink.env"
sed -i 's|^DATA_ROOT=.*|DATA_ROOT=./symlink-root|' "$TMP_DIR/symlink.env"
expect_fail "shared não segue link para fora da raiz" "$TMP_DIR/symlink.env"

write_direct_env "$TMP_DIR/service-password.env"
printf 'RADARR_ADMIN_PASSWORD=isolated-password-123\nDELUGE_ADMIN_PASSWORD=\n' >> "$TMP_DIR/service-password.env"
expect_pass "senhas individuais opcionais" "$TMP_DIR/service-password.env"
printf 'SONARR_ADMIN_PASSWORD=short\n' >> "$TMP_DIR/service-password.env"
expect_fail "senha individual curta" "$TMP_DIR/service-password.env"

write_direct_env "$TMP_DIR/addons.env"
printf 'BAZARR_ENABLED=true\nQBITTORRENT_ENABLED=false\nDASHBOARD_ENABLED=true\n' >> "$TMP_DIR/addons.env"
expect_pass "valid add-on options" "$TMP_DIR/addons.env"
sed 's/^BAZARR_ENABLED=.*/BAZARR_ENABLED=yes/' "$TMP_DIR/addons.env" > "$TMP_DIR/bad-addons.env"
expect_fail "invalid add-on option" "$TMP_DIR/bad-addons.env"

printf 'Todos os testes de validação de ambiente passaram.\n'

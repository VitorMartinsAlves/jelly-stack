#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ENV_FILE="${1:-.env}"
CONFIG_DIR="${2:-config}"

fail() {
  printf 'ERRO: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ENV_FILE" ]] || fail "Arquivo de ambiente não encontrado: $ENV_FILE"

password_count="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { count++ } END { print count + 0 }' "$ENV_FILE")"
[[ "$password_count" -eq 1 ]] || exit 0

password_value="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { sub(/^[^=]*=/, ""); sub(/\r$/, ""); print; exit }' "$ENV_FILE")"
[[ "$password_value" == "CHANGE_ME" ]] || exit 0

if [[ -d "$CONFIG_DIR" ]] && find "$CONFIG_DIR" -type f -print -quit | grep -q .; then
  fail "Há configurações persistentes em $CONFIG_DIR. Defina manualmente STACK_ADMIN_PASSWORD no .env; uma senha nova não será gerada para uma instalação existente."
fi

command -v od >/dev/null 2>&1 || fail "od não encontrado; instale coreutils para gerar uma senha segura."
command -v chown >/dev/null 2>&1 || fail "chown não encontrado; instale coreutils."

generated_password="$(od -An -N32 -tx1 /dev/urandom | tr -d '[:space:]')"
[[ "$generated_password" =~ ^[a-f0-9]{64}$ ]] || fail "Não foi possível gerar uma senha aleatória segura."

temporary_file="$(mktemp "${ENV_FILE}.tmp.XXXXXX")"
cleanup() {
  rm -f -- "$temporary_file"
}
trap cleanup EXIT

if ! awk -v password="$generated_password" '
  BEGIN { replacements = 0 }
  /^STACK_ADMIN_PASSWORD=/ {
    replacements++
    print "STACK_ADMIN_PASSWORD=" password
    next
  }
  { print }
  END {
    if (replacements != 1) exit 1
  }
' "$ENV_FILE" > "$temporary_file"; then
  fail "Não foi possível atualizar STACK_ADMIN_PASSWORD no arquivo .env."
fi

chown --reference="$ENV_FILE" "$temporary_file"
chmod 600 "$temporary_file"
mv -f -- "$temporary_file" "$ENV_FILE"
temporary_file=""

printf 'Senha administrativa aleatória gerada e salva em %s.\n' "$ENV_FILE" >&2

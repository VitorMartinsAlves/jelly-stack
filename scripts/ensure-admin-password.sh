#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ENV_FILE="${1:-.env}"
CONFIG_DIR="${2:-config}"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

[[ -f "$ENV_FILE" ]] || fail "Environment file not found: $ENV_FILE"

password_count="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { count++ } END { print count + 0 }' "$ENV_FILE")"
[[ "$password_count" -eq 1 ]] || exit 0

password_value="$(awk -F= '$1 == "STACK_ADMIN_PASSWORD" { sub(/^[^=]*=/, ""); sub(/\r$/, ""); print; exit }' "$ENV_FILE")"
[[ "$password_value" == "CHANGE_ME" ]] || exit 0

if [[ -d "$CONFIG_DIR" ]] && find "$CONFIG_DIR" -type f -print -quit | grep -q .; then
  fail "Persistent configuration exists in $CONFIG_DIR. Set the existing STACK_ADMIN_PASSWORD in .env; a new password will not be generated."
fi

command -v od >/dev/null 2>&1 || fail "od not found; install coreutils to generate a secure password."
command -v chown >/dev/null 2>&1 || fail "chown not found; install coreutils."

generated_password="$(od -An -N32 -tx1 /dev/urandom | tr -d '[:space:]')"
[[ "$generated_password" =~ ^[a-f0-9]{64}$ ]] || fail "Could not generate a secure random password."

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
  fail "Could not update STACK_ADMIN_PASSWORD in .env."
fi

chown --reference="$ENV_FILE" "$temporary_file"
chmod 600 "$temporary_file"
mv -f -- "$temporary_file" "$ENV_FILE"
temporary_file=""

printf 'Random administrator password generated and saved in %s.\n' "$ENV_FILE" >&2

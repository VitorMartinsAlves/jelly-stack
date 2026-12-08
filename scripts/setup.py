#!/usr/bin/env python3
"""Interactive, non-destructive first-install environment setup."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

MESSAGES = {
    "en": {
        "heading": "Jelly Stack — first-install configuration",
        "client": "Download client (deluge or qbittorrent)",
        "invalid_client": "Choose deluge or qbittorrent.",
        "subtitles": "Enable automatic Bazarr subtitle setup (yes/no)",
        "dashboard": "Enable the local read-only dashboard (yes/no)",
        "recyclarr": "Enable Recyclarr quality size synchronization (yes/no)",
        "suggestarr": "Enable SuggestArr recommendations (manual setup) (yes/no)",
        "maintainerr": "Enable Maintainerr library maintenance (manual setup) (yes/no)",
        "invalid_bool": "Choose yes or no.",
        "uid": "Media owner UID",
        "gid": "Media owner GID",
        "timezone": "Time zone",
        "directory": "Dedicated media directory",
        "bind": "Web bind IPv4 address (loopback recommended)",
        "exists": "Existing .env was not changed.",
        "multiline": "Multiline environment values are not supported.",
        "terminal": "Use an interactive terminal, or copy .env.example manually.",
        "tools": "Missing host tools: ",
        "validation": "Configuration validation failed. No .env was created.",
        "compose": "Docker Compose is unavailable.",
        "cancel": "Setup canceled.",
        "saved": "Configuration saved with mode 600. Run sudo bash ./deploy.sh to install.",
        "optional": "VPN and GPU are optional; configure their settings in .env before deploying.",
    },
    "pt-BR": {
        "heading": "Jelly Stack — configuração da primeira instalação",
        "client": "Cliente de downloads (deluge ou qbittorrent)",
        "invalid_client": "Escolha deluge ou qbittorrent.",
        "subtitles": "Ativar configuração automática de legendas do Bazarr (sim/não)",
        "dashboard": "Ativar painel local de somente leitura (sim/não)",
        "recyclarr": "Ativar sincronização de tamanhos de qualidade do Recyclarr (sim/não)",
        "suggestarr": "Ativar recomendações do SuggestArr (configuração manual) (sim/não)",
        "maintainerr": "Ativar manutenção de biblioteca do Maintainerr (configuração manual) (sim/não)",
        "invalid_bool": "Escolha sim ou não.",
        "uid": "UID do proprietário da mídia",
        "gid": "GID do proprietário da mídia",
        "timezone": "Fuso horário",
        "directory": "Diretório dedicado à mídia",
        "bind": "Endereço IPv4 das interfaces web (loopback recomendado)",
        "exists": "O .env existente não foi alterado.",
        "multiline": "Valores de ambiente com múltiplas linhas não são aceitos.",
        "terminal": "Use um terminal interativo ou copie .env.example manualmente.",
        "tools": "Ferramentas ausentes no host: ",
        "validation": "A validação da configuração falhou. Nenhum .env foi criado.",
        "compose": "Docker Compose indisponível.",
        "cancel": "Configuração cancelada.",
        "saved": "Configuração salva com permissão 600. Execute sudo bash ./deploy.sh para instalar.",
        "optional": "VPN e GPU são opcionais; configure-as no .env antes da instalação.",
    },
}


def prompt(label, default):
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def yes_no(value, messages):
    if value.casefold() in ("yes", "sim"):
        return "true"
    if value.casefold() in ("no", "não", "nao"):
        return "false"
    raise ValueError(messages["invalid_bool"])


def prepare(root, language=None):
    if language is None:
        language = prompt("Language / Idioma (en or pt-BR)", "en")
    if language not in MESSAGES:
        raise ValueError("Choose en or pt-BR / Escolha en ou pt-BR.")
    messages = MESSAGES[language]
    target = root / ".env"
    if target.exists() or target.is_symlink():
        raise FileExistsError(messages["exists"])
    uid = os.environ.get("SUDO_UID", str(os.getuid()))
    gid = os.environ.get("SUDO_GID", str(os.getgid()))
    print(messages["heading"])
    english = language == "en"
    client = prompt(messages["client"], "deluge").casefold()
    if client not in ("deluge", "qbittorrent"):
        raise ValueError(messages["invalid_client"])
    default_no = "no" if english else "não"
    subtitles = yes_no(prompt(messages["subtitles"], default_no), messages)
    dashboard = yes_no(prompt(messages["dashboard"], default_no), messages)
    recyclarr = yes_no(prompt(messages["recyclarr"], default_no), messages)
    suggestarr = yes_no(prompt(messages["suggestarr"], default_no), messages)
    maintainerr = yes_no(prompt(messages["maintainerr"], default_no), messages)
    updates = {
        "DOWNLOAD_CLIENT": client,
        "QBITTORRENT_ENABLED": "true" if client == "qbittorrent" else "false",
        "QBITTORRENT_AUTO_CONFIGURE": "true" if client == "qbittorrent" else "false",
        "BAZARR_ENABLED": subtitles,
        "BAZARR_AUTO_CONFIGURE": subtitles,
        "DASHBOARD_ENABLED": dashboard,
        "RECYCLARR_ENABLED": recyclarr,
        "SUGGESTARR_ENABLED": suggestarr,
        "MAINTAINERR_ENABLED": maintainerr,
        "PUID": prompt(messages["uid"], uid if uid != "0" else "1000"),
        "PGID": prompt(messages["gid"], gid if gid != "0" else "1000"),
        "TZ": prompt(messages["timezone"], "Etc/UTC" if english else "America/Sao_Paulo"),
        "DATA_ROOT": prompt(messages["directory"], "./data"),
        "WEB_BIND_IP": prompt(messages["bind"], "127.0.0.1"),
        "STACK_ADMIN_PASSWORD": secrets.token_hex(32),
        "MEDIA_LANGUAGE": "default" if english else "pt-BR",
        "JELLYFIN_UI_CULTURE": "en-US" if english else "pt-BR",
        "JELLYFIN_METADATA_COUNTRY": "US" if english else "BR",
        "JELLYFIN_METADATA_LANGUAGE": "en" if english else "pt-BR",
    }
    if any("\n" in value or "\r" in value for value in updates.values()):
        raise ValueError(messages["multiline"])
    lines = []
    for line in (root / ".env.example").read_text().splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={updates[key]}" if key in updates else line)
    fd, name = tempfile.mkstemp(prefix=".setup-", dir=root)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write("\n".join(lines) + "\n")
        # Validate the proposed environment in its actual installation directory.
        subprocess.run(["bash", str(root / "scripts/validate-env.sh"), str(temporary)], check=True)
        # Atomic creation without overwriting an existing configuration.
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return language


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=MESSAGES, help="Installer language / idioma do instalador")
    args = parser.parse_args()
    messages = MESSAGES[args.language or "en"]
    if not sys.stdin.isatty():
        raise SystemExit(messages["terminal"])
    try:
        language = args.language or prompt("Language / Idioma (en or pt-BR)", "en")
        if language not in MESSAGES:
            raise ValueError("Choose en or pt-BR / Escolha en ou pt-BR.")
        messages = MESSAGES[language]
        missing = [name for name in ("docker", "bash", "flock", "realpath", "tar", "install", "chown")
                   if not shutil.which(name)]
        if missing:
            raise SystemExit(messages["tools"] + ", ".join(missing))
        try:
            subprocess.run(["docker", "compose", "version"], check=True)
        except subprocess.CalledProcessError:
            raise SystemExit(messages["compose"]) from None
        prepare(ROOT, language)
    except (FileExistsError, ValueError) as error:
        raise SystemExit(str(error)) from None
    except subprocess.CalledProcessError:
        raise SystemExit(messages["validation"]) from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit(messages["cancel"]) from None
    print(messages["saved"])
    print(messages["optional"])


if __name__ == "__main__":
    main()

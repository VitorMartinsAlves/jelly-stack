# Jelly Stack — VPS

Stack Docker Compose com Seerr, Radarr, Sonarr, Prowlarr, Deluge, Gluetun e Jellyfin.

## Serviços

- **Seerr:** solicitações de filmes e séries.
- **Radarr / Sonarr:** gerenciamento de filmes e séries.
- **Prowlarr:** gerenciamento de indexadores.
- **Deluge:** cliente de download, compartilhando exclusivamente a rede do Gluetun.
- **Gluetun:** túnel VPN, healthcheck e kill switch para o Deluge.
- **Jellyfin:** biblioteca e streaming.

Os serviços usam `restart: unless-stopped`. Configurações e dados ficam em diretórios persistentes. Os painéis administrativos são publicados em `127.0.0.1` por padrão.

## Requisitos

- VPS Linux x86-64 ou ARM64 com Docker Engine e Docker Compose plugin.
- Espaço em disco suficiente para downloads e biblioteca.
- Provedor/plano VPN compatível com Gluetun e que permita P2P se esse uso for necessário.
- Para transcodificação, CPU suficiente na VPS. Este compose não presume GPU.

## Instalação

1. Clone o repositório:

   ```bash
   git clone https://github.com/VitorMartinsAlves/jelly-stack.git
   cd jelly-stack
   ```

2. Configure o ambiente:

   ```bash
   cp .env.example .env
   nano .env
   ```

3. Preencha os dados da VPN:
   - `VPN_SERVICE_PROVIDER`: identificador do provedor conforme a documentação do Gluetun.
   - `VPN_TYPE`: `wireguard` ou `openvpn`.
   - WireGuard: `WIREGUARD_PRIVATE_KEY` e, quando exigido pelo provedor, `WIREGUARD_ADDRESSES`.
   - OpenVPN: `OPENVPN_USER` e `OPENVPN_PASSWORD`.
   - `VPN_SERVER_COUNTRIES`: país/região disponível no seu plano. Ajuste se o provedor não tiver servidores no Brasil.

4. Confira seu usuário/grupo no host:

   ```bash
   id
   ```

   Ajuste `PUID` e `PGID` no `.env` quando necessário. O padrão é `1000:1000`.

5. Inicie a stack:

   ```bash
   sudo bash ./deploy.sh
   ```

O deploy valida o arquivo de ambiente, cria as pastas, corrige as configurações por UID/GID (LinuxServer/Jellyfin conforme PUID/PGID e Seerr em 1000:1000), ajusta apenas os diretórios novos de mídia/download, baixa as imagens e inicia os containers.

**Importante sobre permissões:** o Seerr oficial é executado explicitamente como UID/GID 1000, independentemente de `PUID/PGID`; o instalador mantém a pasta `config/seerr` com esse proprietário. Os demais serviços recebem a identidade configurada em `PUID/PGID`. O instalador não executa `chown -R` na biblioteca. Isso evita mudar a propriedade de todos os arquivos de um disco já existente. Se `DATA_ROOT` apontar para uma biblioteca antiga, garanta que o UID/GID definidos em `PUID/PGID` tenham permissão de leitura/escrita nos diretórios e arquivos usados pelo Radarr/Sonarr. Não use `DATA_ROOT=/`.

## Acesso seguro aos painéis

Por padrão, os painéis só escutam no loopback da VPS. Na sua máquina, abra um túnel SSH:

```bash
ssh \
  -L 5055:127.0.0.1:5055 \
  -L 7878:127.0.0.1:7878 \
  -L 8989:127.0.0.1:8989 \
  -L 9696:127.0.0.1:9696 \
  -L 8112:127.0.0.1:8112 \
  -L 8096:127.0.0.1:8096 \
  USUARIO@IP_DA_VPS
```

Com o túnel aberto:

| Serviço | Endereço local |
|---|---|
| Seerr | http://127.0.0.1:5055 |
| Radarr | http://127.0.0.1:7878 |
| Sonarr | http://127.0.0.1:8989 |
| Prowlarr | http://127.0.0.1:9696 |
| Deluge | http://127.0.0.1:8112 |
| Jellyfin | http://127.0.0.1:8096 |

Para acessar usando Tailscale, instale e conecte o Tailscale no host da VPS e altere `WEB_BIND_IP` no `.env` para o IP Tailscale da VPS (100.x.y.z). Recrie os serviços:

```bash
sudo docker compose --env-file .env up -d
```

Não use `WEB_BIND_IP=0.0.0.0` sem firewall e proxy HTTPS. Nunca exponha o Deluge WebUI diretamente à internet.

## Configuração inicial dos aplicativos

### Deluge

Entre no Deluge e altere a senha padrão da WebUI na primeira utilização. Configure:

- Incomplete: `/data/downloads/incomplete`
- Completed: `/data/downloads/complete`

O container LinuxServer usa `/downloads` como diretório padrão inicial; altere os diretórios no Deluge para os caminhos compartilhados acima. Não publique as portas de peers do Deluge no host sem configurar também o encaminhamento de porta no provedor VPN. A disponibilidade e a porta encaminhada dependem do provedor.

### Radarr

- Root Folder: `/data/media/movies`
- Download client: Deluge
- Host: `gluetun`
- Port: `8112`
- Categoria: `movies`
- Completed Download Folder: `/data/downloads/complete`

### Sonarr

- Root Folder: `/data/media/tv`
- Download client: Deluge
- Host: `gluetun`
- Port: `8112`
- Categoria: `tv`
- Completed Download Folder: `/data/downloads/complete`

### Prowlarr

Adicione os indexadores e conecte Radarr/Sonarr em Settings → Apps. Use os nomes internos `radarr` e `sonarr`, nas portas `7878` e `8989`. As chaves de API são geradas nas configurações de cada aplicação.

### Jellyfin

No assistente inicial, crie o administrador e configure as bibliotecas:

- Filmes: `/media/movies`
- Séries: `/media/tv`

A biblioteca é montada em modo somente leitura no Jellyfin; Radarr/Sonarr gerenciam os arquivos.

### Seerr

Complete o assistente inicial e conecte os serviços pelos endereços internos:

- Jellyfin: `http://jellyfin:8096`
- Radarr: `http://radarr:7878`
- Sonarr: `http://sonarr:8989`

## Estrutura de diretórios

Todos os containers que manipulam downloads e biblioteca usam a mesma raiz `/data`. Mantenha downloads e biblioteca no mesmo filesystem para permitir hardlinks e importações sem cópia adicional.

```text
data/
├── downloads/
│   ├── incomplete/
│   └── complete/
└── media/
    ├── movies/
    └── tv/
```

Para usar um disco separado, configure `DATA_ROOT` com o caminho absoluto montado no host, por exemplo `/mnt/media`. O deploy cria os diretórios necessários, sem alterar recursivamente os arquivos que já existirem no disco.

## Operação

Status:

```bash
sudo docker compose --env-file .env ps
```

Logs:

```bash
sudo docker compose --env-file .env logs -f --tail=100
```

Atualizar imagens com backup das configurações e do ambiente:

```bash
sudo bash ./update.sh
```

O update interrompe os containers durante o backup para reduzir o risco de cópias inconsistentes dos bancos, salva `config/` e `.env` em `backups/`, reinicia os serviços, baixa as imagens e aplica a atualização. Backups antigos com mais de 21 dias são removidos. A pasta de mídia em `DATA_ROOT` não é copiada; mantenha um backup separado para os seus arquivos.

## CI e testes

O GitHub Actions executa em push e pull request:

- validação de sintaxe Bash e ShellCheck;
- testes positivos/negativos do validador de `.env`;
- renderização do Compose com dados fictícios;
- testes estruturais de isolamento do Deluge, healthcheck do Gluetun, portas em loopback e montagem somente leitura do Jellyfin.

A CI valida a configuração, mas não inicia downloads nem estabelece uma VPN real.

## Observações

- Somente o Deluge usa a VPN. Seerr, Radarr, Sonarr, Prowlarr e Jellyfin usam a rede normal da VPS, conforme o diagrama original.
- O Gluetun possui healthcheck; o Deluge aguarda o estado saudável antes de iniciar. Se o túnel falhar, o firewall do Gluetun bloqueia a saída do container roteado.
- A instalação não inclui indexadores nem conteúdo. Configure apenas fontes e conteúdos aos quais você tenha direito de acesso.
- A primeira configuração dos aplicativos ainda precisa ser feita uma vez pelas interfaces web.

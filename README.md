# Jelly Stack — VPS

Stack Docker Compose com Seerr, Radarr, Sonarr, Prowlarr, Deluge, Gluetun e Jellyfin.

## O que está incluído

- Seerr: solicitações de filmes e séries.
- Radarr / Sonarr: gerenciamento de filmes e séries.
- Prowlarr: gerenciamento de indexadores.
- Deluge: cliente de download, compartilhando **exclusivamente** a rede do Gluetun.
- Gluetun: túnel VPN e firewall/kill switch para o Deluge.
- Jellyfin: biblioteca e streaming.

Os serviços têm `restart: unless-stopped`; as configurações e os dados ficam em pastas persistentes. O Deluge não possui uma rede Docker independente e não tem portas de peers publicadas diretamente no IP da VPS.

## Requisitos

- VPS Linux x86-64 ou ARM64 com Docker Engine e Docker Compose plugin.
- Espaço em disco suficiente para downloads e biblioteca. Por padrão, os arquivos ficam em `./data`.
- Provedor VPN/plano que permita P2P/torrent e credenciais WireGuard ou OpenVPN compatíveis com Gluetun.
- Para streaming com transcodificação, uma VPS com CPU suficiente. Este compose não presume GPU.

## Subida

1. Clone o repositório e entre na pasta:

   ```bash
   git clone https://github.com/VitorMartinsAlves/jelly-stack.git
   cd jelly-stack
   ```

2. Crie e configure o arquivo de ambiente:

   ```bash
   cp .env.example .env
   nano .env
   ```

3. Preencha obrigatoriamente as credenciais da VPN:
   - `VPN_SERVICE_PROVIDER`: nome do provedor conforme a lista de provedores suportados pelo Gluetun.
   - `VPN_TYPE`: `wireguard` ou `openvpn`.
   - WireGuard: `WIREGUARD_PRIVATE_KEY` e, quando exigido pelo provedor, `WIREGUARD_ADDRESSES`.
   - OpenVPN: `OPENVPN_USER` e `OPENVPN_PASSWORD`.
   - `VPN_SERVER_COUNTRIES`: país/região disponível no seu plano. Se não houver servidor no Brasil, altere.

4. Inicie tudo:

   ```bash
   sudo bash ./deploy.sh
   ```

O script valida a configuração, cria as pastas, ajusta permissões, baixa as imagens e sobe os serviços. Não remova a pasta `config` ou `data`: elas contêm os dados persistentes.

## Acesso seguro aos painéis

Por padrão, todos os painéis são publicados apenas em `127.0.0.1` no host da VPS. Isso evita expor interfaces administrativas diretamente à internet.

Na sua máquina, abra um túnel SSH:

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

Com o túnel aberto, acesse:

| Serviço | Endereço local |
|---|---|
| Seerr | http://127.0.0.1:5055 |
| Radarr | http://127.0.0.1:7878 |
| Sonarr | http://127.0.0.1:8989 |
| Prowlarr | http://127.0.0.1:9696 |
| Deluge | http://127.0.0.1:8112 |
| Jellyfin | http://127.0.0.1:8096 |

Para acessar pelo Tailscale, instale e conecte o Tailscale no host da VPS e altere `WEB_BIND_IP` no `.env` para o IP Tailscale da VPS (100.x.y.z). Depois aplique:

```bash
sudo docker compose --env-file .env up -d
```

Não use `WEB_BIND_IP=0.0.0.0` sem firewall e HTTPS/reverse proxy. Nunca exponha o Deluge WebUI diretamente à internet.

## Configuração inicial dos aplicativos

### Deluge

Entre no Deluge e altere imediatamente a senha padrão da interface. Configure:

- Pasta temporária: `/data/downloads/incomplete`
- Pasta concluída: `/data/downloads/complete`

Não publique a porta de peers do Deluge no host. O tráfego de saída do cliente passa pelo Gluetun. O encaminhamento de porta de entrada depende de suporte específico do seu provedor VPN e não é ativado automaticamente.

### Radarr

- Root Folder: `/data/media/movies`
- Download client: Deluge
- Host: `gluetun`
- Port: `8112`
- Categoria: `movies`
- Pasta de downloads deve ser `/data/downloads/complete` no Deluge.

### Sonarr

- Root Folder: `/data/media/tv`
- Download client: Deluge
- Host: `gluetun`
- Port: `8112`
- Categoria: `tv`

### Prowlarr

Adicione seus indexadores e conecte as aplicações Radarr e Sonarr em Settings → Apps. Use os nomes internos `radarr` e `sonarr`, com as portas `7878` e `8989`. As chaves de API são geradas nas configurações de cada aplicação.

### Jellyfin

No assistente inicial, crie o usuário administrador e adicione as bibliotecas:

- Filmes: `/media/movies`
- Séries: `/media/tv`

A biblioteca está montada como somente leitura para o Jellyfin; Radarr e Sonarr fazem as alterações nos arquivos.

### Seerr

Complete o assistente inicial, conecte ao Jellyfin e configure Radarr/Sonarr com os endereços internos:

- Jellyfin: `http://jellyfin:8096`
- Radarr: `http://radarr:7878`
- Sonarr: `http://sonarr:8989`

## Caminhos compartilhados

Todos os containers que precisam manipular downloads e biblioteca veem a mesma raiz `/data`. Isso evita caminhos diferentes entre o Deluge e Radarr/Sonarr e permite hardlinks/renomeações no mesmo filesystem.

```text
data/
├── downloads/
│   ├── incomplete/
│   └── complete/
└── media/
    ├── movies/
    └── tv/
```

Se usar um disco separado, monte-o no host e ajuste `DATA_ROOT` no `.env` para o caminho absoluto. Mantenha downloads e biblioteca no mesmo filesystem.

## Operação

Ver status:

```bash
sudo docker compose --env-file .env ps
```

Ver logs:

```bash
sudo docker compose --env-file .env logs -f --tail=100
```

Atualizar imagens com backup dos dados de configuração:

```bash
sudo bash ./update.sh
```

O script para os serviços durante o backup para preservar melhor os bancos locais, faz backup de `config/`, mantém os últimos 21 dias e então atualiza as imagens. Ele não faz backup dos arquivos de mídia em `data/`; faça backup dessa pasta em outro armazenamento se os arquivos forem importantes.

## Observações importantes

- Somente o Deluge passa pela VPN. Seerr, Radarr, Sonarr, Prowlarr e Jellyfin usam a rede normal da VPS, igual ao diagrama enviado.
- O Deluge depende das credenciais de VPN e do firewall do Gluetun. Se a VPN não conectar, o download não deve sair pela rede normal.
- A instalação não inclui indexadores nem conteúdo. Configure apenas fontes e conteúdos que você tenha direito de acessar.
- A primeira configuração dos aplicativos ainda precisa ser feita uma vez nas interfaces web; as conexões usam nomes DNS internos do Compose.

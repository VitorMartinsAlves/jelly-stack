# Jelly Stack — instalação automática

Stack Docker Compose com Jellyfin, Seerr, Radarr, Sonarr, Prowlarr e Deluge. A instalação padrão funciona sem VPN. O Gluetun é opcional e isola somente o tráfego do Deluge.

## O que é configurado automaticamente

Ao executar o deploy.sh, o bootstrap aguarda as APIs ficarem disponíveis e faz a configuração inicial:

- **Jellyfin:** cria o administrador e as bibliotecas Movies e TV Shows.
- **Radarr / Sonarr:** habilita autenticação por formulário, cria as pastas raiz e configura o Deluge como cliente de downloads.
- **Prowlarr:** conecta automaticamente ao Radarr e ao Sonarr usando as chaves de API geradas por cada aplicação.
- **Seerr:** conecta ao Jellyfin, Radarr e Sonarr. O login do Seerr usa a mesma conta administrativa do Jellyfin.
- **Deluge:** configura a senha da WebUI, as pastas de download, habilita o plugin Label e cria as categorias necessárias para Radarr e Sonarr.

O bootstrap é idempotente: pode ser executado novamente sem recriar usuários, apagar bibliotecas ou duplicar integrações já existentes. Configurações persistentes são preservadas.

**Prowlarr:** conecta os indexadores ao Radarr/Sonarr e tenta adicionar o Internet Archive como fonte pública de obras em domínio público. Como essa fonte depende de um serviço externo, se o teste de conectividade falhar ela é ignorada com um aviso, sem impedir a instalação. O catálogo do Internet Archive não é focado em português e não substitui trackers brasileiros.

Para conteúdo em português, o catálogo atual do Prowlarr lista trackers brasileiros privados como **Amigos Share Club, BJ-Share, BrasilTracker, CapybaraBR, Locadora e Samaritano**. Eles exigem conta ativa (e alguns podem exigir convite/API); por isso a stack não inventa credenciais nem tenta cadastrá-los sem autorização. Adicione no Prowlarr apenas os trackers nos quais você já tem conta. A lista oficial de suporte fica em [Prowlarr — Supported Indexers](https://wiki.servarr.com/prowlarr/supported-indexers).

O bootstrap cria no Radarr os perfis **Português (Brasil) - 1080p** e **Português (Brasil) - 4K**, sem alterar os perfis existentes. No Sonarr v4, os idiomas são tratados por **Custom Formats**, não pelo antigo sistema de Language Profiles. Por isso, o bootstrap cria o formato **Jelly Stack - Portuguese Audio**, que reconhece português e português do Brasil, e gera os perfis **Português (Brasil) - 1080p** e **Português (Brasil) - 4K** com preferência de áudio em português. Esses perfis exigem que o Sonarr reconheça português no release; itens sem idioma identificável ou em outro idioma não atendem ao perfil. No Seerr, selecione o perfil de qualidade desejado ao solicitar o filme ou a série.

## Credenciais administrativas

O usuário administrativo inicial é `admin`. Na primeira execução, se `STACK_ADMIN_PASSWORD=CHANGE_ME` e ainda não houver arquivos de configuração persistentes, o deploy gera uma senha aleatória forte, grava-a no `.env` e a apresenta no resumo final das credenciais. A senha permanece no arquivo para as próximas execuções. Também é possível definir sua própria senha com pelo menos 10 caracteres.

Senhas independentes podem ser definidas em RADARR_ADMIN_PASSWORD, SONARR_ADMIN_PASSWORD, PROWLARR_ADMIN_PASSWORD e DELUGE_ADMIN_PASSWORD; valores vazios preservam a senha compartilhada. O bootstrap atualiza o login dos serviços Arr e as credenciais das integrações. Para rotacionar Deluge já configurado, altere primeiro sua senha pela interface e depois o .env; para Jellyfin/Seerr, altere a conta Jellyfin e STACK_ADMIN_PASSWORD em conjunto. Não há reset automático de senhas personalizadas.

O Deluge WebUI usa a conta interna `admin`; sua API de autenticação recebe somente a senha. O Seerr autentica usando a conta Jellyfin, portanto não cria uma senha independente. O e-mail do proprietário começa como `admin@localhost`; substitua `SEERR_ADMIN_EMAIL` por um endereço real caso use notificações por e-mail.

Em instalações existentes, não restaure o marcador `CHANGE_ME`: escolha uma senha que corresponda às credenciais já configuradas. O script não gera outra senha quando encontra arquivos persistentes, para evitar divergência com contas existentes.

> Proteja o arquivo `.env`: o deploy aplica permissão `600` e ele não é versionado pelo Git. Use valores literais sem aspas iniciais, interpolação com dólar, espaços nas bordas ou comentários inline. Coloque comentários em linhas separadas.

## Requisitos

- Linux x86-64 ou ARM64.
- Docker Engine e Docker Compose plugin v2.24 ou superior.
- bash, flock, realpath, install e chown no host.
- Espaço em disco para downloads e biblioteca.

## Instalação

    git clone https://github.com/VitorMartinsAlves/jelly-stack.git
    cd jelly-stack
    cp .env.example .env

Ajuste apenas o que for necessário no .env:

- STACK_ADMIN_USERNAME / STACK_ADMIN_PASSWORD: credenciais compartilhadas. A senha é gerada automaticamente se permanecer como `CHANGE_ME` em uma instalação nova.
- SEERR_ADMIN_EMAIL: e-mail do administrador do Seerr (padrão local admin@localhost).
- PUID / PGID: usuário e grupo que terão os arquivos de mídia.
- DATA_ROOT: diretório-base padrão. Use caminho absoluto para outro disco.
- DOWNLOADS_PATH: pasta de downloads no host. Vazia = `DATA_ROOT/downloads`.
- MOVIES_PATH: pasta final de filmes no host. Vazia = `DATA_ROOT/media/movies`.
- TV_PATH: pasta final de séries no host. Vazia = `DATA_ROOT/media/tv`.
- WEB_BIND_IP: 127.0.0.1 por padrão; para Tailscale, use o IP Tailscale da VPS.
- VPN_ENABLED: mantenha false para iniciar sem VPN.

Inicie:

    sudo bash ./deploy.sh

O script valida as configurações, cria os diretórios e baixa as imagens uma por vez. Falhas temporárias de rede/registry (timeout, DNS, reset de conexão, HTTP 429/5xx) recebem até quatro tentativas automáticas com espera progressiva. Depois inicia os serviços e aguarda o bootstrap terminar. Em caso de sucesso, a saída padrão contém seis linhas com o login e a senha de cada plataforma. Avisos e diagnósticos são enviados para stderr, inclusive quando a configuração termina com sucesso.

O bootstrap é um serviço Compose sob o perfil bootstrap, executado uma única vez pelo deploy. Para executar manualmente depois de iniciar os serviços:

    sudo bash ./scripts/compose.sh --profile bootstrap run --rm --no-deps bootstrap

Em uma primeira instalação, não remova as pastas config/ nem data/ durante uma atualização.

## Acesso aos painéis

Os painéis ficam vinculados ao loopback da VPS por padrão. Na sua máquina, abra o túnel SSH:

    ssh \
      -L 5055:127.0.0.1:5055 \
      -L 7878:127.0.0.1:7878 \
      -L 8989:127.0.0.1:8989 \
      -L 9696:127.0.0.1:9696 \
      -L 8112:127.0.0.1:8112 \
      -L 8096:127.0.0.1:8096 \
      USUARIO@IP_DA_VPS

| Aplicativo | Endereço |
|---|---|
| Seerr | http://127.0.0.1:5055 |
| Radarr | http://127.0.0.1:7878 |
| Sonarr | http://127.0.0.1:8989 |
| Prowlarr | http://127.0.0.1:9696 |
| Deluge | http://127.0.0.1:8112 |
| Jellyfin | http://127.0.0.1:8096 |

Não use WEB_BIND_IP=0.0.0.0 sem firewall e proxy HTTPS. Nunca exponha a WebUI do Deluge diretamente à internet.

## Downloads e biblioteca

Os caminhos do host são configuráveis individualmente no .env. Dentro dos containers, os caminhos permanecem estáveis: downloads em `/data/downloads`, filmes em `/data/media/movies`, séries em `/data/media/tv`, e Jellyfin em `/media/movies` e `/media/tv`. Se um campo estiver vazio, usa o padrão baseado em DATA_ROOT. Com `STORAGE_MODE=auto` (padrão) e os três caminhos individuais vazios, Radarr/Sonarr recebem um único bind mount de DATA_ROOT em /data. Isso permite hardlinks quando downloads e biblioteca realmente estão no mesmo filesystem e as permissões permitem. Caminhos individuais explícitos mantêm o modo split e a compatibilidade com discos separados. Não há movimentação automática de mídia nem deduplicação retroativa.

    data/
    ├── downloads/
    │   ├── incomplete/
    │   └── complete/
    └── media/
        ├── movies/
        └── tv/

Caminhos configurados:

| Aplicativo | Caminho dentro do container |
|---|---|
| Deluge | /data/downloads/complete |
| Radarr | /data/media/movies |
| Sonarr | /data/media/tv |
| Jellyfin — filmes | /media/movies |
| Jellyfin — séries | /media/tv |

O Jellyfin monta a biblioteca em modo somente leitura. Radarr e Sonarr são responsáveis por organizar os arquivos.

Exemplo de configuração separando pastas por discos:
    
    DATA_ROOT=./data
    DOWNLOADS_PATH=/mnt/torrents
    MOVIES_PATH=/mnt/media/Filmes
    TV_PATH=/mnt/media/Series

O deploy cria os diretórios necessários e as subpastas `incomplete` e `complete` em DOWNLOADS_PATH. Não executa chown recursivo na biblioteca existente. Os diretórios devem ser distintos e não sobrepostos. No modo split a importação pode exigir cópia completa mesmo no mesmo filesystem. Para habilitar hardlinks, organize os arquivos em DATA_ROOT/downloads, DATA_ROOT/media/movies e DATA_ROOT/media/tv, confirme que todos estão no mesmo filesystem, deixe os caminhos individuais vazios e use STORAGE_MODE=shared ou auto. O modo shared requer Compose 2.24.4+; use split se precisar manter a versão anterior. A troca de topologia não altera os caminhos internos dos aplicativos.

## VPN opcional

O modo padrão não exige credenciais de VPN. Para ativar posteriormente, configure no .env:

    VPN_ENABLED=true
    VPN_SERVICE_PROVIDER=protonvpn
    VPN_TYPE=wireguard
    VPN_SERVER_COUNTRIES=Netherlands
    WIREGUARD_PRIVATE_KEY=SUA_CHAVE
    WIREGUARD_ADDRESSES=SEU_ENDERECO

Execute novamente:

    sudo bash ./deploy.sh

Somente o Deluge passa pelo Gluetun. Jellyfin, Seerr, Radarr, Sonarr e Prowlarr continuam fora do túnel. Quando a VPN estiver ativa, o bootstrap usa o serviço gluetun para a conexão do cliente de downloads.

Para voltar ao modo direto, altere VPN_ENABLED=false e execute o deploy novamente.

## Operação

Status:

    sudo bash ./scripts/compose.sh ps

Logs dos serviços:

    sudo bash ./scripts/compose.sh logs -f --tail=100

Atualizar imagens com backup das configurações e do ambiente:

    sudo bash ./update.sh

O update registra os IDs das imagens anteriores, baixa as imagens antes de interromper os serviços, gera um snapshot de config/ e .env com checksum, atualiza e reaplica o bootstrap. Se a atualização falhar depois do snapshot, tenta restaurar as configurações e imagens locais anteriores. Execute deploy primeiro para aplicar mudanças na topologia ou adicionar serviços novos. Requer Python 3 no host. O rollback não restaura o código Git nem a mídia, e não garante desfazer efeitos externos das aplicações. Os snapshots e tags locais jelly-stack-rollback são preservados até limpeza manual; acompanhe o espaço em disco e não execute prune se precisar deles.

Restauração manual (interrompe a stack e preserva a configuração substituída em backups/pre-restore.*):

    sudo bash ./restore.sh backups/snapshot-...

Para fixar imagens por digest, sem reiniciar containers:

    sudo bash scripts/lock-images.sh

Isso cria um lock local para o modo direto ou VPN atual. O wrapper aplica o lock automaticamente. Execute o script novamente para escolher novos digests; sem lock, os tags padrão continuam sendo usados. Renovate está configurado para sugerir pins e atualizações via PR quando instalado no repositório.

Diagnóstico sem imprimir credenciais:

    sudo bash scripts/doctor.sh

Os healthchecks HTTP indicam disponibilidade dos serviços; não substituem testes completos de integração.

## Instalações existentes

O bootstrap não apaga bancos nem duplica integrações. Radarr, Sonarr e Prowlarr recebem a autenticação definida em STACK_ADMIN_USERNAME e na senha específica (ou STACK_ADMIN_PASSWORD) no .env pela API de configuração de cada aplicativo, portanto o login desses três painéis será alinhado a esses valores. Jellyfin e Seerr não têm senhas existentes redefinidas: se o usuário/senha do .env não autenticar, o bootstrap interrompe a configuração. No Deluge, a senha padrão de fábrica (deluge) pode ser migrada para a senha do .env; uma senha personalizada é preservada e precisa ser alinhada manualmente. Faça backup dos diretórios config/ antes de atualizar uma instalação existente.

**Atenção:** remover config/ apaga os bancos e as configurações dos aplicativos. Isso não é necessário em uma instalação nova e não deve ser usado como etapa de atualização.

## CI e testes

O GitHub Actions valida:

- Sintaxe Bash e ShellCheck.
- Validação do .env, incluindo o modo sem VPN.
- Sintaxe e testes unitários dos inicializadores.
- Renderização do Compose direto e com Gluetun.
- Dependências de inicialização, autenticação, portas em loopback e volumes compartilhados.

A CI valida a configuração e executa uma instalação isolada com containers reais, incluindo uma segunda execução do bootstrap para verificar idempotência. A integração do Internet Archive depende de a definição continuar disponível na versão instalada do Prowlarr.

### Teste VPN real (opcional)

O workflow `VPN live smoke test` é manual e usa os secrets `JELLY_VPN_WIREGUARD_PRIVATE_KEY` e `JELLY_VPN_WIREGUARD_ADDRESSES`, além do provedor e países informados no disparo. Ele verifica a saúde do Gluetun, o namespace compartilhado e a diferença entre IP de saída direto e via túnel. Não é um teste exaustivo de kill switch, IPv6 ou DNS leaks; nenhuma credencial real é necessária no CI normal.

No modo shared, o usuário/grupo PUID/PGID precisa atravessar DATA_ROOT e DATA_ROOT/media. O deploy cria novos diretórios-pai com acesso ao grupo e corrige permissões 0700 root:root somente nos pais padrão ./data e ./data/media legados. Para discos personalizados já existentes, ajuste a permissão de travessia pelo grupo/ACL sem aplicar chmod ou chown recursivo na biblioteca.

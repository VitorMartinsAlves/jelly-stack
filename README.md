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

**Indexadores não são adicionados automaticamente.** Cada usuário precisa escolher os indexadores adequados e inserir credenciais quando o provedor exigir. Não existe uma lista universal que funcione para todas as regiões e contas.

## Credenciais administrativas

O usuário administrativo inicial é `admin`. Na primeira execução, se `STACK_ADMIN_PASSWORD=CHANGE_ME` e ainda não houver arquivos de configuração persistentes, o deploy gera uma senha aleatória forte, grava-a no `.env` e a apresenta no resumo final das credenciais. A senha permanece no arquivo para as próximas execuções. Também é possível definir sua própria senha com pelo menos 10 caracteres.

O Deluge WebUI usa a conta interna `admin`; sua API de autenticação recebe somente a senha. O Seerr autentica usando a conta Jellyfin, portanto não cria uma senha independente. O e-mail do proprietário começa como `admin@localhost`; substitua `SEERR_ADMIN_EMAIL` por um endereço real caso use notificações por e-mail.

Em instalações existentes, não restaure o marcador `CHANGE_ME`: escolha uma senha que corresponda às credenciais já configuradas. O script não gera outra senha quando encontra arquivos persistentes, para evitar divergência com contas existentes.

> Proteja o arquivo `.env`: o deploy aplica permissão `600` e ele não é versionado pelo Git.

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
- DATA_ROOT: raiz dos downloads e da biblioteca. Use caminho absoluto para outro disco.
- WEB_BIND_IP: 127.0.0.1 por padrão; para Tailscale, use o IP Tailscale da VPS.
- VPN_ENABLED: mantenha false para iniciar sem VPN.

Inicie:

    sudo bash ./deploy.sh

O script valida as configurações, cria os diretórios, baixa as imagens, inicia os serviços e aguarda o bootstrap terminar. Em caso de sucesso, a saída contém exclusivamente seis linhas com o login e a senha de cada plataforma. Mensagens operacionais do Docker são ocultadas; erros continuam sendo exibidos.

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

Todos os serviços que manipulam arquivos usam a mesma raiz /data. Mantenha downloads e biblioteca no mesmo filesystem para permitir hardlinks e importação sem cópia adicional.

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

Para usar um disco separado, configure DATA_ROOT com o caminho absoluto montado no host, por exemplo /mnt/media. O deploy cria os diretórios necessários, mas não executa chown -R na biblioteca existente.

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

O update faz backup de config/ e .env, atualiza as imagens, reinicia os serviços e reaplica as integrações automáticas. Backups com mais de 21 dias são removidos. A pasta de mídia em DATA_ROOT não é copiada; mantenha um backup separado dos arquivos.

## Instalações existentes

O bootstrap não apaga bancos nem duplica integrações. Radarr, Sonarr e Prowlarr recebem a autenticação definida em STACK_ADMIN_USERNAME e STACK_ADMIN_PASSWORD no .env por variáveis de ambiente, portanto o login desses três painéis será alinhado a esses valores. Jellyfin e Seerr não têm senhas existentes redefinidas: se o usuário/senha do .env não autenticar, o bootstrap interrompe a configuração. No Deluge, a senha padrão de fábrica (deluge) pode ser migrada para a senha do .env; uma senha personalizada é preservada e precisa ser alinhada manualmente. Faça backup dos diretórios config/ antes de atualizar uma instalação existente.

**Atenção:** remover config/ apaga os bancos e as configurações dos aplicativos. Isso não é necessário em uma instalação nova e não deve ser usado como etapa de atualização.

## CI e testes

O GitHub Actions valida:

- Sintaxe Bash e ShellCheck.
- Validação do .env, incluindo o modo sem VPN.
- Sintaxe e testes unitários dos inicializadores.
- Renderização do Compose direto e com Gluetun.
- Dependências de inicialização, autenticação, portas em loopback e volumes compartilhados.

A CI não inicia os serviços, não autentica em contas externas e não adiciona indexadores.

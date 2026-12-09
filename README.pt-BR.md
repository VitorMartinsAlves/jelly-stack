# Jelly Stack — servidor de mídia self-hosted

[English documentation](README.md)

Stack Docker Compose com Jellyfin, Seerr, Radarr, Sonarr, Prowlarr e Deluge. O Gluetun é opcional. O bootstrap automatiza contas, bibliotecas, pastas raiz e integrações; não fornece mídia ou credenciais de serviços externos.

## Instalação rápida

Requisitos: Linux, Docker Engine, Docker Compose 2.24.4+ (para armazenamento compartilhado/VPN), Git, Bash, util-linux, coreutils, tar e Python 3 para atualizações.

```bash
git clone https://github.com/VitorMartinsAlves/jelly-stack.git
cd jelly-stack
cp .env.example .env
chmod 600 .env
sudo bash ./deploy.sh
```

Como alternativa, o assistente interativo em português permite escolher o cliente de downloads, o Bazarr e o painel local, além de definir os caminhos e gerar uma senha forte:

```bash
python3 scripts/setup.py --language pt-BR
sudo bash ./deploy.sh
```

Use o assistente antes de criar o .env; ele não sobrescreve uma configuração existente. O painel opcional (porta 8780, somente leitura) permite alternar entre português e inglês.

Confira PUID, PGID, TZ e DATA_ROOT no .env. Em instalação nova, CHANGE_ME gera senha forte automaticamente. Não restaure esse marcador em instalações existentes. Por padrão, os painéis ficam disponíveis apenas em 127.0.0.1: Jellyfin 8096, Seerr 5055, Radarr 7878, Sonarr 8989, Prowlarr 9696 e Deluge 8112. Use túnel SSH ou rede privada para acesso remoto.

## Armazenamento, idioma e operação

O modo STORAGE_MODE=auto utiliza um mount compartilhado quando os caminhos individuais estão vazios. Hardlinks exigem o mesmo filesystem e permissões compatíveis. Com discos separados, utilize split e configure DOWNLOADS_PATH, MOVIES_PATH e TV_PATH. Não há migração ou deduplicação automática de arquivos.

São criados perfis Português (Brasil) de 1080p e 4K no Radarr/Sonarr. Para outro idioma, selecione o perfil adequado no Seerr e nos aplicativos conectados. Adicione apenas fontes de mídia que você tem autorização para utilizar.

```bash
sudo bash scripts/doctor.sh
sudo bash update.sh
sudo bash restore.sh backups/snapshot-...
```

O rollback depende dos snapshots e imagens locais preservadas; não restaura mídia nem código Git. Não exponha interfaces administrativas ou arquivos de credenciais à internet.

Consulte o [README em inglês](README.md) para todos os detalhes de configuração, VPN, segurança, diagnóstico, backup e testes.

## Recyclarr (opcional)

Defina `RECYCLARR_ENABLED=true` no `.env` e execute `sudo bash deploy.sh`. O instalador gera a chave privada do servidor e obtém as chaves do Radarr/Sonarr automaticamente. A configuração inicial sincroniza apenas os limites de tamanho recomendados pelo TRaSH, sem substituir perfis PT-BR, formatos personalizados, pontuações ou nomes. Esses limites podem alterar quais lançamentos são aceitos. O agendamento padrão é às 04h no fuso configurado. Use `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync --preview` para visualizar alterações e retire `--preview` para aplicar manualmente. Nenhuma porta é publicada. A configuração fica em `config/recyclarr/`, é incluída nos backups e não é sobrescrita pelo instalador. Para desativar a sincronização agendada, defina `server.schedule.enabled: false` em `settings.yml` e reinicie o serviço, ou desative o add-on e execute o deploy novamente.

## SuggestArr e Maintainerr (opcionais)

Defina `SUGGESTARR_ENABLED=true` e/ou `MAINTAINERR_ENABLED=true` no `.env` e execute `sudo bash deploy.sh`. Acesse `http://127.0.0.1:5000` (SuggestArr) e `http://127.0.0.1:6246` (Maintainerr), ou encaminhe essas portas por SSH. Ambos aparecem no painel quando habilitado. A configuração é persistente e privada.

No SuggestArr, conclua o assistente com sua chave TMDb, chave Jellyfin (`http://jellyfin:8096`) e chave Seerr (`http://seerr:5055`). A configuração inicial exige aprovação manual, mantém autenticação e desabilita pedidos automáticos da próxima temporada e recusas automáticas. Confirme as opções e mantenha a limpeza desativada antes de criar tarefas. No Maintainerr, selecione Jellyfin e configure sua chave; conecte opcionalmente Radarr (`http://radarr:7878`), Sonarr (`http://sonarr:8989`) e Seerr. Nenhuma regra de exclusão nem montagem direta da mídia é criada. As APIs dos serviços conectados ainda podem permitir exclusões; revise as ações antes de ativar regras. Não exponha as interfaces administrativas a usuários não confiáveis. Configurações existentes são preservadas.

## Roadmap e diagnóstico operacional

Consulte o [roadmap principal](README.md#roadmap-and-resume-point) e o [rastreador detalhado](ROADMAP.md). O ponto de retomada é validar o diagnóstico e depois automatizar SuggestArr, Maintainerr e os formatos PT-BR do Recyclarr. Execute `sudo python3 scripts/operations.py ports` para detectar conflitos de portas e `sudo python3 scripts/operations.py report` para verificar armazenamento, indexadores, clientes e indicadores das filas (até 250 itens por serviço). Alertas centralizados opcionais: `sudo python3 scripts/check-health.py --diagnostics --notify`. Nenhuma mídia é apagada, e a saída não inclui títulos ou credenciais.

Para uma instalação nova, habilite também `SUGGESTARR_AUTO_CONFIGURE=true` e/ou `MAINTAINERR_AUTO_CONFIGURE=true`. O provisionamento usa chaves dedicadas do Jellyfin e a chave do Seerr, testa conexões do Maintainerr e desabilita exclusão de dados pelo cliente de downloads. Não cria regras. No SuggestArr, informe sua chave TMDb em `SUGGESTARR_TMDB_API_KEY` (opcional) e conclua o cadastro, escolha de bibliotecas e confirmação no painel. Dados existentes nunca são sobrescritos. As chaves têm privilégios administrativos nos serviços de origem; mantenha as interfaces e os arquivos privados.

### Recyclarr: perfis PT-BR opcionais

Use `RECYCLARR_ENABLED=true` e `RECYCLARR_PTBR_ENABLED=true`. A configuração cria perfis separados de 1080p e 2160p. Pontuação: PT-BR +10000, português genérico +2000 (pode incluir PT-PT), Repack/Proper +5 e LQ -1000; mínimo 1000. O agendamento é pausado até revisão. Execute primeiro `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync --preview`, depois `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync` se estiver de acordo. Selecione os novos perfis manualmente; configurações e mídias existentes não são reatribuídas. A detecção depende de metadados; não garante áudio dublado. O instalador recusa configurações personalizadas e conflitos de nomes.

Execute `sudo python3 scripts/indexer-wizard.py` para o assistente de indexadores e `sudo python3 scripts/indexer-wizard.py --test` para testar as fontes habilitadas. O diagnóstico distingue DNS, autenticação, limite de requisições, TLS/rede e desafios. Com o timer e `--diagnostics`, downloads ativos sem progresso por 30 minutos geram alerta; filas pausadas/aguardando são separadas e períodos longos sem amostragem reiniciam a contagem. Nenhum download é removido automaticamente.

## Control Center (opcional)

Ative `DASHBOARD_ENABLED=true` e execute `sudo bash deploy.sh`. Acesse `http://127.0.0.1:8780` localmente ou via túnel SSH. O painel bilíngue exibe serviços, CPU/RAM do host, capacidade por sistema de arquivos, filas agregadas e alertas. O snapshot inicial é criado na instalação; atualize com `sudo python3 scripts/check-health.py --diagnostics` ou instale o timer de saúde com `--diagnostics`. Dados acima de dez minutos são sinalizados como antigos. Não são expostos chaves, títulos, caminhos de mídia nem Docker socket. O painel é somente leitura e restrito a localhost; não o publique na internet. A indicação de mesmo dispositivo não garante hardlinks. Execute deploy antes de atualizar para esta topologia.

### Frontend do Control Center

Interface migrada para Vue 3, TypeScript, Vite, Pinia e Tailwind CSS em `dashboard/frontend/`. O deploy e o update compilam o painel em um container Node isolado, sem exigir Node no host. O primeiro build exige acesso ao registro npm e memória temporária; builds válidos são reaproveitados quando as entradas não mudam. Para desenvolvimento: `cd dashboard/frontend && npm ci && npm run dev`. O backend Python e as APIs somente leitura permanecem nesta etapa; autenticação e ações administrativas ainda são pendentes.

### Backend e autenticação opcional

FastAPI/Uvicorn com dependências travadas por hash, instaladas em container Python. Para exigir senha no painel local, execute `sudo python3 scripts/dashboard-auth.py set-password`, habilite `DASHBOARD_AUTH_ENABLED=true` junto de `DASHBOARD_ENABLED=true` e rode o deploy. A senha não é gravada em texto puro; a sessão expira em 30 minutos e é invalidada na troca de senha ou reinicialização. Login tem limite de tentativas e logout exige CSRF. O verificador fica em `dashboard-state/`, fora dos backups de configuração; defina nova senha após migrar de host. Acesso somente localhost ou túnel SSH, sem exposição pública. Ações administrativas continuam pendentes.

### Reinicialização administrativa opcional (Linux)

Por padrão, o painel permanece somente leitura. Defina a senha do painel e habilite `DASHBOARD_ENABLED=true`, `DASHBOARD_AUTH_ENABLED=true` e `DASHBOARD_ADMIN_ENABLED=true` no `.env`; execute o deploy. Em um checkout confiável no host com Docker rootful, inicie manualmente `sudo python3 scripts/dashboard-agent.py serve`. Na seção Administração, selecione um serviço permitido, confirme a indisponibilidade temporária e informe novamente a senha. O agente valida a senha independentemente, identifica o container existente em execução e respeita o bloqueio de deploy/update/restore. Não permite comandos arbitrários, criação/remoção, reinicialização de VPN ou clientes de download. A confirmação do comando não garante saúde da aplicação; se o resultado for desconhecido, verifique o serviço antes de tentar novamente. Auditoria em `dashboard-state/admin-audit.jsonl` (0600). Encerre o agente com Ctrl+C; não é instalado automaticamente como serviço persistente. Uso apenas local ou por túnel SSH; Docker rootless/user namespaces não são suportados pelo agente. Para desabilitar, pare o agente, defina `DASHBOARD_ADMIN_ENABLED=false` e execute o deploy.

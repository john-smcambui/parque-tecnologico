# Guia de Manutenção — Parque Tecnológico v2

Este documento existe para que **qualquer pessoa com conhecimento básico de
Python/PHP/SQL** consiga entender, consertar e evoluir este sistema, mesmo sem
nenhum contato prévio com quem o escreveu.

---

## 1. Visão geral da arquitetura

```
┌─────────────┐     HTTP/WS      ┌──────────────────┐
│  Navegador   │ ───────────────▶ │  web (Apache+PHP) │
└─────────────┘                  └─────────┬────────┘
                                             │ proxy reverso
                                             │ /api → backend:8000
                                             │ /ws  → backend:8000
                                  ┌─────────▼────────┐        ┌──────────────┐
                                  │  backend (FastAPI) │◀──────▶│  PostgreSQL  │
                                  └─────────┬────────┘        └──────────────┘
                                             │ UDP 58123 (SNTP + extensão assinada)
                                  ┌─────────▼────────┐
                                  │  agentes (PCs)     │
                                  └────────────────────┘
```

Três containers (`docker-compose.yml`):

1. **`db`** — PostgreSQL puro, um único volume (`parque_db_data`). Se você
   perder esse volume, perde todos os dados — faça backup dele (seção 8).
2. **`backend`** — um processo Python (`uvicorn`, 1 worker — importante, veja
   seção 3.4) que serve três coisas ao mesmo tempo:
   - a API HTTP (`/api/...`) e o WebSocket (`/ws`)
   - o **gateway SNTP** (porta UDP **58123**, a mesma dentro e fora do container)
     que recebe a telemetria dos agentes
   - o **monitor** (thread em segundo plano que faz ping nos equipamentos e nos
     roteadores das lojas a cada `MONITOR_INTERVAL_S` e promove a *inativo* quem
     está offline há mais de `INACTIVE_AFTER_DAYS` dias)
3. **`web`** — Apache com mod_php, serve os arquivos `.php`/`.css`/`.js` e faz
   proxy reverso de `/api` e `/ws` para o backend. **O navegador nunca fala
   direto com o backend** — só com este container, na mesma origem (por causa
   do cookie de sessão `httponly`).

Portas publicadas no host (fora do padrão de propósito; outra aplicação do servidor
já usa 80/123/8000): web `WEB_PORT=58080`, SNTP `SNTP_PORT=58123/udp`, API só em
`127.0.0.1:BACKEND_DEBUG_PORT=58800`. Dentro da rede Docker a API continua em
`backend:8000` (é para lá que o Apache faz o proxy).

O frontend (`web/public/*.php`) é deliberadamente fino: quase toda a lógica de
negócio vive no backend. As páginas PHP montam o layout (sidebar, cores) e
disparam `fetch()` para a API via `assets/js/common.js`.

---

## 2. Onde mexer para...

| Preciso... | Vá em... |
|---|---|
| Entender/alterar o banco | **[docs/DATABASE.md](DATABASE.md)** (todas as tabelas, índices e receitas SQL) |
| Adicionar um campo num equipamento | `backend/migrations/00X_novo.sql` (nova coluna) + `backend/app/equipment_service.py` (`PLAIN_FIELDS`/`clean()`) + `backend/app/routers/equipment.py` (schema Pydantic) + `web/public/assets/js/equip.js` (formulário) |
| Mudar as regras de quem pode editar o quê | `backend/app/deps.py` (`ROLES`, `EQUIPMENT_EDITORS`, `require_roles`) |
| Adicionar um tipo de alerta | `backend/app/alerts.py` (`raise_alert`) — chame de onde fizer sentido (`monitor.py`, `agent_ingest.py`) |
| Mudar o texto/aparência do e-mail de alerta | `backend/app/alerts.py`, função `deliver()` |
| Adicionar uma página nova no frontend | crie `web/public/nome.php` (copie a estrutura de `lojas.php`, que é a mais simples), adicione o link em `web/src/nav.php` |
| Mudar as cores padrão do tema / paletas prontas | `backend/app/themes.py` (`DEFAULT_THEME`, `PRESETS`). As cores de cada usuário ficam em `users.preferences.theme` (`PUT /api/auth/preferences`), aplicadas por `PT.applyTheme()` (`common.js`) e, antes de desenhar, pelo script em `bootstrap.php` (cópia em `localStorage.pt_user_theme`) |
| Mudar colunas da exportação/importação de equipamentos | `backend/app/equipment_io.py` (`COLUMNS`, `HEADER_ALIASES`): a mesma lista serve para exportar e importar. Rotas: `GET /api/equipment/export.{csv,xlsx}`, `GET /api/equipment/import-template.xlsx`, `POST /api/equipment/import?dry_run=true|false` |
| Adicionar um programa de conexão remota | `web/public/assets/js/remote.js` (`METHODS`, `ORDER`, `launch()`) + `REMOTE_METHODS` em `backend/app/routers/auth.py` + o padrão do `ConnectIn` em `routers/equipment.py` |
| Mudar o Conector do Parque (abre o UltraVNC por `ultravnc://` e o AnyDesk por `parque-anydesk:`) | `agent/windows-connector/ParqueConector.cs` (busca dos programas e validação dos endereços) e `ParqueConector.iss` (registro dos endereços); `build.sh` compila (Mono + Inno Setup). Copie o `.exe` (e o `.sha256`) para `parq/instaladores/clientes/` no servidor: a tela **Configurações → Downloads** passa a oferecer a versão nova sozinha (a de número maior). **Atenção:** em `remote.js`, sempre abrir o programa ANTES de copiar algo para a área de transferência (a cópia consome a permissão do clique e o Chrome bloqueia a abertura) |
| Mudar a coleta de hardware do agente (período, campos) | `agent/parque_agent.py` (`hardware_info`, `inventory_hours`, `inv_ts`/`inv_h` no pacote); comparação e histórico em `backend/app/agent_ingest.py` (`_update_technical`) |
| Mudar a detecção/resolução de conflitos de dados | `backend/app/conflicts.py` (o que conta como diferença, aviso repetido, unificar) e `routers/conflicts_api.py`; tela `web/public/conflitos.php`; faixa de atenção `PT.conflictBanner` em `common.js` |
| Mudar a regra de troca de IP / faixa da loja | `agent_ingest.py` (`ip_range`, `store_for_range`, `_ip_changed`); na lista, `PT.ipHtml` em `common.js` e `ip_outside_store` no `SELECT` de `equipment_service.py` |
| Mudar o ícone de sinal do ping | `PT.signalIcon` / `PT.SIGNAL_LEVELS` em `common.js` (limites em ms) e `.pt-signal` em `styles.css` |
| Mudar um menu suspenso (Conectar, Exportar, botão direito do mapa) | `PT.menu.open/toggle` em `web/public/assets/js/remote.js` |
| Mudar o que o agente coleta (CPU, RAM...) | `agent/parque_agent.py` (`hardware_info()`, `_windows_hardware()`/`_linux_hardware()`) e `backend/app/agent_ingest.py` (`ingest()`) |
| Mudar a regra de "inativo" (10 dias) | `.env` `INACTIVE_AFTER_DAYS`; lógica em `backend/app/monitor.py` (`promote_stale_to_inactive()`) |
| Mudar quem pode mexer no almoxarifado | `backend/app/deps.py` (`INVENTORY_EDITORS`) |
| Mudar a senha provisória padrão | `.env` `DEFAULT_TEMP_PASSWORD` (padrão `troque@agora`) |
| Configurar o e-mail dos alertas | tela Plataforma e Notificações (grava `settings.smtp`); lógica em `alerts.smtp_config()`/`send_email()` |
| Mudar quem é a raiz do mapa | `backend/app/routers/views.py` (`/api/map`, campo `map_parent`) |
| Adicionar um endpoint na API | crie a rota em `backend/app/routers/`, registre em `backend/app/main.py` (`for r in (...)`) |
| Mudar a Lista de Compras / a planilha Google | `backend/app/routers/purchases.py` (status, recebimento, ação em lote `POST /api/purchases/status/bulk`) e `backend/app/sheets.py` (fila em segundo plano e o código do Apps Script em `APPS_SCRIPT`); tela `web/public/compras.php` |
| Mudar as faixas de IP dos roteadores / os ramos do mapa | `equipment_service.py` (`norm_range`, `save_ranges`), `routers/views.py` (`_range_branches`) e, no desenho, `withRanges`/`computeLayout` em `web/public/mapa.php` |
| Mudar o arranjo do mapa (máximo de árvores por linha, espaçamentos, colunas) | `PER_ROW`, `LAYOUTS` e `computeLayout` em `web/public/mapa.php` |
| Mudar o relatório da auditoria (ou ligá-lo/desligá-lo) | `backend/app/routers/reports.py` (`GET /api/audit/report`) e `web/public/auditoria-relatorio.php`; liga/desliga por `AUDIT_REPORT_ENABLED` (permissão `view_audit_report`) |
| Mudar a Visão em loja (plantas e posição dos equipamentos) | `backend/app/routers/plans.py` e `web/public/loja.php`; plantas importáveis vêm da pasta do DVRweb montada em `/app/store_plans_source` (`STORE_PLANS_HOST_DIR`) |
| Mudar o sino de notificações | `GET /api/alerts/unread` e `POST /api/alerts/seen` em `routers/ops.py`; `PT.alertBell` em `common.js`; marcação no topo em `parque_render_topbar` (`web/src/nav.php`) |
| Mudar os arquivos de Configurações → Downloads | `backend/app/routers/downloads.py` (`PRODUCTS`, `LINUX_FILES`); arquivos em `parq/instaladores/clientes` (`DOWNLOADS_HOST_DIR`) e `agent/` |
| Lançar uma versão nova do agente (atualização remota) | suba `AGENT_VERSION` em `agent/parque_agent.py` da produção: o servidor passa a oferecê-la sozinho (o arquivo é relido quando muda). Para instalações novas, suba também `AppVersion` no `.iss` e rode `build.sh` (§5.3) |
| Mudar a atualização remota do agente | servidor: `backend/app/agent_update.py` (`offer`, `state`, `MIN_SELF_UPDATE`), `POST /api/agent/update` em `routers/agent_api.py`, `GET/PUT /api/settings/agents` em `routers/settings_api.py`; agente: `try_update`/`restart_self` em `agent/parque_agent.py`; telas Configurações → Agentes (`configuracoes.php`) e botão no equipamento (`equip.js`) |
| Mudar o alarme sonoro (o que toca, som, faixa) | quem entra: `GET /api/alerts/critical-down` em `routers/ops.py`; som e faixa: `PT.playAlarm`/`PT.downAlarm` em `common.js` (`.pt-alarm` em `styles.css`); preferências: `AlarmPrefsIn` em `routers/auth.py` e `preferencias.php` (§3.6.5) |
| Mudar um menu / sub-menu da barra lateral | `$items` em `web/src/nav.php` (grupo = 5º elemento com os sub-itens `[página, ícone, nome, permissão]`) |
| Mudar a tela de Usuários e Níveis | não fica mais no Parque: `gateway/*/new_config/hub/usuarios.html` (aplicação do gateway em `/usuarios/`, sobre `GET/POST/PUT /api/users`) |
| Ver por que algo travou | `docker compose logs -f backend` (tudo vai para stdout **e** para `backend/logs/app.log`, rotacionado em 5 arquivos de 5 MB) |

---

## 3. Backend (`backend/`)

### 3.1 Arquivos principais

- `app/main.py` — monta o FastAPI, registra os routers, os middlewares de
  segurança (rate limit, cabeçalhos) e inicia o monitor + gateway SNTP no
  `startup`.
- `app/config.py` — **toda** configuração vem de variáveis de ambiente. Se uma
  variável nova precisar existir, adicione aqui com um valor padrão sensato.
- `app/db.py` — pool de conexões (psycopg2) e o executor de migrations
  (`run_migrations()`, chamado automaticamente no startup).
- `app/deps.py` — sessão, IP do cliente, e os "níveis" de acesso
  (`ROLES = ["operacao", "encarregado", "supervisor", "diretor", "administrador"]`,
  do menor para o maior). `require_min_role("supervisor")` libera supervisor pra
  cima; `require_roles("administrador", "diretor")` só esses dois.
- `app/security.py` — hash de senha (scrypt, sem depender de libs externas),
  o captcha "não sou um robô" e a assinatura do navegador.
- `app/equipment_service.py` — toda a validação/regra de negócio de
  equipamentos (é aqui que fica a lógica das 4 perguntas obrigatórias na
  adoção: loja, setor, dono, IP).
- `app/monitor.py` — faz ping (ICMP) nos equipamentos e nos roteadores das
  lojas a cada `MONITOR_INTERVAL_S` segundos; decide quando gerar um alerta de
  "offline" ou de "erro recorrente". Cada ciclo (`run_cycle()`) **começa** com
  `promote_stale_to_inactive()`: equipamento adotado que está `offline` sem
  interrupção há mais de `INACTIVE_AFTER_DAYS` dias (contados por
  `last_status_change`) vira `inactive`, ganha um evento `inactive` e gera **um**
  alerta `kind='inactive'` (dedupe `inactive:<id>`). Inativo não volta a gerar
  alerta de queda; se voltar a responder, vira `online` e gera alerta `recovered`.
- `app/agent_ingest.py` + `app/ntp_gateway.py` — recebem e validam a telemetria
  dos agentes (ver seção 5).
- `app/agent_update.py` — atualização remota do agente: versão oferecida, situação de cada
  agente e o que vai no recibo (ver seção 5.3).
- `app/routers/*.py` — um arquivo por área (auth, users, equipment, catalog =
  lojas/setores, views = resumos/grupos/mapa, settings_api = tema, ops =
  alertas/auditoria/sino, reports = relatório da auditoria, inventory = almoxarifado,
  purchases = lista de compras, plans = Visão em loja, downloads = Configurações →
  Downloads, conflicts_api = divergências, agent_api = endpoint HTTP alternativo ao SNTP).
- `app/sheets.py` — ponte com a planilha Google da lista de compras (Apps Script colado na
  planilha, protegido por token): fila em segundo plano (`enqueue`) para a tela não esperar o Google.

### 3.2 Migrations

Ficam em `backend/migrations/*.sql`, aplicadas **automaticamente** no startup,
em ordem alfabética, cada uma uma única vez (controlado pela tabela
`schema_migrations`). **Nunca edite uma migration que já foi aplicada em
produção** — crie uma nova (`002_nome.sql`, `003_nome.sql`...).

Para rodar manualmente:
```bash
docker compose exec backend python3 -c "from app import db; db.init_pool(); print(db.run_migrations())"
```

### 3.3 Rate limiting — por que só 1 worker?

O limitador de requisições (`app/ratelimit.py`) e o controle de replay do SNTP
(`app/agent_ingest.py`) guardam o estado **em memória do processo**. Se você
rodar o backend com mais de 1 worker (`--workers 2`), cada worker terá seus
próprios contadores — o rate limit efetivamente fica mais frouxo (multiplica
pelo nº de workers) mas não quebra nada. Para múltiplos workers de verdade,
esse estado precisaria ir para Redis — não foi feito porque o volume de tráfego
esperado (equipamentos de uma rede de supermercados) não justifica.

### 3.4 Banco de dados

O esquema completo (cada tabela com suas colunas, quem escreve e quem lê, índices,
relacionamentos e receitas SQL) está em **[docs/DATABASE.md](DATABASE.md)** — não é
repetido aqui para não ficar desatualizado. Resumo: `equipment` é a tabela central;
`stores`/`sectors` organizam; `equipment_events`, `alerts`/`alert_deliveries` e
`audit_log` são históricos; `users`/`sessions` cuidam do acesso; `settings` guarda o tema.

### 3.5 Mapa (`GET /api/map`)

Devolve `{"stores": [...], "equipment": [...]}`. Cada equipamento traz, além de
`parent_id` (o que está **gravado** no banco), o campo calculado **`map_parent`**
(o pai **efetivo** no desenho):

1. se `parent_id` estiver preenchido → `map_parent = parent_id` (o pai escolhido à mão manda);
2. senão → `map_parent` = id do **roteador/UTM raiz** da loja (o equipamento `kind='router'`
   da loja sem `parent_id`; empate: menor `id`);
3. o próprio roteador raiz, ou equipamento de loja sem roteador → `map_parent = null`
   (pendura direto na caixa da loja, nó `store-<id>` no `mapa.php`).

Resultado: **loja → roteador/UTM → equipamentos**. O `map_parent` nunca é gravado.

O mesmo endpoint devolve `intranet`: um ponto por loja ativa — o roteador raiz
(`node` = id do equipamento) ou, se a loja não tiver roteador cadastrado, o nó da loja
(`store-<id>`, status do ping do `router_ip`). O `mapa.php` liga esses pontos em malha
(todos com todos) na visão "Todas as lojas": verde = os dois online, vermelho tracejado =
algum offline/inativo.

**Posicionamento (auto arrumação):** o `mapa.php` NÃO usa o layout hierárquico do vis-network
(ele considerava as linhas da intranet e puxava roteadores para fora da loja). `computeLayout(data, modo)`
calcula x/y: cada loja é uma árvore (loja → filhos por `map_parent`, roteadores primeiro, depois
servidores, depois o resto por nome), pai centralizado sobre os filhos, mais de `WRAP` (6) folhas
sob o mesmo pai em grade. Modos em `LAYOUTS`: `vertical` (lojas lado a lado), `horizontal`
(mesma árvore com eixos trocados) e `grid` (lojas quebrando em linhas, largura ≈ √área). As linhas
da intranet só são desenhadas. O mapa só recalcula as posições quando o usuário pede, troca o
filtro ou o conjunto de nós muda; nas atualizações por WebSocket mantém `network.getPositions()`
(preserva o que foi arrastado). O modo fica em `localStorage.pt_map_layout`.

**Qualidade em qualquer zoom:** no canvas tudo escala com o zoom. `styleForZoom()` (no evento
`zoom`, no máximo 1x por quadro) divide tamanhos por `clamp(escala, min, max)` de cada grupo de nó
(`STYLE`: `store`, `router`, `server`, `equip`), mantendo fonte/nó/linha com tamanho constante na
tela dentro da faixa; abaixo de `hideBelow` o rótulo do grupo fica transparente (nível de detalhe).
Os nós usam `group` para isso — não defina `font`/`size` por nó, senão o grupo não tem efeito.
Zoom limitado a `ZOOM_MIN..ZOOM_MAX`. `watchPixelRatio()` refaz o canvas quando muda o
`devicePixelRatio` (zoom do navegador, troca de monitor).
Na tela, o campo **"Pai no mapa (raiz)"** do modal (`equip.js`, `fillParentOptions()`)
lista todos os equipamentos adotados da loja agrupados em Roteadores/UTM, Servidores e
Outros, e grava `parent_id`.

---

### 3.6 Almoxarifado (`routers/inventory.py`)

- Tabelas `inventory_items` e `inventory_movements` (ver DATABASE.md §2.13–2.14).
- Regra central: **o saldo só muda por movimentação** (`POST /api/inventory/items/{id}/movements`
  com `entrada`, `saida` ou `ajuste`). O `PUT` do item recusa `quantity` (`extra="forbid"`).
- A movimentação trava a linha (`FOR UPDATE`), recusa saída maior que o saldo
  (`insufficient_stock`) e item inativo (`item_inactive`).
- Saldo ≤ mínimo após saída/ajuste (ou ao baixar o mínimo) chama `alerts.raise_alert("stock_low")`
  com dedupe `stock_low:<id>`.
- Inativar exige motivo (`esgotado`, `quebrado`, `descartado`, `outro`); reativar limpa o motivo.
- Permissões: leitura para todos os níveis; escrita para `INVENTORY_EDITORS` (Administrador e
  Diretor), exposto ao frontend como `permissions.manage_inventory`.

### 3.6.1 Auditoria paginada

`GET /api/audit?page=&per_page=&action=&username=&q=&date_from=&date_to=` devolve
`{items, total, page, per_page, pages}`; só a página pedida sai do banco (`LIMIT/OFFSET` sobre
`ix_audit_created`). Página além do fim devolve a última. `GET /api/audit/actions` lista as ações
existentes (filtro da tela). A tela guarda a página no endereço (`#p=3`).

### 3.6.2 Lista de Compras (`routers/purchases.py` + `sheets.py`)

- Tabela `purchase_items` (DATABASE.md §2.15). Status livres na tela: `pendente`, `comprado`,
  `negado`; `recebido` só por `POST /api/purchases/{id}/receive`, que na mesma transação (com
  `FOR UPDATE`) lança a entrada no almoxarifado e marca o item. Negado não pode ser recebido.
- Toda gravação devolve na hora e põe o item na fila da planilha (`sheet_sync = 'pendente'`);
  a thread de `sheets.py` envia ao Apps Script e grava `ok`/`erro`. A fila junta pedidos repetidos
  do mesmo item e é retomada na subida (`resume_pending`).
- `POST /api/purchases/status/bulk {ids, status}` muda vários itens de uma vez (os recebidos ficam
  como estão) — a rota fica antes de `/{id}/status` no arquivo de propósito.
- A planilha é configurada em Plataforma e Notificações → Planilha de compras
  (`settings.purchases_sheet`). **O teste nunca deve apontar para a planilha real.**

- `COMPRAS_ENABLED=0` (backend e web) tira a Lista de Compras do ar: o router de compras não é registrado em `main.py`, a fila da planilha não roda, e `nav.php`, `compras.php` e `configuracoes.php` escondem a tela (`PARQUE_COMPRAS`).

### 3.6.3 Relatório da auditoria (`routers/reports.py`)

`GET /api/audit/report?date_from=&date_to=` (até 366 dias, Administrador e Diretor) junta
`audit_log`, `equipment_events`, `equipment_conflicts`, `purchase_items` e o almoxarifado do
período, e repete os números para o período anterior de mesmo tamanho. Só leitura. Desde a 1.6
`equipment_updated` grava `changes: {campo: [antes, depois]}` e `equipment_deleted` grava `reason`.
Com `AUDIT_REPORT_ENABLED=false` a rota responde 404 e o sub-menu some (assim está na produção).

### 3.6.4 Visão em loja, sino e Downloads

- **Visão em loja** (`routers/plans.py`): `store_plans` guarda a imagem (BYTEA, tipo conferido
  pela assinatura) e `plan_pins` a posição em % (DATABASE.md §2.17). Importar do DVRweb só
  aceita caminhos da lista `GET /api/plans/sources` (arquivos dentro de pastas `Mapas`).
- **Sino** (`routers/ops.py`): conta `alerts.created_at > users.alerts_seen_at`; abrir o sino ou
  a tela de Alertas chama `POST /api/alerts/seen`.
- **Downloads** (`routers/downloads.py`): lista os instaladores por padrão de nome (a maior versão
  é a atual), serve só arquivos da lista (nada de caminhos) e monta o `.zip` do agente Linux na hora.

### 3.6.5 Alarme sonoro (1.9.0)

- **Quem entra no alarme** (`GET /api/alerts/critical-down`, `routers/ops.py`): equipamentos **adotados**
  do tipo `server` ou `router` com `status = 'offline'`, mais as lojas ativas cujo `router_ip` está com
  `router_status = 'offline'` (sem repetir quando esse roteador já aparece como equipamento). Cada item
  tem uma chave estável (`eq-<id>` / `store-<id>`) e o início da queda (`since`).
- **Na tela** (`PT.downAlarm()` em `common.js`, ligado em todas as páginas): consulta a cada 30 s e
  também 8 s depois de um `pt:changed` (WebSocket). Toca quando surge uma chave nova ou a mesma com
  outro `since` (caiu de novo depois de voltar). A sirene é gerada por Web Audio (nenhum arquivo de som).
- **Várias abas:** a lista do que já tocou e o horário do último toque ficam no `localStorage`; uma aba
  não toca se outra tocou há menos de 4 s, e **Silenciar** vale para todas as abas.
- **Navegador sem som:** o Chrome só libera áudio depois de um clique ou tecla na página. Enquanto isso
  a faixa vermelha aparece e pede um clique; o primeiro clique destrava e toca.
- **Preferências** de cada usuário em `users.preferences.alarm` (Minhas preferências → Alarme sonoro):
  liga/desliga, volume e repetição em minutos (0 = toca uma vez).

### 3.6.6 Programas instalados (1.9.3)

`app/software.py`, `routers/software.py`, tela `programas.php` (Equipamentos → Programas). O agente 1.7.0 manda a lista
completa em `POST /api/agent/software` (HMAC como o reporte, até 2 MB; não cabe no SNTP). Lista vazia é recusada: é falha
de coleta, não máquina sem programas. Mudanças entre coletas viram evento `software_changed`, sem alerta.

### 3.6.7 Categorias de equipamento e ícones do mapa (1.9.4/1.9.5)
Para criar um tipo novo, mexa em todos estes lugares (o mapa e o cadastro quebram se faltar um):
1. **Migração** que recria `equipment_kind_check` com a lista completa (veja a 017). Na produção as migrações rodam em
   ordem de nome só uma vez: uma migração antiga que ainda não rodou e recria o CHECK com menos tipos derruba os cadastros
   novos, por isso a 015 (impressoras, só no teste) já traz os tipos da 016 e da 017.
2. `equipment_service.py`: `KINDS`, `KIND_LABELS`, `KIND_GROUPS` (grupo e ordem do campo Tipo), `KIND_ALIASES`
   (nomes aceitos nas planilhas) e `DETAIL_TABLES` (tabela de detalhes; `device_details` guarda modelo/série/canais/ramal).
3. `routers/equipment.py` (descrição do campo `kind`), `assets/js/common.js` (`PT.KIND_LABELS` e `PT.KIND_ICONS`),
   `assets/js/equip.js` (campos de detalhe), `mapa.php` (`KIND_ICON`, `KIND_NAME`, `KIND_ORDER`), `mapa-arvore.php`
   (`KIND_ICON` e cores, onde existir) e `loja.php` (`KIND_ICON`).
4. **Ícones:** os do mapa ficam em `web/public/assets/map-icons/<id>_<estado>.svg` (128 px, contorno de estado, classes
   `zr-`). Para converter um ícone do pacote *zabbix-retro-icons*  para esse formato:
   `python3 ~/inova-tech/publicacao/conv_mapa.py <pacote> <saida> <id>...`. **Não
   sobrescreva** ícones que já existem: o visual aprovado do mapa depende deles; crie arquivos novos e troque só o nome no `KIND_ICON`.
5. Suba a versão (`VERSION` e `backend/VERSION`): o `?v=` dos JS e dos ícones vem dela.

### 3.6.8 Telas restritas (1.9.7)
`settings.RESTRITO_USUARIOS` vira a permissão `restrito` em `/api/auth/me`; os itens do menu usam `data-requires="restrito"` (ou `view_audit,restrito`) e `PT.applyPermissions` manda ao painel quem abre a página com o item escondido. Para restringir outra tela, acrescente `restrito` ao item dela em `web/src/nav.php`.

### 3.7 E-mail dos alertas

> **Gmail:** use uma *senha de app* (16 letras, com verificação em duas etapas). A senha normal da conta é recusada (`535 Username and Password not accepted`) e nenhum alerta sai.

`alerts.smtp_config()` monta a configuração efetiva: a gravada pela tela (`settings.smtp`)
vale sobre o `.env`. Porta 465 usa SSL direto; outra porta usa STARTTLS se marcado. Sem
remetente, usa o próprio usuário (o Gmail exige). Erro de autenticação vira uma mensagem
explicando a senha de app. `POST /api/settings/notifications/test-email` envia na hora e
devolve o resultado. WhatsApp continua no código (`send_whatsapp`), mas desativado
(`WHATSAPP_PROVIDER=none`).

---

## 4. Autenticação e segurança — como funciona cada peça

- **Captcha "não sou um robô":** não é um serviço externo (reCAPTCHA etc.). O
  servidor emite um token assinado (`security.issue_challenge`), o navegador
  espera pelo menos 700 ms, conta interações reais de mouse/teclado/toque, e
  verifica um campo-isca (honeypot) escondido via CSS que só um robô
  preencheria. Se tudo bater, devolve um "passe" de uso único válido por 2
  minutos, exigido no `/api/auth/login`.
- **Troca de senha obrigatória:** usuários novos (e quem teve a senha
  redefinida por um admin) têm `must_change_password = TRUE`. Enquanto isso,
  `ready_user()` (em `deps.py`) bloqueia qualquer ação exceto trocar a senha.
  Ao trocar, **todas as sessões daquele usuário são apagadas** e ele precisa
  logar de novo — de propósito, é o comportamento pedido.
- **Assinatura do navegador:** um hash de `User-Agent + Accept-Language +
  SECRET_KEY` é gravado na sessão no login. Se uma requisição chegar com uma
  assinatura diferente da gravada, a sessão é considerada inválida
  (`browser_mismatch`). Isso não substitui HTTPS, mas dificulta o uso do
  cookie roubado em outro navegador.
- **Sessão sem expiração por tempo (v1.1.0):** não existe mais timeout por
  inatividade nem duração máxima (as variáveis de timeout de presença e de
  duração máxima da sessão foram removidas). `deps.resolve_session()` só encerra a sessão por: usuário
  desativado, aba/navegador fechado, ou navegador diferente. Logout e troca de
  senha apagam a sessão diretamente.
- **Celular/tablet (1.7):** trocar de app ou bloquear a tela dispara `pagehide` como se a página
  fechasse, e isso derrubava a sessão. Agora o navegador do celular não manda o aviso de fechamento,
  o servidor ignora `closing_at` em sessões "/ Android" ou "/ iOS" (`deps.is_mobile_session`) e
  essas sessões expiram após `MOBILE_IDLE_H` horas sem uso. Em todas as páginas (e no
  `portal.js` do gateway) há um 2º batimento 4 s depois de abrir, que cancela um aviso de
  fechamento atrasado da página anterior (acontecia ao ir do Parque para o hub).
- **"Fecha o navegador → desloga":** `common.js` (`PT.startPresence()`) registra
  cada aba aberta numa lista em `localStorage` (`pt_open_tabs`). No `pagehide`, a
  aba se remove da lista e, **só se era a última**, manda um `sendBeacon` para
  `/api/auth/closing`. O servidor marca `closing_at`; se nenhuma aba voltar em
  `CLOSE_GRACE_S` segundos (padrão 10), a sessão é encerrada. Recarregar a página
  ou navegar entre páginas também dispara `pagehide`, mas a página nova faz uma
  requisição em menos de 10 s e limpa `closing_at`. Trocar de aba/minimizar não
  derruba nada. Um heartbeat a cada 20 s só revalida a sessão (não há mais prazo).
- **Regra de senha (1.7):** mínimo de 4 caracteres e nada mais (`security.PASSWORD_MIN`,
  `password_problems`); só a senha padrão é recusada como senha definitiva. A caixa
  "não sou um robô" tem `tabindex="-1"` (o Tab vai da senha direto para Entrar).
- **Senha provisória:** ao criar usuário, o Administrador digita a senha (mínimo 4
  caracteres, `security.temp_password_problems`) ou deixa em branco para usar
  `DEFAULT_TEMP_PASSWORD` (`troque@agora`); a redefinição sempre usa essa padrão. Em
  todos os casos `must_change_password = TRUE`, e `password_problems` recusa a padrão como
  nova senha. Atenção: como a padrão é conhecida, uma conta recém-criada ou redefinida
  fica acessível a quem souber a senha até o primeiro login do dono.
- **Níveis de acesso:** só o Administrador cadastra usuários e define o nível
  (`backend/app/routers/users.py`, protegido por `admin_only`). A tela saiu do Parque na 1.7:
  é a aplicação **Usuários e Níveis** do gateway (`/usuarios/`, arquivo
  `gateway/*/new_config/hub/usuarios.html`), que chama essa mesma API. Só
  Administrador e Diretor alteram equipamentos (`EQUIPMENT_EDITORS` em
  `deps.py`) — os demais níveis só **leem**.
- **Rate limit:** por IP, por navegador (cookie `pt_bid`) e por usuário
  logado, mais um limite à parte, mais apertado, para tentativas de login
  (`RATE_LOGIN_PER_5MIN`). Configurável via `.env`.
- **Destino depois do login (`?next=`):** `login.php` só redireciona para endereços
  da **própria origem** (`PT.safeNext` em `common.js`): resolve o valor com
  `new URL(next, location.origin)` e exige mesma origem e protocolo http(s). Qualquer
  outra coisa (`javascript:...`, `https://outro-site`, `//outro-site`, `/<TAB>/outro-site`
  — o navegador remove TAB/quebra de linha e isso vira `//outro-site`) cai no
  `/dashboard.php`. Não volte a usar `PT.url(next)` direto em `location.href`: o
  `PT.url` devolve sem alteração tudo que não começa com `/`.
- **Login central (gateway Nginx):** `GET /api/auth/gateway` é a checagem que o
  gateway faz (`auth_request`) antes de liberar as outras aplicações: `204` com
  `X-Auth-User` (usuário) e `X-Auth-Role` (nível), `401` sem sessão, `403` com senha
  provisória. O gateway repassa o `X-Auth-Role` ao DVRweb, que usa o nível para
  restringir o cadastro de DVRs. Mudar os nomes dos níveis (`ROLES` em `deps.py`)
  exige ajustar também o DVRweb (`DVR_MANAGERS` em `backend/app/core/access.py`).

### 4.1 IMPORTANTE: IP real do cliente (`TRUSTED_PROXIES`)

O backend descobre o IP do usuário pelo `X-Forwarded-For`, que o Apache (`web`)
acrescenta. O cabeçalho é lido **da direita para a esquerda**, pulando os IPs de
proxies confiáveis (`TRUSTED_PROXIES`); o primeiro IP não confiável é o do cliente.
Esse IP é usado na auditoria, nos limites por IP e no captcha (o desafio vale só
para o IP que o pediu).

**Padrão: `127.0.0.1,172.16.0.0/12`** (loopback e redes docker), definido em
`backend/app/config.py`. São os únicos proxies de verdade:

- acesso direto (`http://IP:58080`): o Docker preserva o IP do cliente, e o Apache o
  acrescenta ao `X-Forwarded-For` → `[o que o cliente mandou..., IP real]`;
- pelo gateway Nginx (`http://IP/parq/`): o gateway grava só o IP real
  (`X-Forwarded-For $remote_addr`) e chega ao Apache pelo docker-proxy (`172.x.0.1`)
  → `[IP real, 172.x.0.1]`.

**Nunca inclua as redes da LAN (`192.168.0.0/16`, `10.0.0.0/8`)**: o IP real de um
cliente da LAN passaria a ser "confiável" e o valor anterior — escrito pelo próprio
cliente — seria aceito como IP de origem. Era assim até 19/10/2026 e permitia falsificar o
IP na auditoria e burlar os limites por IP.

`TRUSTED_PROXIES` não é repassado pelo `docker-compose.yml`; para mudar, acrescente-o
ao `environment:` do serviço `backend`. Já `TRUST_PROXY_HEADERS` (padrão `true`) só vale
quando o servidor ASGI não informa o IP de quem conectou; se um dia o backend for
exposto diretamente a uma rede não confiável **sem** o Apache na frente, mude para `false`.

---

## 5. Como funciona a comunicação dos agentes (SNTP/NTP)

Este é o ponto mais incomum do projeto, vale entender bem.

1. O agente (`agent/parque_agent.py`) monta um pacote **SNTP v4 padrão** (48
   bytes) e acrescenta um **campo de extensão privado** (RFC 7822, tipo
   **`EXT_TYPE = 0xF0A1`**). Formato do campo:
   `tipo(2) | tamanho total(2) | tamanho_json(2) | HMAC-SHA256(32) | json | preenchimento até múltiplo de 4 (mínimo 16)`.
   O JSON leva `agent_id`, `hostname`, `ip`, `mac`, `kind`, `os`, `cpu`, `ram`,
   `disk`, `interval`, `version`, `store_code`, `delay_ms`, `offset_ms`, `errors`,
   `ts` e `nonce`, e é assinado com **HMAC-SHA256** usando a `AGENT_KEY` compartilhada.
2. Envia por UDP para a porta **58123** do servidor (`SNTP_PORT`; fora do padrão
   porque a 123 já é usada por outra aplicação no servidor).
3. O `backend/app/ntp_gateway.py` responde **sempre** com um SNTP válido de 48
   bytes. Se o campo de extensão vier certo (assinatura válida, `ts` dentro de
   ±120 s, `nonce` não repetido), ele processa a telemetria (`agent_ingest.py`) e
   devolve, no mesmo pacote, um segundo campo de extensão **assinado** com o
   "recibo" (`state`, `name`, `interval`, `created`, `server_time`). Pacote
   recusado recebe só os 48 bytes (o motivo vai para o log do backend, nunca ao agente).
4. O agente **não altera o relógio** da máquina: ele calcula o offset pela troca
   SNTP, envia `ts` já corrigido pelo relógio do servidor e informa o offset
   (`offset_ms`; acima de 5 s o servidor registra o erro `relogio_desajustado`).
5. Na primeira vez que um agente aparece, o equipamento é criado com
   `adoption_status = 'pending'` — ele só entra no inventário/mapa depois que um
   Administrador/Diretor o **adota** (tela "Adoção de Equipamentos"). Se já houver
   um cadastro com o mesmo MAC (ou hostname único) sem agente, o agente é ligado a ele.
6. Anti-repetição: cada pacote tem um `nonce` único; o servidor guarda os nonces
   vistos nos últimos 2 minutos e recusa repetição.
7. Identidade: `agent_id` = `pt-` + MAC da interface que tem rota até o servidor
   (no Linux, lido de `/sys/class/net/<if>/address`), persistido em `agent_id.txt`
   ao lado do `config.json`.

### 5.1 Códigos de saída do agente

`parque_agent.py --once` é o teste (usado pelo instalador e pelos scripts): tenta o SNTP (UDP `port`,
2 tentativas) e, sem resposta, o HTTP (`POST http://<server>:<web_port>/api/agent/report`, corpo = o mesmo
JSON, cabeçalho `X-Agent-Signature` = HMAC-SHA256 hex). Imprime um relatório em português (resultado de
cada caminho + motivo provável) e, com `--result-file`, grava-o também (cp1252 no Windows, para o Inno
Setup ler). Sai com:

| Código | Significado | O que fazer |
|---|---|---|
| `0` | servidor confirmou (por UDP ou HTTP) | nada — aparece em Adoção |
| `2` | servidor respondeu, mas recusou o pacote | `AGENT_KEY` diferente da do `.env` do servidor, ou relógio |
| `1` | nenhum dos dois caminhos respondeu | IP do servidor, rota, roteador/UTM da loja |

No modo contínuo, `Agent.report()` tenta primeiro o caminho que funcionou por último (`self.transport`)
e, sem resposta, o outro. A resposta HTTP não é assinada (o recibo assinado só existe no SNTP); com HTTP
o desvio de relógio é medido pelo cabeçalho `Date`. Detalhe: o gateway SNTP descarta **em silêncio**
acima de `NTP_RATE_PER_MIN` (30) pacotes/min por IP — muitas máquinas atrás do mesmo NAT podem cair
nesse limite e passar para o HTTP.

No modo contínuo (sem `--once`) o agente nunca sai: em falha, tenta de novo com espera
crescente limitada a **180 s**. Argumentos de linha de comando (`--port`, `--server`...)
só sobrepõem o `config.json` quando passados explicitamente.

### 5.2 Instalação como serviço

- **Windows (instalador .exe):** `agent/windows-installer/ParqueAgente.iss` (Inno Setup 6) gera
  `agent/dist/ParqueAgente-Setup-<versão>.exe` via `build.sh` (Docker `amake/innosetup`). Embute o
  Python embeddable 3.12.10 64 bits (SHA-256 fixado no `build.sh`; assinatura GPG de Steve Dower
  conferida). Tela própria pede IP/porta (58123 padrão)/chave/loja; aceita `/SERVER= /PORT= /KEY= /STORE=`
  na linha de comando. Programa em `{autopf}\ParqueTecnologico` (Program Files: usuários comuns não
  alteram o que roda como SYSTEM); dados em `{commonappdata}\ParqueTecnologico` com ACL só
  SYSTEM/Administradores. Por dentro usa `task_remove.ps1` (antes de instalar e no desinstalador) e
  `task_install.ps1` (grava o config, retoma a posse de pastas/arquivos travados de instalações
  antigas, registra a tarefa). Ao mudar o agente, suba `AGENT_VERSION`/`AppVersion` e rode `build.sh`.
- **Windows (script, alternativa):** `install_windows.ps1` registra a **Tarefa Agendada**
  `ParqueTecnologicoAgente` (SYSTEM, no boot, oculta, reinício a cada 1 min até 999
  vezes) rodando `pythonw.exe parque_agent.py --config config.json` em
  `%ProgramData%\ParqueTecnologico`. O serviço compilado com `csc.exe` das versões
  antigas foi abandonado (ver ERROR_CATALOG). `status_windows.ps1` faz o
  diagnóstico; `uninstall_windows.ps1` remove tudo. Os `.ps1` são ASCII puro de
  propósito (o Windows PowerShell 5.1 lê arquivo sem BOM como ANSI).
- **Inventário no Windows:** via CIM (`Get-CimInstance`) numa única chamada de
  PowerShell, em cache por execução — o `wmic` não existe mais no Windows 11.
- **Linux:** `install_linux.sh` cria `/opt/parque-agent` e a unit systemd
  `parque-agent.service` (`Restart=always`, `RestartSec=10`, `After=network-online.target`).

### 5.3 Atualização remota do agente (1.9.0, agente 1.5.0+)

A versão "do servidor" é o `agent/parque_agent.py` da produção (montado só leitura em
`/app/agent_files`, `AGENT_FILES_DIR`). O backend lê `AGENT_VERSION` desse arquivo e calcula o SHA-256,
em cache até o arquivo mudar.

1. **Oferta:** a cada reporte, `agent_update.offer()` compara a versão do agente com a do servidor.
   Situações (`state()`): `current` (em dia), `outdated` (1.5.0+ e mais antigo: sabe se atualizar),
   `manual` (anterior à 1.5.0: precisa reinstalar uma vez) e `unknown`. Se for `outdated` **e** a
   atualização estiver ligada para ele (`settings.agent_update.auto` ou `equipment.agent_update_requested`),
   o recibo leva `"update": {"version", "sha256", "size"}`. Agentes antigos ignoram o campo.
2. **Download:** o agente faz `POST /api/agent/update` na porta web (58080) com um corpo assinado como o
   reporte. A resposta é o próprio `parque_agent.py`, com `X-Agent-Signature` (HMAC-SHA256 do arquivo
   com a `AGENT_KEY`) e `X-Agent-Version`. Limite de 2 MB.
3. **Conferência:** assinatura HMAC, SHA-256 igual ao do recibo, e `AGENT_VERSION` dentro do arquivo
   igual à versão oferecida. Depois o agente roda `python parque_agent.py.new --version`. No Windows usa
   o `python.exe` ao lado do `pythonw.exe`, porque o `pythonw` não tem saída.
4. **Troca:** copia o atual para `parque_agent.py.bak` e substitui pelo novo (`os.replace`).
5. **Reinício** (`restart_self()`): no Linux, `os.execv` no mesmo processo (o systemd não percebe). No
   Windows, um `cmd.exe` separado espera ~5 s e roda `schtasks /Run /TN ParqueTecnologicoAgente`, e
   repete ~1 min depois para garantir. Em seguida o processo atual termina.
6. **Falha em qualquer passo:** o agente continua na versão atual, registra o motivo no log e só tenta a
   mesma versão de novo depois de 15 min (`UPDATE_RETRY_S`).
7. **Confirmação:** quando o agente reporta a versão nova, `agent_ingest._version_changed()` grava o evento
   `agent_updated` ("Agente 1.5.0 -> 1.5.1") e zera `agent_update_requested`.

**Telas:** Configurações → Agentes (Administrador) mostra a versão oferecida, o liga/desliga da
atualização automática, "Atualizar todos agora" (marca `agent_update_requested` só nos `outdated`) e a lista
por situação. O botão **Atualizar agente** no equipamento (`POST /api/equipment/{id}/agent-update`) recusa
`up_to_date` e `manual_update`.

**Lançar uma versão nova:** suba `AGENT_VERSION` no `parque_agent.py` (no staging, teste e leve para a
produção como o resto do código). Para quem for instalar do zero, gere também o instalador (`AppVersion`
no `.iss` + `build.sh`) e copie o `.exe` e o `.sha256` para `parq/instaladores/clientes`.

**Voltar um agente para a versão anterior** (na própria máquina): copie `parque_agent.py.bak` por cima de
`parque_agent.py` e reinicie. Windows: pasta `C:\Program Files\ParqueTecnologico`, depois
`schtasks /End /TN ParqueTecnologicoAgente` e `schtasks /Run /TN ParqueTecnologicoAgente`. Linux:
`/opt/parque-agent`, depois `sudo systemctl restart parque-agent`. Para ele não se atualizar de novo, desligue
a atualização automática antes.

### 5.4 Troca de IP informada na hora (agente 1.6.0+)

Entre um reporte e outro (intervalo normal ou espera de reconexão), `Agent.wait_or_ip_change()` confere o
IP local a cada `IP_WATCH_S` (5 s), com o mesmo `local_ip_for()` do reporte (IP da interface que chega ao
servidor). Se for diferente do IP do último reporte (`last_ip`), o agente grava no log
`IP da máquina mudou: A -> B; informando o servidor agora`, reporta imediatamente e zera a espera de
reconexão. Sem rede (`None`) não conta como troca: ele espera o IP novo aparecer.

No servidor nada muda: `agent_ingest._update_technical()` grava o IP novo (`previous_ip`, `ip_changed_at`) e
`_ip_changed()` registra `ip_changed` (mesma faixa) ou `ip_range_changed` com a loja dona da faixa nova e,
se o equipamento adotado foi para a faixa de outra loja, o alerta "mudou de faixa de IP". Agentes até a
1.5.x só mandam o IP novo no próximo reporte do intervalo (até 1 h, ou 3 min sem conexão).

Existe também um caminho alternativo por HTTP
(`POST /api/agent/report`, `backend/app/routers/agent_api.py`) com a mesma
assinatura HMAC (cabeçalho `X-Agent-Signature` em hex), para redes onde só a porta
web está liberada — o agente atual **não usa esse caminho** (só SNTP).

---

### 5.5 Programas instalados (agente 1.7.0+)

`Agent.send_software()` roda depois de um reporte aceito, quando vence `software_due`: na partida, a cada
`inventory_hours` e no "Coletar agora" (recibo com `collect`). Windows: chaves Uninstall de HKLM (64 e 32 bits), sem
componentes de sistema e atualizações; a saída do PowerShell vem em base64 para não estragar acentos. Por rodar como
SYSTEM, programas instalados só para um usuário (HKCU) não aparecem. Linux: dpkg ou rpm. Falhou: nova tentativa em
`SOFTWARE_RETRY_S` (15 min), sem atrapalhar o reporte. Só usa a porta web: rede que só libera UDP não manda a lista.

## 6. Frontend (`web/`)

- `web/src/bootstrap.php` — busca o tema/identidade da plataforma no backend
  (`GET /api/settings/public`) e monta `<head>`/`<body>` com as variáveis CSS
  (`--pt-brand`, `--pt-base`...). **Importante:** essa busca usa a variável de
  ambiente `BACKEND_INTERNAL_URL` (padrão `http://backend:8000`, o nome do
  serviço no `docker-compose.yml`) — se você rodar o Apache fora do Docker
  Compose, precisa `SetEnv BACKEND_INTERNAL_URL http://onde-estiver:8000`.
- `web/src/nav.php` — a barra lateral. Os itens com `$perm` definido só
  aparecem se `user.permissions[$perm]` for verdadeiro (checado em
  `common.js`, função `applyPermissions`). Um item com um 5º elemento vira **grupo com
  sub-menu** (Visualização, Equipamentos, Auditoria, Configurações); cada sub-item pode ter a
  própria permissão e o grupo some se nenhum sub-item sobrar. Os grupos abertos ficam só em
  `sessionStorage.pt_nav_open` enquanto se navega: recarregar, voltar, entrar de novo ou sair
  do Parque (Sair, hub, DVRweb, Usuários — o `portal.js` limpa) começa com tudo fechado.
- **Cache dos arquivos:** CSS e JS são carregados com `?v=<VERSION>`. Ao mudar `styles.css` ou
  um `.js`, **suba o `VERSION`**, senão os navegadores continuam com a cópia antiga.
- `parque_render_topbar` (`nav.php`) desenha o **sino de notificações** (`PT.alertBell`).
- `web/public/assets/js/common.js` — o "SDK" do frontend: `PT.get/post/put/del`
  (fetch com tratamento de erro padronizado), `PT.requireSession()` (guarda de
  página — redireciona para login ou troca-de-senha quando preciso),
  `PT.onRealtimeChange()` (WebSocket com reconexão automática).
- `web/src/nav.php` também controla o **menu recolhível**: clique no ícone do topo
  (`#pt-collapse-btn`) alterna a classe `pt-collapsed` no `<html>` (CSS em `styles.css`)
  e salva em `localStorage.pt_sidebar_collapsed`; um script logo no início do shell aplica
  a classe antes de desenhar, para não "piscar".
- `web/public/assets/js/equip.js` — o modal de cadastro/edição/adoção de
  equipamento, reaproveitado em `equipamentos.php`, `adocao.php` e `mapa.php`.

### 6.1 Um detalhe de ordenação que já causou bug uma vez — cuidado ao copiar padrão

Cada página que usa `nav.php` só deve buscar dados da API depois do evento
`pt:ready` (disparado por `nav.php` **depois** que `PT.requireSession()`
confirma a sessão), **nunca** em `DOMContentLoaded` puro:

```js
// CERTO
document.addEventListener("pt:ready", load);

// ERRADO — dispara load() em paralelo com a checagem de sessão; se a sessão
// estiver com troca de senha pendente, a página chega a fazer chamadas que
// tomam 403 antes do redirecionamento acontecer
document.addEventListener("DOMContentLoaded", load);
```

`document.addEventListener("pt:changed", load)` (recarrega ao receber um
evento do WebSocket) pode continuar como está — esse é seguro em qualquer
ordem, pois só dispara depois que a página já está de pé.

---

## 7. Variáveis de ambiente (`.env`)

Todas documentadas em `.env.example` (as que não estão lá têm padrão em
`backend/app/config.py`). As que exigem atenção especial:

| Variável | Padrão | O que faz / o que acontece se estiver errada |
|---|---|---|
| `WEB_PORT` | `58080` | Porta do site no host (`http://IP:58080`). |
| `SNTP_PORT` | `58123` | Porta UDP dos agentes no host **e** dentro do container (vira `NTP_PORT` no backend). Se mudar, reinstale/reconfigure os agentes com `-Port`/`--port`. |
| `BACKEND_DEBUG_PORT` | `58800` | API publicada só em `127.0.0.1` para depuração (`/docs`, `/api/health`). |
| `NTP_PORT` | `58123` | Porta em que o gateway escuta (o compose preenche a partir de `SNTP_PORT`). |
| `CLOSE_GRACE_S` | `10` | Computador: segundos após a última aba avisar que fechou até encerrar a sessão. |
| `MOBILE_IDLE_H` | `12` | Celular/tablet: horas sem uso até a sessão expirar (lá o "fechar" não encerra). |
| `AUDIT_REPORT_ENABLED` | `true` | `false` esconde Auditoria → Relatório (API 404). Na produção está `false`. |
| `DOWNLOADS_HOST_DIR` | `../instaladores/clientes` | Pasta do servidor com os instaladores de Configurações → Downloads (montada só leitura). |
| `STORE_PLANS_HOST_DIR` | `../../dvrweb/cameras-lojas` | Plantas do DVRweb que a Visão em loja pode importar (montada só leitura). |
| `INACTIVE_AFTER_DAYS` | `10` | Dias seguidos offline até o equipamento virar *inativo* (cinza). |
| `SECRET_KEY` | — | Se mudar, **todos os captchas em voo e sessões existentes** ficam inválidos (força novo login geral). Gere uma vez e não troque à toa. |
| `AGENT_KEY` | — | Se mudar, **todos os agentes instalados param de se comunicar** (código 2) até o `config.json` de cada máquina ser atualizado. |
| `SMTP_HOST` vazio | — | Alertas por e-mail ficam "skipped" (visível na tela Alertas). |
| `WHATSAPP_PROVIDER=none` | `none` | Idem para WhatsApp. Suporta `twilio` ou `webhook` (`alerts.send_whatsapp`). |
| `INITIAL_ADMIN_PASSWORD` vazio | — | Só importa na **primeira** subida: uma senha aleatória é gerada e aparece nos logs. |

As antigas variáveis de timeout de presença e de duração máxima de sessão **não existem mais** (v1.1.0).

---

## 8. Backup e restauração

O único dado que realmente importa é o volume do Postgres. Mais receitas em
[docs/DATABASE.md](DATABASE.md#6-receitas-de-manutenção).

```bash
# backup
docker compose exec -T db pg_dump -U parque parque > backup_$(date +%Y%m%d).sql

# restaurar (banco vazio)
cat backup_20260923.sql | docker compose exec -T db psql -U parque parque
```

Os logs (`backend/logs/app.log`, volume `parque_logs`) são só para
depuração — não precisam de backup.

---

## 9. O que foi testado e o que não foi

Para você calibrar a confiança em cada parte:

**Testado de ponta a ponta, com PostgreSQL real, Apache real e navegador real
(Playwright/Chromium):**
- Login com captcha, honeypot, rate limit de tentativas, bloqueio de conta
- Troca de senha obrigatória → derruba sessões → login de novo
- Todos os 5 níveis de acesso, incluindo bloqueio real na API (não só na tela)
- Cadastro/edição/exclusão de lojas, setores, equipamentos e usuários
- Adoção de equipamentos, hierarquia no mapa (com detecção de ciclo)
- WebSocket (atualização em tempo real entre páginas)
- Alertas por e-mail e WhatsApp (testado com servidor SMTP e webhook falsos)
- Agente real conversando via UDP (SNTP) com o gateway, incluindo
  reconexão estável (`agent_id` persistente) e rejeição de replay/assinatura
  inválida
- Importador de dados legados (rodado com uma base real de 259 equipamentos)
- Tema customizável (cores aplicadas em todas as páginas, incluindo mobile)
- Layout responsivo (celular e desktop)
- Instalador do agente Linux (`install_linux.sh`) até o ponto em que o
  ambiente de testes permitiu (sem `systemd` como processo 1 no sandbox de
  desenvolvimento) — os arquivos gerados (unit do systemd, `config.json`) foram
  conferidos manualmente

**Testado na v1.1.0 (servidor Linux com Docker):**
- `docker compose up -d --build` com as portas novas, migrações 001 e 002
- Agente Linux (`parque_agent.py`) contra o gateway em 58123: códigos 0, 1 e 2
- `/api/map` com `map_parent`, promoção a inativo pelo monitor
- Sintaxe de todos os `.py`, `.php`, `.js`, `.sh` e dos `.ps1` (parser do PowerShell 7)

**Testado na 1.5–1.7 (ambiente de teste, depois produção em 19/10/2026):**
- Lista de Compras contra um simulador que roda o Apps Script real (planilha em memória com
  3 s de atraso): inserção, edição, status, recebimento e fila; ação em lote com itens temporários
- Faixas de IP no mapa, relatório da auditoria, Visão em loja (importação da planta do DVRweb,
  pinos, permissões), sino, Downloads e o app Usuários e Níveis: por API e por capturas do
  Chromium sem interface (`zenika/alpine-chrome`, precisa de `--shm-size=1g`), também em 400 px
- Sessão: celular sobrevive ao aviso de fechamento; computador encerra; aviso atrasado cancelado
- Senha de 4 caracteres: criar, entrar e trocar

**Testado na 1.9.0 (ambiente de teste, depois produção em 23/10/2026):**
- Atualização remota no Linux de ponta a ponta (1.5.0 → 1.5.1): download, conferência, `.bak`, reinício
  e evento no histórico. Também os caminhos de falha (SHA-256 errado, assinatura errada): o agente fica
  na versão atual. O agente 1.4.0 ignora a oferta, como esperado
- Consultas do alarme e da tela Agentes no backend; faixa e som do alarme no Chromium sem interface

**Não testado (sem ambiente disponível para isso):**
- **Reinício do agente no Windows depois da atualização remota** (`restart_self`, via `schtasks`). Antes de
  ligar a atualização automática, atualize um PC Windows pelo botão "Atualizar agente" e confira o log.
- `install_windows.ps1`, `status_windows.ps1`, `uninstall_windows.ps1` e a coleta
  CIM do agente nunca rodaram num Windows real (só passaram no parser do
  PowerShell). Teste numa máquina de homologação antes de distribuir em massa.
- `install_linux.sh` não foi executado num host com systemd (só `bash -n`).

---

## 10. Problemas conhecidos / dívidas técnicas

- 5 dos 250 ativos originais do Levantamento tinham a mesma etiqueta de
  patrimônio (asset_tag) que outro ativo. O importador (seção "Migrar dados"
  do README) pula essas linhas e avisa — foram cadastros duplicados desde a
  planilha original; vale revisar manualmente.
- O rate limiter é em memória de processo (ver 3.3) — não é um problema até
  vocês precisarem escalar o backend horizontalmente.
- Não existe 2FA "de verdade" (segundo fator por app/SMS) — o que foi pedido e
  implementado é a caixa "não sou um robô". Se no futuro isso for necessário,
  é um novo campo em `users` (`totp_secret`) + uma tela extra no login.
- A regra de senha ficou propositalmente simples (4 caracteres, sem exigências, pedido de uso):
  senhas fracas são aceitas. Os limites de tentativas de login e o bloqueio de conta continuam.
- Há **dois arquivos de versão**: `VERSION` na raiz (telas/PHP e o `?v=` do CSS/JS) e `backend/VERSION`
  (`/api/health` e a API). Ao lançar uma versão, suba os dois. Na 1.9.0 o `backend/VERSION` ficou para trás
  e a produção mostrou 1.8.4 até a correção.
- Agentes até a 1.4.0 não se atualizam pelo servidor: precisam ser reinstalados uma vez com o instalador
  1.5.0 ou mais novo. A tela Configurações → Agentes lista quem está nessa situação ("reinstalar").
- O link do sub-menu Relatório continua no HTML quando `AUDIT_REPORT_ENABLED=false`; quem o
  esconde é a permissão `view_audit_report` (e a página/rota recusam). Não é segredo, só desligado.

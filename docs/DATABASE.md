# Banco de dados — Parque Tecnológico v2

Este documento descreve **todas** as tabelas, índices e relacionamentos do banco,
e traz receitas de manutenção prontas para copiar. A fonte da verdade continua
sendo `backend/migrations/*.sql`; se algo aqui divergir de lá, vale o SQL.

---

## 1. Visão geral

- **PostgreSQL 16** (imagem `postgres:16-alpine`), um único banco (`parque` por padrão),
  guardado no volume Docker `parque_db_data`. A porta 5432 **não** é publicada no host:
  só o container `backend` fala com o banco.
- **Migrações automáticas no boot:** ao subir, o backend (`backend/app/db.py`,
  `run_migrations()`) aplica os arquivos `backend/migrations/*.sql` **em ordem alfabética**,
  cada um **uma única vez**:
  - a tabela `schema_migrations` registra o nome de cada arquivo já aplicado;
  - `pg_advisory_lock(727274)` impede que duas instâncias do backend apliquem migrações
    ao mesmo tempo;
  - cada arquivo roda numa transação; se falhar, nada dele fica gravado e o backend não sobe
    (o erro aparece em `docker compose logs backend`).
- **Migrações existentes:**

| Arquivo | O que faz |
|---|---|
| `001_init.sql` | Esquema inicial completo (todas as tabelas abaixo). |
| `002_inactive_status.sql` | Status `inactive` em `equipment.status` e índice `ix_equipment_status_change`. |
| `003_almoxarifado.sql` | Tabelas do almoxarifado: `inventory_items` e `inventory_movements`. |
| `006_compras.sql` | Lista de compras: `purchase_items` (sincronizada com a planilha Google). |
| `007_compras_status.sql` | Lista de compras: status `cancelado` vira `negado`; novo status `aprovado`. |
| `008_router_ranges.sql` | Faixas de IP por roteador/UTM: `router_ranges` (ramos do mapa topológico). |
| `009_alertas_lidos.sql` | Sino de notificações: `users.alerts_seen_at` (até quando o usuário viu os alertas). |
| `010_visao_loja.sql` | Visão em loja: `store_plans` (plantas) e `plan_pins` (posição dos equipamentos). |
| `011_compras_sem_aprovado.sql` | Lista de compras: sai o status `aprovado` (itens nele voltam a `pendente`). |

- **Onde fica o DDL:** todo `CREATE/ALTER` está em `migrations/`. A única exceção, de
  propósito, é o `CREATE TABLE IF NOT EXISTS schema_migrations` em `db.py`: é a tabela que
  controla as próprias migrações, então precisa existir antes delas.

---

## 2. Mapa das tabelas

### 2.1 `schema_migrations`
**Para que serve:** controle das migrações já aplicadas.
**Quem escreve:** `db.run_migrations()` no boot. **Quem lê:** o mesmo.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `version` | TEXT (PK) | nome do arquivo, ex.: `002_inactive_status.sql` |
| `applied_at` | TIMESTAMPTZ | quando foi aplicado |

### 2.2 `users`
**Para que serve:** pessoas com acesso ao sistema.
**Quem escreve:** `routers/users.py` (cadastro pelo Administrador), `routers/auth.py`
(login, troca de senha, perfil), `seed.py` (admin inicial).
**Quem lê:** `deps.py` (sessão), `alerts.py` (destinatários), telas de usuários.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `username` | TEXT único | login, sempre minúsculo (CHECK) |
| `full_name` | TEXT | nome completo |
| `email` | TEXT | e-mail para alertas (opcional) |
| `whatsapp` | TEXT | número internacional `+55...` para alertas (opcional) |
| `password_hash` | TEXT | `scrypt$N$r$p$sal$hash` — nunca a senha |
| `role` | TEXT | nível: `administrador`, `diretor`, `supervisor`, `encarregado`, `operacao` |
| `active` | BOOLEAN | usuário desativado não loga e perde as sessões |
| `must_change_password` | BOOLEAN | obriga trocar a senha provisória antes de usar o sistema |
| `receives_alerts` | BOOLEAN | recebe alertas por e-mail/WhatsApp |
| `preferences` | JSONB | preferências do próprio usuário (migração 004): `theme` (7 cores `#RRGGBB`; ausente = tema padrão) e `remote` (`methods`: programas do menu Conectar; `ssh_user`; `anydesk_format`: `standard`/`custom`/`msi`; `anydesk_prefix`) e, desde a 1.9.0, `alarm` (`enabled`, `volume` 5–100, `repeat_min` 0–60; ausente = ligado, 70 %, a cada 2 min) |
| `failed_attempts` | INT | erros de senha seguidos (zera ao acertar) |
| `locked_until` | TIMESTAMPTZ | bloqueio temporário após `LOGIN_MAX_FAILS` erros |
| `last_login_at` | TIMESTAMPTZ | último login com sucesso |
| `created_by` | BIGINT → `users` | quem cadastrou |
| `created_at`, `updated_at` | TIMESTAMPTZ | auditoria básica |

### 2.3 `sessions`
**Para que serve:** sessões abertas (um registro por login).
**Quem escreve:** `auth.py` (login/logout/closing), `deps.py` (atualiza `last_seen`, apaga
sessão inválida), `users.py` (apaga ao desativar/redefinir senha).
**Quem lê:** `deps.resolve_session()` em toda requisição autenticada.

A partir da v1.1.0 a sessão **não expira por tempo**: só termina ao clicar em Sair, ao fechar
a última aba (sinal `closing_at` + `CLOSE_GRACE_S`), ao trocar de navegador, ou quando o
usuário é desativado/troca a senha.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `token_hash` | TEXT único | sha256 do token do cookie `pt_session` (o token em si nunca é gravado) |
| `user_id` | BIGINT → `users` (CASCADE) | dono da sessão |
| `browser_sig` | TEXT | hash de User-Agent + Accept-Language + `SECRET_KEY` do login |
| `browser_label` | TEXT | texto amigável, ex.: `Chrome 126 / Windows` |
| `ip` | TEXT | IP do login |
| `created_at` | TIMESTAMPTZ | início |
| `last_seen` | TIMESTAMPTZ | última requisição/batimento (informativo) |
| `closing_at` | TIMESTAMPTZ | quando a última aba avisou que fechou (NULL = aberta) |

### 2.4 `stores`
**Para que serve:** lojas/filiais.
**Quem escreve:** `routers/catalog.py` (cadastro), `monitor.py` (estado do roteador),
`tools_import_legacy.py`. **Quem lê:** quase todas as telas, monitor, mapa.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `code` | TEXT único | nº da loja (ex.: `001`) |
| `name` | TEXT | nome da loja |
| `router_ip` | TEXT | IP do roteador/UTM principal = “endereço” da loja, pingado pelo monitor |
| `active` | BOOLEAN | loja desativada some dos cadastros e do monitor |
| `router_status` | TEXT | `online` / `offline` / `unknown` |
| `router_latency_ms` | REAL | latência do último ping |
| `router_last_seen` | TIMESTAMPTZ | última resposta do roteador |
| `created_at` | TIMESTAMPTZ | cadastro |

### 2.5 `sectors`
**Para que serve:** setores (açougue, frente de caixa, escritório...), compartilhados entre
as lojas e usados no cadastro e nos filtros.
**Quem escreve:** `catalog.py` e `equipment_service.resolve_sector()` (cria pelo nome).

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `name` | TEXT único | nome do setor |
| `code` | TEXT (único, sem diferenciar maiúsculas) | sigla (ex.: `FIN`, `COM`), nome da árvore do setor no mapa — migração 012 |

### 2.6 `equipment` — **tabela central**
**Para que serve:** todo item do parque.
**Quem escreve:** `equipment_service.py` (cadastro/edição/adoção pela tela),
`agent_ingest.py` (descoberta e telemetria dos agentes), `monitor.py` (status),
`tools_import_legacy.py`. **Quem lê:** todas as telas, monitor, alertas, mapa.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `kind` | TEXT | `server`, `desktop`, `notebook`, `mobile`, `pdv`, `printer`, `router`, `peripheral` |
| `hostname` | TEXT | nome da máquina |
| `asset_tag` | TEXT | etiqueta de patrimônio / nº de série |
| `ip_address` | INET | IP (vazio se DHCP sem IP conhecido) |
| `ip_type` | TEXT | `fixed` ou `dhcp` |
| `mac_address` | TEXT | `AA:BB:CC:DD:EE:FF` |
| `store_id` | BIGINT → `stores` | loja |
| `sector_id` | BIGINT → `sectors` | setor |
| `owner_name` | TEXT | a quem pertence / quem usa |
| `owner_user_id` | BIGINT → `users` | dono, quando é usuário do sistema |
| `parent_id` | BIGINT → `equipment` | **pai no mapa** definido à mão (NULL = pendura no roteador/UTM da loja) |
| `subnet`, `anydesk_id`, `vnc_port` | — | dados de acesso remoto |
| `os_name`, `cpu`, `ram`, `storage_type`, `storage_size` | TEXT | inventário (o agente atualiza) |
| `description` | TEXT | observações |
| `adoption_status` | TEXT | `pending` (descoberto pelo agente) ou `adopted` (conta no inventário) |
| `adopted_by`, `adopted_at` | — | quem adotou e quando |
| `agent_id` | TEXT único | id estável do agente instalado (derivado do MAC) |
| `agent_version`, `agent_interval_s` | — | versão e intervalo do agente |
| `status` | TEXT | `online` (verde), `offline` (vermelho), `inactive` (cinza, offline há `INACTIVE_AFTER_DAYS`+ dias), `unknown` |
| `latency_ms` | REAL | latência (ping ou SNTP) |
| `clock_offset_ms` | REAL | diferença do relógio da máquina para o servidor |
| `last_seen` | TIMESTAMPTZ | último sinal de vida |
| `last_status_change` | TIMESTAMPTZ | quando o `status` mudou pela última vez (base da regra de inativo) |
| `inventory_at` | TIMESTAMPTZ | quando o agente coletou o hardware pela última vez (agente 1.4+) |
| `inventory_interval_h` | INT | de quantas em quantas horas o agente coleta o hardware (definido na instalação) |
| `inventory_requested` | BOOLEAN | "Coletar agora" pedido na tela; o próximo recibo manda `collect` ao agente e zera |
| `agent_update_requested` | BOOLEAN | "Atualizar agente" pedido na tela (ou "Atualizar todos agora"); o recibo oferece a versão nova a este agente e volta a FALSE quando ele reporta a versão do servidor — migração 013 |
| `previous_ip`, `ip_changed_at` | INET, TIMESTAMPTZ | IP antes da última troca informada pelo agente e quando foi |
| `created_by`, `created_at`, `updated_at` | — | auditoria básica |

> O mapa (`GET /api/map`) **não grava nada**: ele calcula o campo `map_parent` na hora
> (`parent_id` se houver; senão, o roteador/UTM raiz da loja). O banco guarda só `parent_id`.

### 2.7 `servers`, `desktops`, `notebooks`, `mobile_devices`
**Para que serve:** detalhes 1:1 por tipo de equipamento (PK = `equipment_id`, apagados em
cascata com o equipamento). **Quem escreve/lê:** `equipment_service._upsert_details()` /
`_attach_details()`.

| Tabela | Colunas |
|---|---|
| `servers` | `server_role` (função), `virtualization` (físico, VMware, Hyper-V...), `services` |
| `desktops` | `form_factor` (torre, mini-PC, all-in-one), `monitor` |
| `notebooks` | `screen_size`, `battery_health`, `has_dock` |
| `mobile_devices` | `device_type` (coletor, tablet, smartphone), `imei`, `phone_number`, `app_version` |

- **Tipos (`kind`):** `pdv`, `desktop`, `notebook`, `server`, `coletor`, `tablet`, `celular`, `voip`, `ramal`, `fxs`,
  `router`, `switch`, `unifi`, `dvr`, `camera`, `tv`, `roku`, `balanca_prix3`, `balanca_prix4`, `balanca_prix5`,
  `balanca_checkout`, `balanca_plataforma`, `etiquetadora`, `printer`, `peripheral` (e `mobile`, só por compatibilidade;
  a 016 converteu os antigos). A lista vale pelo CHECK `equipment_kind_check`, recriado nas migrações 016 e 017.
- **`device_details`** (migração 016): `equipment_id`, `model`, `serial`, `channels` (DVR) e `extension` (VoIP/FXS/ramal),
  para câmera, DVR, VoIP, FXS, ramal, switch, UniFi, TV, Roku e balanças. Coletor, tablet e celular continuam em `mobile_devices`.

### 2.8 `equipment_events`
**Para que serve:** histórico cru de cada equipamento: `created`, `adopted`, `online`,
`offline`, `inactive`, `error`, `ip_changed` (mesma faixa da loja), `ip_range_changed` (faixa de outra
loja), `hardware_changed` (antes -> depois), `conflict`, `agent_linked`, `agent_updated` (1.9.0: o agente passou a
reportar outra versão, ex.: `Agente 1.4.0 -> 1.5.0`, por atualização remota ou reinstalação). É a base do cálculo de
“falha recorrente” (N quedas/erros numa janela).
**Quem escreve:** `monitor.py`, `agent_ingest.py`, `equipment_service.py`.
**Quem lê:** `monitor.recurrent_check()`, `GET /api/equipment/{id}/events`.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `equipment_id` | BIGINT → `equipment` (CASCADE) | equipamento |
| `store_id` | BIGINT → `stores` (CASCADE) | loja no momento do evento |
| `event_type` | TEXT | tipo do evento (lista acima) |
| `detail` | TEXT | detalhe livre (ex.: `10.0.0.5 -> 10.0.0.9`, origem `icmp`/`agent`) |
| `created_at` | TIMESTAMPTZ | quando |

### 2.8.1 `equipment_conflicts`
**Para que serve:** conflitos de dados — um agente informa o mesmo nome e/ou IP (na mesma loja) de OUTRO
equipamento cadastrado, com dados diferentes. Enquanto `resolved_at` é NULL, o aviso se repete.
**Quem escreve:** `conflicts.py` (a cada reporte do agente; resolução pela tela). **Quem lê:** tela Conflitos de
dados, faixa de atenção, `GET /api/summary`, coluna `open_conflicts` da lista de equipamentos.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `equipment_id` | BIGINT → `equipment` (CASCADE) | equipamento do agente que reportou |
| `other_id` | BIGINT → `equipment` (CASCADE) | o outro cadastro com o mesmo nome/IP |
| `match_on` | TEXT | `hostname`, `ip` ou `hostname_ip` |
| `differences` | JSONB | `[{"field","label","agent","registered"}]` (vazio = provável cadastro duplicado) |
| `fingerprint` | TEXT | resumo das diferenças: "ignorar" vale até elas mudarem |
| `occurrences` | INT | quantos reportes do agente com o conflito |
| `first_seen`, `last_seen` | TIMESTAMPTZ | primeiro e último reporte com o conflito |
| `resolved_at`, `resolved_by` | — | quando/quem resolveu |
| `resolution` | TEXT | `merged` (unificado), `ignored` ou `auto` (os dados passaram a bater) |

Índice único parcial: um conflito em aberto por par (`equipment_id`, `other_id`).

### 2.9 `alerts`
**Para que serve:** alertas gerados: `offline`, `recurrent`, `agent_error`, `store_offline`,
`inactive`, `recovered`, `test`.
**Quem escreve:** `alerts.raise_alert()` (chamado por `monitor.py`, `agent_ingest.py`,
`ops.py`); `ops.py` marca como resolvido (um a um ou em lote, `POST /api/alerts/ack/bulk`). **Quem lê:** telas Painel e Alertas
(a tela Alertas lista só os em aberto, `acknowledged_at IS NULL`, até marcar "Mostrar resolvidos").

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `kind` | TEXT | tipo (lista acima) |
| `severity` | TEXT | `info`, `warning`, `critical` |
| `equipment_id` | BIGINT → `equipment` | equipamento (se houver) |
| `store_id` | BIGINT → `stores` | loja (se houver) |
| `message` | TEXT | texto enviado |
| `dedupe_key` | TEXT | chave anti-repetição (ex.: `offline:42`): o mesmo alerta não se repete dentro de `ALERT_COOLDOWN_MIN` |
| `created_at` | TIMESTAMPTZ | quando |
| `acknowledged_by`, `acknowledged_at` | — | quem marcou como resolvido e quando (vazio = em aberto) |

### 2.10 `alert_deliveries`
**Para que serve:** resultado do envio de cada alerta, por usuário e canal.
**Quem escreve:** `alerts.deliver()`. **Quem lê:** tela Alertas (coluna Envio).

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `alert_id` | BIGINT → `alerts` (CASCADE) | alerta |
| `user_id` | BIGINT → `users` | destinatário |
| `channel` | TEXT | `email` ou `whatsapp` |
| `status` | TEXT | `sent`, `failed`, `skipped` (canal não configurado) |
| `error` | TEXT | mensagem de erro do envio |
| `created_at` | TIMESTAMPTZ | quando |

### 2.11 `audit_log`
**Para que serve:** quem fez o quê, de onde e com qual navegador.
**Quem escreve:** `audit.record()` (chamado pelos routers). **Quem lê:** tela Auditoria.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `user_id` | BIGINT → `users` | autor (NULL em login de usuário inexistente) |
| `username` | TEXT | login digitado/autor (fica mesmo se o usuário for apagado) |
| `action` | TEXT | ex.: `login`, `equipment_updated`, `store_created` |
| `entity`, `entity_id` | TEXT | o que foi afetado |
| `detail` | JSONB | dados da alteração |
| `ip` | TEXT | IP real do cliente |
| `browser_label` | TEXT | navegador/sistema |
| `created_at` | TIMESTAMPTZ | quando |

### 2.12 `settings`
**Para que serve:** configuração editável pelo Administrador, em JSONB: `theme` (cores),
`platform` (nome e autor exibidos no rodapé) e `smtp` (servidor de e-mail dos alertas: `host`,
`port`, `user`, `password`, `from`, `starttls` — vale sobre o `.env`; a senha nunca sai pela API) e
`agent_update` (`{"auto": true|false}`, Configurações → Agentes; **sem a linha = desligado**: só se atualiza
o agente pedido na tela).
**Quem escreve:** `routers/settings_api.py`. **Quem lê:** `GET /api/settings/public`
(usado pelo PHP para montar o tema).

| Coluna | Tipo | O que guarda |
|---|---|---|
| `key` | TEXT (PK) | `theme`, `platform`, `smtp`, `purchases_sheet` ou `agent_update` |
| `value` | JSONB | o valor |
| `updated_by`, `updated_at` | — | quem alterou e quando |

### 2.13 `inventory_items` (almoxarifado)
**Para que serve:** itens do almoxarifado — um registro por tipo de item (ex.: "Mouse USB"), com o
saldo atual. Itens não são apagados: quando acabam/quebram são **inativados** com motivo.
**Quem escreve:** `routers/inventory.py`. **Quem lê:** tela Almoxarifado, alerta de estoque mínimo.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `code` | TEXT | código interno/SKU (opcional; único sem diferenciar maiúsculas) |
| `name` | TEXT | nome do item |
| `item_type` | TEXT | `equipamento` ou `material` |
| `category` | TEXT | categoria livre (periféricos, cabos...) |
| `unit` | TEXT | unidade (`un`, `cx`, `m`, `kg`...) |
| `quantity` | NUMERIC(14,3) | saldo atual (≥ 0) — **só muda por movimentação** |
| `min_quantity` | NUMERIC(14,3) | estoque mínimo; saldo ≤ mínimo gera alerta `stock_low` |
| `store_id` | BIGINT → `stores` | onde está guardado (NULL = almoxarifado central) |
| `location` | TEXT | prateleira/armário |
| `description` | TEXT | observações |
| `status` | TEXT | `ativo` ou `inativo` |
| `inactive_reason` | TEXT | `esgotado`, `quebrado`, `descartado`, `outro` (obrigatório se inativo) |
| `inactive_note`, `inactivated_by`, `inactivated_at` | — | detalhe, quem e quando inativou |
| `created_by`, `created_at`, `updated_at` | — | auditoria básica |

### 2.14 `inventory_movements` (almoxarifado)
**Para que serve:** histórico de toda alteração de saldo. **Quem escreve:** `inventory.move()` e o
cadastro (saldo inicial vira uma `entrada`). **Quem lê:** histórico do item e aba "Últimas movimentações".

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador |
| `item_id` | BIGINT → `inventory_items` (CASCADE) | item |
| `movement_type` | TEXT | `entrada`, `saida` ou `ajuste` |
| `quantity` | NUMERIC(14,3) | entrada/saída: quanto; ajuste: a nova contagem |
| `balance_before`, `balance_after` | NUMERIC(14,3) | saldo antes e depois |
| `store_id` | BIGINT → `stores` | saída: loja de destino |
| `counterpart` | TEXT | saída: quem retirou; entrada: fornecedor |
| `note` | TEXT | observação (ex.: nº do chamado) |
| `user_id` | BIGINT → `users` | quem registrou |
| `created_at` | TIMESTAMPTZ | quando |

A movimentação trava a linha do item (`SELECT ... FOR UPDATE`): duas saídas simultâneas não
deixam o saldo negativo.

### 2.15 `purchase_items` (lista de compras)
**Para que serve:** itens a comprar, no formato da planilha Google de compras. **Quem escreve:**
`routers/purchases.py` (cadastro, status, recebimento) e `sheets.py` (resultado da sincronização).
**Quem lê:** tela Lista de Compras.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador (aparece como "Compra #N" no histórico do almoxarifado) |
| `status` | TEXT | `pendente`, `comprado`, `negado` ou `recebido` (na planilha: Pendente, Comprado, Negado, Instalado / Finalizado; `aprovado` existiu da 007 à 011) |
| `product`, `quantity` | TEXT, NUMERIC(14,3) | produto e quantidade |
| `unit_price`, `freight` | NUMERIC(14,2) | valor unitário e frete do item (R$) |
| `total` | NUMERIC(16,2) gerada | `round(quantity * unit_price + freight, 2)` |
| `justification`, `supplier`, `link` | TEXT | justificativa, fornecedor, link do produto |
| `inventory_item_id`, `movement_id` | BIGINT → `inventory_items` / `inventory_movements` | recebimento: item e entrada gerados |
| `received_quantity`, `received_at`, `received_by` | | quanto chegou, quando e quem recebeu |
| `sheet_row` | INT | linha na planilha (conferida antes de usar) |
| `sheet_product`, `sheet_link` | TEXT | produto/link como foram gravados na planilha: localizam a linha depois de edições |
| `sheet_sync` | TEXT | `ok`, `erro`, `pendente` (na fila de envio, `sheets.enqueue`) ou `desligado` (planilha não configurada) |
| `sheet_error`, `sheet_synced_at` | TEXT, TIMESTAMPTZ | motivo da última falha; última sincronização |
| `created_by`, `created_at`, `updated_at` | | auditoria básica |

O recebimento trava o item da compra e o do almoxarifado (`FOR UPDATE`) na mesma transação: não há
recebimento duplo. A configuração da planilha (URL do App da Web, aba e token) fica em
`settings.key = 'purchases_sheet'`; o token só sai da API no código do script (Administrador).

### 2.16 `router_ranges` (faixas de IP do roteador/UTM)
**Para que serve:** faixas de IP atendidas por um roteador além da faixa da loja; no mapa cada uma vira
um ramo abaixo do roteador. **Quem escreve:** `equipment_service.save_ranges()` (cadastro/edição do
roteador; a lista enviada substitui a anterior; trocar o tipo do equipamento para outro que não seja
roteador apaga as faixas). **Quem lê:** `routers/views.py` (mapa), `equipment_service.SELECT`
(`ip_outside_store`), `agent_ingest.store_for_range()` (loja de um equipamento novo) e o relatório.

| Coluna | Tipo | O que guarda |
|---|---|---|
| `id` | BIGSERIAL (PK) | identificador (no mapa: nó `range-<id>`) |
| `router_id` | BIGINT → `equipment` (CASCADE) | roteador/UTM dono da faixa |
| `cidr` | CIDR | a faixa, ex.: `192.168.30.0/24` (máscara de /8 a /30) |
| `label` | TEXT | descrição: câmeras, Wi-Fi... |
| `created_at` | TIMESTAMPTZ | quando foi cadastrada |

Única por `(router_id, cidr)`. Quem fica no ramo: equipamento pendurado no roteador (pai à mão ou,
sem pai, a raiz da loja) com IP na faixa; vale a faixa **mais específica** (maior máscara). Faixa contida
em outra do mesmo roteador é sub-ramo dela. Busca de exemplo:
`SELECT e.hostname FROM equipment e JOIN router_ranges rr ON e.ip_address <<= rr.cidr WHERE rr.id = 5;`

Na `audit_log`, `equipment_updated` grava (desde a 1.6) `detail = {"hostname", "changes": {campo: [antes, depois]},
"ip_ranges": {"added", "removed"}}` e `equipment_deleted` grava `reason` (motivo informado na exclusão).

### 2.17 `store_plans` e `plan_pins` (Visão em loja)
**Para que serve:** plantas de cada loja e onde cada equipamento está nelas. **Quem escreve:**
`routers/plans.py` (Administrador e Diretor). **Quem lê:** tela Visualização → Visão em loja.

`store_plans`: `id`, `store_id` → `stores` (CASCADE), `name` (ex.: "Loja", "ADM"), `mime`
(`image/png`, `image/jpeg`, `image/webp`, conferido pela assinatura do arquivo), `image` BYTEA
(até 15 MB), `size`, `source` (caminho de origem quando importada das plantas do DVRweb),
`created_by`, `created_at`, `updated_at`.

`plan_pins`: `plan_id` → `store_plans` (CASCADE), `equipment_id` → `equipment` (CASCADE),
`x_pct`, `y_pct` (0 a 100: posição em % da imagem), `updated_at`; único por `(plan_id, equipment_id)`.
O equipamento precisa ser da mesma loja da planta (checado na API).

`users.alerts_seen_at` (009): quando o usuário abriu o sino ou a tela de Alertas pela última vez; a
bolinha do sino conta os `alerts.created_at` posteriores. Novos usuários começam com `now()`.

---

## 3. Índices e restrições

| Nome | Tabela | Por quê |
|---|---|---|
| `ux_equipment_store_ip` (único, parcial) | `equipment(store_id, ip_address)` | O mesmo IP privado (ex.: `192.168.0.10`) pode existir em lojas diferentes, **nunca duas vezes na mesma loja**. Só vale quando loja e IP estão preenchidos. Violação → erro `duplicate_ip`. |
| `ux_equipment_tag` (único, parcial) | `equipment(asset_tag)` | Etiqueta de patrimônio não se repete (ignora vazio). Violação → `duplicate_tag`. |
| `equipment.agent_id` UNIQUE | `equipment` | Um agente = um equipamento. |
| `ix_equipment_store`, `ix_equipment_sector`, `ix_equipment_kind` | `equipment` | Filtros das telas e agrupamentos. |
| `ix_equipment_parent` | `equipment(parent_id)` | Montagem do mapa e verificação de ciclos na hierarquia. |
| `ix_equipment_status_change` (parcial, `002`) | `equipment(status, last_status_change)` só adotados | Varredura do monitor que promove `offline` → `inactive`. |
| `equipment_status_check` (`002`) | `equipment.status` | Aceita `online`, `offline`, `inactive`, `unknown`. |
| `ix_events_equipment` | `equipment_events(equipment_id, created_at DESC)` | Histórico e contagem de falhas recorrentes. |
| `ix_alerts_dedupe` | `alerts(dedupe_key, created_at DESC)` | Checagem de cooldown (não repetir o mesmo alerta). |
| `ix_audit_created` | `audit_log(created_at DESC)` | Tela de auditoria (mais recentes primeiro). |
| `ix_sessions_user` | `sessions(user_id)` | Derrubar todas as sessões de um usuário. |
| `ux_inventory_code` (único, parcial) | `inventory_items(lower(code))` | Código do item não se repete (ignora vazio). Violação → `duplicate_code`. |
| `ix_inventory_status` | `inventory_items(status, name)` | Lista de ativos/inativos ordenada por nome. |
| `ix_inventory_movements_item`, `ix_inventory_movements_created` | `inventory_movements` | Histórico do item e últimas movimentações. |
| CHECKs de `quantity >= 0` e "inativo tem motivo" | `inventory_items` | Saldo nunca negativo; inativação sempre explicada. |
| CHECKs de `role`, `kind`, `ip_type`, `adoption_status`, `severity`, `channel`, `status` | várias | Garantem que só valores conhecidos entram no banco. |

---

## 4. Relacionamentos

```
users ─┬─< sessions                      (CASCADE: apagar usuário apaga sessões)
       ├─< audit_log.user_id             (SET NULL)
       └─< alert_deliveries.user_id      (SET NULL)

stores ──< equipment ──┬── servers / desktops / notebooks / mobile_devices   (1:1, CASCADE)
sectors ─< equipment   ├─< equipment_events                                  (CASCADE)
                       └─< equipment (parent_id: pai no mapa, SET NULL)

equipment ─┐
stores ────┴─< alerts ──< alert_deliveries                                   (CASCADE)

stores ─< inventory_items ──< inventory_movements >── stores (destino da saída)
users ──< inventory_movements.user_id (SET NULL)

settings (isolada, chave/valor)
schema_migrations (isolada, controle das migrações)
```

Hierarquia desenhada no mapa: **loja → roteador/UTM → equipamentos**. O roteador raiz é o
equipamento `kind='router'` da loja sem `parent_id` (empate: menor `id`). Quem tem
`parent_id` preenchido fica pendurado nesse pai.

---

## 5. Como alterar o banco com segurança

1. **Nunca edite uma migração que já rodou** (`001_init.sql`, `002_...`). Ela não roda de novo
   em bancos existentes — sua mudança só valeria em instalações novas e o esquema divergiria.
2. Crie um arquivo novo com o próximo número: `backend/migrations/003_descricao.sql`.
3. Escreva de forma idempotente: `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`,
   `CREATE INDEX IF NOT EXISTS`, `DROP CONSTRAINT IF EXISTS`.
4. Reinicie o backend (`docker compose up -d --build backend`): a migração é aplicada no boot.
   Confira em `docker compose logs backend` (`Aplicando migration 003_...`).
5. Faça backup antes (receita abaixo).

---

## 6. Receitas de manutenção

Todas rodam na pasta do projeto (onde está o `docker-compose.yml`).

```bash
# backup
docker compose exec -T db pg_dump -U parque parque > backup_$(date +%Y%m%d).sql

# restaurar (num banco vazio)
cat backup_20261015.sql | docker compose exec -T db psql -U parque parque

# abrir o psql
docker compose exec db psql -U parque parque
```

```sql
-- migrações aplicadas
SELECT version, applied_at FROM schema_migrations ORDER BY version;

-- promover um usuário a administrador
UPDATE users SET role = 'administrador', updated_at = now() WHERE username = 'fulano';

-- definir manualmente o pai de um equipamento no mapa (prefira a tela: campo "Pai no mapa")
UPDATE equipment SET parent_id = (SELECT id FROM equipment WHERE hostname = 'ROTEADOR-01')
 WHERE hostname = 'PC-01';

-- voltar um equipamento para "raiz da loja" (pendura no roteador/UTM)
UPDATE equipment SET parent_id = NULL WHERE hostname = 'PC-01';

-- forçar reteste de um equipamento inativo (o monitor reavalia no próximo ciclo)
UPDATE equipment SET status = 'unknown', last_status_change = now() WHERE id = 42;

-- listar inativos
SELECT id, hostname, last_seen, last_status_change FROM equipment WHERE status = 'inactive' ORDER BY last_seen;

-- limpar eventos com mais de 90 dias
DELETE FROM equipment_events WHERE created_at < now() - interval '90 days';

-- itens do almoxarifado no estoque mínimo
SELECT name, quantity, min_quantity, unit FROM inventory_items WHERE status = 'ativo' AND quantity <= min_quantity ORDER BY name;

-- derrubar todas as sessões (força novo login geral)
DELETE FROM sessions;
```

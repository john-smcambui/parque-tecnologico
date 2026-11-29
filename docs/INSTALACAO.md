# Instalação do zero — Parque Tecnológico v2

Passo a passo para colocar o sistema no ar num servidor novo e ligar as máquinas das
lojas. Tempo estimado: 30 minutos para o servidor + 2 minutos por máquina.

---

## 1. Pré-requisitos

**Servidor** (Linux, ex.: Ubuntu 22.04/24.04):
- Docker e o plugin Docker Compose (`docker compose version` deve responder)
- 2 GB de RAM, 10 GB de disco livres
- IP fixo na rede das lojas (ex.: `192.168.10.5`)
- Portas livres no host: **58080/tcp** (site), **58123/udp** (agentes), 58800/tcp em
  `127.0.0.1` (depuração). Se alguma estiver ocupada, troque no `.env` (passo 2).

**Máquinas das lojas:** Windows 10/11/Server ou Linux com Python 3.8+ (no Windows o
instalador baixa o Python sozinho se não houver).

---

## 2. Configurar o `.env`

Na pasta do projeto (onde está o `docker-compose.yml`):

```bash
cp .env.example .env
nano .env
```

Preencha **obrigatoriamente**:

| Variável | Como gerar / o que pôr |
|---|---|
| `POSTGRES_PASSWORD` | senha forte para o banco: `openssl rand -hex 16` |
| `SECRET_KEY` | `openssl rand -hex 32` — gere uma vez e não troque (trocar derruba todas as sessões) |
| `AGENT_KEY` | `openssl rand -hex 24` — é a chave que você vai usar ao instalar cada agente |

Revise também:

| Variável | Padrão | Quando mudar |
|---|---|---|
| `WEB_PORT` | `58080` | se a porta estiver ocupada no host |
| `SNTP_PORT` | `58123` | idem (lembre de usar a mesma porta nos agentes) |
| `BACKEND_DEBUG_PORT` | `58800` | idem |
| `INACTIVE_AFTER_DAYS` | `10` | dias offline até um equipamento virar "inativo" |
| `INITIAL_ADMIN_PASSWORD` | vazio | deixe vazio para o sistema gerar uma senha temporária |
| `SMTP_*`, `WHATSAPP_*` | vazio/none | para os alertas por e-mail/WhatsApp (opcional) |
| `APP_NAME`, `APP_AUTHOR` | — | nome e autor no rodapé (também editáveis depois pela tela) |

---

## 3. Subir

```bash
docker compose up -d --build
docker compose ps                 # db, backend e web devem ficar "healthy"
```

## 4. Senha inicial do administrador

```bash
docker compose logs backend | grep -A3 "ADMINISTRADOR INICIAL"
```

Aparece assim (só na primeira subida):

```
USUÁRIO ADMINISTRADOR INICIAL CRIADO
  Usuário: admin
  Senha:   xxxxxxxxxxxx
```

## 5. Primeiro login

Abra `http://IP-DO-SERVIDOR:58080` (ex.: `http://192.168.10.5:58080`), entre com
`admin` e a senha do passo 4, marque "Não sou um robô". O sistema obriga a trocar a
senha e pede login de novo.

A sessão não expira por tempo: só sai ao clicar em **Sair** ou ao fechar o navegador/
a última aba do sistema.

## 6. Cadastrar as lojas

Menu **Configurações → Filiais → Nova filial**: nº da loja (ex.: `001`), nome e o **IP do
roteador/UTM principal** da loja. Esse IP é pingado a cada 30 s; se parar de responder,
a loja aparece como "sem comunicação" e é gerado alerta.

Opcional: cadastre também o roteador/UTM como equipamento (tipo **Roteador / Switch**)
para ele virar a raiz da loja no mapa (loja → roteador → equipamentos).

## 7. Liberar a porta dos agentes no firewall

Os agentes falam com o servidor por **UDP 58123**; se ela estiver bloqueada no caminho, usam
**HTTP na porta 58080/tcp** (a mesma do site), então basta o site abrir na loja para o agente funcionar. Libere no servidor e, se houver, no
firewall/UTM entre as lojas e o servidor:

```bash
sudo ufw allow 58123/udp      # se o servidor usa ufw
sudo ufw allow 58080/tcp      # site
```

## 8. Instalar o agente nas máquinas

Copie a pasta `agent/` para a máquina (pendrive, compartilhamento de rede...).

**Windows — instalador (recomendado):** copie `instaladores/clientes/ParqueAgente-Setup-1.2.3.exe` para a
máquina, dê dois cliques e preencha: **IP do servidor** (já vem `192.168.10.5`, com as portas 58123/udp e
58080/tcp), **chave dos agentes** (`AGENT_KEY`) e **nº da loja**. Depois da instalação aparece a tela
**Teste de comunicação** com o resultado de cada caminho, por exemplo:

```
RESULTADO: OK
Servidor: 192.168.10.5   (este computador: 192.168.20.15)

1) SNTP  porta 58123/udp:  SEM RESPOSTA - tempo esgotado (4 s sem resposta)
2) HTTP  porta 58080/tcp:  OK

Servidor confirmou o cadastro (estado: pending, nome: PDV-01).
A porta UDP 58123 está bloqueada no caminho até o servidor; o agente vai usar
a porta web 58080/tcp (funciona normalmente). Para usar o UDP, libere-o no roteador/UTM.
```

Se nada responder, a tela diz o motivo provável (IP de outra máquina, sem rota, nada respondeu) e o
botão **Testar novamente** repete o teste. Se o SmartScreen avisar, clique em **Mais informações →
Executar assim mesmo** (o instalador não é assinado digitalmente). Para desinstalar:
Configurações → Aplicativos → "Parque Tecnológico - Agente".

Em massa (sem telas): `ParqueAgente-Setup-1.2.3.exe /VERYSILENT /SERVER=IP /KEY=CHAVE /STORE=001` (opcional `/WEBPORT=58080`).

**Windows — por script (alternativa)** — abra o PowerShell **como Administrador** dentro da pasta `agent`:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Server 192.168.10.5 -Key "SUA_AGENT_KEY" -StoreCode 001
```

- `-Server`: IP do servidor, **sem `< >`**. `-Key`: a `AGENT_KEY` do `.env`.
  `-StoreCode`: nº da loja (opcional, adianta a adoção). `-Port` só se mudou o `SNTP_PORT`.
- Rode o **arquivo** com `-File` (colar o conteúdo no console não funciona).
- O resultado aparece no fim:
  - `Teste de comunicacao: OK (codigo 0)` → pronto;
  - `CHAVE RECUSADA (codigo 2)` → a chave não bate com a `AGENT_KEY` do servidor;
  - `SEM RESPOSTA (codigo 1)` → nem UDP 58123 nem HTTP 58080 responderam: IP errado ou servidor inalcançável
    (o relatório acima do código explica o motivo provável).
- Diagnóstico depois: `powershell -ExecutionPolicy Bypass -File .\status_windows.ps1`

**Linux:**

```bash
sudo ./install_linux.sh --server 192.168.10.5 --key SUA_AGENT_KEY --store-code 001
```

## 9. Adotar os equipamentos

Menu **Adoção de Equipamentos**: cada máquina com agente aparece aqui em menos de 1
minuto. Clique em **Adotar** e informe loja, setor, a quem pertence e IP (ou marque DHCP).
Só depois disso ela conta no inventário, no mapa e nos alertas.

Equipamentos sem agente (impressoras, roteadores, PDVs...) são cadastrados direto em
**Equipamentos → Novo**. Use o campo **"Pai no mapa (raiz)"** para pendurá-los no lugar
certo da topologia.

## 10. Usuários e alertas

Desde a 1.7, **Usuários e Níveis** é uma aplicação do gateway, fora do Parque:
`http://servidor/usuarios/` (cartão no hub, só para o Administrador). Sem o gateway, o cadastro
continua disponível pela API (`/api/users`, documentada em `/docs` do backend). Cadastre as
pessoas (senha com no mínimo 4 caracteres), defina o nível e marque "Recebe alertas" para quem
deve receber e-mail/WhatsApp. Teste em **Auditoria → Alertas → Enviar alerta de teste**; o sino
no topo das telas mostra os alertas novos de cada usuário.

## 10.1 Opcionais

- **Lista de Compras ligada à planilha Google:** Configurações → Plataforma e Notificações →
  Planilha de compras (o passo a passo do Apps Script está na própria tela).
- **Downloads:** coloque os instaladores (`ParqueAgente-Setup-X.exe`, `ParqueConector-Setup-X.exe`
  e os `.sha256`) em `../instaladores/clientes` (ou aponte `DOWNLOADS_HOST_DIR`).
- **Visão em loja:** as plantas podem ser enviadas pela tela ou importadas da pasta de plantas do
  DVRweb (`STORE_PLANS_HOST_DIR`, padrão `../../dvrweb/cameras-lojas`).
- **Relatório da auditoria:** ligado por padrão; `AUDIT_REPORT_ENABLED=false` no `.env` o esconde.

## 11. Backup

O único dado que importa é o banco. Agende um backup diário (ex.: `crontab -e`):

```bash
0 2 * * * cd /caminho/do/projeto && docker compose exec -T db pg_dump -U parque parque > /backup/parque_$(date +\%Y\%m\%d).sql
```

Restauração e outras receitas: [DATABASE.md](DATABASE.md#6-receitas-de-manutenção).

## 12. Atualizar para uma versão nova

```bash
docker compose exec -T db pg_dump -U parque parque > backup_antes_da_atualizacao.sql
docker tag v2-web:latest v2-web:pre-<versão>; docker tag v2-backend:latest v2-backend:pre-<versão>   # rollback das imagens
# substitua os arquivos do projeto (mantenha o seu .env); neste servidor:
# git pull --ff-only /srv/inova-tech/parq/v2-staging feature/base-path
docker compose build backend web && docker compose up -d --no-deps backend web
docker compose logs --tail=40 backend     # confira "Aplicando migration ..." sem erro
```

Para voltar: `git reset --hard <commit anterior>`, retague as imagens `pre-<versão>` como `latest`,
`docker compose up -d --no-deps backend web` e, se as migrações novas já tiverem rodado, restaure o
backup do banco (as migrações não têm "desfazer").

Ao lançar uma versão, suba os **dois** arquivos de versão: `VERSION` (telas) e `backend/VERSION` (API).

### 12.1 Registro: 1.9.0 na produção (23/10/2026)

Saiu da 1.8.4 (`8bae5d6`) para a 1.9.0 (`c5a1278`): atualização remota do agente e alarme sonoro.

| Item | Onde / como |
|---|---|
| Backup do banco antes da troca | `parq/backups/parque_pre_v1.9.0_20261023_0900.sql` |
| Imagens anteriores (1.8.4) | `v2-web:pre-1.9.0` e `v2-backend:pre-1.9.0` |
| Migração aplicada | `013_agente_atualizacao.sql` (só acrescenta `equipment.agent_update_requested`) |
| Instalador do agente | `ParqueAgente-Setup-1.5.0.exe` + `.sha256` em `parq/instaladores/clientes` (aparece em Downloads) |
| Atualização automática dos agentes | **desligada** (sem a linha `agent_update` em `settings`) |

**Rollback para a 1.8.4**, em `parq/v2`:

```bash
git reset --hard 8bae5d6
docker tag v2-web:pre-1.9.0 v2-web:latest; docker tag v2-backend:pre-1.9.0 v2-backend:latest
docker compose up -d --no-deps backend web
```

A migração 013 pode ficar: a 1.8.4 ignora a coluna nova. Só restaure o backup do banco se os dados
tiverem sido danificados, porque a restauração apaga o que foi gravado depois das 09:00 de 23/10.
Agentes que já tenham passado para a 1.5.0 continuam funcionando com a 1.8.4 (o recibo só não oferece
mais atualizações).

**Pendências depois da troca (situação em 23/10):**
1. `/api/health` ainda mostra 1.8.4, porque o `backend/VERSION` ficou para trás no commit. A correção está no
   staging (`29b4b83`) e vale na produção depois de reconstruir o backend.
2. Reinstalar o agente 1.5.0 em um PC Windows (`ParqueAgente-Setup-1.5.0.exe /VERYSILENT`), testar o botão
   **Atualizar agente** e conferir o log. Só depois disso ligar a atualização automática em
   Configurações → Agentes.
3. Reinstalar uma vez os agentes até a 1.4.0 (a tela Agentes mostra quais são).

### 12.2 Registro: 1.9.1 e agente 1.6.0 na produção (26/10/2026)

| Item | Onde / como |
|---|---|
| 1.9.1 (correção do Testar agora) | `f90faae`, às 11:18; backup `parq/backups/parque_pre_v1.9.1_20261026_1117.sql`; imagens `v2-*:pre-1.9.1` (= 1.9.0) |
| Agente 1.6.0 | `630c9c0` + merge `d3386fc`, às 16:45, sem rebuild (o backend lê `./agent` montado); instalador 1.6.0 + `.sha256` em `parq/instaladores/clientes` |
| Atualização automática dos agentes | ligada (`agent_update.auto = true`), agentes 1.5.0+ passam sozinhos para a 1.6.0 |

**Rollback:** só o agente: `git reset --hard f90faae` e tire o 1.6.0 de `parq/instaladores/clientes`. A 1.9.1
inteira: `git reset --hard 86be8dc`, retague `v2-*:pre-1.9.1` como `latest` e `docker compose up -d --no-deps backend web`.
O servidor não rebaixa agentes que já estejam na 1.6.0.

### 12.3 Registro: 1.9.2 na produção (27/10/2026)

Saiu da 1.9.1 (`d3386fc`) para a 1.9.2 (`fd25f02`): alertas marcados em lote e resolvidos escondidos. Sem migração.

| Item | Onde / como |
|---|---|
| Backup do banco (14:43) | `parq/backups/parque_pre_v1.9.2_20261027_1443.sql` (restauração testada num Postgres descartável) |
| Imagens anteriores (1.9.1) | `v2-web:pre-1.9.2` e `v2-backend:pre-1.9.2` |
| Rollback pronto | `parq/backups/rollback_1.9.2_20261027_1443/` (`rollback.sh` + `LEIA-ME.txt` + link para o backup) |

```bash
cd /srv/inova-tech/parq/backups/rollback_1.9.2_20261027_1443
./rollback.sh            # volta imagens e código para a 1.9.1; os dados ficam como estão
./rollback.sh --banco    # também restaura o banco de 14:43 (perde o que entrou depois; pede confirmação)
```

A partir desta versão, todo deploy na produção deixa uma pasta `parq/backups/rollback_<versão>_<data>/` assim.

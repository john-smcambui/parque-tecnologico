# Parque Tecnológico v2

Sistema de gestão do parque de TI (servidores, desktops, notebooks, PDVs, impressoras,
roteadores e dispositivos móveis) com mapa topológico, inventário por loja/setor, adoção de
equipamentos, alertas por e-mail/WhatsApp, autenticação com níveis de acesso e
agentes de telemetria para Windows e Linux.

- **Backend:** Python 3.12 / FastAPI, PostgreSQL 16
- **Frontend:** PHP + JavaScript puro (sem framework de build), tema customizável
- **Agentes:** Python multiplataforma (só biblioteca padrão), falam com o servidor via SNTP na porta **UDP 58123**
  (se o UDP estiver bloqueado na rede, usam automaticamente HTTP na porta web **58080/tcp**)
- **Orquestração:** Docker Compose (banco + backend + frontend)

Versão atual: **1.9.3** (ver [Histórico de versões](#histórico-de-versões)).

## Documentação

| Documento | Para quê |
|---|---|
| [docs/INSTALACAO.md](docs/INSTALACAO.md) | Passo a passo de instalação do zero (servidor, agentes, firewall, backup) |
| [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md) | Arquitetura, "onde mexer para...", protocolo dos agentes — leia se vai manter o código |
| [docs/DATABASE.md](docs/DATABASE.md) | Todas as tabelas, índices, relacionamentos e receitas SQL de manutenção |
| [docs/ERROR_CATALOG.md](docs/ERROR_CATALOG.md) | Códigos de erro da API e problemas reais já vividos, com solução |

---

## Subir o sistema

Requer Docker e Docker Compose. Passo a passo completo em [docs/INSTALACAO.md](docs/INSTALACAO.md).

```bash
cp .env.example .env      # preencha POSTGRES_PASSWORD, SECRET_KEY (openssl rand -hex 32) e AGENT_KEY (openssl rand -hex 24)
docker compose up -d --build
docker compose logs -f backend     # na 1ª subida mostra a senha temporária do admin
```

Acesse `http://IP-DO-SERVIDOR:58080/login.php`. No primeiro login o sistema obriga a troca
da senha temporária.

> **Atrás do gateway Nginx (produção atual):** o acesso dos usuários é por `http://IP-DO-SERVIDOR/`
> (login central da Inova Tech) e o Parque fica em `/parq/` (`BASE_PATH=/parq` no `.env`). A porta
> 58080 continua aberta para os agentes. Detalhes de segurança dessa publicação (IP real do
> cliente, destino depois do login, nível repassado ao DVRweb) em
> [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md), seção 4.

### Portas (fora do padrão de propósito)

Outra aplicação neste servidor já usa 80/123/8000, então o projeto usa portas próprias,
todas ajustáveis no `.env`:

| Porta | Variável | Serviço | Uso |
|---|---|---|---|
| **58080/tcp** | `WEB_PORT` | web (Apache+PHP) | interface para os usuários: `http://IP:58080` |
| **58123/udp** | `SNTP_PORT` | backend (gateway SNTP) | comunicação dos agentes — libere no firewall |
| **127.0.0.1:58800/tcp** | `BACKEND_DEBUG_PORT` | backend (API) | só depuração local (`/docs`, `/api/health`), não fica exposta na rede |
| — | — | PostgreSQL | **não** é publicado no host |

---

## Como o sistema se comporta

### Sessão (login)
- **No computador não há expiração por tempo**: a sessão não cai por inatividade nem por duração.
- Ela termina quando o usuário clica em **Sair**, quando **a última aba** do sistema é
  fechada (ou o navegador inteiro), quando o cookie é usado em **outro navegador**, ou quando
  o usuário é desativado / troca a senha.
- Trocar de aba, minimizar ou deixar a página parada **não** derruba a sessão.
- **Celular/tablet:** trocar de aplicativo ou bloquear a tela parece, para o navegador, "fechar a
  página"; por isso lá a sessão **não** termina ao fechar, e sim depois de **12 horas sem uso**
  (`MOBILE_IDLE_H`) ou em **Sair**. Antes da 1.7 isso pedia a senha de novo ao sair e ao voltar.
- Na caixa **"Não sou um robô"** o Tab não para mais: do campo Senha o Tab vai direto para Entrar
  (a caixa é marcada com o mouse ou o dedo).

### Status dos equipamentos

| Status | Cor | Significado |
|---|---|---|
| **online** | verde | respondeu ao ping ou o agente reportou recentemente |
| **offline** | vermelho | parou de responder (confirmado após `OFFLINE_CONFIRM_CHECKS` falhas seguidas) — gera alerta |
| **inativo** | cinza | ficou **offline por mais de 10 dias** seguidos (`INACTIVE_AFTER_DAYS`) — gera um alerta único e para de alertar queda |
| **desconhecido** | cinza claro | ainda não foi testado (ex.: sem IP e sem agente) |

Um equipamento inativo que voltar a responder vira **online** e gera alerta de recuperação.

**Sinal (ping):** na lista de Equipamentos e no Painel a latência aparece em **barras**, como Wi-Fi/celular,
e se atualiza sozinha a cada medição (o valor em ms fica na dica do mouse):
4 barras verdes < 50 ms · 3 verdes < 100 ms · 2 amarelas < 200 ms · 1 vermelha = 200 ms ou mais · sem barras com ✕ = sem resposta.

### Coleta de hardware, troca de IP e conflitos de dados
- **Coleta de hardware:** o agente consulta CPU, memória, disco e sistema ao iniciar e de novo a cada
  **N horas, definido na instalação** (padrão 24, de 1 a 168). O servidor compara com o cadastro: o que não bater é
  **atualizado** e a mudança fica no histórico do equipamento (`hardware_changed`, com antes → depois); a partir da
  2ª coleta, mudança de hardware também gera alerta (ex.: memória retirada). Diferença só de formatação
  ("8GB" x "8 GB") não conta. No **Editar equipamento** aparecem a hora da última coleta, o período e o botão
  **Coletar agora** (o agente refaz a coleta no próximo reporte, em até ~2 min).
- **Troca de IP (faixas por loja):** cada loja tem a própria faixa (`192.168.20.x` = loja 004, pelo IP do
  roteador/UTM); só o final muda entre as máquinas. Na lista, o IP mostra a faixa discreta e o **final em destaque**.
  Quando o agente informa outro IP, o anterior fica guardado e o sistema diferencia:
  - **mesma faixa** (só o final mudou, ex.: `.50 → .73`): evento `ip_changed` e o sinal ↻ ao lado do IP por 7 dias;
  - **faixa de outra loja**: evento `ip_range_changed` dizendo de qual loja é a nova faixa, sinal ⇄ amarelo e
    **alerta** ("confira se o equipamento mudou de loja").
  - Sinal ⚠ ao lado do IP = IP fora da faixa da loja do cadastro.
  - Agente novo instalado sem nº da loja já chega na Adoção com a loja **sugerida pela faixa** do IP.
- **Conflito de dados:** quando um agente informa o **mesmo nome ou IP** (na mesma loja) de **outro** equipamento
  cadastrado e as informações não batem (nome, IP, MAC, hardware ou outro agente), abre-se um conflito:
  - **aviso repetido de atenção**: faixa amarela em todas as telas, ⚠ na linha do equipamento e alerta por
    e-mail/WhatsApp repetido a cada `CONFLICT_ALERT_REPEAT_MIN` minutos (padrão 60) enquanto estiver em aberto;
  - em **Equipamentos → Divergência** os dois lados aparecem lado a lado com as diferenças, e as saídas são:
    **É a mesma máquina: unificar** (o agente passa para o cadastro existente, que mantém loja/setor/dono, e o
    equipamento descoberto pelo agente é apagado), **São máquinas diferentes: ignorar** (volta se as diferenças
    mudarem) ou **Editar** um dos cadastros — corrigido o dado, o conflito some sozinho no próximo reporte.
  - Nome igual com MAC diferente **não** é mais vinculado automaticamente: vira conflito para você decidir.

### Almoxarifado
- Estoque de **equipamentos e materiais** (menu **Almoxarifado**): cada item tem saldo, unidade,
  estoque mínimo, categoria e onde está guardado (almoxarifado central ou uma loja).
- O saldo só muda por **movimentação**: *entrada* (compra/devolução), *saída* (com loja de destino
  e quem retirou) ou *ajuste* (contagem física). Tudo fica no histórico de cada item.
- Item que **acabou, quebrou ou foi descartado** é **inativado** com o motivo (não é apagado);
  pode ser reativado depois.
- Saldo no mínimo ou zerado gera alerta (`stock_low`) para quem recebe alertas.
- Administrador e Diretor cadastram e movimentam; os demais níveis consultam.

### Lista de Compras
- Menu **Lista de Compras**, no formato da planilha de compras: **Status · Produto · Qtd · Valor unit. ·
  Frete · Valor total do item · Justificativa · Fornecedor · Link**. O total é calculado
  (qtd × valor unit. + frete).
- Status: *Pendente*, *Comprado*, *Negado* e *Recebido* (na planilha: **Instalado / Finalizado**).
  A troca entre Pendente, Comprado e Negado é livre na própria lista (ex.: Negado → Pendente) e
  vai para a planilha; Recebido só pelo botão **Receber**.
- **Vários de uma vez:** marque os itens (ou **Marcar todos**, na caixa do cabeçalho), escolha o status
  na barra que aparece e clique em **Aplicar aos marcados**; a planilha é atualizada em seguida. Itens
  recebidos não podem ser marcados.
- **Receber** lança o item no **almoxarifado** como *entrada* (fornecedor e "Compra #N" no histórico),
  somando a um item existente ou cadastrando um novo (só nome, tipo, unidade e onde fica; o resto se
  completa depois no Almoxarifado), e muda a planilha para *Instalado / Finalizado*.
- **Sincronização com a planilha Google:** cada item adicionado vira uma linha na planilha (abaixo da
  última com produto, com a formatação/fórmula da linha de cima); edições e mudanças de status atualizam
  a mesma linha. A ligação é por um **Apps Script** colado na própria planilha (sem projeto no Google
  Cloud): **Plataforma e Notificações → Planilha de compras** mostra o código (com o token), os passos e
  o botão **Testar conexão**. As colunas são achadas pelo cabeçalho; a linha de cada item é localizada
  pelo produto + link, então inserir/apagar linhas na planilha não confunde.
- A planilha é atualizada **em segundo plano**: a tela fecha na hora e a coluna Planilha mostra
  "enviando" até o Google responder (a fila sobrevive a um reinício do servidor). Se falhar (sem internet,
  token trocado...), o item continua salvo no Parque e aparece com **erro**; use **Reenviar** (ou **Reenviar todos**).
- Administrador e Diretor mantêm a lista e dão o recebimento; os demais níveis consultam.
- **Liga/desliga por instalação:** `COMPRAS_ENABLED=0` no `.env` esconde a Lista de Compras (menu, página,
  bloco da planilha nas Configurações) e tira a API `/api/purchases` do ar. Os dados continuam no banco.

### Notificações
- **E-mail:** configure em **Plataforma e Notificações → Notificações por e-mail** (botão
  "Preencher para Gmail") e use **Enviar e-mail de teste**. No Gmail é obrigatório usar uma
  **senha de app** (Conta Google → Segurança → Verificação em duas etapas → Senhas de app).
  Recebem os usuários marcados com "Recebe alertas" que tenham e-mail.
- **WhatsApp:** desativado nesta versão (não há provedor contratado).

### Usuários e senhas
- **Usuários e Níveis** saiu do Parque e virou uma aplicação própria do gateway, como a documentação:
  `http://servidor/usuarios/` (cartão no hub, visível só para o Administrador). É o mesmo cadastro do
  login central, que vale para o Parque, o DVRweb e a Documentação; o endereço antigo
  `/parq/usuarios.php` redireciona para lá.
- **Senha:** no mínimo **4 caracteres**, qualquer combinação (sem exigir letras, números ou
  maiúsculas). Só a senha padrão `troque@agora` é recusada como senha definitiva.
- Ao criar um usuário, o Administrador **define a senha provisória** (mínimo 4 caracteres) ou deixa em
  branco para usar a padrão **`troque@agora`** (`DEFAULT_TEMP_PASSWORD`).
- **Redefinir senha** (ícone de chave) volta a senha para `troque@agora`.
- Nos dois casos o usuário é obrigado a trocar a senha no primeiro login, e a nova senha não
  pode ser a padrão.

### Equipamentos: exportar e importar planilha
- **Exportar ▾** baixa o que está filtrado na tela em **Excel (.xlsx)** ou **CSV**.
- **Importar** (Administrador e Diretor) aceita **.xlsx** ou **.csv** com as **mesmas colunas da exportação**
  (há um **modelo** com aba de instruções e a lista de lojas). Linha **sem ID** cadastra; linha **com o ID** de um
  equipamento existente **atualiza só as células preenchidas** — dá para exportar, editar no Excel e importar de volta.
- Antes de gravar aparece a **pré-visualização** (nada é salvo ainda): o que será criado/atualizado e os erros de cada
  linha (loja inexistente, tipo desconhecido, IP repetido...). Linhas com erro são ignoradas na importação.

### Conexão remota (botão Conectar e botão direito do mapa)
- Na lista de Equipamentos, o botão **Conectar** (ícone de tomada, ao lado do ping) abre o menu de programas; no
  **Mapa**, o **botão direito** num equipamento mostra o mesmo menu, mais *Testar ping*, *Editar equipamento* e
  *Recolher/Expandir*.
- Programas: **RDP** (baixa um arquivo `.rdp`, o Windows abre), **AnyDesk** (abre o AnyDesk instalado já conectando
  no AnyDesk ID cadastrado ou no IP, pelo **Conector do Parque**, abaixo; o ID também é copiado), **UltraVNC** (abre o
  UltraVNC instalado já conectado em IP::porta, também pelo Conector), **SSH** (`ssh://` + copia o comando),
  **Página web** HTTP/HTTPS e **Copiar IP**.
  O programa precisa estar instalado no computador de quem clica (o navegador só "chama" o programa).
- **Conector do Parque (UltraVNC e AnyDesk):** o navegador só consegue "chamar" programas por endereços registrados no
  Windows; o UltraVNC não registra nenhum e o link `anydesk:` do AnyDesk nem sempre abre/preenche o ID. Instale **uma vez
  por computador** o `ParqueConector-Setup.exe` (botão em *Minhas preferências → Conexão remota*, ou
  `instaladores/clientes/`). Não precisa de Administrador; ele registra os endereços `ultravnc://` e `parque-anydesk:` e,
  a cada clique, encontra o programa instalado (qualquer versão, 32/64 bits) — o AnyDesk também **portátil**: o que
  estiver aberto, ou `AnyDesk*.exe` em Downloads, Área de Trabalho, Documentos, OneDrive e na raiz dos discos (até 2–3
  níveis de subpasta); se não achar, pergunta onde está o `AnyDesk.exe` e guarda a resposta — e abre `vncviewer.exe IP::porta` ou `AnyDesk.exe ID`. No primeiro clique o navegador pergunta se pode
  abrir o "ParqueConector": marque *Sempre permitir*. Log em `%LOCALAPPDATA%\ParqueTecnologico\Conector\conector.log`.
  Quem quiser o link `anydesk:` do próprio AnyDesk escolhe em *Minhas preferências → Como abrir o AnyDesk*. Recompilar: `./agent/windows-connector/build.sh`
  (e depois `docker compose up -d --build web`).
- Cada usuário escolhe em **Minhas preferências → Conexão remota** quais programas aparecem, o **tipo do AnyDesk** (padrão, personalizado com prefixo ou MSI personalizado — cada um usa um formato
  de link diferente) e o usuário padrão do SSH.
  Toda conexão aberta fica registrada na **Auditoria**.

### Minhas preferências (cores por usuário)
- As cores da tela são **de cada usuário**: **Minhas preferências → Aparência** (paletas prontas *Escuro* e *Claro*
  ou cores livres, com pré-visualização). Valem em qualquer computador em que a pessoa entrar; **Usar tema padrão**
  remove a personalização. A tela de login usa sempre o tema padrão.

### Menu lateral
- Clique no **ícone do topo do menu** para recolhê-lo (fica só com os ícones) ou expandi-lo;
  a escolha fica salva no navegador. No celular, o mesmo clique fecha o menu.
- **Equipamentos** tem sub-menu: **Levantamento** (a lista de equipamentos, com filtros, exportação e
  importação), **Divergência** (antiga "Conflitos de dados") e **Adoção** (antiga "Adoção de Equipamentos").
- **Visualização:** **Mapa Topológico** e **Visão em loja** (planta da loja, ver abaixo).
- **Auditoria** tem sub-menu: **Log** (a trilha de sempre: quem fez o quê, de onde e com qual
  navegador; Administrador e Diretor), **Relatório** (idem) e **Alertas** (todos).
- **Configurações:** **Minhas preferências**, **Plataforma e Notificações** (Administrador) e **Downloads**.
- Um grupo do menu sem nenhum item permitido para o usuário não aparece.

### Alertas (Auditoria → Alertas)
- A lista mostra só os alertas **em aberto**. A caixa **Mostrar resolvidos**, acima do quadro, traz os
  resolvidos de volta, sempre abaixo dos em aberto e com "Resolvido por …".
- Para resolver vários de uma vez: marque as caixas da primeira coluna (a do cabeçalho marca **todos** os em
  aberto da lista) e use **Marcar como resolvidos** na barra que aparece. Cada linha também tem o botão
  **Marcar como resolvido**. Ao resolver, o alerta some da lista.
- Resolver fica com Supervisor, Diretor e Administrador; cada alerta resolvido entra na Auditoria
  ("Alerta resolvido", com `bulk` quando feito em lote). A coluna **Envio** mostra o resultado do
  e-mail/WhatsApp de cada alerta.

### Sino de notificações
- No canto superior direito de todas as telas: a **bolinha vermelha** mostra quantos alertas chegaram
  desde a última vez que **você** viu (cada usuário tem a sua contagem). Clicar no sino mostra os
  mais recentes (os novos em destaque) e zera a contagem; abrir **Auditoria → Alertas** também zera.
  Atualiza sozinho, em tempo real, e o sino balança quando chega um alerta novo.

### Visão em loja
- Em **Visualização → Visão em loja**, escolha a loja e a planta (abas: ex. *Loja*, *ADM*). Cada
  equipamento aparece **no lugar onde está**, com o ícone do tipo e a cor do status ao vivo (verde
  online, vermelho piscando offline, cinza inativo). Clique num equipamento para conectar, testar o
  ping ou editar. Zoom pelos botões (ou Ctrl + roda do mouse), **tela cheia** e **Nomes** liga/desliga
  os rótulos. Inspirada na aba "Câmeras Em Loja" do DVRweb.
- **Montar planta** (Administrador e Diretor): **Enviar planta** (PNG, JPG ou WebP, até 15 MB) ou
  **Importar do DVRweb** (as plantas das pastas *Mapas* de cada loja, as mesmas do DVRweb);
  arraste os equipamentos da lista lateral para a planta (no celular: toque no equipamento e depois
  no lugar), arraste para mover e use o botão direito (ou toque longo) para tirar da planta.
  A posição é guardada em % da imagem, então vale em qualquer tamanho de tela.

### Downloads
- Em **Configurações → Downloads**, qualquer usuário baixa a versão mais nova do **Agente (Windows)**,
  do **Conector do Parque** e do **Agente (Linux, .zip)**, com o SHA-256 para conferir; as versões
  anteriores ficam logo abaixo. Os instaladores vêm de `parq/instaladores/clientes` no servidor
  (montada só leitura; `DOWNLOADS_HOST_DIR`) e não levam a chave dos agentes. O link "Baixar o
  Conector" de Minhas preferências também passou a funcionar (apontava para um arquivo inexistente).

### Relatório da auditoria
- Em **Auditoria → Relatório**, escolha um **mês** ou as **datas de início e fim** (ou os atalhos
  *Este mês*, *Mês passado*, *Últimos 30 dias*, *Este ano*; até 366 dias) e clique em
  **Gerar relatório**. Tudo é comparado com o **período anterior de mesmo tamanho**.
- Conteúdo: **resumo e pontos de atenção** (frases curtas com o que mudou e o que pede ação),
  **indicadores** com a variação (▲/▼), **equipamentos modificados** (clique na linha: campo,
  valor anterior → novo, quem mudou ou se foi o agente, e quando), **divergências de informação**
  (conflitos de dados, IP fora das faixas da loja, cadastros incompletos), **gastos** (compras
  recebidas, por fornecedor, pedidos por status, negados, em aberto e consumo do almoxarifado por
  loja), **inativações e motivos** (equipamentos inativados por ficar sem responder, excluídos com
  o motivo informado, itens do almoxarifado inativados), **quedas** e **atividade por usuário**.
- Pode ser desligado por ambiente: `AUDIT_REPORT_ENABLED=false` no `.env` esconde o sub-menu, a página volta
  para o Log e a API responde 404 (na produção ficou desligado na 1.7.2).
- **Imprimir / PDF** gera a versão em papel (os detalhes vão abertos). O período fica no endereço
  da página, então dá para recarregar ou mandar o link.
- Desde a 1.6, a alteração de equipamento grava na auditoria o valor **anterior e o novo**, e a
  exclusão pede o **motivo**. Registros antigos mostram só o valor novo.

### Tipos de equipamento (categorias)
- O campo **Tipo** do cadastro é agrupado como no levantamento (25 tipos):
  - **Computadores:** PDV, Desktop, Laptop, Servidor
  - **Móveis:** Coletor, Tablet, Celular
  - **Telefonia:** VoIP, Ramal, FXS
  - **Rede:** Roteador, Switch, UniFi
  - **CFTV e telas:** DVR, Câmera IP, TV, Roku Stick
  - **Balanças:** Prix 3 Fit/Plus, Prix 4 Uno, Prix 5 Plus, checkout 8217, plataforma 2099, etiquetadora IT400M
  - **Impressão e outros:** Impressora, Periférico/Outro
- Cada tipo tem seu ícone no mapa (pacote *zabbix-retro-icons*), em 5 estados: ok, alerta, fora, desligado e
  manutenção. O estado vem do monitoramento por ping, igual para todos os tipos: basta cadastrar o IP.
- Câmera, DVR, VoIP, FXS, ramal, switch, UniFi, TV, Roku e balanças guardam **modelo e série** (DVR também os canais;
  VoIP, FXS e ramal, o ramal). Coletor, tablet e celular guardam IMEI e linha.
- Planilhas de importação aceitam os nomes antigos ("Móvel (coletor/tablet)", "Roteador / Switch"...) e variações
  como "balança", "prix 4", "it400m".

### Telas restritas por login
- `RESTRITO_USUARIOS` no `.env` (logins separados por vírgula) limita **Visão em loja**, **Equipamentos → Programas**,
  **Auditoria → Log** e **Configurações → Plataforma e Notificações** a esses usuários: para os demais os itens somem do
  menu e a página aberta pelo endereço volta ao painel. Vazio = todos veem (padrão). A API dessas telas continua com as
  regras de nível de sempre; a restrição é de tela.

### Mapa topológico
- **Equipamentos mestres no campo Pai no mapa:** quem já tem dependentes ganha um grupo com o nome do tipo (ex.: *Switch*),
  como Roteadores/UTM e Servidores; os demais ficam em *Outros equipamentos*.
- Hierarquia: **loja → roteador/UTM → equipamentos**. Ao cadastrar um equipamento do tipo
  *Roteador / Switch* numa loja, todos os demais equipamentos daquela loja passam a
  ramificar dele (não da caixa da loja).
- Para pendurar um equipamento em outro (ex.: PDV num servidor, ou num segundo roteador),
  edite o equipamento e escolha o campo **"Pai no mapa (raiz)"**: ele lista Roteadores/UTM,
  Servidores e Outros equipamentos da mesma loja. Em branco = pendura no roteador/UTM da loja.
- Não é preciso mexer no banco: tudo é feito pela tela.
- **Faixas de IP do roteador:** um Roteador/UTM pode atender várias faixas (ex.: `192.168.20.0/24`
  da loja e `10.10.5.0/24` das câmeras). Edite o roteador → **Faixas de IP deste roteador/UTM** →
  *Adicionar faixa* (aceita `192.168.30`, `192.168.30.x` ou `192.168.30.0/24`, com descrição).
  No mapa, cada faixa vira um **ramo abaixo do roteador** e os equipamentos com IP dentro dela
  ficam **em coluna, um abaixo do outro, por ordem de IP**. Uma faixa contida em outra do mesmo
  roteador (ex.: `10.10.5.0/24` dentro de `10.10.0.0/16`) vira **sub-ramo** abaixo da maior.
  Equipamento com pai definido à mão num servidor continua no servidor; quem tem dependentes abre
  o próprio ramo ao lado da coluna. A caixa da faixa mostra quantos equipamentos tem e quantos
  estão offline; clique recolhe/expande e duplo clique abre as faixas do roteador. IP dentro de
  uma faixa extra da loja não conta como "fora da faixa da loja", e o agente usa essas faixas
  para descobrir a loja de um equipamento novo.
- **Auto arrumação:** botões **Árvore vertical**, **Árvore horizontal** e **Grade por loja**
  reorganizam o mapa. Em todos, o roteador/UTM de cada loja fica **logo abaixo (ou ao lado) da
  sua loja**, centralizado, com os equipamentos embaixo dele; mais de 6 equipamentos sob o mesmo
  pai são arrumados em linhas. Os nós podem ser arrastados à mão: a posição se mantém nas
  atualizações automáticas de status e só é refeita ao clicar num botão, trocar o filtro de loja
  ou quando entra/sai um equipamento. O modo escolhido fica salvo no navegador.
- **Intranet:** na visão "Todas as lojas", os roteadores/UTM principais das lojas aparecem ligados
  entre si (malha). Linha **verde** = os dois lados respondendo; **vermelha tracejada** = um dos
  lados sem comunicação; cinza = ainda não testado. Loja sem roteador cadastrado como equipamento
  usa o IP do roteador da própria loja. Pode ser escondida pela caixa "Intranet entre roteadores".

---

## Instalar os agentes nas máquinas

O agente (`agent/parque_agent.py`) roda em segundo plano, inicia com o sistema e fala com o
servidor pela **porta UDP 58123**; se ela não tiver resposta (roteador/UTM que bloqueia UDP fora do
padrão), manda o mesmo pacote assinado por **HTTP na porta web 58080/tcp** e segue por ela. O equipamento aparece em **Equipamentos → Adoção** assim
que o agente sincroniza pela primeira vez (menos de 1 minuto) — defina loja, setor e a quem
pertence para ele passar a contar no inventário e no mapa.

**Windows — instalador gráfico (recomendado):** copie `instaladores/clientes/ParqueAgente-Setup-1.5.0.exe`
para a máquina e dê dois cliques. O assistente pede o **IP do servidor** (já vem `192.168.10.5`; as portas
**58123/udp** e **58080/tcp** também), a chave dos agentes, o nº da loja e **de quantas em quantas horas coletar o
hardware** (padrão 24); instala com Python embutido (não
precisa ter Python), registra a tarefa agendada e mostra a tela **Teste de comunicação**: o resultado de cada
caminho (UDP e HTTP) e o motivo provável de qualquer falha, com o botão **Testar novamente**.
- Os instaladores das máquinas ficam em `/srv/parq/instaladores/clientes/` (com o `.sha256` de cada um) e os
  pacotes `.zip` de cada versão do sistema em `/srv/parq/instaladores/zips/`.
- Desinstalar: **Configurações → Aplicativos → "Parque Tecnológico - Agente"**.
- Reinstalar com o mesmo `.exe` reaproveita o servidor/loja já configurados (chave em branco = mantém a atual).
- Implantação em massa, sem telas:
  `ParqueAgente-Setup-1.5.0.exe /VERYSILENT /SERVER=192.168.10.5 /KEY=SUA_AGENT_KEY /STORE=001 /INVENTORY=24`
- O `.exe` não é assinado digitalmente: o Windows SmartScreen pode avisar "O Windows protegeu o
  computador" → **Mais informações → Executar assim mesmo**.
- Programa em `C:\Program Files\ParqueTecnologico`; configuração e logs em
  `C:\ProgramData\ParqueTecnologico` (acessível só a Administradores e SYSTEM).
- Para gerar o `.exe` de novo (após mudar o agente): `./agent/windows-installer/build.sh` no servidor (usa Docker);
  ele já copia o resultado para a pasta de instaladores. A versão vem de `#define AppVersion` no `ParqueAgente.iss`.

**Atualização remota do agente (1.5.0+):** o servidor oferece a versão de `agent/parque_agent.py` do repositório.
Em **Configurações → Plataforma e Notificações → Agentes** liga-se a atualização automática (todo agente
desatualizado se atualiza no próximo reporte) ou pede-se **Atualizar todos agora**; no cadastro do equipamento há
o botão **Atualizar agente**. O agente baixa o arquivo por HTTP (`POST /api/agent/update`, porta 58080, pedido e
resposta assinados com a AGENT_KEY), confere o SHA-256 que veio no recibo, testa a versão nova (`--version`),
guarda a atual em `parque_agent.py.bak` e reinicia (Linux: no mesmo processo; Windows: roda a tarefa agendada de
novo). Qualquer falha mantém a versão atual e tenta de novo em 15 min. Para publicar uma versão nova: mude
`AGENT_VERSION` no `parque_agent.py` (e o `AppVersion` do `.iss`, para o instalador).
- **Agentes até a 1.4.0 não sabem se atualizar** (o recurso não existia neles): rode o instalador novo **uma vez**
  em cada máquina — no Windows `ParqueAgente-Setup-1.5.0.exe /VERYSILENT` (mantém servidor, chave e loja);
  no Linux `sudo ./install_linux.sh` sem parâmetros (só troca o arquivo). A tela Agentes lista quais faltam.

**Windows — por script (alternativa)** (PowerShell **como Administrador**, na pasta `agent`):
```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Server 192.168.10.5 -Key "SUA_AGENT_KEY" -StoreCode 001 -InventoryHours 24
```
- Instala como **Tarefa Agendada** `ParqueTecnologicoAgente` (roda como SYSTEM, inicia com o
  Windows, sem janela, se reinicia sozinha). Não usa mais serviço compilado.
- Se não houver Python na máquina, baixa o Python *embeddable* automaticamente.
- No fim faz um teste de comunicação e informa o resultado: `0` = OK, `2` = chave errada,
  `1` = sem resposta (IP/porta/firewall).
- Diagnóstico a qualquer momento: `powershell -ExecutionPolicy Bypass -File .\status_windows.ps1`
- Remover: `powershell -ExecutionPolicy Bypass -File .\uninstall_windows.ps1`
- Logs: `%ProgramData%\ParqueTecnologico\logs\agent.log`
- Escreva o IP puro (sem `< >`) e rode o **arquivo** com `-File` (colar no console não funciona).

**Linux** (Ubuntu/Debian/CentOS):
```bash
sudo ./agent/install_linux.sh --server 192.168.10.5 --key SUA_AGENT_KEY --store-code 001 --inventory-hours 24
```
Instala como serviço systemd `parque-agent` (`Restart=always`) e faz o mesmo teste no fim.
Logs: `journalctl -u parque-agent -f`. Remover: `sudo ./agent/uninstall_linux.sh`.

---

## Migrar dados de uma instalação antiga (v1)

```bash
docker compose exec backend python3 -m app.tools_import_legacy \
    --devices /caminho/para/parque_devices.json \
    --levantamento /caminho/para/levantamento_ativos.json \
    --dry-run          # tire essa linha depois de conferir o resumo
```

Ele cria as lojas e setores automaticamente (códigos provisórios `IMP-001`, `IMP-002`...,
renomeáveis em **Configurações → Filiais**) e marca os equipamentos como adotados. Rodar de novo não
duplica. Etiquetas de patrimônio repetidas são puladas e listadas no resumo.

---

## Desenvolvimento local (sem Docker)

```bash
createdb parque_dev
cd backend
pip install -r requirements.txt
export DATABASE_URL=postgresql://usuario:senha@localhost/parque_dev
export SECRET_KEY=dev-secret AGENT_KEY=dev-agent-key
uvicorn app.main:app --reload --port 8000

# frontend: Apache local com mod_php e proxy reverso para localhost:8000 em /api e /ws
# (veja web/apache-vhost.conf), com SetEnv BACKEND_INTERNAL_URL http://127.0.0.1:8000
```

Documentação interativa da API (Swagger): `http://127.0.0.1:58800/docs` no servidor
(ou `/redoc`). Todo endpoint tem descrição em português de quem pode chamá-lo.

---

## Estrutura do repositório

```
backend/     API FastAPI, migrations SQL, monitor, gateway SNTP, importador legado
agent/       Agente de telemetria (Windows/Linux) + instaladores, diagnóstico e desinstaladores
web/         Frontend PHP + JS/CSS
docs/        INSTALACAO, DEVELOPER_GUIDE, DATABASE, ERROR_CATALOG
docker-compose.yml, .env.example, VERSION
```

---

## Histórico de versões

### 1.9.7
- **Telas restritas por login** (`RESTRITO_USUARIOS`): Visão em loja, Programas, Log e Plataforma e Notificações.

### 1.9.6
- **Pai no mapa:** equipamento que já tem dependentes aparece num grupo próprio, pelo tipo.

### 1.9.5
- **Categoria Balanças:** Prix 3 Fit/Plus, Prix 4 Uno, Prix 5 Plus, checkout 8217, plataforma 2099 e etiquetadora IT400M,
  com ícones de mapa nos 5 estados (migração 017).

### 1.9.4
- **Categorias do levantamento:** o Tipo passa a ter grupos; "Móvel" virou Coletor, Tablet e Celular (migração 016 converte
  os cadastros) e entram Ramal, Switch, UniFi, TV e Roku Stick, com modelo e série (`device_details`).
- **Ícones do mapa** das categorias novas. Os ícones das categorias que já existiam não mudaram.
- **Lista de Compras desligável** (`COMPRAS_ENABLED`).

### 1.9.3

- **Programas instalados** (agente 1.7.0): Equipamentos → Programas mostra o que existe no parque, em quantas máquinas e
  em quais versões; `programas.php?equipment=ID` lista os de uma máquina. A coleta acompanha a de hardware e o "Coletar agora".
  O que entra ou sai entre coletas fica no histórico do equipamento. Agentes até a 1.4.0 precisam ser reinstalados uma vez.

### 1.9.2
- **Alertas:** caixa de seleção em cada alerta em aberto, **marcar todos** no cabeçalho e botão **Marcar como
  resolvidos** (`POST /api/alerts/ack/bulk`). Os resolvidos ficam escondidos até marcar **Mostrar resolvidos**
  (que substitui "Mostrar só os em aberto") e aparecem abaixo dos em aberto. "Visto" passa a se chamar
  "Resolvido" (mesma coluna `acknowledged_at`, sem migração).
- Na produção desde 27/10/2026. Rollback pronto: [docs/INSTALACAO.md §12.3](docs/INSTALACAO.md#123-registro-192-na-produção-27102026).

### 1.9.1
- **Testar agora** (ping manual) não derruba mais a máquina com agente ativo: se o agente reportou dentro de
  3 intervalos, a falha do ping (comum no Windows, que bloqueia ICMP) não muda o status. Mudanças feitas pelo
  teste geram evento ("teste manual") e o aviso explica o resultado.
- **Agente 1.6.0:** informa o IP novo na hora quando a máquina muda de rede/loja (confere a cada 5 s, ver
  [docs/DEVELOPER_GUIDE.md §5.4](docs/DEVELOPER_GUIDE.md#54-troca-de-ip-informada-na-hora-agente-160)).
  Instalador `ParqueAgente-Setup-1.6.0.exe` em Downloads.
- Na produção desde 26/10/2026 ([docs/INSTALACAO.md §12.2](docs/INSTALACAO.md#122-registro-191-e-agente-160-na-produção-26102026)).

### 1.9.0
- **Atualização remota do agente** (agente 1.5.0): Configurações → Agentes (automática para todos, "Atualizar todos
  agora", lista por versão/situação) e botão **Atualizar agente** no equipamento. Arquivo assinado + SHA-256, teste
  antes de trocar, backup `.bak`, reinício automático; histórico "Agente 1.4.0 -> 1.5.0" no equipamento.
  Agentes até a 1.4.0 precisam ser reinstalados uma vez (instalador mantém a configuração).
- **Alarme sonoro**: quando um **servidor** ou **roteador/UTM** adotado fica offline, ou o roteador/UTM de uma loja
  para de responder, toda tela aberta mostra uma faixa vermelha e toca uma sirene (repete a cada 2 min até
  **Silenciar**; volta a tocar se cair de novo). Volume, repetição e liga/desliga em Minhas preferências → Alarme sonoro.
- Na produção desde 23/10/2026, com a atualização automática dos agentes desligada até o teste num PC Windows.
  Backup, rollback e pendências: [docs/INSTALACAO.md §12.1](docs/INSTALACAO.md#121-registro-190-na-produção-23102026).

### 1.8.4
- Mapa: volta o desenho de dentro das árvores da 1.8.2 (ramos lado a lado; faixas e servidores com os
  equipamentos em coluna; linhas curvas). A cascata para baixo e as ligações em "cotovelo" da 1.8.3 saíram.
- Mantido: no topo, no máximo **5 árvores** (lojas ou setores) por linha; as demais descem para novas linhas.

### 1.8.3
- Mapa: no topo ficam no máximo **5 árvores** (lojas ou setores) por linha; as demais descem para novas
  linhas, alinhadas em colunas.
- Mapa: cada árvore cresce **só para baixo** (cascata): cada filho na linha de baixo, recuado para a direita.
  Abrir/recolher um nó estica ou encolhe a árvore na vertical, sem empurrar as vizinhas para os lados.
- Mapa: ligações em "cotovelo" (descem pela esquerda e entram no equipamento pela lateral), sem cortar os
  irmãos; tracejadas quando o equipamento está offline.

### 1.8.2
- Mapa: a **faixa de IP** do roteador passa a ter o mesmo formato do roteador/UTM (losango com o texto
  embaixo: faixa, descrição e "x/y online") numa cor própria, **rosa**, que não é usada em outro lugar.
  Parte dos equipamentos offline = anel âmbar; nenhum responde = losango vermelho. As linhas da faixa
  também ficam rosa.

### 1.8.1
- Mapa: novo visual do **balão da faixa de IP** (etiqueta arredondada com fundo no tom do status,
  CIDR em destaque, descrição e "✓ online / ✕ offline" na cor do status).

### 1.8.0
- Monitor: quando o ping rápido falha, tenta de novo com 3 pacotes e até 5 s antes de contar a falha
  (celulares e notebooks em economia de energia, como os da faixa DHCP/Wi-Fi, demoram a responder).
- Mapa: a caixa da **faixa de IP** do roteador mostra o status (borda verde = todos online, âmbar = parte
  offline, vermelha = nenhum responde) e a contagem "x online · y offline".
- Mapa: os equipamentos pendurados num **servidor** (e em qualquer equipamento que não seja roteador)
  ficam em coluna, por ordem de IP, igual à faixa do roteador.
- Mapa: **Por loja / Por setor**. Por setor, cada setor vira uma árvore própria pela sigla (FIN, COM...),
  com uma caixa por loja e os equipamentos em coluna; filtro por setor.
- Setores ganham **sigla** (migração `012_setores_sigla.sql`). Menu **Configurações** passa a ter
  **Filiais** (antes "Lojas / Filiais") e **Setores** (nova página: nome, sigla, totais, "ver árvore").

### 1.7.2
- Lista de Compras: **marcar todos** / vários itens e definir o status de todos os marcados de uma vez.
- Almoxarifado: sai a coluna **Código** da lista (o campo continua no cadastro do item e na busca).

### 1.7.1
- Lista de Compras sem o status **Aprovado**: os itens que estavam Aprovados voltam a **Pendente**
  (a planilha é atualizada sozinha). Migração `011_compras_sem_aprovado.sql`.
- Os grupos do menu começam fechados ao recarregar a página, ao entrar de novo e ao sair do Parque
  (Sair, hub, DVRweb, Usuários, botão Voltar); abertos só enquanto se navega pelo menu.

### 1.7.0
- **Usuários e Níveis** virou aplicação própria do gateway (`/usuarios/`), fora do menu do Parque.
- Menus novos: **Visualização** (Mapa Topológico, **Visão em loja**), **Configurações** (Minhas
  preferências, Plataforma e Notificações, **Downloads**); **Alertas** dentro de Auditoria.
- **Sino de notificações** no topo, com a contagem de alertas novos por usuário. Migração `009_alertas_lidos.sql`.
- **Visão em loja:** planta da loja com os equipamentos posicionados e o status ao vivo; plantas
  enviadas ou importadas do DVRweb. Migração `010_visao_loja.sql`.
- **Downloads** dos instaladores do agente e do Conector.
- **Celular:** a sessão não cai mais ao trocar de app, ao sair para o hub nem ao voltar (expira
  após 12 h sem uso). O aviso de fechamento atrasado de uma página também não derruba mais a
  sessão de quem já abriu a página seguinte.
- **Senha:** mínimo de 4 caracteres, sem outras exigências. O Tab não para mais no "Não sou um robô".

### 1.6.0
- **Faixas de IP por roteador/UTM:** várias faixas por roteador; no mapa cada faixa é um ramo
  abaixo do roteador, com os equipamentos dela em coluna por ordem de IP, e sub-faixas como
  sub-ramos. Migração `008_router_ranges.sql`.
- **Auditoria com sub-menu:** *Log* (trilha atual) e *Relatório* do período (mês ou datas): alterações,
  divergências, gastos, inativações e motivos, quedas e atividade por usuário, comparados ao
  período anterior, com impressão/PDF.
- Alteração de equipamento passa a registrar *antes → depois*; exclusão pede o motivo.
- **Equipamentos com sub-menu:** *Levantamento* (lista), *Divergência* (antes "Conflitos de dados") e
  *Adoção* (antes "Adoção de Equipamentos").

### 1.5.0
- **Lista de Compras** (menu novo): itens no formato da planilha de compras, sincronizados com a
  planilha Google por Apps Script (configuração em Plataforma e Notificações → Planilha de compras).
  O recebimento lança o item no almoxarifado e marca a planilha como "Instalado / Finalizado".
  Status Pendente, Aprovado, Comprado, Negado e Recebido; planilha atualizada em segundo plano.
  Migrações `006_compras.sql` e `007_compras_status.sql`.

### 1.4.0
- **Coleta periódica de hardware** pelo agente (agente 1.4.0), com o período escolhido na instalação (campo novo no
  instalador do Windows, `/INVENTORY=`, `-InventoryHours`, `--inventory-hours`). O servidor atualiza o cadastro quando a
  coleta não bate, registra antes → depois e alerta mudanças a partir da 2ª coleta. Botão **Coletar agora**.
- **Conflitos de dados:** agente com o mesmo nome/IP de outro cadastro e dados diferentes gera aviso repetido (faixa nas
  telas, ⚠ na lista, alerta a cada `CONFLICT_ALERT_REPEAT_MIN`) até ser resolvido na nova tela **Conflitos de dados**
  (unificar, ignorar ou corrigir). Nome igual com MAC diferente deixou de ser vinculado automaticamente.
- **Troca de IP por faixa da loja:** guarda o IP anterior e diferencia troca dentro da faixa (só o final) de troca para a
  faixa de outra loja (alerta, apontando a loja). IP com o final em destaque; ⚠ quando fora da faixa da loja. Loja
  sugerida pela faixa para agentes novos.
- **Sinal do ping em barras** (como Wi-Fi/celular) na lista de Equipamentos e no Painel; o toast do ping diz a qualidade.
- Banco: migration `005_inventory_conflicts.sql` (colunas de coleta e de IP anterior em `equipment`, tabela
  `equipment_conflicts`). Backup antes de atualizar.
- Agentes 1.2.3 continuam funcionando (sem período de coleta: só coletam ao reiniciar); para a coleta periódica,
  reinstale com o `ParqueAgente-Setup-1.5.0.exe` por cima.

### 1.3.5
- **AnyDesk portátil:** além do instalado, o Conector encontra o AnyDesk portátil — o que já estiver aberto, ou
  `AnyDesk*.exe` (inclusive "AnyDesk (1).exe") em Downloads, Área de Trabalho, Documentos, OneDrive e na raiz dos discos
  (ex.: `C:\Ferramentas\AnyDesk.exe`), com subpastas. Se não encontrar, abre uma janela para indicar o `AnyDesk.exe`, e
  o caminho fica guardado para os próximos cliques.

### 1.3.4
- **Correção: o AnyDesk abria o desinstalador do Conector.** O desinstalador do próprio Conector se chama
  "Parque Tecnológico - Conector (UltraVNC e AnyDesk)" no Windows, e a 1.3.3 o aceitava como o AnyDesk (o mesmo podia
  acontecer com o UltraVNC). Agora o programa só é aceito pelo nome do arquivo (`AnyDesk*.exe` / `vncviewer.exe`) e pelo
  fabricante; desinstaladores e o próprio Conector são ignorados, e o instalador apaga a busca guardada pela 1.3.3.

### 1.3.3
- **AnyDesk continuava sem abrir** pelo link `anydesk:` no Chrome do Windows (a ordem abrir/copiar da 1.3.2 não era a
  causa). Agora o AnyDesk também abre pelo Conector, que executa `AnyDesk.exe ID` e já conecta no ID. O Conector
  UltraVNC virou **Conector do Parque** (`ParqueConector-Setup.exe`, instala por cima do 1.3.2). Novo padrão em
  *Minhas preferências → Como abrir o AnyDesk*: "Pelo Conector do Parque"; os links `anydesk:` continuam como opção.

### 1.3.2
- **VNC agora abre direto no UltraVNC** (sem arquivo `.vnc`): novo **Conector UltraVNC** para Windows
  (`agent/windows-connector/`, programa C# + instalador Inno Setup) que registra `ultravnc://`, localiza o UltraVNC
  instalado em qualquer versão e abre já conectado. Download em *Minhas preferências → Conexão remota*.
- **Correção: AnyDesk deixou de abrir na 1.3.1.** O ID era copiado *antes* de abrir o programa, e a cópia pelo método
  antigo do navegador consumia a permissão do clique — o Chrome então bloqueava a abertura em silêncio. Agora abre
  primeiro e copia depois (o mesmo foi corrigido no SSH).

### 1.3.1
- **VNC não abria no Windows:** o link `vnc://` só funciona se o visualizador registrar esse endereço, e o TightVNC e o
  UltraVNC não registram. Agora o sistema baixa um **arquivo `.vnc`** no formato do visualizador escolhido em
  *Minhas preferências* (TightVNC/UltraVNC ou RealVNC); o link `vnc://` continua como opção.
- **AnyDesk abria sem o ID preenchido:** o ID passa a ser copiado ao abrir (Ctrl+V cola no campo) e há a opção do
  **tipo de cliente AnyDesk** (padrão `anydesk:ID`, personalizado `anydesk-PREFIXO:ID` ou MSI
  `anydesk:AnyDesk-PREFIXO_msi:ID`, conforme a documentação oficial).

### 1.3.0
- **Equipamentos — exportar em .xlsx e .csv** (menu *Exportar ▾*, respeita os filtros) e **importar planilha**
  (.xlsx/.csv) com pré-visualização, modelo com instruções e atualização pelo ID (exporta → edita → importa).
- **Conexão remota:** botão *Conectar* ao lado do ping (RDP, AnyDesk, VNC, SSH, página web, copiar IP) e
  **menu do botão direito no mapa** (conectar, ping, editar, recolher/expandir). Conexões ficam na Auditoria.
- **Cores por usuário** em *Minhas preferências* (nova página, para todos os níveis); saem as paletas *Verde
  supermercado* e *Vermelho e branco* e a seção global *Cores do tema*. A tela de administração passa a se chamar
  **Plataforma e Notificações**.
- Migração `004_user_preferences.sql` (`users.preferences`). Nova dependência do backend: `openpyxl`.
- Correção: miniaturas das paletas prontas apareciam sem as cores.

### 1.2.3
- **Correção do "PermissionError: Permission denied: C:\\ProgramData\\ParqueTecnologico\\config.json"** no
  teste do instalador: o ajuste de permissões (`icacls ... /inheritance:r ... /T`) era aplicado também em cada
  arquivo e deixava o `config.json` recém-gravado **sem nenhuma permissão** (nem o Administrador lia; a tarefa
  do agente também não). Agora a trava (só SYSTEM e Administradores) é feita só na pasta e os arquivos herdam
  dela; o instalador confere se o arquivo pode ser lido e grava as permissões no `install.log`.
- Se o `config.json` não puder ser lido, o teste mostra o motivo (permissão ou arquivo em uso), se o processo é
  Administrador e as permissões atuais; arquivo travado por antivírus é relido algumas vezes.
- Se o registro da tarefa falhar, a tela final mostra o fim do `install.log`.

### 1.2.2
- **Correção do "O teste terminou (código 1) sem gerar relatório"** no instalador: o agente caía antes do teste
  ao pegar o nome do Windows por `platform.release()`, que no Python 3.12 consulta o **WMI** (trava/derruba o
  processo quando o WMI da máquina está com defeito). Agora usa `sys.getwindowsversion()`, sem WMI.
  O mesmo erro também derrubava o agente instalado como tarefa (por isso nenhum equipamento chegava à Adoção).
- O teste nunca mais fica sem explicação: qualquer erro do agente vai para o relatório (com o detalhe técnico),
  falhas do processo ficam em `C:\ProgramData\ParqueTecnologico\logs\teste_falha.log` e o instalador mostra
  também a saída do Python quando não houver relatório. Configuração inválida/sem chave gera relatório próprio.
- Saída do PowerShell com acentos não derruba mais a coleta de inventário.

### 1.2.1
- **Teste de comunicação do instalador com resposta:** o agente tenta o UDP 58123 e, sem resposta, o
  **HTTP na porta web 58080** (rota `/api/agent/report`, que já existia no servidor). A nova tela
  *Teste de comunicação* mostra o resultado de cada caminho e o motivo provável (IP errado, máquina
  que não é o servidor, sem rota, UDP bloqueado no roteador/UTM, chave ou relógio), com **Testar novamente**.
- **Agente com caminho alternativo:** se o UDP não passa, o agente usa HTTP sozinho e continua assim;
  nova opção `web_port` no `config.json` (padrão 58080) e `--web-port`/`--result-file` na linha de comando.
- Instalador já vem com o IP do servidor `192.168.10.5` e o campo **Porta web**; `/WEBPORT=` na instalação silenciosa.
- Instaladores reunidos em `/srv/parq/instaladores/` (o `build.sh` copia para lá).
- **Mapa:** clique num servidor/roteador/equipamento com outros pendurados **recolhe/expande** a subárvore
  (mostra quantos estão ocultos e quantos offline); botões *Recolher todos* / *Expandir todos*.
- **Mapa:** rótulos com contraste mais suave (cor do texto puxada para o tom secundário do tema e contorno
  na cor do fundo, sem halo).

### 1.2.0
- **Mapa nítido em qualquer zoom:** rótulos, nós e linhas mantêm tamanho legível na tela; ao afastar,
  somem primeiro os nomes dos equipamentos e depois dos roteadores (ficam as lojas); texto com contorno,
  cores do tema e canvas refeito ao mudar o zoom do navegador ou de monitor.
- **Aparência e Plataforma redesenhada:** menu de seções (Plataforma, Notificações, Cores do tema),
  paletas prontas em miniatura e pré-visualização ao vivo das cores antes de aplicar.
- **Auditoria paginada no servidor** (25/50/100/200 por página) com filtros por usuário, ação,
  período e busca livre; só a página atual é carregada.
- **Mapa:** botões de auto arrumação (árvore vertical, horizontal, grade por loja) e roteador/UTM
  sempre posicionado sob a loja a que pertence; arrastar à mão não é desfeito a cada atualização.
- **Instalador gráfico do agente para Windows** (`ParqueAgente-Setup-1.2.0.exe`, Inno Setup): pede o IP
  do servidor com a porta 58123 já preenchida, embute o Python, testa a comunicação e traz desinstalador.
  Corrige o "acesso negado ao config.json" ao reinstalar por cima de uma instalação anterior.
- **Almoxarifado:** itens (equipamentos e materiais) com saldo, mínimo e local; entradas, saídas e
  ajustes com histórico; inativação com motivo (esgotado, quebrado, descartado); alerta de estoque
  mínimo; exportação CSV. Migração `003_almoxarifado.sql`.
- **E-mail configurável pela tela** (com preset Gmail, porta 465/SSL e e-mail de teste); a causa de
  "notificação não funcionou" era a falta de servidor SMTP e de provedor de WhatsApp configurados.
  A coluna Envio dos alertas mostra o motivo ao passar o mouse.
- **Senhas:** o Administrador define a senha ao criar o usuário; a redefinição usa `troque@agora`.
- **Menu lateral recolhível** pelo ícone do topo.
- **Mapa:** intranet entre os roteadores/UTM principais das lojas.

### 1.1.0
- **Portas fora do padrão:** web `58080`, SNTP dos agentes `58123/udp`, API de depuração
  `127.0.0.1:58800`; todas configuráveis no `.env` (`WEB_PORT`, `SNTP_PORT`, `BACKEND_DEBUG_PORT`).
- **Mapa:** o roteador/UTM da loja passa a ser a raiz da topologia (loja → roteador → equipamentos).
- **Seletor "Pai no mapa (raiz)"** lista roteadores, servidores e demais equipamentos da loja:
  a hierarquia é definida pela tela, sem mexer no banco.
- **Janelas (modais) auto-ajustáveis:** cabeçalho e botão Salvar sempre visíveis; só o corpo rola.
- **Fim da sessão por tempo:** só sai ao clicar em Sair ou fechar a última aba/o navegador.
- **Status inativo:** 10+ dias offline vira *inativo* (cinza), com alerta único e KPI no Painel.
- **Rodapé** com nome da plataforma, versão e autor no fim de todas as páginas.
- **Agente Windows por Tarefa Agendada** (o serviço compilado com `csc.exe` não instalava),
  inventário via CIM (o `wmic` não existe mais no Windows 11), novo `status_windows.ps1`.
- **Documentação do banco** (`docs/DATABASE.md`) e guia de instalação (`docs/INSTALACAO.md`).
- Correção: filtros de Tipo e Status da tela Equipamentos não eram aplicados.
- Correção: "Exportar CSV" ignorava os filtros da tela (agora exporta o que está filtrado).
- Correção: ícone do WhatsApp aparecia vazio na coluna Envio da tela Alertas.

### 1.0.0
- Primeira versão da v2: FastAPI + PostgreSQL + frontend PHP, adoção de equipamentos, mapa,
  alertas por e-mail/WhatsApp, níveis de acesso, auditoria e agentes SNTP.

## Segurança

Encontrou uma falha? Não abra issue pública: escreva para o autor pelo perfil do GitHub.
Nunca publique `.env`, a pasta de segredos nem dumps do banco.

## Licença

[GNU AGPL-3.0](LICENSE). Você pode usar, estudar, modificar e redistribuir; quem oferecer uma
versão modificada como serviço na rede precisa publicar o código dessa versão sob a mesma
licença.

Autor: John Lucky (Inova Tech). Projeto criado para a operação de uma rede de supermercados;
nomes de empresa, lojas, DVRs e endereços nesta versão pública são exemplos.

# Catálogo de erros da API

Toda resposta de erro da API segue o formato:

```json
{"detail": {"code": "algum_codigo", "message": "Texto em português para mostrar ao usuário"}}
```

O frontend (`assets/js/common.js`, função `PT.api`) já lê `detail.message` e
mostra num toast — normalmente você só precisa se importar com `code` quando
for tratar um caso especial na tela (como já é feito em `login.php` para
`rate_limited`, mostrando o tempo de espera do cabeçalho `Retry-After`).

| Código | Status HTTP | Quando acontece |
|---|---|---|
| `not_authenticated` | 401 | Sem cookie de sessão, ou sessão inválida sem motivo mais específico |
| `session_expired` | 401 | Computador: a última aba/o navegador foi fechado. Celular/tablet: `MOBILE_IDLE_H` horas sem uso (1.7) |
| `browser_mismatch` | 401 | A sessão foi aberta em outro navegador/dispositivo |
| `user_disabled` | 401 | O usuário foi desativado por um Administrador |
| `invalid_credentials` | 401 | Usuário ou senha incorretos |
| `account_locked` | 423 | Muitas tentativas de login erradas seguidas — aguarde `LOGIN_LOCK_MINUTES` |
| `captcha_required` \| `captcha_failed` | 400 | A caixa "não sou um robô" não foi validada ou expirou |
| `password_change_required` | 403 | Usuário precisa trocar a senha provisória antes de continuar |
| `forbidden` | 403 | Nível de acesso insuficiente para a ação |
| `rate_limited` | 429 | Limite de requisições excedido (veja o cabeçalho `Retry-After`) |
| `not_found` | 404 | Registro não existe (equipamento, loja, setor, usuário, alerta...) |
| `weak_password` | 422 | Senha com menos de 4 caracteres, ou a nova senha igual à padrão `troque@agora` (`security.password_problems`; desde a 1.7 não há outras exigências). Vale também para a senha provisória definida pelo Administrador |
| `wrong_password` | 400 | Na troca de senha: a senha atual está errada (`same_password` deixou de existir na 1.7) |
| `username_taken` | 409 | Nome de usuário já existe |
| `invalid_role` \| `invalid_username` \| `invalid_email` \| `invalid_whatsapp` | 422 | Validação de cadastro de usuário |
| `last_admin` | 409 | Tentativa de desativar/rebaixar o único Administrador ativo |
| `invalid_kind` \| `invalid_ip` \| `invalid_mac` \| `invalid_ip_type` \| `invalid_port` \| `missing_field` \| `too_long` | 422 | Validação de campos de equipamento |
| `invalid_store` \| `invalid_sector` \| `invalid_parent` | 422 | Referência inválida (loja desativada, setor inexistente, ciclo na hierarquia, servidor pai de outra loja) |
| `adoption_incomplete` | 422 | Faltou loja, setor, dono ou IP ao tentar adotar/salvar um equipamento adotado |
| `duplicate_ip` | 409 | Já existe outro equipamento com este IP **na mesma loja** (o mesmo IP pode repetir entre lojas diferentes) |
| `duplicate_tag` | 409 | Etiqueta/nº de série já usado por outro equipamento |
| `store_exists` \| `sector_exists` | 409 | Nº de loja ou nome de setor já cadastrado |
| `store_in_use` \| `sector_in_use` | 409 | Não é possível excluir: há equipamentos vinculados (desative a loja em vez de excluir) |
| `no_ip` | 422 | Tentou pingar um equipamento sem IP cadastrado (DHCP) |
| `no_agent` | 422 | "Coletar agora" ou "Atualizar agente" num equipamento sem agente instalado |
| `up_to_date` | 409 | "Atualizar agente": o agente já está na versão oferecida pelo servidor (1.9.0) |
| `manual_update` | 422 | "Atualizar agente": o agente é anterior à 1.5.0 e não sabe se atualizar — reinstale uma vez com `ParqueAgente-Setup-1.5.0.exe` (mantém a configuração) ou `sudo ./install_linux.sh` no Linux |
| `not_found` (atualização do agente) | 404 | `POST /api/agent/update`: o `agent/parque_agent.py` não está na pasta montada em `AGENT_FILES_DIR` |
| `already_resolved` | 409 | Conflito de dados já resolvido (por outra pessoa ou porque os dados passaram a bater) |
| `cannot_merge` | 409 | Não dá para unificar o conflito: o equipamento do agente já foi adotado ou o outro cadastro tem agente próprio — corrija ou exclua o cadastro errado |
| `invalid_color` | 422 | Cor do tema fora do formato `#RRGGBB` |
| `agent_auth_failed` | 401 | Assinatura HMAC do agente inválida (chave `AGENT_KEY` divergente) — só no endpoint HTTP alternativo `/api/agent/report`; o gateway SNTP trata isso silenciosamente (não expõe erro ao agente) |
| `too_large` | 413 | Corpo da requisição do agente HTTP maior que 4 KB |
| `internal_error` | 500 | Erro não tratado — **olhe os logs do backend**, o detalhe fica só lá (nunca é exposto na resposta) |
| `invalid_quantity` \| `invalid_item_type` \| `invalid_movement` \| `invalid_reason` | 422 | Almoxarifado: quantidade negativa/zero, tipo, movimentação ou motivo de inativação inválidos |
| `insufficient_stock` | 409 | Almoxarifado: a saída pede mais do que o saldo do item |
| `item_inactive` | 422 / 409 | Almoxarifado: item inativo não movimenta estoque (reative-o) / já está inativo |
| `duplicate_code` | 409 | Almoxarifado: já existe item com este código (sem diferenciar maiúsculas) |
| `invalid_range` \| `duplicate_range` \| `too_many_ranges` | 422 | Faixas de IP do roteador: faixa inválida ou máscara fora de /8–/30, repetida no mesmo cadastro, mais de 50 |
| `invalid_status` | 422 | Lista de Compras: status diferente de pendente, comprado ou negado (Recebido só pelo botão Receber; Aprovado saiu na 1.7.1) |
| `purchase_received` | 409 | Lista de Compras: item já recebido não muda mais (nem edição nem status) |
| `purchase_closed` | 409 | Lista de Compras: receber um item negado (mude para Pendente ou Comprado) ou já recebido |
| `invalid_value` \| `invalid_link` \| `invalid_item` | 422 | Lista de Compras: valor negativo/inválido, link sem http(s), item do almoxarifado inexistente no recebimento |
| `sheet_disabled` \| `invalid_url` | 409 / 422 | Planilha de compras não configurada / URL que não é a do App da Web do Apps Script |
| `invalid_period` | 422 | Relatório da auditoria: data final antes da inicial ou período maior que 366 dias |
| `disabled` | 404 | Relatório da auditoria desligado neste ambiente (`AUDIT_REPORT_ENABLED=false`, como na produção) |
| `invalid_image` | 422 | Visão em loja: o arquivo enviado não é PNG, JPG nem WebP (conferido pelo conteúdo, não pela extensão) |
| `too_large` (planta) | 413 | Visão em loja: imagem da planta maior que 15 MB |
| `other_store` | 422 | Visão em loja: o equipamento é de outra loja que não a da planta |
| `stock_low` (tipo de alerta, não é erro HTTP) | — | Item do almoxarifado chegou ao estoque mínimo ou zerou |
| `inactive` (tipo de alerta, não é erro HTTP) | — | Equipamento ficou offline por mais de `INACTIVE_AFTER_DAYS` dias e foi marcado como inativo (cinza) |

---

# Problemas reais já vividos (sintoma → causa → solução)

Coisas que já aconteceram em instalação/uso e como resolver. Antes de abrir o código,
procure o sintoma aqui.

| Sintoma | Causa | Solução |
|---|---|---|
| Backend em *restart loop*, log `PermissionError: [Errno 13] '/logs'` | `ROOT` em `config.py` resolvia para `/` em vez de `/app`, e o usuário `parque` não pode criar `/logs` | `ROOT = Path(__file__).resolve().parents[1]` em `backend/app/config.py` (já corrigido) ou `LOG_DIR=/app/logs` no ambiente |
| Instalador Windows "abre e fecha rápido" e o serviço não aparece | o instalador antigo compilava um serviço com `csc.exe`; caminhos do Windows dentro de string C# não verbatim (`\P`, `\p`) geravam erro **CS1009**, engolido por `\| Out-Null` | v1.1.0: instalador por **Tarefa Agendada**, sem compilação, com pausa no fim para ler o resultado |
| `-Server <192.168.10.4>` dá erro "operador reservado" | `<` é operador reservado do PowerShell; os `< >` da documentação eram só marcador | passe o IP puro: `-Server 192.168.10.4` |
| Script colado no console não funciona | colado, o script perde `$PSScriptRoot`/`$MyInvocation` e não acha o `parque_agent.py` | rode o arquivo: `powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Server IP -Key CHAVE` |
| Hardware (CPU/RAM/disco) em branco no inventário de máquinas Windows 11 | `wmic` foi removido do Windows 11 recente | v1.1.0: o agente usa consultas CIM via PowerShell (`Get-CimInstance`) |
| 403 `password_change_required` ao abrir uma página | a página buscava a API antes da checagem de sessão terminar | buscar dados só no evento `pt:ready` (já implementado em todas as páginas; ver DEVELOPER_GUIDE §6.1) |
| Instalador: "Teste de comunicação: SEM RESPOSTA" (até 1.2.0) | o IP digitado era o de exemplo (`192.168.10.4`, outra máquina) ou o UDP 58123 não passa no roteador/UTM da loja; até a 1.2.0 o agente só usava UDP e o teste não dizia o motivo | 1.2.1: o instalador já vem com `192.168.10.5`, o agente cai para HTTP 58080 e a tela *Teste de comunicação* mostra o motivo; **Testar novamente** repete |
| Instalador 1.2.1: "O teste terminou (código 1) sem gerar relatório" | o Python do agente caía em `platform.release()` (consulta ao WMI do Windows no Python 3.12) antes de chegar ao teste; o mesmo derrubava o agente da tarefa agendada | 1.2.2: nome do Windows via `sys.getwindowsversion()`; erros vão para o relatório e para `logs\\teste_falha.log` |
| Teste do instalador: `PermissionError: [Errno 13] Permission denied: ...\\config.json` (até 1.2.2) | `icacls <pasta> /inheritance:r /grant:r ...(OI)(CI)F /T` atingia cada arquivo: o `config.json` (só com permissões herdadas) ficava sem nenhuma | 1.2.3: trava só a pasta e faz os arquivos herdarem (`icacls <pasta>\\* /reset /T`); o instalador confere a leitura |
| Equipamento não aparece em Adoção | agente não está rodando, ou chave errada, ou porta UDP bloqueada | Windows: `status_windows.ps1`; Linux: `systemctl status parque-agent`. Teste `--once`: código **2** = `AGENT_KEY` diferente da do `.env`; código **1** = sem resposta (IP/porta UDP 58123/firewall) |
| `docker compose up` falha com "port is already allocated" / "address already in use" | outra aplicação do host já usa a porta | ajuste `WEB_PORT`, `SNTP_PORT` ou `BACKEND_DEBUG_PORT` no `.env` e suba de novo (se mudar `SNTP_PORT`, reconfigure os agentes) |
| Celular: ao sair para o hub ou trocar de app, pede a senha de novo (e de novo ao voltar) — até 1.7 | o aviso de "página fechando" (`sendBeacon` no `pagehide`) também dispara ao trocar de app no celular e, ao ir para o hub, chegava atrasado, depois do 1º batimento da página nova; 10 s depois a sessão caía | 1.7: celular não manda o aviso e expira por `MOBILE_IDLE_H`; 2º batimento 4 s após abrir qualquer página cancela aviso atrasado |
| Tela nova sem estilo / botão fora do lugar logo depois de atualizar | o navegador manteve o `styles.css`/`.js` antigo: o endereço leva `?v=<VERSION>` e a versão não foi trocada | suba o `VERSION` sempre que mexer em CSS/JS (DEVELOPER_GUIDE §6) |
| Lista de Compras: coluna Planilha fica em **erro** | URL/token do Apps Script errados, aba renomeada, ou a lista suspensa da coluna STATUS recusa o valor | passe o mouse no "erro" para ver o motivo; confira em Plataforma e Notificações → Planilha de compras (**Testar conexão**) e use **Reenviar** |
| Captura de tela do Chromium em Docker trava ou o navegador some | `/dev/shm` padrão (64 MB) pequeno para imagens grandes (ex.: planta de 2 MB) | `docker run --shm-size=1g ... zenika/alpine-chrome` |
| Agente recusado (código 2) mesmo com a chave certa | relógio da máquina muito errado (janela anti-replay de 120 s) | o agente já reenvia com o horário corrigido pelo servidor; se persistir, confira o log do backend (`horário do agente fora da janela`) |
| Alertas aparecem com envio "não enviado" (skipped) e ninguém recebe e-mail | servidor de e-mail não configurado, ou nenhum usuário com "Recebe alertas" + e-mail | configure em Plataforma e Notificações → Notificações por e-mail, clique em "Enviar e-mail de teste" e marque "Recebe alertas" nos usuários. Passe o mouse no ícone da coluna Envio para ver o motivo |
| E-mail de teste falha com "Usuário/senha do e-mail recusados" (Gmail) | o Gmail não aceita a senha normal da conta por SMTP | gere uma **senha de app** (exige verificação em duas etapas) e cole no campo Senha |
| Agente fica "Desatualizado" em Configurações → Agentes e não troca de versão | atualização automática desligada e nenhum pedido feito, ou a atualização falhou (o agente tenta de novo a cada 15 min) | clique em **Atualizar agente** no equipamento. Se não mudar, procure `Atualização para X falhou` no log do agente: SHA-256/assinatura (chave `AGENT_KEY` diferente), porta 58080 bloqueada na loja ou a versão nova não passou no teste `--version` |
| Agente aparece como "Reinstalar uma vez" | agente 1.4.0 ou anterior: não tem o código de atualização remota | reinstale com `ParqueAgente-Setup-1.5.0.exe /VERYSILENT` (mantém servidor, chave e loja) ou `sudo ./install_linux.sh` sem parâmetros |
| Windows: agente parou de reportar logo depois de uma atualização remota | a tarefa agendada não foi iniciada de novo (reinício pelo `schtasks`, não testado em Windows real) | `schtasks /Run /TN ParqueTecnologicoAgente`; se a versão nova não rodar, copie `parque_agent.py.bak` por cima de `parque_agent.py` em `C:\Program Files\ParqueTecnologico` e rode a tarefa (DEVELOPER_GUIDE §5.3) |
| Alarme não toca, mas a faixa vermelha aparece | o navegador só libera som depois de um clique na página, ou o alarme está desligado/volume baixo em Minhas preferências → Alarme sonoro | clique em qualquer lugar da página (a faixa avisa); confira as preferências |
| `/api/health` mostra a versão anterior depois de atualizar | `backend/VERSION` não foi trocado junto com o `VERSION` da raiz (aconteceu na 1.9.0) | suba os dois arquivos e reconstrua o backend |
| `install_windows.ps1`: `Exceção ao chamar "WriteAllText"... O acesso ao caminho 'C:\ProgramData\ParqueTecnologico\config.json' foi negado` | já existia um `config.json` de instalação anterior com permissão travada/somente leitura (ou antivírus bloqueando o PowerShell) | use o instalador `ParqueAgente-Setup-<versão>.exe`, que retoma a posse da pasta e substitui o arquivo; o `install_windows.ps1` atual também faz isso |

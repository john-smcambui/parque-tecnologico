; =============================================================================
; Parque Tecnológico - instalador do agente para Windows (Inno Setup 6)
;
; Gera ParqueAgente-Setup-<versão>.exe: assistente em português que pede o IP do
; servidor (porta UDP 58123 já preenchida), a chave dos agentes, o nº da loja e de quantas
; em quantas horas o agente coleta o hardware (CPU, memória, disco, sistema; padrão 24 h);
; instala o agente com Python embutido (não precisa de Python na máquina), registra
; a tarefa agendada (SYSTEM, no boot, sem janela), testa a comunicação (UDP e, se
; não passar, HTTP na porta web) e mostra o relatório com o motivo de qualquer falha,
; com botão "Testar novamente". O desinstalador fica em "Aplicativos instalados".
;
; Compilar (no servidor Linux):   ./build.sh
;
; Instalação silenciosa (implantação em massa):
;   ParqueAgente-Setup-1.7.0.exe /VERYSILENT /SERVER=192.168.10.5 /KEY=CHAVE /STORE=001 [/PORT=58123] [/WEBPORT=58080] [/INVENTORY=24]
;   (código de saída do instalador: 0 = ok; o resultado do teste vai para o log de instalação)
;
; Atualizar uma máquina que já tem o agente (mantém servidor, chave e loja do config.json):
;   ParqueAgente-Setup-1.7.0.exe /VERYSILENT
;   Só é preciso para agentes até a 1.4.0; da 1.5.0 em diante o agente se atualiza pelo servidor.
; =============================================================================
#define AppVersion "1.7.0"
#define DefaultServer "192.168.10.5"
#define DefaultPort "58123"
#define DefaultWebPort "58080"
#define DefaultInventoryHours "24"

[Setup]
AppId={{9F58D459-4431-4F0E-A6FF-913105ECCA3A}
AppName=Parque Tecnológico - Agente
AppVersion={#AppVersion}
AppVerName=Parque Tecnológico - Agente {#AppVersion}
AppPublisher=Equipe de TI
DefaultDirName={autopf}\ParqueTecnologico
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=no
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=6.3
OutputDir=..\dist
OutputBaseFilename=ParqueAgente-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Parque Tecnológico - Agente
UninstallDisplayIcon={app}\python\pythonw.exe
CloseApplications=no
SetupLogging=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "..\parque_agent.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "task_install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "task_remove.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "build\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task_remove.ps1"""; \
  Flags: runhidden waituntilterminated; RunOnceId: "RemoverTarefa"

[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\ParqueTecnologico"
Type: filesandordirs; Name: "{app}"

[Messages]
ptbr.WelcomeLabel2=Este assistente instala o agente do Parque Tecnológico neste computador.%n%nO agente roda em segundo plano, inicia junto com o Windows e envia o inventário (CPU, memória, disco, IP) ao servidor, refazendo a coleta do hardware no período escolhido, pela porta UDP {#DefaultPort} (ou, se ela estiver bloqueada na rede, pela porta web {#DefaultWebPort}).%n%nTenha em mãos o IP do servidor e a chave dos agentes (AGENT_KEY).
ptbr.UninstalledAll=O agente do Parque Tecnológico foi removido deste computador.%n%nO equipamento continua cadastrado no servidor; para apagá-lo use a tela Equipamentos.

[Code]
const
  TASK_NAME = 'ParqueTecnologicoAgente';

var
  ServerPage: TInputQueryWizardPage;
  TestPage: TWizardPage;
  TestMemo: TNewMemo;
  TestButton: TNewButton;
  ExistingKey: String;
  ResultText: String;
  Installed: Boolean;

{ ---------------------------------------------------------------- utilitários }
function DataDir(): String;
begin
  Result := ExpandConstant('{commonappdata}\ParqueTecnologico');
end;

function PowerShellExe(): String;
begin
  Result := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
end;

{ valor de uma chave "texto" ou numérica do config.json existente (leitura simples, sem parser JSON) }
function JsonValue(const Json, Key: String): String;
var
  P, I: Integer;
  S: String;
begin
  Result := '';
  P := Pos('"' + Key + '"', Json);
  if P = 0 then Exit;
  S := Copy(Json, P + Length(Key) + 2, Length(Json));
  P := Pos(':', S);
  if P = 0 then Exit;
  S := Trim(Copy(S, P + 1, Length(S)));
  if (Length(S) > 0) and (S[1] = '"') then
  begin
    I := 2;
    while (I <= Length(S)) and (S[I] <> '"') do
    begin
      if S[I] = '\' then I := I + 1;
      Result := Result + S[I];
      I := I + 1;
    end;
  end
  else
  begin
    I := 1;
    while (I <= Length(S)) and (Pos(S[I], '0123456789') > 0) do
    begin
      Result := Result + S[I];
      I := I + 1;
    end;
  end;
end;

function JsonEscape(const Value: String): String;
begin
  Result := Value;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

function IsValidServer(const S: String): Boolean;
var
  I: Integer;
begin
  Result := Length(S) > 0;
  for I := 1 to Length(S) do
    if Pos(S[I], 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-') = 0 then
      Result := False;
end;

function RunPowerShell(const ScriptPath, Args: String; var Code: Integer): Boolean;
begin
  Result := Exec(PowerShellExe(), '-NoProfile -ExecutionPolicy Bypass -File "' + ScriptPath + '" ' + Args,
                 '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

{ ---------------------------------------------------------------- teste de comunicação }
{ Roda o agente em modo teste (--once): ele tenta UDP e HTTP e grava um relatório em português. }
procedure RunTest();
var
  ResultFile, OutFile, CrashFile: String;
  Report, Extra: AnsiString;
  Code: Integer;
begin
  ResultFile := ExpandConstant('{tmp}\teste_comunicacao.txt');
  OutFile := ExpandConstant('{tmp}\teste_saida.txt');
  CrashFile := DataDir() + '\logs\teste_falha.log';
  DeleteFile(ResultFile);
  DeleteFile(OutFile);
  if TestMemo <> nil then
  begin
    TestMemo.Text := 'Testando a comunicação com o servidor (até ~30 segundos)...';
    TestButton.Enabled := False;
    WizardForm.NextButton.Enabled := False;
  end;
  { via cmd /c para guardar também a saída/erros do Python (se ele nem chegar a gerar o relatório) }
  if not Exec(ExpandConstant('{cmd}'),
              '/C ""' + ExpandConstant('{app}\python\python.exe') + '" "' + ExpandConstant('{app}\parque_agent.py') +
              '" --config "' + DataDir() + '\config.json" --once --result-file "' + ResultFile +
              '" > "' + OutFile + '" 2>&1"',
              DataDir(), SW_HIDE, ewWaitUntilTerminated, Code) then
    Report := 'Não foi possível executar o teste: ' + SysErrorMessage(Code)
  else if not LoadStringFromFile(ResultFile, Report) then
  begin
    Report := 'O teste terminou (código ' + IntToStr(Code) + ') sem gerar relatório.' + #13#10 +
              'Envie o texto abaixo ao suporte.' + #13#10#13#10;
    if LoadStringFromFile(OutFile, Extra) and (Trim(String(Extra)) <> '') then
      Report := Report + '--- saída do agente ---' + #13#10 + Extra + #13#10;
    if LoadStringFromFile(CrashFile, Extra) and (Trim(String(Extra)) <> '') then
      Report := Report + '--- falha do processo (' + CrashFile + ') ---' + #13#10 + Extra + #13#10;
  end;
  case Code of
    0: ResultText := 'Teste de comunicação: OK. O computador já aparece em "Adoção de Equipamentos" no sistema.';
    2: ResultText := 'Teste de comunicação: CHAVE RECUSADA. Execute o instalador de novo com a chave correta.';
  else
    ResultText := 'Teste de comunicação: SEM RESPOSTA do servidor. O agente fica instalado e tenta de novo sozinho.';
  end;
  Log(ResultText);
  Log(String(Report));
  if TestMemo <> nil then
  begin
    TestMemo.Text := String(Report);
    TestButton.Enabled := True;
    WizardForm.NextButton.Enabled := True;
  end;
  DeleteFile(ResultFile);
  DeleteFile(OutFile);
end;

procedure TestButtonClick(Sender: TObject);
begin
  RunTest();
end;

{ ---------------------------------------------------------------- tela "Servidor" }
procedure InitializeWizard();
var
  Json: AnsiString;
  Server, Port, WebPort, Store, Inventory: String;
begin
  ServerPage := CreateInputQueryPage(wpWelcome,
    'Servidor do Parque Tecnológico',
    'Informe onde está o servidor que vai receber os dados deste computador.',
    'IP do servidor do sistema (o mesmo usado para abrir o sistema no navegador). As portas padrão já vêm preenchidas: só altere se o administrador mudou SNTP_PORT/WEB_PORT no servidor.');
  ServerPage.Add('IP do servidor:', False);
  ServerPage.Add('Porta UDP:', False);
  ServerPage.Add('Chave dos agentes (AGENT_KEY):', True);
  ServerPage.Add('Nº da loja (opcional, adianta a adoção):', False);
  ServerPage.Add('Porta web (TCP, usada se o UDP estiver bloqueado):', False);
  ServerPage.Add('Coleta de hardware a cada quantas horas (1 a 168; 24 = uma vez por dia):', False);

  Server := ExpandConstant('{param:SERVER|}');
  Port := ExpandConstant('{param:PORT|{#DefaultPort}}');
  WebPort := ExpandConstant('{param:WEBPORT|{#DefaultWebPort}}');
  Store := ExpandConstant('{param:STORE|}');
  Inventory := ExpandConstant('{param:INVENTORY|{#DefaultInventoryHours}}');
  ExistingKey := '';

  { reinstalação: reaproveita o que já estava configurado }
  if LoadStringFromFile(DataDir() + '\config.json', Json) then
  begin
    if Server = '' then Server := JsonValue(Json, 'server');
    if (ExpandConstant('{param:PORT|}') = '') and (JsonValue(Json, 'port') <> '') then Port := JsonValue(Json, 'port');
    if (ExpandConstant('{param:WEBPORT|}') = '') and (JsonValue(Json, 'web_port') <> '') then WebPort := JsonValue(Json, 'web_port');
    if Store = '' then Store := JsonValue(Json, 'store_code');
    if (ExpandConstant('{param:INVENTORY|}') = '') and (JsonValue(Json, 'inventory_hours') <> '') then Inventory := JsonValue(Json, 'inventory_hours');
    ExistingKey := JsonValue(Json, 'key');
    if ExistingKey <> '' then
      ServerPage.PromptLabels[2].Caption := 'Chave dos agentes (em branco = manter a atual):';
  end;

  if Server = '' then Server := '{#DefaultServer}';
  ServerPage.Values[0] := Server;
  ServerPage.Values[1] := Port;
  ServerPage.Values[2] := ExpandConstant('{param:KEY|}');
  ServerPage.Values[3] := Store;
  ServerPage.Values[4] := WebPort;
  ServerPage.Values[5] := Inventory;

  { tela "Teste de comunicação" (depois da instalação): relatório + botão "Testar novamente" }
  TestPage := CreateCustomPage(wpInstalling, 'Teste de comunicação',
    'Resultado do teste entre este computador e o servidor do Parque Tecnológico.');
  TestMemo := TNewMemo.Create(TestPage);
  TestMemo.Parent := TestPage.Surface;
  TestMemo.Left := 0;
  TestMemo.Top := 0;
  TestMemo.Width := TestPage.SurfaceWidth;
  TestMemo.Height := TestPage.SurfaceHeight - ScaleY(36);
  TestMemo.ReadOnly := True;
  TestMemo.ScrollBars := ssVertical;
  TestMemo.WordWrap := True;
  TestButton := TNewButton.Create(TestPage);
  TestButton.Parent := TestPage.Surface;
  TestButton.Caption := 'Testar novamente';
  TestButton.Width := ScaleX(140);
  TestButton.Height := ScaleY(26);
  TestButton.Left := 0;
  TestButton.Top := TestPage.SurfaceHeight - TestButton.Height;
  TestButton.OnClick := @TestButtonClick;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
begin
  Result := True;
  if CurPageID <> ServerPage.ID then Exit;
  ServerPage.Values[0] := Trim(ServerPage.Values[0]);
  ServerPage.Values[3] := Trim(ServerPage.Values[3]);
  if not IsValidServer(ServerPage.Values[0]) then
  begin
    SuppressibleMsgBox('Informe o IP do servidor só com números e pontos (ex.: {#DefaultServer}), sem espaços nem < >.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  Port := StrToIntDef(Trim(ServerPage.Values[1]), 0);
  if (Port < 1) or (Port > 65535) then
  begin
    SuppressibleMsgBox('Porta inválida. A porta padrão do sistema é {#DefaultPort}.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  Port := StrToIntDef(Trim(ServerPage.Values[4]), 0);
  if (Port < 1) or (Port > 65535) then
  begin
    SuppressibleMsgBox('Porta web inválida. A porta padrão do sistema é {#DefaultWebPort}.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  Port := StrToIntDef(Trim(ServerPage.Values[5]), 0);
  if (Port < 1) or (Port > 168) then
  begin
    SuppressibleMsgBox('Informe de quantas em quantas horas o agente coleta o hardware: de 1 a 168 (padrão {#DefaultInventoryHours}).', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  if (ServerPage.Values[2] = '') and (ExistingKey = '') then
  begin
    SuppressibleMsgBox('Informe a chave dos agentes (AGENT_KEY do arquivo .env do servidor).', mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
                         MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := 'Servidor:' + NewLine + Space + ServerPage.Values[0] + ' (porta UDP ' + Trim(ServerPage.Values[1]) +
            '; alternativa web ' + Trim(ServerPage.Values[4]) + '/tcp)' + NewLine + NewLine;
  if ServerPage.Values[3] <> '' then
    Result := Result + 'Loja:' + NewLine + Space + ServerPage.Values[3] + NewLine + NewLine;
  Result := Result + 'Coleta de hardware:' + NewLine + Space + 'a cada ' + Trim(ServerPage.Values[5]) + ' hora(s)' + NewLine + NewLine;
  Result := Result + 'Programa:' + NewLine + Space + ExpandConstant('{app}') + NewLine + NewLine +
            'Configuração e logs:' + NewLine + Space + DataDir() + NewLine + NewLine +
            'Execução:' + NewLine + Space + 'Tarefa agendada "' + TASK_NAME + '" (inicia com o Windows, sem janela)';
end;

{ ---------------------------------------------------------------- instalação }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  { para a tarefa/processos de uma instalação anterior antes de substituir os arquivos }
  ExtractTemporaryFile('task_remove.ps1');
  RunPowerShell(ExpandConstant('{tmp}\task_remove.ps1'), '', Code);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Key, Json, TmpConfig, Args: String;
  InstallLog: AnsiString;
  LogStart: Integer;
  Lines: TArrayOfString;
  Code: Integer;
begin
  if CurStep <> ssPostInstall then Exit;

  Key := ServerPage.Values[2];
  if Key = '' then Key := ExistingKey;
  Json := '{' + #13#10 +
          '  "server": "' + JsonEscape(ServerPage.Values[0]) + '",' + #13#10 +
          '  "port": ' + IntToStr(StrToIntDef(Trim(ServerPage.Values[1]), {#DefaultPort})) + ',' + #13#10 +
          '  "web_port": ' + IntToStr(StrToIntDef(Trim(ServerPage.Values[4]), {#DefaultWebPort})) + ',' + #13#10 +
          '  "key": "' + JsonEscape(Key) + '",' + #13#10 +
          '  "interval": 60,' + #13#10 +
          '  "inventory_hours": ' + IntToStr(StrToIntDef(Trim(ServerPage.Values[5]), {#DefaultInventoryHours})) + ',' + #13#10 +
          '  "store_code": "' + JsonEscape(ServerPage.Values[3]) + '",' + #13#10 +
          '  "kind": ""' + #13#10 + '}';
  TmpConfig := ExpandConstant('{tmp}\config.json');
  SetArrayLength(Lines, 1);
  Lines[0] := Json;
  SaveStringsToUTF8File(TmpConfig, Lines, False);     { UTF-8: o agente lê com utf-8-sig (aceita BOM) }

  WizardForm.StatusLabel.Caption := 'Registrando a tarefa agendada...';
  Args := '-AppDir "' + ExpandConstant('{app}') + '" -DataDir "' + DataDir() + '" -ConfigSource "' + TmpConfig + '"';
  if (not RunPowerShell(ExpandConstant('{app}\task_install.ps1'), Args, Code)) or (Code <> 0) then
  begin
    ResultText := 'ATENÇÃO: não foi possível registrar a tarefa agendada (código ' + IntToStr(Code) + ').' + #13#10 +
                  'Detalhes em ' + DataDir() + '\logs\install.log';
    if LoadStringFromFile(DataDir() + '\logs\install.log', InstallLog) then
    begin
      LogStart := Length(InstallLog) - 699;
      if LogStart < 1 then LogStart := 1;
      ResultText := ResultText + #13#10#13#10 + 'Final do log:' + #13#10 + Copy(String(InstallLog), LogStart, 700);
    end;
    DeleteFile(TmpConfig);
    Log(ResultText);
    Exit;
  end;
  DeleteFile(TmpConfig);     { o arquivo temporário tem a chave }

  Installed := True;
  WizardForm.StatusLabel.Caption := 'Testando a comunicação com o servidor...';
  RunTest();
end;

{ tela de teste só aparece se a tarefa foi registrada (senão não há o que testar) }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (TestPage <> nil) and (PageID = TestPage.ID) and not Installed;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (ResultText <> '') then
    WizardForm.FinishedLabel.Caption := ResultText + #13#10#13#10 +
      'Para desinstalar: Configurações > Aplicativos > "Parque Tecnológico - Agente".';
end;

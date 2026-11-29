; =============================================================================
; Parque Tecnológico - instalador do Conector de acesso remoto (Inno Setup 6)
;
; Registra no Windows os endereços ultravnc:// e parque-anydesk: apontando para ParqueConector.exe, que
; encontra o UltraVNC / AnyDesk instalado (qualquer versão) e abre o programa já conectando no equipamento.
; Instala por usuário, sem precisar de Administrador (ou para todos os usuários, se executado como
; Administrador). Atualiza por cima do antigo "Conector UltraVNC" 1.3.2 (mesmo AppId).
;
; Compilar (no servidor Linux):   ./build.sh
; Instalação silenciosa:          ParqueConector-Setup.exe /VERYSILENT
; =============================================================================
#define AppVersion "1.3.5"

[Setup]
AppId={{6C1E4E2B-7B57-4C8C-9E0A-3F1C2D9B5A71}
AppName=Parque Tecnológico - Conector (UltraVNC e AnyDesk)
AppVersion={#AppVersion}
AppVerName=Parque Tecnológico - Conector {#AppVersion}
AppPublisher=Equipe de TI
DefaultDirName={autopf}\ParqueTecnologico\Conector
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
MinVersion=6.1sp1
OutputDir=..\dist
OutputBaseFilename=ParqueConector-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Parque Tecnológico - Conector (UltraVNC e AnyDesk)
UninstallDisplayIcon={app}\ParqueConector.exe
SetupLogging=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[InstallDelete]
; versão 1.3.2 (só UltraVNC)
Type: files; Name: "{app}\ConectorUltraVNC.exe"
; 1.3.3 podia ter guardado o desinstalador do conector como "AnyDesk"/"UltraVNC": refaz a busca
Type: files; Name: "{localappdata}\ParqueTecnologico\Conector\anydesk.txt"
Type: files; Name: "{localappdata}\ParqueTecnologico\Conector\vncviewer.txt"

[Files]
Source: "build\ParqueConector.exe"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; HKA = do usuário (instalação normal) ou de todos (como Administrador)
Root: HKA; Subkey: "Software\Classes\ultravnc"; ValueType: string; ValueName: ""; ValueData: "URL:UltraVNC (Parque Tecnológico)"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\ultravnc"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\ultravnc\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\ParqueConector.exe"",0"
Root: HKA; Subkey: "Software\Classes\ultravnc\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ParqueConector.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\parque-anydesk"; ValueType: string; ValueName: ""; ValueData: "URL:AnyDesk (Parque Tecnológico)"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\parque-anydesk"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\parque-anydesk\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\ParqueConector.exe"",0"
Root: HKA; Subkey: "Software\Classes\parque-anydesk\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ParqueConector.exe"" ""%1"""

[Messages]
ptbr.WelcomeLabel2=Este assistente instala o Conector do Parque Tecnológico.%n%nCom ele, os botões "UltraVNC" e "AnyDesk" do sistema (lista de Equipamentos e botão direito do Mapa) abrem o programa instalado neste computador já conectando no equipamento.

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Missing: String;
begin
  if CurStep <> ssPostInstall then Exit;
  { confere se os programas estão instalados (o conector só abre o que já existe): bit 1 = UltraVNC, bit 2 = AnyDesk }
  if not Exec(ExpandConstant('{app}\ParqueConector.exe'), '--check', '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Code := 3;
  Log('Verificação dos programas: código ' + IntToStr(Code) + '.');
  Missing := '';
  if (Code and 1) <> 0 then Missing := Missing + '  - UltraVNC (pelo menos o Viewer)' + #13#10;
  if (Code and 2) <> 0 then Missing := Missing + '  - AnyDesk (instalado ou portátil; o portátil também pode ser indicado no primeiro clique)' + #13#10;
  if Missing <> '' then
    SuppressibleMsgBox('O conector foi instalado, mas não encontrou neste computador:' + #13#10#13#10 + Missing + #13#10 +
                       'Instale o que for usar; não é preciso reinstalar o conector.', mbInformation, MB_OK, IDOK);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption := 'Conector instalado.' + #13#10#13#10 +
      'No sistema, clique em Conectar → UltraVNC ou AnyDesk. Na primeira vez o navegador pergunta se pode abrir o ' +
      '"ParqueConector": marque "Sempre permitir" e confirme.';
end;

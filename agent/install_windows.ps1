# =============================================================================
# Parque Tecnologico - instalador do agente no Windows (10/11/Server)
#
# PREFIRA o instalador grafico agent\dist\ParqueAgente-Setup-<versao>.exe (traz o
# Python embutido e o desinstalador). Este script fica como alternativa.
#
# Instala o agente como TAREFA AGENDADA (roda como SYSTEM, inicia com o Windows,
# sem janela, se reinicia sozinha). Nao usa mais servico compilado com csc.exe
# (a versao antiga falhava com erro CS1009 escondido e nao instalava nada).
#
# Uso (PowerShell como Administrador, na pasta onde estao os arquivos):
#   powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Server 192.168.10.5 -Key "SUA_AGENT_KEY" -StoreCode 001
#
# Observacao: escreva o IP puro (sem < >) e rode o ARQUIVO com -File; colar o
# conteudo no console nao funciona.
# Arquivo em ASCII de proposito (o Windows PowerShell 5.1 le arquivo sem BOM como ANSI).
# =============================================================================
param(
    [Parameter(Mandatory)][string]$Server,
    [Parameter(Mandatory)][string]$Key,
    [int]$Port = 58123,
    [int]$IntervalSeconds = 60,
    [ValidateRange(1, 168)][int]$InventoryHours = 24,
    [string]$StoreCode = "",
    [string]$Kind = ""
)

$ErrorActionPreference = "Stop"
$ServiceName = "ParqueTecnologicoAgente"
$InstallDir  = Join-Path $env:ProgramData "ParqueTecnologico"
$ConfigPath  = Join-Path $InstallDir "config.json"
$LogPath     = Join-Path $InstallDir "logs\agent.log"
$PythonEmbedUrl = "https://www.python.org/ftp/python/3.12.7/python-3.12.7-embed-amd64.zip"

function Pause-AntesDeFechar {
    if ([Environment]::UserInteractive -and $Host.Name -eq "ConsoleHost") {
        Read-Host "`nPressione ENTER para fechar" | Out-Null
    }
}

function Falhar([string]$Mensagem) {
    Write-Host "`nERRO: $Mensagem" -ForegroundColor Red
    Pause-AntesDeFechar
    exit 1
}

# --- 1) elevacao --------------------------------------------------------------
$ehAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
           ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $ehAdmin) { Write-Host "Abra o PowerShell como Administrador e rode de novo."; Pause-AntesDeFechar; exit 1 }

# --- 2) arquivos de origem ----------------------------------------------------
if (-not $PSScriptRoot) {
    Falhar ("Este script precisa ser executado como arquivo, nao colado no console:`n" +
            "  powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Server IP -Key CHAVE")
}
$AgentSource = Join-Path $PSScriptRoot "parque_agent.py"
if (-not (Test-Path $AgentSource)) { Falhar "parque_agent.py nao encontrado ao lado do instalador ($PSScriptRoot)." }
if ($Server -match "[<>]") { Falhar "Informe o IP puro, sem < >. Exemplo: -Server 192.168.10.5" }

Write-Host "==> Parque Tecnologico - instalando o agente"
Write-Host "    Servidor: $Server  porta UDP: $Port  intervalo: $IntervalSeconds s  coleta de hardware: a cada $InventoryHours h"

# --- remove resquicios da versao antiga (servico compilado / tarefa anterior) -
if (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue) {
    Write-Host "==> Removendo servico antigo"
    Stop-Service $ServiceName -Force -ErrorAction SilentlyContinue
    sc.exe delete $ServiceName | Out-Null
}
if (Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue) {
    Write-Host "==> Removendo tarefa agendada anterior"
    Stop-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $ServiceName -Confirm:$false -ErrorAction SilentlyContinue
}
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*parque_agent.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

New-Item -ItemType Directory -Force -Path $InstallDir, (Join-Path $InstallDir "logs") | Out-Null
# pasta/config de uma instalacao anterior com permissao travada (causa do "acesso negado" no WriteAllText):
# Administradores retomam o controle e o config.json antigo e apagado antes de gravar o novo
takeown /F $InstallDir /A 2>&1 | Out-Null
icacls $InstallDir /grant "*S-1-5-32-544:(OI)(CI)F" /T /C /Q 2>&1 | Out-Null
if (Test-Path $ConfigPath) {
    takeown /F $ConfigPath /A 2>&1 | Out-Null
    icacls $ConfigPath /reset /C /Q 2>&1 | Out-Null
    attrib -R -H -S $ConfigPath 2>&1 | Out-Null
    Remove-Item $ConfigPath -Force -ErrorAction SilentlyContinue
    if (Test-Path $ConfigPath) { Falhar "Nao foi possivel substituir $ConfigPath (antivirus bloqueando?). Prefira o instalador ParqueAgente-Setup.exe." }
}

# --- 3) Python: .\python\python.exe > Python do sistema > embeddable baixado ---
function Testar-Python([string]$exe) {
    if (-not $exe -or -not (Test-Path $exe)) { return $false }
    if ($exe -like "*\WindowsApps\*") { return $false }   # atalho da Microsoft Store, nao e Python de verdade
    try {
        $v = & $exe -c "import sys; print(1 if sys.version_info >= (3, 8) else 0)" 2>$null
        return ($LASTEXITCODE -eq 0 -and "$v".Trim() -eq "1")
    } catch { return $false }
}

$PyCli = $null
foreach ($candidato in @((Join-Path $PSScriptRoot "python\python.exe"), (Join-Path $InstallDir "python\python.exe"))) {
    if (Testar-Python $candidato) { $PyCli = $candidato; break }
}
if (-not $PyCli) {
    foreach ($nome in @("python.exe", "python3.exe", "py.exe")) {
        $cmd = Get-Command $nome -ErrorAction SilentlyContinue
        if ($cmd -and (Testar-Python $cmd.Source)) {
            $PyCli = $cmd.Source
            if ($nome -eq "py.exe") {   # o lancador py.exe nao serve para a tarefa: pega o python.exe real
                $real = & $PyCli -3 -c "import sys; print(sys.executable)" 2>$null
                if (Testar-Python "$real".Trim()) { $PyCli = "$real".Trim() } else { $PyCli = $null }
            }
            if ($PyCli) { break }
        }
    }
}
if (-not $PyCli) {
    Write-Host "==> Python nao encontrado: baixando o Python embeddable"
    $zip = Join-Path $env:TEMP "parque_python_embed.zip"
    $dest = Join-Path $InstallDir "python"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $PythonEmbedUrl -OutFile $zip -UseBasicParsing
        if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
        Expand-Archive -Path $zip -DestinationPath $dest -Force
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
    } catch {
        Falhar ("Nao foi possivel baixar o Python ($($_.Exception.Message)).`n" +
                "Sem internet? Copie a pasta 'python' (Python embeddable 3.8+) para junto do instalador e rode de novo.")
    }
    $PyCli = Join-Path $dest "python.exe"
    if (-not (Testar-Python $PyCli)) { Falhar "O Python baixado nao funcionou nesta maquina ($PyCli)." }
}
# pythonw.exe nao abre janela nenhuma: e o preferido para a tarefa agendada
$PyExe = Join-Path (Split-Path $PyCli) "pythonw.exe"
if (-not (Test-Path $PyExe)) { $PyExe = $PyCli }
Write-Host "    Python: $PyCli"

# --- 5) copia o agente --------------------------------------------------------
Copy-Item $AgentSource (Join-Path $InstallDir "parque_agent.py") -Force

# --- 6) config.json SEM BOM (o Python nao le JSON com BOM) e so para admins ---
$cfg = [ordered]@{
    server     = $Server
    port       = $Port
    key        = $Key
    interval   = $IntervalSeconds
    inventory_hours = $InventoryHours
    store_code = $StoreCode
    kind       = $Kind
}
$json = $cfg | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($ConfigPath, $json, (New-Object System.Text.UTF8Encoding($false)))
# pasta inteira (programa, Python, chave) so para SYSTEM e Administradores: usuarios comuns nao
# conseguem trocar arquivos que a tarefa executa como SYSTEM
# trava so a pasta (com heranca) e faz os arquivos herdarem dela: "/inheritance:r /T" nos arquivos
# deixava o config.json sem nenhuma permissao (nem o Administrador lia)
icacls $InstallDir /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" /C /Q | Out-Null
icacls (Join-Path $InstallDir "*") /reset /T /C /Q | Out-Null

# --- 8) tarefa agendada -------------------------------------------------------
Write-Host "==> Registrando a tarefa agendada '$ServiceName'"
$Action    = New-ScheduledTaskAction -Execute $PyExe `
               -Argument "`"$InstallDir\parque_agent.py`" --config `"$ConfigPath`"" -WorkingDirectory $InstallDir
$Trigger   = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
               -StartWhenAvailable -Hidden -ExecutionTimeLimit ([TimeSpan]::Zero) `
               -RestartInterval (New-TimeSpan -Minutes 1) -RestartCount 999
try {
    Register-ScheduledTask -TaskName $ServiceName -Action $Action -Trigger $Trigger `
        -Principal $Principal -Settings $Settings -Force | Out-Null
    Start-ScheduledTask -TaskName $ServiceName
} catch {
    Falhar "Nao foi possivel registrar a tarefa agendada: $($_.Exception.Message)"
}

# --- 9) teste de comunicacao imediato -----------------------------------------
Write-Host "==> Teste de comunicacao com ${Server}:$Port/udp"
& $PyCli (Join-Path $InstallDir "parque_agent.py") --config $ConfigPath --once
$codigo = $LASTEXITCODE
switch ($codigo) {
    0 { Write-Host "Teste de comunicacao: OK (codigo 0)" -ForegroundColor Green
        Write-Host "Pronto: o equipamento aparece agora em Adocao de Equipamentos." }
    2 { Write-Host "Teste de comunicacao: CHAVE RECUSADA (codigo 2)" -ForegroundColor Yellow
        Write-Host "O servidor respondeu, mas a chave esta errada: confira -Key com a AGENT_KEY do .env do servidor." }
    default { Write-Host "Teste de comunicacao: SEM RESPOSTA (codigo $codigo)" -ForegroundColor Red
        Write-Host "Confira o IP do servidor, se a porta UDP $Port esta liberada e o firewall da rede." }
}

# --- 10) resumo ---------------------------------------------------------------
Write-Host ""
Write-Host "Pasta:   $InstallDir"
Write-Host "Tarefa:  $ServiceName  (Agendador de Tarefas, roda como SYSTEM ao iniciar o Windows)"
Write-Host "Log:     $LogPath"
Write-Host "Status:  powershell -ExecutionPolicy Bypass -File .\status_windows.ps1"
Pause-AntesDeFechar
exit $codigo

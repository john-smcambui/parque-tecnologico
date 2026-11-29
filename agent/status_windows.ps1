# =============================================================================
# Parque Tecnologico - diagnostico do agente no Windows
#
# Uso (PowerShell como Administrador):
#   powershell -ExecutionPolicy Bypass -File .\status_windows.ps1
#
# Mostra: 1) tarefa agendada  2) processo  3) config.json  4) ultimas linhas do log
#         5) teste de comunicacao ao vivo (--once)
# Arquivo em ASCII de proposito (o Windows PowerShell 5.1 le arquivo sem BOM como ANSI).
# =============================================================================
$ServiceName = "ParqueTecnologicoAgente"
$InstallDir  = Join-Path $env:ProgramData "ParqueTecnologico"
$ConfigPath  = Join-Path $InstallDir "config.json"
$LogPath     = Join-Path $InstallDir "logs\agent.log"

function Pause-AntesDeFechar {
    if ([Environment]::UserInteractive -and $Host.Name -eq "ConsoleHost") {
        Read-Host "`nPressione ENTER para fechar" | Out-Null
    }
}
function Secao([string]$titulo) { Write-Host "`n=== $titulo ===" -ForegroundColor Cyan }

# --- 1) tarefa agendada -------------------------------------------------------
Secao "1) Tarefa agendada"
$task = Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
$cmdTarefa = $null
if ($task) {
    $info = Get-ScheduledTaskInfo -TaskName $ServiceName
    Write-Host "Estado:            $($task.State)"
    Write-Host "Ultimo resultado:  $($info.LastTaskResult)  (0 = ok; 267009 = em execucao)"
    Write-Host "Ultima execucao:   $($info.LastRunTime)"
    Write-Host "Proxima execucao:  $($info.NextRunTime)"
    $cmdTarefa = $task.Actions | Select-Object -First 1
    Write-Host "Comando:           $($cmdTarefa.Execute) $($cmdTarefa.Arguments)"
} else {
    Write-Host "Tarefa '$ServiceName' NAO encontrada. Rode o install_windows.ps1." -ForegroundColor Red
}
if (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue) {
    Write-Host "Atencao: ainda existe o servico antigo '$ServiceName'. Rode o install_windows.ps1 de novo para remove-lo." -ForegroundColor Yellow
}

# --- 2) processo --------------------------------------------------------------
Secao "2) Processo do agente"
$procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
           Where-Object { $_.CommandLine -and $_.CommandLine -like "*parque_agent.py*" -and $_.CommandLine -notlike "*--once*" })
if ($procs.Count) {
    $procs | ForEach-Object { Write-Host "PID $($_.ProcessId): $($_.Name)  iniciado em $($_.CreationDate)" }
} else {
    Write-Host "Nenhum processo do agente rodando." -ForegroundColor Red
}

# --- 3) config.json -----------------------------------------------------------
Secao "3) Configuracao ($ConfigPath)"
$cfg = $null
if (Test-Path $ConfigPath) {
    try {
        $cfg = Get-Content $ConfigPath -Raw | ConvertFrom-Json
        Write-Host "Servidor:   $($cfg.server)"
        Write-Host "Porta UDP:  $($cfg.port)"
        Write-Host "Intervalo:  $($cfg.interval) s"
        Write-Host "Loja:       $($cfg.store_code)"
        Write-Host "Chave:      $(if ($cfg.key) { "$($cfg.key.Length) caracteres" } else { 'VAZIA' })"   # nunca mostra a chave
    } catch {
        Write-Host "config.json invalido: $($_.Exception.Message)" -ForegroundColor Red
    }
} else {
    Write-Host "config.json NAO encontrado." -ForegroundColor Red
}

# --- 4) log -------------------------------------------------------------------
Secao "4) Ultimas linhas do log ($LogPath)"
if (Test-Path $LogPath) {
    Get-Content $LogPath -Tail 15
} else {
    Write-Host "Sem log ainda (o agente nunca rodou como tarefa)."
}

# --- 5) teste ao vivo ---------------------------------------------------------
Secao "5) Teste de comunicacao (--once)"
# caminhos lidos da propria tarefa: funciona tanto com o instalador .exe (programa em
# Program Files) quanto com o install_windows.ps1 (tudo em ProgramData)
$agent = Join-Path $InstallDir "parque_agent.py"
$py = $null
if ($cmdTarefa) {
    $py = $cmdTarefa.Execute -replace "pythonw\.exe$", "python.exe"
    if ($cmdTarefa.Arguments -match '^"([^"]+parque_agent\.py)"') { $agent = $Matches[1] }
}
if ($py -and (Test-Path $py) -and (Test-Path $agent) -and $cfg) {
    & $py $agent --config $ConfigPath --once
    $codigo = $LASTEXITCODE
    switch ($codigo) {
        0 { Write-Host "Teste de comunicacao: OK (codigo 0)" -ForegroundColor Green }
        2 { Write-Host "Teste de comunicacao: CHAVE RECUSADA (codigo 2) - a chave nao bate com a AGENT_KEY do servidor." -ForegroundColor Yellow }
        default { Write-Host "Teste de comunicacao: SEM RESPOSTA (codigo $codigo) - confira IP, porta UDP $($cfg.port) e firewall." -ForegroundColor Red }
    }
} else {
    Write-Host "Nao foi possivel testar: agente, Python ou config.json ausentes." -ForegroundColor Red
}

Pause-AntesDeFechar

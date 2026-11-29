# =============================================================================
# Parque Tecnologico - usado INTERNAMENTE pelo instalador (ParqueAgente-Setup.exe).
# Prepara a pasta de dados, grava o config.json, trava as permissoes e registra
# a tarefa agendada que roda o agente como SYSTEM no boot, sem janela.
# Codigo de saida: 0 = ok; 1 = falha (detalhe em <DataDir>\logs\install.log).
# Arquivo em ASCII de proposito (o Windows PowerShell 5.1 le arquivo sem BOM como ANSI).
# =============================================================================
param(
    [Parameter(Mandatory)][string]$AppDir,          # C:\Program Files\ParqueTecnologico (python + agente)
    [Parameter(Mandatory)][string]$DataDir,         # C:\ProgramData\ParqueTecnologico (config, agent_id, logs)
    [Parameter(Mandatory)][string]$ConfigSource     # config.json gerado pelo instalador numa pasta temporaria
)
$ErrorActionPreference = "Stop"
$TaskName = "ParqueTecnologicoAgente"
$Config = Join-Path $DataDir "config.json"
$LogDir = Join-Path $DataDir "logs"
$Admins = "*S-1-5-32-544"   # grupo Administradores (SID: funciona em Windows de qualquer idioma)
$System = "*S-1-5-18"       # conta SYSTEM

function Log([string]$msg) {
    try { Add-Content -Path (Join-Path $LogDir "install.log") -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $msg) } catch {}
}

# icacls sem derrubar o script: com ErrorActionPreference=Stop, qualquer linha no stderr de um
# comando nativo redirecionado com 2>&1 vira excecao no PowerShell 5.1
function Invoke-Icacls([string[]]$IcaclsArgs) {
    $ErrorActionPreference = "Continue"
    $out = & icacls.exe @IcaclsArgs 2>&1 | ForEach-Object { "$_" }
    return [pscustomobject]@{ Code = $LASTEXITCODE; Out = ($out -join " | ") }
}

try {
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    # pasta de uma instalacao antiga com permissao travada: Administradores retomam o controle
    takeown /F $DataDir /A 2>&1 | Out-Null
    icacls $DataDir /grant "${Admins}:(OI)(CI)F" /T /C /Q 2>&1 | Out-Null
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    Log "Instalando: AppDir=$AppDir DataDir=$DataDir"

    # config.json antigo travado/somente leitura/oculto foi a causa do "acesso negado" do script antigo
    if (Test-Path $Config) {
        takeown /F $Config /A 2>&1 | Out-Null
        icacls $Config /reset /C /Q 2>&1 | Out-Null
        attrib -R -H -S $Config 2>&1 | Out-Null
        Remove-Item $Config -Force
    }
    Copy-Item $ConfigSource $Config -Force

    # so SYSTEM e Administradores acessam a pasta de dados (a chave do agente fica no config.json).
    # A trava e feita SO NA PASTA (com heranca) e os arquivos/subpastas passam a HERDAR dela.
    # (ate a 1.2.2 o "/inheritance:r ... /T" era aplicado tambem em cada arquivo: o config.json recem
    #  copiado so tinha permissoes herdadas, ficava sem nenhuma e nem o Administrador conseguia le-lo)
    $r = Invoke-Icacls @($DataDir, "/inheritance:r", "/grant:r", "${System}:(OI)(CI)F", "${Admins}:(OI)(CI)F", "/C")
    if ($r.Code -ne 0) { Log ("icacls pasta (codigo $($r.Code)): " + $r.Out) }
    $r = Invoke-Icacls @((Join-Path $DataDir "*"), "/reset", "/T", "/C")
    if ($r.Code -ne 0) { Log ("icacls reset (codigo $($r.Code)): " + $r.Out) }
    Log ("Permissoes do config.json: " + (Invoke-Icacls @($Config)).Out)
    try {
        [IO.File]::ReadAllText($Config) | Out-Null
    } catch {
        throw ("config.json gravado, mas nao pode ser lido apos ajustar as permissoes: " + $_.Exception.Message)
    }

    $PyW = Join-Path $AppDir "python\pythonw.exe"
    $Agent = Join-Path $AppDir "parque_agent.py"
    if (-not (Test-Path $PyW)) { throw "pythonw.exe nao encontrado em $PyW" }

    $Action    = New-ScheduledTaskAction -Execute $PyW -Argument "`"$Agent`" --config `"$Config`"" -WorkingDirectory $DataDir
    $Trigger   = New-ScheduledTaskTrigger -AtStartup
    $Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
    $Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                   -StartWhenAvailable -Hidden -ExecutionTimeLimit ([TimeSpan]::Zero) `
                   -RestartInterval (New-TimeSpan -Minutes 1) -RestartCount 999
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal `
        -Settings $Settings -Description "Parque Tecnologico - agente de telemetria (SNTP)" -Force | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    Log "Tarefa '$TaskName' registrada e iniciada"
    exit 0
} catch {
    Log ("ERRO: " + $_.Exception.Message)
    exit 1
}

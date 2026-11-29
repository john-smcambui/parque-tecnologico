# =============================================================================
# Parque Tecnologico - remove o agente do Windows
#
# Uso (PowerShell como Administrador):
#   powershell -ExecutionPolicy Bypass -File .\uninstall_windows.ps1
#
# Remove, nesta ordem e sem falhar se algo nao existir: tarefa agendada ->
# servico antigo -> processos do agente -> pasta %ProgramData%\ParqueTecnologico.
# Arquivo em ASCII de proposito (o Windows PowerShell 5.1 le arquivo sem BOM como ANSI).
# =============================================================================
$ServiceName = "ParqueTecnologicoAgente"
$InstallDir  = Join-Path $env:ProgramData "ParqueTecnologico"

function Pause-AntesDeFechar {
    if ([Environment]::UserInteractive -and $Host.Name -eq "ConsoleHost") {
        Read-Host "`nPressione ENTER para fechar" | Out-Null
    }
}

$ehAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
           ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $ehAdmin) { Write-Host "Abra o PowerShell como Administrador e rode de novo."; Pause-AntesDeFechar; exit 1 }

# 1) tarefa agendada
if (Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $ServiceName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarefa agendada removida."
} else { Write-Host "Tarefa agendada: nao existia." }

# 2) servico da versao antiga
if (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue) {
    Stop-Service $ServiceName -Force -ErrorAction SilentlyContinue
    sc.exe delete $ServiceName | Out-Null
    Write-Host "Servico antigo removido."
} else { Write-Host "Servico antigo: nao existia." }

# 3) processos ainda vivos
$procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
           Where-Object { $_.CommandLine -and $_.CommandLine -like "*parque_agent.py*" })
foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Host "Processos encerrados: $($procs.Count)"

# 4) pasta de instalacao
if (Test-Path $InstallDir) {
    Start-Sleep -Seconds 1
    Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path $InstallDir) { Write-Host "Nao foi possivel apagar tudo em $InstallDir (arquivo em uso?). Apague manualmente." -ForegroundColor Yellow }
    else { Write-Host "Pasta $InstallDir removida." }
} else { Write-Host "Pasta de instalacao: nao existia." }

Write-Host ""
Write-Host "Agente removido. O equipamento continua cadastrado no servidor:"
Write-Host "para apaga-lo, use a tela Equipamentos."
Pause-AntesDeFechar

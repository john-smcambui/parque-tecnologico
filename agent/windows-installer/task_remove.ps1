# =============================================================================
# Parque Tecnologico - usado INTERNAMENTE pelo instalador e pelo desinstalador.
# Para e remove a tarefa agendada, o servico das versoes antigas, os processos do
# agente e os arquivos de programa que versoes antigas deixavam em ProgramData.
# NAO apaga config.json nem agent_id.txt (o desinstalador apaga a pasta depois).
# Nunca falha: tudo e "se existir".
# Arquivo em ASCII de proposito (o Windows PowerShell 5.1 le arquivo sem BOM como ANSI).
# =============================================================================
$ErrorActionPreference = "SilentlyContinue"
$TaskName = "ParqueTecnologicoAgente"
$LegacyDir = Join-Path $env:ProgramData "ParqueTecnologico"

if (Get-ScheduledTask -TaskName $TaskName) {
    Stop-ScheduledTask -TaskName $TaskName
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
if (Get-Service -Name $TaskName) {          # servico compilado com csc.exe das versoes antigas
    Stop-Service $TaskName -Force
    sc.exe delete $TaskName | Out-Null
}
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*parque_agent.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Milliseconds 800

# install_windows.ps1 antigo copiava o programa e o Python para ProgramData: remove so o programa
foreach ($item in @("parque_agent.py", "python")) {
    $p = Join-Path $LegacyDir $item
    if (Test-Path $p) { Remove-Item $p -Recurse -Force }
}
exit 0

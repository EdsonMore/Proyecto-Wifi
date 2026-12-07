param(
    [string]$Server,
    [string]$AgentId,
    [string]$Token,
    [int]$Interval = 10,
    [switch]$Scan,
    [string]$TaskName = "WifiContinuidadAgente",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarea '$TaskName' eliminada."
    return
}

if (-not ($Server -and $AgentId -and $Token)) {
    throw "Indica -Server, -AgentId y -Token (los mismos que muestra el panel al crear la sede)."
}

$agentScript = (Resolve-Path (Join-Path $PSScriptRoot "..\agent\main.py")).Path
$python = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command python.exe -ErrorAction Stop).Source }

$arguments = "`"$agentScript`" --server $Server --agent-id $AgentId --token $Token --interval $Interval"
if ($Scan) { $arguments += " --scan" }

$action = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory (Split-Path $agentScript)
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host "Agente instalado como tarea '$TaskName': arranca al iniciar sesion y se reinicia si se cae."
Write-Host "Para quitarlo: .\scripts\install_agent_service.ps1 -Uninstall"

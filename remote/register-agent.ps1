param([string]$Runtime = "$env:USERPROFILE\.ledger\remote\runtime")
$ErrorActionPreference = 'Stop'
$taskName = 'LedgerRemoteAgent'
$python = Join-Path $env:USERPROFILE 'miniconda3\pythonw.exe'
$configPath = Join-Path $env:USERPROFILE '.ledger\remote\config.dpapi'
if (-not (Test-Path -LiteralPath $configPath)) { throw 'Provision the sealed local configuration first.' }
$action = New-ScheduledTaskAction -Execute $python -Argument "-B -m ledger.remote_agent --config `"$configPath`"" -WorkingDirectory $Runtime
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 20 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
Write-Output 'LedgerRemoteAgent registered as the current interactive user, without elevation.'
Write-Output 'Local stop: Stop-ScheduledTask -TaskName LedgerRemoteAgent'

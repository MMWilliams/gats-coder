param([switch]$Stop, [string]$SignIn)
$ErrorActionPreference = 'Stop'
if ($Stop) {
    Stop-ScheduledTask -TaskName LedgerRemoteAgent
    Write-Output 'Ledger Remote stopped. Start ledger-remote again to reconnect.'
    exit
}
$runtime = Join-Path $env:USERPROFILE '.ledger\remote\runtime'
$python = Join-Path $env:USERPROFILE 'miniconda3\python.exe'
if ($SignIn) {
    # Opens Ledger's persistent browser profile here, at the PC, for a one-time sign-in.
    Set-Location $runtime
    & $python -B -m ledger.remote_agent --config (Join-Path $env:USERPROFILE '.ledger\remote\config.dpapi') --sign-in $SignIn
    exit
}
$task = Get-ScheduledTask -TaskName LedgerRemoteAgent
if ($task.State -ne 'Running') { Start-ScheduledTask -TaskName LedgerRemoteAgent }
for ($attempt=0; $attempt -lt 10; $attempt++) {
    if ((Get-ScheduledTask -TaskName LedgerRemoteAgent).State -eq 'Running') { break }
    Start-Sleep -Milliseconds 250
    if ($attempt -eq 4) { Start-ScheduledTask -TaskName LedgerRemoteAgent }
}
if ((Get-ScheduledTask -TaskName LedgerRemoteAgent).State -ne 'Running') {
    throw 'Ledger agent did not start. Check the LedgerRemoteAgent scheduled task.'
}
$arguments = '-w new --size 100,54 new-tab --title "Ledger Remote - private pairing" --suppressApplicationTitle -d "' + $runtime + '" "' + $python + '" -B -m ledger.remote_pair'
Start-Process -FilePath 'wt.exe' -ArgumentList $arguments -WindowStyle Normal

param([switch]$Stop, [string]$SignIn, [switch]$Setup, [switch]$Open, [switch]$Keys)
$ErrorActionPreference = 'Stop'
if ($Stop) {
    Stop-ScheduledTask -TaskName LedgerRemoteAgent
    Write-Output 'Ledger Remote stopped. Start ledger-remote again to reconnect.'
    exit
}
$runtime = Join-Path $env:USERPROFILE '.ledger\remote\runtime'
$python = Join-Path $env:USERPROFILE 'miniconda3\python.exe'
$config = Join-Path $env:USERPROFILE '.ledger\remote\config.dpapi'
$data = Join-Path $env:USERPROFILE '.ledger\remote\data'
if ($SignIn) {
    # Opens Ledger's persistent browser profile here, at the PC, for a one-time sign-in.
    Set-Location $runtime
    & $python -B -m ledger.remote_agent --config $config --sign-in $SignIn
    exit
}

if ($Keys) {
    # Accounts need the owner's own sign-up; keys go in at a hidden prompt, each only once.
    Set-Location $runtime
    $services = @(
        @{Name = 'rentcast'; ApiHost = 'api.rentcast.io'; Page = 'https://www.rentcast.io/api'},
        @{Name = 'telnyx'; ApiHost = 'api.telnyx.com'; Page = 'https://portal.telnyx.com'}
    )
    foreach ($service in $services) {
        $name = $service.Name
        if ((& $python -B -c "import sys; from ledger import credentials; print(sys.argv[1] in credentials.stored())" $name).Trim() -eq 'True') {
            Write-Output "$name key already stored"
            continue
        }
        Write-Output "$name`: sign up on the page that just opened, create an API key, then paste it below."
        Start-Process $service.Page
        & $python -B -m ledger setup --key $name --host $service.ApiHost
        if ($LASTEXITCODE -ne 0) { Write-Output "$name key not stored. Run ledger-remote -Keys again when you have it." }
    }
    Set-Location $env:USERPROFILE
    exit
}

function Test-RelayCurrent([string]$relay, [string]$static) {
    # The relay serves its UI files verbatim, so matching hashes mean this build is live.
    foreach ($name in 'app.js', 'protocol.js') {
        $live = (Invoke-WebRequest -UseBasicParsing -Uri "$relay/$name").Content
        if ($live -is [string]) { $live = [Text.Encoding]::UTF8.GetBytes($live) }
        $sha = [Security.Cryptography.SHA256]::Create()
        $remote = [BitConverter]::ToString($sha.ComputeHash($live))
        $local = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes((Join-Path $static $name))))
        if ($remote -ne $local) { return $false }
    }
    return $true
}

if ($Setup) {
    # One step to activation. Every part checks its own state first, so re-running is safe.
    Set-Location $runtime
    $source = Join-Path $env:USERPROFILE 'gats-coder\.claude\worktrees\ledger-remote-control\remote'
    if (-not (Test-Path $source)) { $source = Join-Path $env:USERPROFILE 'gats-coder\remote' }
    $relay = (& $python -B -c "import sys; from ledger.remote_protocol import read_config; print(read_config(sys.argv[1])['url'].rstrip('/'))" $config).Trim()

    Write-Output '1/4 Relay'
    if (Test-RelayCurrent $relay (Join-Path $source 'app\static')) { Write-Output '    already current' }
    else {
        $unix = '/' + $source.Substring(0, 1).ToLower() + ($source.Substring(2) -replace '\\', '/')
        Push-Location (Join-Path $env:USERPROFILE 'teqri-cloud')
        try { & 'C:\Program Files\Git\bin\bash.exe' scripts/deploy-ssh.sh --site ledger --repo $unix --kind service --svc-app app.main:app }
        finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { throw 'Relay deploy failed.' }
        # The new release takes a minute to boot; the proxy answers 502 until it does.
        $deadline = (Get-Date).AddMinutes(3)
        do {
            Start-Sleep -Seconds 5
            try { $current = Test-RelayCurrent $relay (Join-Path $source 'app\static') } catch { $current = $false }
        } until ($current -or (Get-Date) -gt $deadline)
        if (-not $current) { throw 'Relay deploy did not take effect.' }
        Write-Output '    deployed'
    }

    Write-Output '2/4 Gmail app password'
    if ((& $python -B -c "from ledger import credentials; print('gmail' in credentials.stored())").Trim() -eq 'True') { Write-Output '    already stored' }
    else {
        Write-Output '    Create one named "Ledger" on the page that just opened, then paste it below.'
        Start-Process 'https://myaccount.google.com/apppasswords'
        & $python -B -m ledger setup --key gmail --host imap.gmail.com,smtp.gmail.com
        if ($LASTEXITCODE -ne 0) { throw 'Gmail app password not stored.' }
    }

    Write-Output '3/4 TextFree sign-in'
    if (Test-Path (Join-Path $data 'browser-profile')) { Write-Output '    profile exists (ledger-remote -SignIn <url> signs in again)' }
    else { & $python -B -m ledger.remote_agent --config $config --sign-in 'https://messages.textfree.com' }

    Write-Output '4/4 Scheduled jobs'
    $pending = Join-Path $data 'jobs.json.pending'
    if (Test-Path $pending) {
        foreach ($job in (Get-Content $pending -Raw | ConvertFrom-Json)) {
            Write-Output "    first run of $($job.name):"
            Push-Location $job.cwd
            try { & $job.argv[0] @($job.argv | Select-Object -Skip 1) }
            finally { Pop-Location }
            if ($LASTEXITCODE -ne 0) { throw "$($job.name) failed; fix it, then run ledger-remote -Setup again." }
        }
        Move-Item $pending (Join-Path $data 'jobs.json') -Force
        Write-Output '    enabled'
    } elseif (Test-Path (Join-Path $data 'jobs.json')) { Write-Output '    already enabled' }
    else { Write-Output '    none configured' }
    Write-Output "Done. Results arrive on $relay; pair below if this phone isn't paired yet."
    Set-Location $env:USERPROFILE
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
if ($Open) {
    # Incognito keeps the secret pairing link out of Chrome's history and sync.
    Set-Location $runtime
    $link = (& $python -B -c "from pathlib import Path; from ledger.remote_pair import pairing_link; from ledger.remote_protocol import read_config; print(pairing_link(read_config(Path.home() / '.ledger/remote/config.dpapi')))").Trim()
    Start-Process chrome "--incognito --new-window $link"
    exit
}
$arguments = '-w new --size 100,54 new-tab --title "Ledger Remote - private pairing" --suppressApplicationTitle -d "' + $runtime + '" "' + $python + '" -B -m ledger.remote_pair'
Start-Process -FilePath 'wt.exe' -ArgumentList $arguments -WindowStyle Normal

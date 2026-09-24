$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$statePath = Join-Path $project 'results\webui-state.json'
if (Test-Path $statePath) {
    $state = Get-Content $statePath -Raw | ConvertFrom-Json
    $body = @{token=$state.shutdown_token} | ConvertTo-Json
    try {
        $reply = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/internal/shutdown' -ContentType 'application/json' -Body $body -TimeoutSec 30
        if (!$reply.ok) { throw 'Web UI shutdown was not acknowledged.' }
        for ($i=0; $i -lt 40; $i++) {
            if (!(Get-Process -Id $state.pid -ErrorAction SilentlyContinue)) { break }
            Start-Sleep -Milliseconds 250
        }
        if (Get-Process -Id $state.pid -ErrorAction SilentlyContinue) { throw 'Web UI process did not exit.' }
        Write-Output 'Web UI stopped.'
    } catch {
        $listener = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object Port -eq 8765
        if ($listener) { throw "Web UI shutdown failed; unrelated listener was not killed: $_" }
    }
}
$status = & "$PSScriptRoot\status_bonsai2.ps1" | ConvertFrom-Json
if ($status.bonsai_status -eq 'ACTIVE') { & "$PSScriptRoot\release_vram.ps1" }
Write-Output 'Bonsai inference OFF.'

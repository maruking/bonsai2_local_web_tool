$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$statePath = Join-Path $project 'results\server-state.json'
if (!(Test-Path $statePath)) { Write-Output 'No owned server state.'; exit 0 }
$state = Get-Content $statePath -Raw | ConvertFrom-Json
$proc = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
if (!$proc) { Write-Output 'Server already stopped.'; exit 0 }
$recordedStart = ([datetime]$state.process_start_utc).ToUniversalTime()
if ($proc.Path -ne $state.runtime -or $proc.StartTime.ToUniversalTime().Ticks -ne $recordedStart.Ticks) { throw 'PID identity mismatch; refusing to stop another process.' }
Stop-Process -Id $proc.Id
Wait-Process -Id $proc.Id -ErrorAction SilentlyContinue
Write-Output 'Bonsai server stopped.'

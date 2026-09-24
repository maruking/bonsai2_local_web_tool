$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$resultDir = Join-Path $project 'results'
New-Item -ItemType Directory -Force -Path $resultDir | Out-Null
function Read-Gpu {
    $line = & nvidia-smi --query-gpu=name,memory.used,memory.free,memory.total --format=csv,noheader,nounits -i 0
    if ($LASTEXITCODE -ne 0) { throw 'nvidia-smi failed' }
    $parts = $line -split ',' | ForEach-Object { $_.Trim() }
    [ordered]@{name=$parts[0];used_mib=[int]$parts[1];free_mib=[int]$parts[2];total_mib=[int]$parts[3]}
}
$before = Read-Gpu
& "$PSScriptRoot\stop_bonsai2.ps1" | Out-Null
$state = Get-Content (Join-Path $resultDir 'server-state.json') -Raw | ConvertFrom-Json
$gone = $false
for ($i=0; $i -lt 40; $i++) {
    $candidate = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
    if (!$candidate) { $gone = $true; break }
    Start-Sleep -Milliseconds 250
}
if (!$gone) { throw 'Bonsai process still exists; VRAM release not confirmed.' }
Start-Sleep -Milliseconds 700
$after = Read-Gpu
$record = [ordered]@{measured_at=(Get-Date).ToUniversalTime().ToString('o');pid=$state.pid;
    process_exited=$gone;gpu_before=$before;gpu_after=$after;
    vram_released_mib=($before.used_mib-$after.used_mib);
    note='Board-wide nvidia-smi usage includes other GPU processes; a simultaneous workload can affect the difference.'}
$record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $resultDir 'last-vram-release.json')
$record | ConvertTo-Json -Depth 5

$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$statePath = Join-Path $project 'results\server-state.json'
$active = $false
if (Test-Path $statePath) {
    $state = Get-Content $statePath -Raw | ConvertFrom-Json
    $proc = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
    if ($proc) {
        $recordedStart = ([datetime]$state.process_start_utc).ToUniversalTime()
        $active = $proc.Path -eq $state.runtime -and $proc.StartTime.ToUniversalTime().Ticks -eq $recordedStart.Ticks
    }
}
$line = & nvidia-smi --query-gpu=name,memory.used,memory.free,memory.total --format=csv,noheader,nounits -i 0
if ($LASTEXITCODE -ne 0) { throw 'nvidia-smi failed' }
$parts = $line -split ',' | ForEach-Object { $_.Trim() }
[ordered]@{bonsai_status=$(if($active){'ACTIVE'}else{'OFF'});gpu_name=$parts[0];vram_used_mib=[int]$parts[1];
    vram_free_mib=[int]$parts[2];vram_total_mib=[int]$parts[3];server_pid=$(if($active){$state.pid}else{$null})} | ConvertTo-Json -Depth 3

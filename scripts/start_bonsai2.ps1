param(
    [ValidateSet(0,8192,16384,32768,65536,262144)][int]$Context = 0,
    [switch]$StressTest,
    [string]$Projector = ''
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$root = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path
$cfg = Get-Content (Join-Path $project 'config\baseline.json') -Raw | ConvertFrom-Json
if ($Context -eq 0) { $Context = [int]$cfg.context }
if ($Context -eq 262144 -and !$StressTest) { throw '262K requires explicit -StressTest.' }
if ($cfg.host -ne '127.0.0.1' -or $cfg.gpu_layers -lt 1) { throw 'Loopback binding and GPU offload are required.' }
$model = Join-Path $root $cfg.model
$runtime = Join-Path $root $cfg.runtime
if (!(Test-Path -LiteralPath $model -PathType Leaf)) { throw 'モデルを配置してください' }
if (!(Test-Path -LiteralPath $runtime -PathType Leaf)) { throw 'Pinned runtime missing. Run scripts\install_runtime.ps1.' }
$gpu = & nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv,noheader
if ($LASTEXITCODE -ne 0 -or ($gpu -join '') -notmatch 'RTX 4090') { throw 'RTX 4090 not detected.' }
$devices = & $runtime --list-devices 2>&1
if ($LASTEXITCODE -ne 0 -or ($devices -join '') -notmatch 'CUDA0.*RTX 4090') { throw "CUDA runtime unavailable: $devices" }
$listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
if ($listeners | Where-Object Port -eq $cfg.port) { throw "Port $($cfg.port) is occupied; no process was stopped." }
$logdir = Join-Path $locations.shared_root 'logs'
New-Item -ItemType Directory -Force -Path $logdir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$stdout = Join-Path $logdir "$stamp-ctx$Context.stdout.log"
$stderr = Join-Path $logdir "$stamp-ctx$Context.stderr.log"
$argsList = @('-m',('"{0}"' -f $model),'--host','127.0.0.1','--port',"$($cfg.port)",'--alias',$cfg.alias,
    '-c',"$Context",'-ngl',"$($cfg.gpu_layers)",'--device','CUDA0','--fit','off',
    '-b',"$($cfg.batch)",'-ub',"$($cfg.ubatch)",'-fa',$cfg.flash_attention,
    '-ctk',$cfg.cache_k,'-ctv',$cfg.cache_v,'-np',"$($cfg.parallel)",'--jinja','--reasoning',$cfg.reasoning,
    '--no-context-shift','--metrics','--cache-ram',"$($cfg.cache_ram_mib)",'--ctx-checkpoints',"$($cfg.context_checkpoints)",
    '--log-verbosity','4','--cors-origins','http://127.0.0.1:8080,http://localhost:8080')
if ($cfg.spec_type) {
    $argsList += @('--spec-type',$cfg.spec_type,'--spec-draft-n-min',"$($cfg.spec_draft_n_min)",
        '--spec-draft-n-max',"$($cfg.spec_draft_n_max)",'--spec-draft-p-min',"$($cfg.spec_draft_p_min)")
}
if ($Projector) {
    $Projector = (Resolve-Path -LiteralPath $Projector).Path
    $argsList += @('--mmproj',('"{0}"' -f $Projector),'--image-max-tokens','1024')
}
$before = & nvidia-smi
$before | Set-Content -Encoding utf8 (Join-Path $logdir "$stamp-gpu-before.txt")
$watch = [Diagnostics.Stopwatch]::StartNew()
$proc = Start-Process -FilePath $runtime -ArgumentList $argsList -WorkingDirectory (Split-Path $runtime) -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
$ready = $false
try {
    while ($watch.Elapsed.TotalSeconds -lt 240) {
        $proc.Refresh()
        if ($proc.HasExited) { throw "Runtime exited with $($proc.ExitCode). See $stderr" }
        try {
            $health = Invoke-RestMethod "http://127.0.0.1:$($cfg.port)/health" -TimeoutSec 2
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    if (!$ready) { throw "Startup timeout. See $stderr" }
    $log = Get-Content -LiteralPath $stderr -Raw
    $offloadLayers = if ($cfg.expected_offload_layers) { [int]$cfg.expected_offload_layers } else { 65 }
    if ($log -notmatch "offloaded $offloadLayers/$offloadLayers layers to GPU") { throw "Full $offloadLayers/$offloadLayers GPU offload was not confirmed." }
    $state = [ordered]@{pid=$proc.Id; process_start_utc=$proc.StartTime.ToUniversalTime().ToString('o'); context=$Context;
        launch_to_health_seconds=$watch.Elapsed.TotalSeconds; started_utc=(Get-Date).ToUniversalTime().ToString('o');
        runtime=$runtime; model=$model; projector=$Projector; command=('"{0}" {1}' -f $runtime,($argsList -join ' '));
        endpoint="http://127.0.0.1:$($cfg.port)/v1/"; stdout=$stdout; stderr=$stderr;
        gpu_idle=(& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)}
    $state | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 (Join-Path $project 'results\server-state.json')
    $state | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 (Join-Path $logdir "$stamp-startup.json")
    Write-Output "Ready: $($state.endpoint) | PID $($proc.Id) | context $Context | load $([math]::Round($watch.Elapsed.TotalSeconds,2)) s"
} catch {
    $failure = $_
    if (!$proc.HasExited) {
        Stop-Process -InputObject $proc
        [void]$proc.WaitForExit(5000)
    }
    & nvidia-smi | Set-Content -Encoding utf8 (Join-Path $logdir "$stamp-failure-gpu.txt")
    $failureLog = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
    if ($failureLog -match 'out of memory|cuda_error_out_of_memory|CUDA error:\s*2\b' -or $failure.Exception.Message -match 'out of memory') {
        throw "Bonsai GPU allocation failed (out of memory). See $stderr"
    }
    throw
}

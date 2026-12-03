param(
    [ValidateSet(0,8192,16384,32768,65536,262144)][int]$Context = 0,
    [switch]$StressTest,
    [string]$Projector = '',
    [string]$ModelId = '',
    [switch]$UseConfiguredProjector
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$root = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path
$cfg = Get-Content (Join-Path $project 'config\baseline.json') -Raw | ConvertFrom-Json
if ($ModelId) {
    $resolved = & (Join-Path $project '.venv/Scripts/python.exe') (Join-Path $project 'scripts/resolve_anima_model.py') $ModelId
    if ($LASTEXITCODE -ne 0) { throw 'Anima model approval or hash verification failed.' }
    $profile = $resolved | ConvertFrom-Json
    $cfg.expected_offload_layers = $profile.offload_layers
    $cfg.model = $profile.gguf
    $cfg.model_sha256 = $profile.sha256
    if ($profile.mtp -and $cfg.spec_type -ne 'draft-mtp') { throw 'Approved MTP launch settings are unavailable.' }
    if (!$profile.mtp) { $cfg.spec_type = $null }
    if ($Context -ne 0 -and $Context -ne [int]$cfg.context) { throw 'Anima profiles require the pinned Context.' }
    $approvedProjector = [string]$profile.projector_path
    if ($Projector -and $Projector -ne $approvedProjector) { throw 'Projector does not match the approved model.' }
    $Projector = $approvedProjector
}
if ($Context -eq 0) { $Context = [int]$cfg.context }
if ($Context -eq 262144 -and !$StressTest) { throw '262K requires explicit -StressTest.' }
if ($cfg.host -ne '127.0.0.1' -or $cfg.gpu_layers -lt 1) { throw 'Loopback binding and GPU offload are required.' }
$model = Join-Path $root $cfg.model
$runtime = Join-Path $root $cfg.runtime
if (!(Test-Path -LiteralPath $model -PathType Leaf)) { throw 'モデルを配置してください' }
if (!(Test-Path -LiteralPath $runtime -PathType Leaf)) { throw 'Pinned runtime missing. Run scripts\install_runtime.ps1.' }
$contextRequested = $PSBoundParameters.ContainsKey('Context')
if ($UseConfiguredProjector -and !$Projector -and !$ModelId) {
    $workbench = Get-Content (Join-Path $project 'config\workbench.json') -Raw | ConvertFrom-Json
    $Projector = Join-Path $root $workbench.projector
}
if ($Projector) { $Projector = (Resolve-Path -LiteralPath $Projector).Path }
$statePath = Join-Path $project 'results\server-state.json'
$mutex = [Threading.Mutex]::new($false, "Local\MARU.Bonsai.Start.$($cfg.port)")
$mutexHeld = $false
try {
    try { $mutexHeld = $mutex.WaitOne(15000) } catch [Threading.AbandonedMutexException] { $mutexHeld = $true }
    if (!$mutexHeld) { throw 'Bonsai is already starting. Wait for startup to finish.' }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $cfg.port -ErrorAction SilentlyContinue)
    if ($listeners.Count) {
        $saved = if (Test-Path -LiteralPath $statePath) { Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json }
        $existing = if ($saved) { Get-Process -Id $saved.pid -ErrorAction SilentlyContinue }
        if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne $cfg.host -or
            !$existing -or $listeners[0].OwningProcess -ne $existing.Id -or $existing.Path -ne $runtime -or
            $existing.StartTime.ToUniversalTime().Ticks -ne ([datetime]$saved.process_start_utc).ToUniversalTime().Ticks -or
            $saved.model -ne $model -or ($contextRequested -and $saved.context -ne $Context) -or
            ($Projector -and $saved.projector -ne $Projector)) {
            throw "Port $($cfg.port) is occupied by an unverified or incompatible listener."
        }
        $health = Invoke-RestMethod "http://127.0.0.1:$($cfg.port)/health" -TimeoutSec 3
        if ($health.status -ne 'ok') { throw 'The existing Bonsai listener is not ready.' }
        Write-Output "Bonsai already running: $($saved.endpoint) | PID $($existing.Id) | context $($saved.context)"
        return
    }
    $gpu = & nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv,noheader
    if ($LASTEXITCODE -ne 0 -or ($gpu -join '') -notmatch 'RTX 4090') { throw 'RTX 4090 not detected.' }
    $devices = & $runtime --list-devices 2>&1
    if ($LASTEXITCODE -ne 0 -or ($devices -join '') -notmatch 'CUDA0.*RTX 4090') { throw "CUDA runtime unavailable: $devices" }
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
        $ownedListeners = @(Get-NetTCPConnection -State Listen -LocalPort $cfg.port -ErrorAction SilentlyContinue)
        if ($ownedListeners.Count -ne 1 -or $ownedListeners[0].LocalAddress -ne $cfg.host -or $ownedListeners[0].OwningProcess -ne $proc.Id) {
            throw "The new Bonsai process does not exclusively own port $($cfg.port). See $stderr"
        }
        $log = Get-Content -LiteralPath $stderr -Raw
        $offloadLayers = if ($cfg.expected_offload_layers) { [int]$cfg.expected_offload_layers } else { 65 }
        if ($log -notmatch "offloaded $offloadLayers/$offloadLayers layers to GPU") { throw "Full $offloadLayers/$offloadLayers GPU offload was not confirmed." }
        $state = [ordered]@{pid=$proc.Id; process_start_utc=$proc.StartTime.ToUniversalTime().ToString('o'); context=$Context;
            launch_to_health_seconds=$watch.Elapsed.TotalSeconds; started_utc=(Get-Date).ToUniversalTime().ToString('o');
            mtp=[bool]$cfg.spec_type; runtime=$runtime; model=$model; model_id=$(if($ModelId){$ModelId}else{$cfg.model}); projector=$Projector; command=('"{0}" {1}' -f $runtime,($argsList -join ' '));
            endpoint="http://127.0.0.1:$($cfg.port)/v1/"; stdout=$stdout; stderr=$stderr;
            gpu_idle=(& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)}
        $state | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 $statePath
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
} finally {
    if ($mutexHeld) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}

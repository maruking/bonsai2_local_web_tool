param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$settings = Get-Content (Join-Path $project 'config\settings.json') -Raw | ConvertFrom-Json
if ($settings.webui_host -ne '127.0.0.1' -or $settings.webui_port -ne 8765) { throw 'Web UI must use 127.0.0.1:8765 in this launcher.' }
$url = 'http://127.0.0.1:8765/'
$app = Join-Path $project 'webui\app.py'
$listeners = @(Get-NetTCPConnection -State Listen -LocalPort $settings.webui_port -ErrorAction SilentlyContinue)
if ($listeners.Count) {
    $stateFile = Join-Path $project 'results\webui-state.json'
    $state = if (Test-Path -LiteralPath $stateFile) { Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json }
    $owner = if ($state) { Get-CimInstance Win32_Process -Filter "ProcessId = $([int]$state.pid)" }
    $appPattern = '(?:^|\s)"?' + [regex]::Escape($app) + '"?$'
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
        $listeners[0].OwningProcess -ne $state.pid -or !$owner -or
        $owner.Name -notmatch '^pythonw?\.exe$' -or $owner.CommandLine -notmatch $appPattern) {
        throw 'Web UI port 8765 is occupied by an unverified process.'
    }
    $response = Invoke-RestMethod ($url + 'api/status') -TimeoutSec 3
    if (!$response.version) { throw 'The existing Workbench listener did not return its status.' }
    Write-Output "Web UI already running: $url | PID $($owner.ProcessId) | Bonsai $($response.bonsai)"
    if (!$NoBrowser) { Start-Process $url }
    return
}
$baseline = Get-Content (Join-Path $project 'config\baseline.json') -Raw | ConvertFrom-Json
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$model = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path | Join-Path -ChildPath $baseline.model
if (!(Test-Path -LiteralPath $model -PathType Leaf)) { throw 'モデルを配置してください' }
$python = Join-Path $project '.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Dedicated Python venv missing. Run scripts\setup_tests.ps1.' }
$stdout = Join-Path $project 'data\webui.stdout.log'
$stderr = Join-Path $project 'data\webui.stderr.log'
New-Item -ItemType Directory -Force -Path (Join-Path $project 'data') | Out-Null
$proc = Start-Process -FilePath $python -ArgumentList ('"{0}"' -f $app) -WorkingDirectory $project -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
$ready = $false
for ($i=0; $i -lt 80; $i++) {
    $proc.Refresh()
    if ($proc.HasExited) { throw "Web UI exited. See $stderr" }
    try {
        $response = Invoke-RestMethod 'http://127.0.0.1:8765/api/status' -TimeoutSec 2
        if ($response.version) { $ready = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 250
}
if (!$ready) { throw "Web UI startup timed out. See $stderr" }
Write-Output "Web UI ready: $url | Bonsai $($response.bonsai)"
if (!$NoBrowser) { Start-Process $url }

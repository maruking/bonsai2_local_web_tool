$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$settings = Get-Content (Join-Path $project 'config\settings.json') -Raw | ConvertFrom-Json
if ($settings.webui_host -ne '127.0.0.1' -or $settings.webui_port -ne 8765) { throw 'Web UI must use 127.0.0.1:8765 in this launcher.' }
$baseline = Get-Content (Join-Path $project 'config\baseline.json') -Raw | ConvertFrom-Json
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$model = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path | Join-Path -ChildPath $baseline.model
if (!(Test-Path -LiteralPath $model -PathType Leaf)) { throw 'モデルを配置してください' }
$python = Join-Path $project '.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Dedicated Python venv missing. Run scripts\setup_tests.ps1.' }
$listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
if ($listeners | Where-Object Port -eq $settings.webui_port) { throw 'Web UI port 8765 is occupied. Existing process was not stopped.' }
# The Web UI waits on CPU; a previous owned inference process is unloaded first.
$status = & "$PSScriptRoot\status_bonsai2.ps1" | ConvertFrom-Json
if ($status.bonsai_status -eq 'ACTIVE') { & "$PSScriptRoot\release_vram.ps1" | Out-Null }
$stdout = Join-Path $project 'data\webui.stdout.log'
$stderr = Join-Path $project 'data\webui.stderr.log'
New-Item -ItemType Directory -Force -Path (Join-Path $project 'data') | Out-Null
$app = Join-Path $project 'webui\app.py'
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
if ($response.bonsai -ne 'OFF') { throw 'Inference remained ACTIVE after Web UI launch.' }
Write-Output "Web UI ready: http://127.0.0.1:8765/ | PID $($proc.Id) | Bonsai OFF"
Start-Process 'http://127.0.0.1:8765/'

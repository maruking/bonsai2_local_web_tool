param([switch]$StressTest)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$python = Join-Path $project '.venv\Scripts\python.exe'
$sizes = @(16384,32768,65536)
if ($StressTest) { $sizes += 262144 }
try {
    foreach ($size in $sizes) {
        & "$PSScriptRoot\stop_bonsai2.ps1"
        & "$PSScriptRoot\start_bonsai2.ps1" -Context $size -StressTest:$StressTest
        $target = [int]($size * 0.75)
        & $python "$PSScriptRoot\benchmark_bonsai2.py" --mode context --target-tokens $target
        if ($LASTEXITCODE -ne 0) { throw "Context $size benchmark failed; configuration was not reduced." }
    }
} finally {
    & "$PSScriptRoot\stop_bonsai2.ps1"
    & "$PSScriptRoot\start_bonsai2.ps1" -Context 8192
}

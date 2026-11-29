$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$root = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path
$bench = Join-Path $root 'runtimes\llama.cpp\prism-b10709-9a9394a-cuda13.3\llama-bench.exe'
$model = Join-Path $root 'Ternary-Bonsai-2-27B-PTQ1_0.gguf'
$profiles = @(
    @{name='baseline'; batch=512; ubatch=128; fa='on'; cache='f16'},
    @{name='batch1024'; batch=1024; ubatch=256; fa='on'; cache='f16'},
    @{name='q8kv'; batch=512; ubatch=128; fa='on'; cache='q8_0'},
    @{name='flash_off'; batch=512; ubatch=128; fa='off'; cache='f16'}
)
try {
    & "$PSScriptRoot\stop_bonsai2.ps1"
    foreach ($profile in $profiles) {
        $name = $profile.name
        $argsList = @('-m',('"{0}"' -f $model),'-ngl','99','-dev','CUDA0','-p','512','-n','128','-r','3','-o','json',
            '-b',"$($profile.batch)",'-ub',"$($profile.ubatch)",'-fa',$profile.fa,'-ctk',$profile.cache,'-ctv',$profile.cache)
        $record = @{profile=$profile;command=('"{0}" {1}' -f $bench,($argsList -join ' ')); gpu_before=(& nvidia-smi | Out-String)}
        $proc = Start-Process -FilePath $bench -ArgumentList $argsList -WindowStyle Hidden -PassThru -Wait -RedirectStandardOutput "$project\results\tuning-$name.json" -RedirectStandardError "$project\results\tuning-$name.stderr.log"
        $record.exit_code = $proc.ExitCode
        $record.gpu_after = (& nvidia-smi | Out-String)
        $record | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 "$project\results\tuning-$name-manifest.json"
        Write-Output "$name exit=$($proc.ExitCode)"
        if ($proc.ExitCode -ne 0) { throw "Tuning $name failed; see logs. No fallback applied." }
    }
} finally {
    & "$PSScriptRoot\start_bonsai2.ps1" -Context 8192
}

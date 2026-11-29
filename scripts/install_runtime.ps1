$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$locations = Get-Content (Join-Path $project 'config/storage/locations.json') -Raw | ConvertFrom-Json
$root = (Resolve-Path -LiteralPath $locations.model_runtime_root).Path
$tag = 'prism-b10709-9a9394a'
$release = Invoke-RestMethod "https://api.github.com/repos/PrismML-Eng/llama.cpp/releases/tags/$tag"
$dest = Join-Path $root "runtimes\llama.cpp\$tag-cuda13.3"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
foreach ($asset in ($release.assets | Where-Object name -match 'win-cuda-13.3-x64')) {
    $archive = Join-Path (Split-Path $dest) $asset.name
    if (!(Test-Path $archive)) { Invoke-WebRequest $asset.browser_download_url -OutFile $archive }
    if ((Get-FileHash $archive -Algorithm SHA256).Hash.ToLower() -ne $asset.digest.Replace('sha256:','')) { throw "Checksum mismatch: $archive" }
    Expand-Archive -LiteralPath $archive -DestinationPath $dest -Force
}
& (Join-Path $dest 'llama-server.exe') --list-devices

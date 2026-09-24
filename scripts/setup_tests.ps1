param([string]$PythonPath = 'C:\Users\maruk\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
if (!(Test-Path -LiteralPath $PythonPath)) { throw 'Pass -PythonPath with a working Python 3.10+ executable. No Python will be installed automatically.' }
& $PythonPath -m venv --without-pip (Join-Path $project '.venv')
if ($LASTEXITCODE -ne 0) { throw 'Dedicated venv creation failed; existing Python was not modified.' }
& (Join-Path $project '.venv\Scripts\python.exe') --version

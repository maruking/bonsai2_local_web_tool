$ErrorActionPreference = 'Stop'
$hostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Windows管理者としてPowerShellを開き、このスクリプトを実行してください。'
}
$content = [IO.File]::ReadAllText($hostsPath)
$active = $content -split "`r?`n" | Where-Object { $_ -notmatch '^\s*#' -and $_ -match '(^|\s)bonsai_local\.net(\s|$)' }
if ($active) {
    if ($active | Where-Object { $_ -match '^\s*127\.0\.0\.1\s+.*\bbonsai_local\.net\b' }) {
        Write-Output 'Already registered: bonsai_local.net -> 127.0.0.1'
        exit 0
    }
    throw "既存のbonsai_local.net設定があります。手動で内容を確認してください: $active"
}
$backup = "$hostsPath.maru-backup-$(Get-Date -Format yyyyMMddHHmmss)"
Copy-Item -LiteralPath $hostsPath -Destination $backup
[IO.File]::AppendAllText($hostsPath, "`r`n127.0.0.1 bonsai_local.net # MARU Local AI Workbench`r`n")
Write-Output "Registered: http://bonsai_local.net/ (hosts backup: $backup)"

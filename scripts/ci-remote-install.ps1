# Windows remote-install coverage: the installer's real default path (pip from GitHub at a tag) in an isolated folder.
# Time-bounded and retried; on failure prints git/pip diagnostics. Usage: powershell -NoProfile -File scripts\ci-remote-install.ps1 [-Ref v0.10.0]
param([string]$Ref = 'v0.10.0')
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'ci-net.ps1')
$root = Split-Path -Parent $PSScriptRoot
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('last7 remote ' + [guid]::NewGuid().ToString('N').Substring(0, 6))
New-Item -ItemType Directory -Path $work | Out-Null
$env:LAST7_HOME = Join-Path $work 'inst dir'; $env:LAST7_BIN = Join-Path $work 'bin dir'
$env:LAST7_REF = $Ref; $env:LAST7_SRC = ''
$self = (Get-Process -Id $PID).Path
$ok = $false
foreach ($i in 1..3) {
    Write-Host "== remote install $Ref (attempt $i of 3, 600s limit)"
    $c = Invoke-Bounded $self @('-NoProfile', '-File', "`"$(Join-Path $root 'scripts\install.ps1')`"") 600
    if ($c -eq 0 -and (& (Join-Path $env:LAST7_BIN 'last7.exe') --version) -eq "LAST7 $Ref") { $ok = $true; break }
    Write-Host "== diagnostics (attempt $i)"
    Invoke-Bounded 'git' @('--version') 30 | Out-Null
    Invoke-Bounded 'git' @('ls-remote', '--tags', 'https://github.com/vasabiiagent/last7.git', $Ref) 60 | Out-Null
    Invoke-Bounded 'python' @('-m', 'pip', '--version') 30 | Out-Null
    if ($i -lt 3) { Start-Sleep -Seconds (10 * $i) }
}
if (-not $ok) { throw "remote install of $Ref failed after 3 attempts (output above)" }
$env:LAST7_SRC = ''
& $self -NoProfile -File (Join-Path $root 'scripts\install.ps1') --uninstall
if ((Test-Path (Join-Path $env:LAST7_BIN 'last7.exe')) -or (Test-Path $env:LAST7_HOME)) { throw 'uninstall left files' }
Write-Host "remote install OK: $Ref"

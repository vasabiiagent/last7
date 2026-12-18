# CI-only helpers: every remote fetch is time-bounded, retried and prints the real tool output. Dot-source this file.
$PrevSha = '166741d9dfa488df11c76ca12ecb9639df6795f9'   # v0.9.0 commit the lifecycle upgrades from and rolls back to

function Invoke-Bounded([string]$File, [string[]]$ArgList, [int]$TimeoutSec) {
    $o = [System.IO.Path]::GetTempFileName(); $e = [System.IO.Path]::GetTempFileName()
    $p = Start-Process -FilePath $File -ArgumentList $ArgList -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
    $null = $p.Handle   # keeps the process handle so ExitCode is readable on PowerShell 5.1
    if ($p.WaitForExit($TimeoutSec * 1000)) { $code = $p.ExitCode }
    else { & taskkill /F /T /PID $p.Id *> $null; $code = 124; Write-Host "timed out after ${TimeoutSec}s: $File" }
    Get-Content -LiteralPath $o, $e -ErrorAction SilentlyContinue | Out-Host
    Remove-Item -LiteralPath $o, $e -Force -ErrorAction SilentlyContinue
    return $code
}

function Get-PinnedRelease([string]$Dest, [string]$Sha, [int]$Attempts = 3, [int]$TimeoutSec = 120) {
    foreach ($i in 1..$Attempts) {
        Remove-Item -LiteralPath $Dest -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "== fetch $Sha (attempt $i of $Attempts, ${TimeoutSec}s limit)"
        $c = Invoke-Bounded 'git' @('-c', 'http.lowSpeedLimit=1000', '-c', 'http.lowSpeedTime=30', 'clone', '--quiet', '--no-checkout', 'https://github.com/vasabiiagent/last7.git', "`"$Dest`"") $TimeoutSec
        if ($c -eq 0) {
            & git -C $Dest checkout --quiet $Sha 2>&1 | Out-Host
            if ($LASTEXITCODE -eq 0 -and ((& git -C $Dest rev-parse HEAD) -eq $Sha)) { return }
            Write-Host 'checkout or SHA verification failed'
        }
        if ($i -lt $Attempts) { Start-Sleep -Seconds (5 * $i) }
    }
    throw "could not fetch and verify $Sha after $Attempts attempts (git output above)"
}

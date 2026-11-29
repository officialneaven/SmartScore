param([switch]$NoBrowser, [int]$ScorePort = 8769, [int]$FrontendPort = 5174)
$ErrorActionPreference = 'Stop'
$scoreRoot = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $scoreRoot 'local_data\launcher'
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Read-Health([string]$Url) {
    try { return Invoke-RestMethod -Uri $Url -TimeoutSec 3 } catch { return $null }
}
function Start-ServiceChecked($Name, $Exe, $Arguments, $WorkingDirectory, $Port, $Health, $Verify) {
    $existing = Read-Health $Health
    if ($existing -and (& $Verify $existing)) { Write-Host "[ready] $Name on $Port"; return }
    if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
        throw "Port $Port is occupied by an unrecognized service. No process was stopped."
    }
    if (!(Test-Path -LiteralPath $Exe)) { throw "Missing runtime: $Exe" }
    $process = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $WorkingDirectory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs "$Name.out.log") -RedirectStandardError (Join-Path $logs "$Name.err.log")
    Set-Content -LiteralPath (Join-Path $logs "$Name.pid") -Value $process.Id
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        $value = Read-Health $Health
        if ($value -and (& $Verify $value)) { Write-Host "[started] $Name on $Port"; return }
        $process.Refresh()
        if ($process.HasExited) { throw "$Name exited. Read $logs\$Name.err.log" }
        Start-Sleep -Milliseconds 500
    }
    throw "$Name is not ready. Read $logs\$Name.err.log"
}
try {
    $env:SCORE_ENGINE_SESSION_DIR = Join-Path $scoreRoot 'sessions'
    $env:SCORE_ENGINE_DATA_DIR = Join-Path $scoreRoot 'local_data'
    $env:SCORELOCAL_MODELS_DIR = Join-Path $scoreRoot 'models'
    $env:SCORE_ENGINE_ORIGIN = "http://127.0.0.1:$ScorePort"
    $env:KIAM_BACKEND_ORIGIN = $env:SCORE_ENGINE_ORIGIN
    # Parent shells sometimes define DEBUG=release, which is not a Pydantic boolean.
    $env:DEBUG = 'false'
    $scorePython = Join-Path $scoreRoot '.venv\Scripts\python.exe'
    Start-ServiceChecked 'score' $scorePython "-m uvicorn server:app --host 127.0.0.1 --port $ScorePort" $scoreRoot $ScorePort "$env:SCORE_ENGINE_ORIGIN/openapi.json" { param($r) $r.info.title -match 'ScoreLocal' }
    $frontend = Join-Path $scoreRoot 'desktop'
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
    if (!(Test-Path -LiteralPath $vite)) { throw "Missing KiAm desktop dependencies. Run npm ci in $frontend." }
    Start-ServiceChecked 'frontend' $node ('"{0}" --host 127.0.0.1 --port {1} --strictPort' -f $vite,$FrontendPort) $frontend $FrontendPort "http://127.0.0.1:$FrontendPort/" { param($r) [string]$r -match '<div id="root"' }
    Write-Host "KiAm: http://localhost:$FrontendPort"
    Write-Host "Score:   http://localhost:$ScorePort"
    Write-Host "Logs:    $logs"
    if (!$NoBrowser) { Start-Process "http://localhost:$FrontendPort" }
    exit 0
} catch { Write-Error $_; exit 1 }

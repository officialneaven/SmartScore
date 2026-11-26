param([switch]$NoBrowser, [string]$DenoiseRoot = '', [int]$ScorePort = 8767, [int]$BackendPort = 8000, [int]$FrontendPort = 5173)
$ErrorActionPreference = 'Stop'
$scoreRoot = Split-Path -Parent $PSScriptRoot
if (!$DenoiseRoot) { $DenoiseRoot = Join-Path (Split-Path -Parent (Split-Path -Parent $scoreRoot)) 'Denoise' }
$DenoiseRoot = (Resolve-Path -LiteralPath $DenoiseRoot).Path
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
    $env:VITE_SCORE_ENGINE_ORIGIN = $env:SCORE_ENGINE_ORIGIN
    $env:VITE_BACKEND_ORIGIN = "http://127.0.0.1:$BackendPort"
    # Parent shells sometimes define DEBUG=release, which is not a Pydantic boolean.
    $env:DEBUG = 'false'
    $scorePython = Join-Path $scoreRoot '.venv\Scripts\python.exe'
    Start-ServiceChecked 'score' $scorePython "-m uvicorn server:app --host 127.0.0.1 --port $ScorePort" $scoreRoot $ScorePort "$env:SCORE_ENGINE_ORIGIN/openapi.json" { param($r) $r.info.title -match 'ScoreLocal' }
    $backend = Join-Path $DenoiseRoot 'backend'
    $denoisePython = Join-Path $backend 'venv\Scripts\python.exe'
    $venvConfig = Join-Path $backend 'venv\pyvenv.cfg'
    if ((Test-Path -LiteralPath $venvConfig) -and (Test-Path -LiteralPath $denoisePython)) {
        $config = Get-Content -LiteralPath $venvConfig -Raw
        $recorded = [regex]::Match($config, '(?m)^executable = (.+)$').Groups[1].Value.Trim()
        if ($recorded -and !(Test-Path -LiteralPath $recorded)) {
            $uv = Get-Command uv.exe -ErrorAction SilentlyContinue
            if (!$uv) { throw 'Denoise Python is missing. Install uv or recreate backend\venv with Python 3.11.' }
            $managed = (& $uv.Source python find 3.11).Trim()
            if (!$managed -or !(Test-Path -LiteralPath $managed)) { throw 'Could not locate a working Python 3.11 runtime.' }
            $config = [regex]::Replace($config, '(?m)^home = .*$', 'home = ' + (Split-Path -Parent $managed))
            $config = [regex]::Replace($config, '(?m)^executable = .*$', 'executable = ' + $managed)
            [System.IO.File]::WriteAllText($venvConfig, $config)
            Write-Host '[repaired] Denoise Python 3.11 runtime path'
        }
    }
    Start-ServiceChecked 'denoise' $denoisePython "-m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort" $backend $BackendPort "http://127.0.0.1:$BackendPort/health" { param($r) $r.status -eq 'healthy' }
    $frontend = Join-Path $DenoiseRoot 'frontend'
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
    if (!(Test-Path -LiteralPath $vite)) { throw "Missing Denoise frontend dependencies. Run npm ci in $frontend." }
    Start-ServiceChecked 'frontend' $node ('"{0}" --host 127.0.0.1 --port {1} --strictPort' -f $vite,$FrontendPort) $frontend $FrontendPort "http://127.0.0.1:$FrontendPort/" { param($r) [string]$r -match '<div id="root"' }
    Write-Host "Denoise: http://localhost:$FrontendPort"
    Write-Host "Score:   http://localhost:$ScorePort"
    Write-Host "Logs:    $logs"
    if (!$NoBrowser) { Start-Process "http://localhost:$FrontendPort" }
    exit 0
} catch { Write-Error $_; exit 1 }

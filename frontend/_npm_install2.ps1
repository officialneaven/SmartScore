$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'e:/Work Hold/KiAm/ScoreLocal_V5_2_macOS/frontend'
npm install --legacy-peer-deps
Write-Host "EXIT_CODE=$LASTEXITCODE" -ForegroundColor Green

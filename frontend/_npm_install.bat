@echo off
cd /d "e:\Work Hold\KiAm\ScoreLocal_V5_2_macOS\frontend"
npm install --legacy-peer-deps > npm_install.log 2>&1
echo DONE >> npm_install.log

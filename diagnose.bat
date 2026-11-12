@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist .venv (
    echo No .venv found. Run run_scorelocal.bat first.
    pause
    exit /b 1
)

set VENV_PY=.venv\Scripts\python.exe
if not exist "%VENV_PY%" (
    echo Virtual environment corrupted. Delete .venv and re-run run_scorelocal.bat
    pause
    exit /b 1
)

echo Running engine diagnostics...
"%VENV_PY%" check_engine.py
echo.
echo Diagnostic saved to: %cd%\logs\engine_diagnostic.json
echo.
if exist logs\engine_diagnostic.json (
    type logs\engine_diagnostic.json
)
pause

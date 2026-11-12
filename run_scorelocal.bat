@echo off
setlocal enabledelayedexpansion

:: ============================================================
:: ScoreLocal V5.2 - Windows Launcher (Robust Edition v2)
:: ============================================================
:: - Auto-detects Python 3.10-3.12
:: - Auto-detects FFmpeg (PATH or WinGet packages)
:: - Auto-adds venv\Scripts to PATH
:: - Uses direct venv python to avoid ExecutionPolicy issues
:: - Logs everything to logs\launcher.log
:: ============================================================

cd /d "%~dp0"

if not exist logs mkdir logs
if not exist models\separator mkdir models\separator
if not exist local_data mkdir local_data

set LOGFILE=logs\launcher.log
echo [LAUNCHER] Starting at %date% %time% > "%LOGFILE%"
echo [LAUNCHER] Working dir: %cd% >> "%LOGFILE%"

echo ====================================================
echo  ScoreLocal V5.2 - Windows local accuracy engine
echo ====================================================
echo.

:: ============================================================
:: [1/7] Detect Python 3.10-3.12
:: ============================================================
echo [1/7] Detecting Python...
echo [1/7] Detecting Python... >> "%LOGFILE%"

set "PY_EXE="
set "PY_VER="
set "PY_MINOR="

where python >nul 2>&1
if !errorlevel! equ 0 (
    for /f "tokens=2 delims= " %%a in ('python --version 2^>^&1') do set "PY_VER=%%a"
    for /f "tokens=2 delims=." %%a in ("!PY_VER!") do set "PY_MINOR=%%a"
    set "PY_EXE=python"
)

if "!PY_EXE!"=="" (
    where python3 >nul 2>&1
    if !errorlevel! equ 0 (
        for /f "tokens=2 delims= " %%a in ('python3 --version 2^>^&1') do set "PY_VER=%%a"
        for /f "tokens=2 delims=." %%a in ("!PY_VER!") do set "PY_MINOR=%%a"
        set "PY_EXE=python3"
    )
)

if "!PY_EXE!"=="" (
    where py >nul 2>&1
    if !errorlevel! equ 0 (
        for /f "tokens=2 delims= " %%a in ('py --version 2^>^&1') do set "PY_VER=%%a"
        for /f "tokens=2 delims=." %%a in ("!PY_VER!") do set "PY_MINOR=%%a"
        set "PY_EXE=py"
    )
)

if "!PY_EXE!"=="" (
    echo ERROR: Python 3.10-3.12 not found.
    echo Install from https://www.python.org/downloads/ and check "Add Python to PATH"
    pause
    exit /b 1
)

if !PY_MINOR! lss 10 (
    echo ERROR: Python !PY_VER! too old. Use 3.10-3.12.
    pause
    exit /b 1
)
if !PY_MINOR! gtr 12 (
    echo ERROR: Python !PY_VER! too new. Use 3.10-3.12.
    pause
    exit /b 1
)

echo [OK] Python !PY_VER! via !PY_EXE!
echo [OK] Python !PY_VER! via !PY_EXE! >> "%LOGFILE%"
echo.

:: ============================================================
:: [2/7] Check FFmpeg + ffprobe
:: ============================================================
echo [2/7] Checking FFmpeg...
echo [2/7] Checking FFmpeg... >> "%LOGFILE%"

where ffmpeg >nul 2>&1
if !errorlevel! neq 0 (
    :: Search WinGet packages
    echo [2/7] Not in PATH, searching WinGet packages...
    echo [2/7] Not in PATH, searching WinGet packages... >> "%LOGFILE%"
    for /f "delims=" %%d in ('dir /b /ad "C:\Users\%USERNAME%\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg*" 2^>nul') do (
        for /f "delims=" %%b in ('dir /b /ad "C:\Users\%USERNAME%\AppData\Local\Microsoft\WinGet\Packages\%%d\ffmpeg-*" 2^>nul') do (
            set "FFMPEG_BIN=C:\Users\%USERNAME%\AppData\Local\Microsoft\WinGet\Packages\%%d\%%b\bin"
            if exist "!FFMPEG_BIN!\ffmpeg.exe" (
                set "PATH=!FFMPEG_BIN!;!PATH!"
                echo [2/7] Found FFmpeg at !FFMPEG_BIN!
                echo [2/7] Found FFmpeg at !FFMPEG_BIN! >> "%LOGFILE%"
                goto :ffmpeg_found
            )
        )
    )
    :ffmpeg_found
    where ffmpeg >nul 2>&1
    if !errorlevel! neq 0 (
        echo ERROR: ffmpeg not found.
        echo Install: winget install Gyan.FFmpeg
        echo Or download from https://www.gyan.dev/ffmpeg/builds/ and add bin\ to PATH
        pause
        exit /b 1
    )
)

where ffprobe >nul 2>&1
if !errorlevel! neq 0 (
    echo ERROR: ffprobe not found.
    pause
    exit /b 1
)

for /f "tokens=3" %%a in ('ffmpeg -version ^| findstr /R /C:"^ffmpeg version"') do set FFVER=%%a
echo [OK] FFmpeg !FFVER!
echo [OK] FFmpeg !FFVER! >> "%LOGFILE%"
echo.

:: ============================================================
:: [3/7] Create isolated environment
:: ============================================================
echo [3/7] Creating isolated environment...
echo [3/7] Creating isolated environment... >> "%LOGFILE%"

if not exist .venv (
    echo [3/7] Creating venv...
    echo [3/7] Creating venv... >> "%LOGFILE%"
    !PY_EXE! -m venv .venv >> "%LOGFILE%" 2>&1
    if !errorlevel! neq 0 (
        echo ERROR: venv creation failed. Check %LOGFILE%
        pause
        exit /b 1
    )
) else (
    echo [3/7] venv exists.
    echo [3/7] venv exists. >> "%LOGFILE%"
)

set VENV_PY=.venv\Scripts\python.exe
if not exist "%VENV_PY%" (
    echo ERROR: venv python missing at %VENV_PY%
    pause
    exit /b 1
)

:: Add venv Scripts to PATH so audio-separator.exe is found
set "PATH=%cd%\.venv\Scripts;!PATH!"
echo [3/7] Added .venv\Scripts to PATH
echo [3/7] Added .venv\Scripts to PATH >> "%LOGFILE%"

echo [3/7] Upgrading pip...
"%VENV_PY%" -m pip install -U pip wheel setuptools >> "%LOGFILE%" 2>&1
echo.

:: ============================================================
:: [4/7] Install dependencies
:: ============================================================
echo [4/7] Installing dependencies...
echo [4/7] Installing dependencies... >> "%LOGFILE%"

"%VENV_PY%" -m pip install -r requirements.txt >> "%LOGFILE%" 2>&1
if !errorlevel! neq 0 (
    echo ERROR: pip install failed. Check %LOGFILE%
    pause
    exit /b 1
)
echo [OK] Dependencies installed
echo [OK] Dependencies installed >> "%LOGFILE%"
echo.

:: ============================================================
:: [5/7] Engine preflight
:: ============================================================
echo [5/7] Running engine preflight...
echo [5/7] Running engine preflight... >> "%LOGFILE%"

"%VENV_PY%" check_engine.py >> "%LOGFILE%" 2>&1
if !errorlevel! neq 0 (
    echo.
    echo ERROR: Preflight failed. Check logs\engine_diagnostic.json
    type logs\engine_diagnostic.json
    pause
    exit /b 1
)
echo [OK] Preflight passed
echo [OK] Preflight passed >> "%LOGFILE%"
echo.

:: ============================================================
:: [6/7] Prepare models
:: ============================================================
echo [6/7] Preparing model weights (first run downloads ~350 MB)...
echo [6/7] Preparing model weights... >> "%LOGFILE%"

"%VENV_PY%" prepare_models.py >> "%LOGFILE%" 2>&1
if !errorlevel! neq 0 (
    echo ERROR: Model prep failed. Check %LOGFILE%
    pause
    exit /b 1
)
echo [OK] Models ready
echo [OK] Models ready >> "%LOGFILE%"
echo.

:: ============================================================
:: [7/7] Start server
:: ============================================================
echo [7/7] Starting server on http://127.0.0.1:8765
echo [7/7] Starting server... >> "%LOGFILE%"
echo.
echo ====================================================
echo  ScoreLocal is running!
echo  Open: http://127.0.0.1:8765
echo  Press Ctrl+C to stop.
echo ====================================================
echo.

"%VENV_PY%" -m uvicorn server:app --host 127.0.0.1 --port 8765

echo [LAUNCHER] Server stopped at %date% %time% >> "%LOGFILE%"
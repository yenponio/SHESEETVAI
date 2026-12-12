@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" (
    "%PY%" -B run_ai.py %*
) else (
    python -B run_ai.py %*
)
if errorlevel 1 exit /b 1


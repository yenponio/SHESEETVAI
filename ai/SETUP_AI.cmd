@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv || exit /b 1
)
set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt || exit /b 1
if /i "%~1"=="cpu" goto check
if /i "%~1"=="cuda" (
    "%PY%" -m pip install -r requirements-cuda.txt
) else (
    "%PY%" -m pip install -r requirements-directml.txt
)
if errorlevel 1 echo Optional GPU setup failed. Continuing with PyTorch.
:check
"%PY%" -B run_ai.py --check


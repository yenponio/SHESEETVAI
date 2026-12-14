@echo off
setlocal
cd /d "%~dp0..\backend" || exit /b 1
set "GATE_PY=venv\Scripts\python.exe"
"%GATE_PY%" -c "import django, serial, psutil" >nul 2>&1
if not errorlevel 1 goto detect
rem The copied venv may still point to the original laptop's Python.
set "GATE_PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
set "PYTHONPATH=%CD%\venv\Lib\site-packages"
"%GATE_PY%" -c "import django, serial, psutil" || goto failed

:detect
set "GATE_PORT=%~1"
if defined GATE_PORT goto confirm
rem Enumerate Uno devices without opening the serial port.
for %%I in ("%GATE_PY%") do set "PATH=%%~dpI;%PATH%"
for /f "delims=" %%P in ('python.exe -c "from serial.tools.list_ports import comports; ports=[p.device for p in comports() if p.vid in (0x2341,0x2a03) and p.pid in (0x0043,0x0001)]; print(ports[0] if len(ports)==1 else '')"') do set "GATE_PORT=%%P"
if defined GATE_PORT goto confirm
echo Could not identify a single Uno. Check Device Manager and run START_GATE.cmd COMx with the correct port.
goto failed

:confirm
echo SHESEETVAI USB gate - %GATE_PORT%
echo.
echo Close Arduino Serial Monitor before continuing.
echo Keep the SHESEETVAI_GATE_TEST sketch (firmware folder) uploaded.
echo The bench motors MUST currently represent the CLOSED position.
echo Opening USB may reset the Uno; this starts a new gate session.
echo.
choice /c YN /m "Is this the gate port, with motors CLOSED and Serial Monitor closed?"
if not "%errorlevel%"=="1" exit /b 1
"%GATE_PY%" manage.py gate_bridge --port "%GATE_PORT%" --closed-reference
if errorlevel 1 goto failed
pause
exit /b 0

:failed
pause
exit /b 1

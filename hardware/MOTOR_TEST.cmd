@echo off
cd /d "%~dp0"
rem Bench check: turns both gate motors a short distance and back.
rem Usage: MOTOR_TEST.cmd            (uses COM5)
rem        MOTOR_TEST.cmd COM7
set "GATE_PORT=COM5"
if not "%~1"=="" set "GATE_PORT=%~1"
echo SHESEETVAI motor test - %GATE_PORT%
echo Close the gate bridge window and Arduino Serial Monitor first.
echo The motors WILL MOVE a short distance and return. Keep hands clear.
echo.
..\backend\venv\Scripts\python.exe firmware\motor_test.py %GATE_PORT%
echo.
echo When finished, start the gate again with START_GATE.cmd
pause

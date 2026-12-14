@echo off
cd /d "%~dp0..\backend"
venv\Scripts\python.exe manage.py send_violation_emails --watch
pause

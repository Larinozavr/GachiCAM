@echo off
cd /d "%~dp0"
if exist .venv rmdir /s /q .venv
echo .venv removed.
pause

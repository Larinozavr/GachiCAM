@echo off
setlocal
cd /d "%~dp0"
set PY=py -3.12
%PY% --version >nul 2>&1 || set PY=py -3
if not exist ".venv\Scripts\python.exe" (
  echo Creating .venv...
  %PY% -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat
python -m pip install -U pip >nul
python -m pip install -r requirements.txt || goto :fail
python main.py
goto :eof
:fail
echo.
echo ERROR. See messages above.
pause

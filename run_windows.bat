@echo off
setlocal

set "ROOT=%~dp0"
set "PYTHON=%ROOT%.venv\Scripts\python.exe"

cd /d "%ROOT%"

if not exist "%PYTHON%" (
    echo Virtual environment not found. Creating .venv...
    py -m venv "%ROOT%.venv"
)

echo Installing dependencies...
"%PYTHON%" -m pip install -r "%ROOT%requirements.txt"

echo Starting AAROGYA AI...
"%PYTHON%" "%ROOT%run_app.py"

endlocal

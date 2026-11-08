@echo off
REM TRADER INTELLIGENCE backend - Windows launcher (needs Python 3.11+ from python.org)
cd /d %~dp0backend
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || goto :err
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\pip install -r requirements.txt || goto :err
)
if not exist ..\.env (
  echo Missing .env - copy .env.example to .env and fill your keys.
  pause & exit /b 1
)
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("..\.env") do if not "%%B"=="" set "%%A=%%B"
echo Starting server on http://0.0.0.0:8000  (docs: http://localhost:8000/docs)
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
exit /b 0
:err
echo Setup failed. Make sure Python 3.11+ is installed and on PATH.
pause

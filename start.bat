@echo off
cd /d "%~dp0"
if not exist .twiggy312\Scripts\python.exe py -3.12 -m venv .twiggy312 || goto fail
.twiggy312\Scripts\python -c "import sys;sys.exit(sys.version_info[:2]!=(3,12))" || goto fail
.twiggy312\Scripts\python -m pip install -r requirements.txt || goto fail
.twiggy312\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-access-log
exit /b
:fail
echo Check your Python 3.12 environment.
pause

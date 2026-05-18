@echo off
echo Killing existing Python processes...
taskkill /f /im python.exe 2>nul
taskkill /f /im uvicorn.exe 2>nul
timeout /t 2 /nobreak >nul

echo Clearing __pycache__...
for /d /r %%d in (__pycache__) do @if exist "%%d" rd /s /q "%%d"

echo Starting uvicorn (no-reload mode)...
uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-reload

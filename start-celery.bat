@echo off
echo Killing existing Celery processes...
taskkill /f /im celery.exe 2>nul
timeout /t 2 /nobreak >nul

echo Starting Celery worker...
celery -A app.tasks worker --loglevel=INFO --pool=solo

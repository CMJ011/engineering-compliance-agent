@echo off
cd /d "%~dp0.."
python web\server.py --port 8765 --open
pause

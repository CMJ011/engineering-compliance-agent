@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set "PORT=%~1"
if "%PORT%"=="" set "PORT=8765"
python web\server.py --port %PORT% --open
if errorlevel 1 (
  echo.
  echo [错误] 启动失败：端口 %PORT% 可能已被另一个 web/server.py 占用或无法监听。
  echo 同一端口只允许一个服务；请关闭旧的服务窗口，或用其他端口运行本脚本。
  echo 本脚本不会自动结束其他进程。
  pause
  exit /b 1
)
pause

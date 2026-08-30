@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call Start_Kinnu.bat
if not exist ".venv\Scripts\python.exe" exit /b 1
set "VPY=%CD%\.venv\Scripts\python.exe"
for /f "tokens=2 delims=:" %%A in ('ipconfig ^| findstr /R /C:"IPv4 Address"') do set "LANIP=%%A"
set "LANIP=%LANIP: =%"
echo.
echo Kinnu on this PC: http://127.0.0.1:8000
if defined LANIP echo Kinnu on your Wi-Fi network: http://%LANIP%:8000
echo.
echo Keep this window open while using Kinnu.
start "Kinnu Browser" http://127.0.0.1:8000
"%VPY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000

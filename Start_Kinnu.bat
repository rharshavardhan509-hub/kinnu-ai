@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo ================================================
echo                    KINNU AI
echo          Advanced One-Click Windows Launcher
echo ================================================
echo.

set "PYEXE="
where py >nul 2>nul && set "PYEXE=py"
if not defined PYEXE where python >nul 2>nul && set "PYEXE=python"
if not defined PYEXE (
  echo Python not found. Installing Python 3.12 using winget...
  where winget >nul 2>nul || (echo winget is unavailable. Install Python 3.12 and run again.& pause & exit /b 1)
  winget install --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  set "PATH=%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python312\Scripts;%PATH%"
  if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PYEXE=%LocalAppData%\Programs\Python\Python312\python.exe"
  if not defined PYEXE where py >nul 2>nul && set "PYEXE=py"
  if not defined PYEXE where python >nul 2>nul && set "PYEXE=python"
)
if not defined PYEXE (echo Python could not be found.& pause & exit /b 1)

if not exist ".venv\Scripts\python.exe" "%PYEXE%" -m venv .venv
set "VPY=%CD%\.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check
"%VPY%" -m pip install -r requirements.txt --disable-pip-version-check
if not exist ".env" copy /y ".env.example" ".env" >nul

set "OLLAMA="
where ollama >nul 2>nul && set "OLLAMA=ollama"
if not defined OLLAMA if exist "%LocalAppData%\Programs\Ollama\ollama.exe" set "OLLAMA=%LocalAppData%\Programs\Ollama\ollama.exe"
if not defined OLLAMA if exist "%ProgramFiles%\Ollama\ollama.exe" set "OLLAMA=%ProgramFiles%\Ollama\ollama.exe"
if not defined OLLAMA (
  echo Ollama not found. Installing with winget...
  where winget >nul 2>nul || (echo winget unavailable. Install Ollama and run again.& pause & exit /b 1)
  winget install --id Ollama.Ollama --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LocalAppData%\Programs\Ollama\ollama.exe" set "OLLAMA=%LocalAppData%\Programs\Ollama\ollama.exe"
  if exist "%ProgramFiles%\Ollama\ollama.exe" set "OLLAMA=%ProgramFiles%\Ollama\ollama.exe"
)
if not defined OLLAMA (echo Ollama could not be located. Close this window and run again.& pause & exit /b 1)

start "Kinnu Ollama" /min "%OLLAMA%" serve
timeout /t 4 /nobreak >nul
"%OLLAMA%" pull llama3.2:3b
REM Vision model is optional but installed automatically when possible.
"%OLLAMA%" pull qwen2.5vl:3b

start "Kinnu Browser" http://127.0.0.1:8000
echo.
echo Kinnu is opening at http://127.0.0.1:8000
echo Keep this window open while using Kinnu.
echo.
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

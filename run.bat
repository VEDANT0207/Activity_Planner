@echo off
title SmartDay 2.0 — Personal Productivity Intelligence
color 0B

cd /d "%~dp0"

echo =====================================================================
echo         SMARTDAY 2.0 (FastAPI + Relational SQL + AI/ML)
echo =====================================================================
echo.

if not exist "backend\.env" (
    echo [INFO] Creating backend\.env from template...
    copy "backend\.env.example" "backend\.env" >nul
    echo [IMPORTANT] Please set your MySQL password in backend\.env
    echo.
)

echo [1/3] Checking Python environment...
call conda activate planner_env 2>nul
if errorlevel 1 (
    if exist "venv\Scripts\activate.bat" (
        echo [INFO] Activating virtual environment (venv)...
        call venv\Scripts\activate.bat
    )
)

python --version >nul 2>&1
if errorlevel 1 (
    color 0C
    echo [ERROR] Python is not installed or not in PATH!
    pause
    exit /b 1
)

python -c "import fastapi, uvicorn, sqlalchemy, pymysql, sklearn" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing FastAPI and ML dependencies...
    python -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        color 0C
        echo [ERROR] Package installation failed. Check internet connection.
        pause
        exit /b 1
    )
)

echo.
echo [2/3] Dependencies verified!
echo [3/3] Starting SmartDay 2.0 FastAPI Server & Launching Browser...
echo.
echo App URL:  http://127.0.0.1:5000
echo API Docs: http://127.0.0.1:5000/docs
echo Press Ctrl + C in this window to stop the server anytime.
echo =====================================================================
echo.

start /b "" cmd /c "ping 127.0.0.1 -n 3 >nul & start http://127.0.0.1:5000"

cd backend
python -m uvicorn app:app --host 127.0.0.1 --port 5000 --reload

if errorlevel 1 (
    color 0C
    echo.
    echo [ERROR] Server stopped unexpectedly. Review the trace above.
)

pause

@echo off
title Smart Daily Task Management System (SmartDay)
color 0B

:: Ensure working directory is always the project root
cd /d "%~dp0"

echo =====================================================================
echo           SMART DAILY TASK MANAGEMENT SYSTEM (SmartDay)
echo =====================================================================
echo.

:: 1. Ensure .env exists
if not exist "backend\.env" (
    echo [INFO] Creating backend\.env from template...
    copy "backend\.env.example" "backend\.env" >nul
    echo [IMPORTANT] Please make sure your MySQL password is set in backend\.env
    echo.
)

:: 2. Try activating Conda environment (planner_env) or venv if available
echo [1/3] Checking Python environment...
call conda activate planner_env 2>nul
if errorlevel 1 (
    if exist "venv\Scripts\activate.bat" (
        echo [INFO] Activating virtual environment (venv)...
        call venv\Scripts\activate.bat
    )
)

:: 3. Check if python is available
python --version >nul 2>&1
if errorlevel 1 (
    color 0C
    echo [ERROR] Python is not installed or not in PATH!
    echo Please install Python 3.9+ from https://www.python.org/
    pause
    exit /b 1
)

:: 4. Verify required packages (flask, pymysql)
python -c "import flask, pymysql" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing required packages...
    python -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        color 0C
        echo.
        echo [ERROR] Package installation failed.
        echo Please ensure you have internet access or run:
        echo     pip install -r backend\requirements.txt
        echo in your terminal.
        echo.
        pause
        exit /b 1
    )
)

echo.
echo [2/3] Dependencies verified!
echo [3/3] Starting Flask Web Server & Launching Browser...
echo.
echo Web URL: http://127.0.0.1:5000
echo (Your browser will launch automatically in 2 seconds)
echo Keep this window open while using the app. Press Ctrl + C to stop.
echo =====================================================================
echo.

:: Auto-launch default browser in parallel after 2 seconds
start /b "" cmd /c "ping 127.0.0.1 -n 3 >nul & start http://127.0.0.1:5000"

:: Start the Flask app
cd backend
python app.py

:: If python crashes, pause and show error instead of closing
if errorlevel 1 (
    color 0C
    echo.
    echo =====================================================================
    echo [ERROR] The server stopped unexpectedly.
    echo Review the error trace above.
    echo =====================================================================
)

pause

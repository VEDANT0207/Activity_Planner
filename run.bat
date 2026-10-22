@echo off
title Smart Daily Task Management System
color 0B

echo =====================================================================
echo           SMART DAILY TASK MANAGEMENT SYSTEM (SmartDay)
echo =====================================================================
echo.

:: Check if backend\.env exists, if not create from example
if not exist "backend\.env" (
    echo [INFO] Creating backend\.env from template...
    copy "backend\.env.example" "backend\.env" >nul
    echo [IMPORTANT] Please make sure your MySQL password is set in backend\.env
    echo.
)

:: Check if python is available
python --version >nul 2>&1
if errorlevel 1 (
    color 0C
    echo [ERROR] Python is not installed or not added to your system PATH!
    echo Please install Python 3.9+ from https://www.python.org/
    pause
    exit /b
)

:: Install requirements
echo [1/2] Checking and installing dependencies...
pip install -r backend\requirements.txt

echo.
echo [2/2] Starting Flask Web Server...
echo.
echo Application will be live at: http://127.0.0.1:5000
echo Press Ctrl + C in this window to stop the server anytime.
echo =====================================================================
echo.

cd backend
python app.py

pause

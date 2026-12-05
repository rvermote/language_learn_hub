@echo off
setlocal

:: 2. Check if .env exists
if not exist ".env" (
    echo Error: .env file not found.
    echo Please create a .env file with your GEMINI_API_KEY.
    pause
    exit /b 1
)

:: 3. Set up the Python virtual environment
if not exist "venv\" (
    echo Creating Python virtual environment...
    python -m venv venv
)

echo Activating virtual environment...
call venv\Scripts\activate

:: 4. Install/update Python dependencies
echo Installing Python dependencies...
pip install -r requirements.txt -q

:: 5. Run the Python script
echo Starting Korean Immersion Radio...
python main.py

pause
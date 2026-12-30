@echo off
cd /d "%~dp0"
python -c "import sys" 2>nul || (echo Python not found. & pause & exit /b)
python -c "import flask, requests" 2>nul || python -m pip install -r requirements.txt || (pause & exit /b)

if exist .env goto have_env
if exist keys.bat call keys.bat & goto have_keys

echo No .env or keys.bat found. Enter your credentials (press Enter to skip optional ones):
set /p "YT_KEY=YouTube API key: "
set /p "FB_APP_ID=Facebook App ID (Enter to skip): "
set /p "FB_APP_SECRET=Facebook App Secret (Enter to skip): "
> .env echo YT_KEY=%YT_KEY%
>> .env echo FB_APP_ID=%FB_APP_ID%
>> .env echo FB_APP_SECRET=%FB_APP_SECRET%
echo Saved credentials to .env (ignored by git).
goto ready

:have_keys
call keys.bat

:have_env
:ready
start "" /min cmd /c "timeout /t 3 >nul & start http://localhost:5000"
python app.py %*
pause

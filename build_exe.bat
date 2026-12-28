@echo off
rem Rebuilds Launcher.exe and DiabloGame.exe.
rem Only needed after changing launcher.py or requirements.txt.
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :failed
python tools\build_release.py || goto :failed
echo.
echo Done. Launcher.exe and DiabloGame.exe are ready.
pause
exit /b 0
:failed
echo.
echo The build failed. See the messages above.
pause
exit /b 1

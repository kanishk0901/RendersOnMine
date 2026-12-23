@echo off
setlocal
cd /d "%~dp0"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" (
    "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" -m rendersonmine --desktop
) else (
    py -3 -m rendersonmine --desktop
)
if errorlevel 1 pause

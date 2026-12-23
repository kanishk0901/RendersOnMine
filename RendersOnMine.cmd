@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m rendersonmine --desktop
) else if exist "local\buildenv\Scripts\python.exe" (
    "local\buildenv\Scripts\python.exe" -m rendersonmine --desktop
) else if defined VIRTUAL_ENV (
    "%VIRTUAL_ENV%\Scripts\python.exe" -m rendersonmine --desktop
) else if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" (
    "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" -m rendersonmine --desktop
) else (
    py -3 -m rendersonmine --desktop
)
if errorlevel 1 pause

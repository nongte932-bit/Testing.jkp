@echo off
cd /d "%~dp0"
echo Working folder: %cd%
echo.
if not exist jokpoon_timer.pyw (
  echo ERROR: jokpoon_timer.pyw was not found in this folder.
  echo Put this bat file and jokpoon_timer.pyw together in one normal folder. Do not run from inside a zip file.
  pause
  exit /b 1
)
set PY=py
%PY% --version >nul 2>&1
if errorlevel 1 (
  set PY=python
  %PY% --version >nul 2>&1
  if errorlevel 1 (
    echo ERROR: Python was not found.
    echo Install Python from python.org and tick Add Python to PATH, then run this again.
    pause
    exit /b 1
  )
)
echo Using: %PY%
%PY% --version
echo.
echo Installing PyInstaller - needs internet...
%PY% -m pip install --upgrade pyinstaller
if errorlevel 1 (
  echo ERROR: could not install PyInstaller. Check your internet connection.
  pause
  exit /b 1
)
echo.
echo Building...
%PY% -m PyInstaller --onedir --noconsole --name JokpoonTimer jokpoon_timer.pyw
if errorlevel 1 (
  echo ERROR: build failed. Read the messages above.
  pause
  exit /b 1
)
echo.
if exist "dist\JokpoonTimer\JokpoonTimer.exe" (
  echo SUCCESS! Output: %cd%\dist\JokpoonTimer\JokpoonTimer.exe
  explorer "dist\JokpoonTimer"
) else (
  echo Build finished but the output was not found. Check the messages above.
)
pause

@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0release\publish_private_repo.ps1"
if errorlevel 1 (
  echo.
  echo Private GitHub publication failed. Review the message above.
  pause
  exit /b 1
)
echo.
echo Private repository and pre-release completed.
pause

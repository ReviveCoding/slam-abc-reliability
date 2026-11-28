@echo off
setlocal
cd /d "%~dp0"
where pwsh.exe >nul 2>nul
if not errorlevel 1 (
  pwsh.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0release\publish_private_repo.ps1"
) else (
  powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0release\publish_private_repo.ps1"
)
if errorlevel 1 (
  echo.
  echo Private GitHub publication failed. Review the message above.
  pause
  exit /b 1
)
echo.
echo Private repository and pre-release completed.
pause

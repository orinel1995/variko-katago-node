@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\windows\bootstrap.ps1" %*
exit /b %errorlevel%

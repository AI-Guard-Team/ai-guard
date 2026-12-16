@echo off
rem Deney 3 - Aysenur: olcum gunu (ev aginda)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0locust-hazirlik.ps1" -Adim hepsi %*
echo.
pause

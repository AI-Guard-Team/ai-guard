@echo off
rem Deney 3 - Aysenur: bir kezlik kurulum ve deneme kosusu
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0locust-hazirlik.ps1" -Adim kurulum %*
echo.
pause

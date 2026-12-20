@echo off
rem Deney 3 - Yagmur: Masaustundeki deney3-sonuclar.zip ile analiz
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sunucu-hazirlik.ps1" -Adim analiz %*
echo.
pause

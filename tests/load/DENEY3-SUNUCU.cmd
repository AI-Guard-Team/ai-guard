@echo off
rem Deney 3 - Yagmur: sunucuyu hazirlar ve olcum boyunca isleme/bellek izler
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sunucu-hazirlik.ps1" -Adim basla %*
echo.
pause

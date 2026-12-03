@echo off
rem Doble clic: abre un selector de carpeta.
rem Arrastrar una carpeta encima: convierte esa carpeta.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0convert_to_hap.ps1" %*
pause

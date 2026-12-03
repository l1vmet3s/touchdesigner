@echo off
rem Instalador del detector de faceTrackGEN. Doble clic.
rem Opciones (desde cmd): install.bat -Force   recrea el entorno
rem                       install.bat -Cpu     torch sin CUDA
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause

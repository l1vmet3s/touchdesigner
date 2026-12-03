@echo off
rem Convertir a HAP con interfaz: abre la herramienta en el navegador.
rem La ventana de PowerShell queda minimizada; se cierra con el botón Cerrar de la página.
start "Convertir a HAP" /min powershell -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0hap_app.ps1" %*

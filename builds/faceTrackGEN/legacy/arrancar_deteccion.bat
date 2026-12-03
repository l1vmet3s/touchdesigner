@echo off
REM ============================================================
REM  Arrancador del detector de caras (DancersFaces)
REM  Doble clic para lanzar. Cierra la ventana o Ctrl+C para parar.
REM ============================================================

REM ---- EDITA ESTA RUTA con la carpeta del proyecto en este PC ----
set PROYECTO=C:\DancersFaces

REM ---- Dispositivo: 0 = GPU (club) | cpu = sin GPU (pruebas) ----
set DISPOSITIVO=0

cd /d "%PROYECTO%"
call venv\Scripts\activate

python face_detect_osc.py --source ndi --ndi-name TD-DETECT --device %DISPOSITIVO% --model yolov12n-face.pt

echo.
echo El detector se ha detenido. Pulsa una tecla para cerrar.
pause >nul

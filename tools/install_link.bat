@echo off
rem Instala la libreria de Ableton Link (LinkPython-extern, 385 KB) que usa beatsyncCTRL para ser master de tempo.
rem Se instala UNA vez por ordenador, en  Documentos\l1vmet3s_av\pylibs  (no toca la carpeta de TouchDesigner,
rem no necesita administrador). Necesita internet solo esta vez.
rem Uso: doble clic. Si TouchDesigner no esta en la ruta por defecto:  install_link.bat "D:\TD\bin\python.exe"
setlocal
set "PY=%~1"
if "%PY%"=="" set "PY=C:\Program Files\Derivative\TouchDesigner\bin\python.exe"
if not exist "%PY%" (
  echo No encuentro el Python de TouchDesigner en:
  echo   %PY%
  echo Arrastra python.exe de la carpeta bin de TouchDesigner sobre este archivo, o pasalo como argumento.
  pause
  exit /b 1
)
set "DEST=%USERPROFILE%\Documents\l1vmet3s_av\pylibs"
if not exist "%DEST%" mkdir "%DEST%"
echo Instalando LinkPython-extern en %DEST% ...
"%PY%" -I -m pip install --only-binary=:all: --target "%DEST%" --no-warn-script-location --disable-pip-version-check LinkPython-extern
if errorlevel 1 (
  echo.
  echo La instalacion ha fallado. Revisa la conexion a internet y vuelve a probar.
  pause
  exit /b 1
)
echo.
echo Hecho. En beatsyncCTRL, activa Link (pagina Sync): Link Status debe pasar a "On".
echo Si usas otra carpeta, ponla en Link Library Folder.
pause

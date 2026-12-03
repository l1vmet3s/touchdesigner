# faceTrackGEN — instalar en otro ordenador

Pensado para el PC del club (Windows + NVIDIA). Unos 10 minutos, casi todo esperando la descarga.

## Qué llevar
- La carpeta **`tools/facedetect`** entera (scripts, emojis demo, instalador; los modelos los baja el instalador).
  **Sin** la subcarpeta `.venv`: se crea allí.
- **`tox/GEN/faceTrackGEN.tox`**.

Puedes ponerlas donde quieras (p. ej. `D:\Visuales\facedetect`). Si luego mueves la carpeta,
vuelve a ejecutar el instalador.

## Instalar
1. Doble clic en **`install.bat`** (dentro de `facedetect`).
2. Si no hay Python 3.12, pregunta si instalarlo: responde `s`.
3. Espera. Con GPU NVIDIA descarga ~3 GB (torch con CUDA).
4. Al final verás una lista con **OK / FALLO** y `Listo.` en verde.
   El resumen queda en `install_report.txt`.

El instalador:
- elige CUDA 12.8 / 12.6 / 11.8 según el driver NVIDIA (o CPU si no hay NVIDIA),
- baja los tres modelos YOLO de sus autores si no están en `models` (17 MB),
- se puede repetir sin miedo: reutiliza lo que ya está bien,
- guarda la ruta de la carpeta en la variable de usuario `FACETRACK_HOME`, que el módulo usa
  cuando **Detector Folder** e **Image Folder** están vacíos.

Opciones (desde una ventana de `cmd` en la carpeta):
```
install.bat -Force    recrea el entorno desde cero
install.bat -Cpu      instala sin CUDA (pruebas en un portátil sin NVIDIA)
```

## Usar en TouchDesigner
1. Arrastra `faceTrackGEN.tox` al proyecto y conecta el vídeo (Switch de cámaras) a su entrada.
2. Página **Transport** → **Check Installation**. En **Status** debe salir
   `check OK · GPU … · 3/3 modelos · Spout · NDI`.
3. Página **Detector** → **Run**. Status: `ok · face · spout`, Latency 2–3, FPS 25–30.

## Si algo falla
| Status / síntoma | Qué hacer |
|---|---|
| `sin Detector Folder: ejecuta …install.bat` | No se ejecutó el instalador en esta máquina, o pon la ruta a mano en Detector Folder |
| `falta …python.exe` | El `.venv` no existe o se copió de otra máquina: `install.bat -Force` |
| `check con FALLOS · SIN GPU` | Driver NVIDIA ausente o antiguo: actualizarlo y `install.bat -Force` |
| `esperando vídeo (spout "TD-DETECT")` | No llega imagen a la entrada del módulo, o hay **otro faceTrackGEN** con el mismo Source Name |
| `caído …, reinicio en N s` | Mira `facetrack.log` en la carpeta del detector |
| El OSC no llega (FPS 0 con Status ok) | Firewall de Windows: permitir TouchDesigner y Python en redes privadas |
| Sin emojis | Image Folder vacío usa `overlays_demo`; para los tuyos, pon tu carpeta de PNG |

Dos `faceTrackGEN` a la vez: cada uno con su **Source Name**, **Data Port** y **Control Port**.

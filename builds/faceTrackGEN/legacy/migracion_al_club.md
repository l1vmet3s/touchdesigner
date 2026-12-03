# Migración al ordenador del club

Guía para montar el sistema de detección de caras en el PC del club (MSI Katana, RTX 4060). El objetivo: que una vez instalado, arrancar todo sea **abrir TouchDesigner y hacer doble clic en un `.bat`**, sin tocar código.

---

## 1. Qué llevarte del estudio

Copia a un USB o a la nube:

- El proyecto de TouchDesigner: tu archivo **`.toe`**.
- La carpeta del detector con: **`face_detect_osc.py`**, **`list_cameras.py`**, **`arrancar_deteccion.bat`** y el modelo **`yolov12n-face.pt`**.
- Los tres shaders de respaldo: **`face_frame_original.frag`**, **`face_frame_grid.frag`**, **`face_lines_plexus.frag`**. (Ya van dentro del `.toe`, pegados en sus GLSL TOP, pero llevarlos sueltos no está de más.)

**NO copies la carpeta `venv`.** Esa se vuelve a crear en el club (guarda rutas de esta máquina y no funcionaría allí).

---

## 2. Instalar Python en el club

> Recomendación: en el club instala **Python 3.11 o 3.12**, no la 3.9. El código es idéntico, pero esas versiones se llevan mejor con la GPU (torch + CUDA) y con `cyndilib`. Marca **"Add to PATH"** al instalar.

Comprueba en un Símbolo del sistema (cmd, no PowerShell):
```
py --list
```
Debe aparecer la 3.11 o 3.12.

---

## 3. Crear el entorno y las librerías

Crea una carpeta para el proyecto (p. ej. `C:\DancersFaces`), copia ahí los archivos del punto 1, y en un **cmd**:

```
cd /d "C:\DancersFaces"
py -3.12 -m venv venv
venv\Scripts\activate
```

(Cuando veas `(venv)` delante, sigue.)

### 3a. PyTorch con GPU (lo más importante para el rendimiento)

Para usar la RTX 4060 hay que instalar torch **con CUDA**, y **antes** que ultralytics (si no, se instala la versión lenta de CPU). Mira en https://pytorch.org/get-started/locally/ el comando actual para tu CUDA; suele ser algo como:

```
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
```

Comprueba que ve la GPU:
```
python -c "import torch; print(torch.cuda.is_available())"
```
Tiene que decir **`True`**. Si dice `False`, repasa drivers de NVIDIA / versión de CUDA antes de seguir.

### 3b. El resto de librerías

```
pip install ultralytics python-osc opencv-python cyndilib
```

`cyndilib` necesita que el **runtime de NDI** esté en el sistema. En el club ya lo tendréis por usar NDI con las OBSBOT; si no, instala **NDI Tools**.

---

## 4. Entrada de las cámaras en TouchDesigner

Abre el `.toe`. Lo único que cambia respecto al estudio es **de dónde sale el vídeo**: en casa era la webcam; en el club son las tres OBSBOT por NDI.

1. Crea (o reusa) tres **NDI In TOP**, uno por OBSBOT. En cada uno, parámetro **Source Name**, elige la cámara correspondiente de la lista NDI.
2. Conéctalos a las entradas del **Switch** (en lugar del Video Device In de la webcam).
3. El **Switch** sigue siendo tu selector de cámara (su parámetro **Index**: 0, 1, 2).
4. El resto de la red queda **igual**: Switch → NDI Out (`TD-DETECT`) y Switch → entrada de los shaders. El script ni se entera del cambio, porque sigue leyendo `TD-DETECT`.

Asegúrate de que el **NDI Out TOP** mantiene el **Source Name** exactamente `TD-DETECT`.

---

## 5. El arrancador (`.bat`)

Abre `arrancar_deteccion.bat` con el Bloc de notas y ajusta:

- La **ruta** de la carpeta (la del punto 3).
- Que use la **GPU**: `--device 0` (en el estudio era `--device cpu`).

Guárdalo. A partir de ahí, arrancar el detector es **doble clic** en ese `.bat`.

---

## 6. Orden de arranque en cada sesión

1. Abre el proyecto **TouchDesigner** (`.toe`). Empieza a emitir `TD-DETECT` por NDI.
2. Doble clic en **`arrancar_deteccion.bat`**. El script se conecta a `TD-DETECT`, detecta y manda las caras por OSC.
3. En TD, las caras empiezan a aparecer recortadas con su marco.

(Si lanzas el `.bat` antes de abrir TD, el script espera unos segundos buscando la fuente; con que abras TD a tiempo, la encuentra.)

---

## 7. Verificaciones rápidas si algo no va

- **El script no encuentra el NDI** → ¿TD está abierto y el NDI Out se llama `TD-DETECT`? ¿El Switch está enviando una entrada con imagen?
- **`torch.cuda.is_available()` da False** → drivers NVIDIA / versión de CUDA de torch.
- **El OSC In DAT en TD no se llena** → suele ser el **firewall de Windows**. Permite el acceso a TD y a Python, o revisa el puerto **7000**.
- **Va lento aun con GPU** → en el `.bat`, baja la resolución de inferencia añadiendo `--imgsz 512` (menos preciso con caras pequeñas, pero más rápido). El umbral de detección se ajusta con `--conf` (p. ej. `--conf 0.4`).

---

## 8. Ajustes en vivo desde cabina (recordatorio)

Todo se toca en la página **Vectors 1** de cada GLSL TOP, sin tocar código:

- **Marco**: `uColor` (color) y primer valor de `uParams` (grosor en px).
- **Aire alrededor de la cara (padding)**: en el shader de posición original va en `uHead` (3er valor); en el grid, en `uParams` (4º valor).
- **Grid**: `uGrid` = columnas, filas, separación.
- **Líneas Plexus**: `uColor` (color), `uLine` = grosor, distancia de conexión, opacidad.
- **Selector de cámara**: parámetro **Index** del Switch.

---

## Notas

- El `venv` se recrea en cada máquina; no se copia.
- Estudio (CPU, `--device cpu`) y club (GPU, `--device 0`) usan el **mismo** código; solo cambia ese flag y la fuente de vídeo dentro de TD.
- Si quieres acelerar también el portátil del estudio (RTX 3060), puedes instalar ahí torch con CUDA igual que en el punto 3a.

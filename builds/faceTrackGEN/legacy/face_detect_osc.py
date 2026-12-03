#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
face_detect_osc.py
==================
Detecta caras (modelo YOLO-face) y las TRACKEA con IDs persistentes, enviando
las cajas a TouchDesigner por OSC. La inferencia corre aqui, en un proceso
aparte, asi que NO bloquea el render de TouchDesigner.

Lee el video de:
  - una WEBCAM         -> para probar todo el pipeline hoy mismo, sin NDI.
  - una fuente NDI     -> en produccion, el "TD-DETECT" que reenvia TD con la
                          camara que tengas seleccionada en el Switch TOP.

PROTOCOLO OSC (lo que recibe TouchDesigner):
  Direccion: /faces
  Args:      count, luego [id, xc, yc, w, h] por cada cara
  Coordenadas normalizadas 0..1, centro + tamano, origen ARRIBA-IZQUIERDA
  (mismo espacio que espera el shader face_frame_original.frag).

  Se envia tambien /faces 0 cuando no hay caras, para que TD limpie.

Uso rapido:
  # 1) prueba con la webcam del portatil y ventana de debug:
  python face_detect_osc.py --source webcam --show

  # 2) produccion, leyendo el NDI que reenvia TD:
  python face_detect_osc.py --source ndi --ndi-name TD-DETECT --device 0
"""

import argparse
import time
import numpy as np

from pythonosc.udp_client import SimpleUDPClient
from ultralytics import YOLO


# ===========================================================================
#  FUENTES DE VIDEO  (interfaz comun: read() -> frame BGR uint8 HxWx3, o None)
# ===========================================================================
class VideoSource:
    def read(self):
        raise NotImplementedError

    def close(self):
        pass


class WebcamSource(VideoSource):
    """Webcam local via OpenCV. cv2 ya entrega BGR, que es lo que quiere YOLO."""
    def __init__(self, index=0, width=1280, height=720):
        import cv2
        self.cv2 = cv2
        # CAP_DSHOW evita el arranque lento de la webcam en Windows.
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise RuntimeError(f"No pude abrir la webcam #{index}")

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        self.cap.release()


class NDISource(VideoSource):
    """Recibe una fuente NDI cuyo nombre CONTENGA 'name_contains'.
    Asi da igual como se llame la camara real: TD reenvia la activa con el
    nombre fijo 'TD-DETECT' y este script siempre lee esa."""
    def __init__(self, name_contains="TD-DETECT", timeout=15.0):
        from cyndilib.finder import Finder
        from cyndilib.receiver import Receiver
        from cyndilib.video_frame import VideoFrameSync
        from cyndilib.wrapper.ndi_recv import RecvColorFormat, RecvBandwidth

        self.finder = Finder()
        self.finder.open()

        source = self._find_source(name_contains, timeout)
        if source is None:
            raise RuntimeError(
                f"No encontre ninguna fuente NDI que contenga '{name_contains}'. "
                f"Comprueba que TD esta enviando el NDI Out con ese nombre."
            )
        print(f"Conectado a NDI: {source.name}")

        self.receiver = Receiver(
            color_format=RecvColorFormat.RGBX_RGBA,   # llega como RGBA
            bandwidth=RecvBandwidth.highest,
        )
        self.vf = VideoFrameSync()
        self.receiver.frame_sync.set_video_frame(self.vf)
        self.receiver.set_source(source)

    def _find_source(self, name_contains, timeout):
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.finder.wait_for_sources(1.0)
            names = list(self.finder.get_source_names())
            for n in names:
                if name_contains.lower() in n.lower():
                    return self.finder.get_source(n)
            if names:
                print("Fuentes NDI visibles (esperando TD-DETECT):", names)
            time.sleep(0.2)
        return None

    def read(self):
        self.receiver.frame_sync.capture_video()
        xres, yres = self.vf.get_resolution()
        if xres <= 0 or yres <= 0 or self.vf.get_data_size() <= 0:
            return None
        # get_array() entrega los bytes RGBA planos; lo formamos a HxWx4.
        arr = np.asarray(self.vf.get_array(), dtype=np.uint8).reshape(yres, xres, 4)
        # RGBA -> BGR (descarta alpha, invierte R<->B) para alimentar a YOLO.
        bgr = arr[:, :, [2, 1, 0]]
        return np.ascontiguousarray(bgr)

    def close(self):
        try:
            self.finder.close()
        except Exception:
            pass


# ===========================================================================
#  DEBUG opcional: dibuja las cajas e IDs en una ventana
# ===========================================================================
def draw_debug(cv2, frame, faces):
    h, w = frame.shape[:2]
    for (fid, xc, yc, bw, bh) in faces:
        x1 = int((xc - bw / 2) * w); y1 = int((yc - bh / 2) * h)
        x2 = int((xc + bw / 2) * w); y2 = int((yc + bh / 2) * h)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 180), 2)
        cv2.putText(frame, f"id {fid}", (x1, max(0, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 180), 1, cv2.LINE_AA)
    cv2.imshow("face_detect_osc (q para salir)", frame)
    return cv2.waitKey(1) & 0xFF == ord("q")


# ===========================================================================
#  MAIN
# ===========================================================================
def main():
    ap = argparse.ArgumentParser(description="YOLO-face + tracking -> OSC a TouchDesigner")
    ap.add_argument("--source", choices=["webcam", "ndi"], default="webcam")
    ap.add_argument("--ndi-name", default="TD-DETECT", help="Subcadena del nombre NDI a leer")
    ap.add_argument("--cam-index", type=int, default=0, help="Indice de webcam")
    ap.add_argument("--model", default="yolov11n-face.pt", help="Ruta al modelo YOLO-face")
    ap.add_argument("--osc-ip", default="127.0.0.1")
    ap.add_argument("--osc-port", type=int, default=7000)
    ap.add_argument("--conf", type=float, default=0.35, help="Umbral de confianza")
    ap.add_argument("--imgsz", type=int, default=640, help="Resolucion de inferencia")
    ap.add_argument("--max-faces", type=int, default=64, help="Tope de caras por frame")
    ap.add_argument("--device", default="0", help="'0' = GPU CUDA, 'cpu' = CPU")
    ap.add_argument("--show", action="store_true", help="Ventana de debug con cv2")
    args = ap.parse_args()

    print(f"Cargando modelo: {args.model} (device={args.device})")
    model = YOLO(args.model)

    client = SimpleUDPClient(args.osc_ip, args.osc_port)
    print(f"Enviando OSC -> {args.osc_ip}:{args.osc_port}")

    src = WebcamSource(args.cam_index) if args.source == "webcam" else NDISource(args.ndi_name)
    cv2 = src.cv2 if (args.show and args.source == "webcam") else None
    if args.show and cv2 is None:
        import cv2 as _cv2
        cv2 = _cv2

    # Para medir fps real de inferencia.
    t_last, frames, fps = time.time(), 0, 0.0

    print("En marcha. Ctrl+C para salir.")
    try:
        while True:
            frame = src.read()
            if frame is None:
                time.sleep(0.005)
                continue

            results = model.track(
                frame,
                persist=True,                 # mantiene IDs entre frames
                conf=args.conf,
                imgsz=args.imgsz,
                tracker="bytetrack.yaml",     # tracker incluido en ultralytics
                device=args.device,
                verbose=False,
            )
            r = results[0]

            faces = []
            if r.boxes is not None and len(r.boxes) > 0:
                xywhn = r.boxes.xywhn.cpu().numpy()          # [N,4] centro+tamano normalizado
                confs = r.boxes.conf.cpu().numpy()           # [N]
                if r.boxes.id is not None:
                    ids = r.boxes.id.cpu().numpy().astype(int)
                else:
                    ids = np.full(len(xywhn), -1, dtype=int)  # aun sin track asignado
                # Las mas fiables primero, por si capamos con --max-faces.
                for k in np.argsort(-confs)[: args.max_faces]:
                    xc, yc, bw, bh = xywhn[k]
                    faces.append((int(ids[k]), float(xc), float(yc), float(bw), float(bh)))

            # Mensaje OSC: count + [id, xc, yc, w, h] * count
            osc_args = [len(faces)]
            for f in faces:
                osc_args += [f[0], f[1], f[2], f[3], f[4]]
            client.send_message("/faces", osc_args)

            # FPS de inferencia (informativo)
            frames += 1
            if time.time() - t_last >= 1.0:
                fps = frames / (time.time() - t_last)
                t_last, frames = time.time(), 0
                print(f"\rcaras: {len(faces):3d}   infer fps: {fps:5.1f}", end="")

            if args.show:
                if draw_debug(cv2, frame.copy(), faces):
                    break

    except KeyboardInterrupt:
        print("\nSaliendo...")
    finally:
        src.close()
        if args.show and cv2 is not None:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

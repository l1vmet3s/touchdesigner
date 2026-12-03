#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
list_cameras.py
===============
Lista las camaras del sistema: nombre, indice y si entregan imagen o salen
negras. Sirve para saber que numero pasarle a --cam-index sin ir probando.

Uso:
  # (opcional, para ver los NOMBRES de las camaras)
  pip install pygrabber

  python list_cameras.py
"""

import cv2


def get_names():
    """Nombres de las camaras por orden de indice (solo Windows, via pygrabber)."""
    try:
        from pygrabber.dshow_graph import FilterGraph
        return FilterGraph().get_input_devices()
    except Exception:
        return None


def probe(index):
    """Abre una camara y mira si entrega imagen. Devuelve (abre?, brillo_medio)."""
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        return None
    ok, bright = False, 0.0
    for _ in range(5):                 # descartar los primeros frames (warmup)
        r, frame = cap.read()
        if r and frame is not None:
            ok = True
            bright = float(frame.mean())
    cap.release()
    return (ok, bright)


def main():
    names = get_names()
    print("\nBuscando camaras...\n")

    if names is not None:
        print("Dispositivos detectados (por orden de indice):")
        for i, n in enumerate(names):
            print(f"  indice {i}: {n}")
        print()
        max_check = max(len(names), 4)
    else:
        print("(pygrabber no instalado: muestro solo indices, sin nombres.\n"
              " Para ver los nombres:  pip install pygrabber )\n")
        max_check = 6

    print("Probando cuales entregan imagen:")
    for i in range(max_check):
        label = names[i] if (names and i < len(names)) else f"indice {i}"
        res = probe(i)
        if res is None:
            print(f"  indice {i} ({label}): no se abre")
            continue
        ok, bright = res
        if not ok:
            print(f"  indice {i} ({label}): abre pero no da frames")
        elif bright < 5:
            print(f"  indice {i} ({label}): imagen NEGRA (brillo {bright:.0f})  ->  probablemente virtual / sin senal")
        else:
            print(f"  indice {i} ({label}): IMAGEN OK (brillo {bright:.0f})  <-  USA ESTE")
    print()


if __name__ == "__main__":
    main()

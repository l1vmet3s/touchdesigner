#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_env.py — diagnóstico del detector de faceTrackGEN
Lo usan install.ps1 (al terminar) y el botón Check del módulo.

Imprime una línea por comprobación y, al final, una línea JSON que empieza por
'RESULT ' con el resumen (la lee FaceTrackExt para el Status del panel).
Código de salida: 0 si todo lo imprescindible está bien, 1 si no.
"""
import json
import sys
import time
from pathlib import Path

# Con la salida redirigida a archivo, Windows usa cp1252: forzar UTF-8.
try:
	sys.stdout.reconfigure(encoding='utf-8')
except Exception:
	pass

HERE = Path(__file__).resolve().parent
MODELS = ('yolov12n-face.pt', 'yolo11n.pt', 'yolo11n-pose.pt')
res = {'python': sys.version.split()[0]}
ok_all = True


def line(name, ok, info=''):
	print('%-10s %s  %s' % (name, 'OK  ' if ok else 'FALLO', info), flush=True)


# torch + GPU
try:
	import torch
	cuda = torch.cuda.is_available()
	gpu = torch.cuda.get_device_name(0) if cuda else ''
	res.update(torch=torch.__version__, cuda=cuda, gpu=gpu)
	line('torch', True, '%s · %s' % (torch.__version__, ('GPU ' + gpu) if cuda else 'SIN GPU (irá en CPU)'))
except Exception as e:
	res.update(torch=None, cuda=False)
	line('torch', False, repr(e))
	ok_all = False

# ultralytics + modelos (carga e inferencia en blanco)
try:
	import numpy as np
	from ultralytics import YOLO
	dev = 0 if res.get('cuda') else 'cpu'
	blank = np.zeros((480, 640, 3), np.uint8)
	loaded = []
	for m in MODELS:
		p = HERE / 'models' / m
		if not p.is_file():
			line('modelo', False, 'falta ' + m)
			ok_all = False
			continue
		t0 = time.perf_counter()
		YOLO(str(p)).predict(blank, device=dev, verbose=False)
		loaded.append(m)
		line('modelo', True, '%s (%.1f s)' % (m, time.perf_counter() - t0))
	res['models'] = loaded
except Exception as e:
	res['models'] = []
	line('ultralytics', False, repr(e))
	ok_all = False

# Spout (transporte recomendado)
try:
	import SpoutGL
	r = SpoutGL.SpoutReceiver()
	spout = bool(r.createOpenGL())
	r.closeOpenGL()
	res['spout'] = spout
	line('spout', spout, '' if spout else 'no pude crear el contexto OpenGL')
	ok_all &= spout
except Exception as e:
	res['spout'] = False
	line('spout', False, repr(e))
	ok_all = False

# NDI (opcional: necesita el runtime de NDI instalado)
try:
	from cyndilib.finder import Finder
	f = Finder()
	f.open()
	f.close()
	res['ndi'] = True
	line('ndi', True, 'opcional')
except Exception as e:
	res['ndi'] = False
	line('ndi', False, 'opcional, sin runtime NDI: %r' % e)

# OSC
try:
	import pythonosc  # noqa: F401
	res['osc'] = True
	line('osc', True)
except Exception as e:
	res['osc'] = False
	line('osc', False, repr(e))
	ok_all = False

res['ok'] = bool(ok_all)
print('RESULT ' + json.dumps(res, ensure_ascii=False), flush=True)
sys.exit(0 if ok_all else 1)

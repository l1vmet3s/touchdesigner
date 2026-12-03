#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
facetrack.py — detector externo de faceTrackGEN
================================================
Proceso aparte (no bloquea TouchDesigner). Lo lanza y vigila el propio módulo.

  TD ──(NDI o Spout: vídeo con nº de frame grabado en la esquina)──> facetrack
  TD <──────────── OSC /ft/faces, /ft/status ──────────────────────  facetrack
  TD ──────────── OSC /ft/ctl/* (target, conf, imgsz, max, active, quit) ──>

OSC hacia TD (puerto --data-port):
  /ft/faces   frame count [id xc yc w h conf] * count
              coords normalizadas 0..1, centro + tamaño, origen ARRIBA-IZQUIERDA.
              frame = nº de frame que TD grabó en la imagen (-1 si no se pudo leer).
  /ft/status  fps infer_ms target transport source_ok   (≈ 1 vez por segundo)

OSC desde TD (puerto --ctl-port):
  /ft/ctl/target s (face|body|head)   /ft/ctl/conf f   /ft/ctl/imgsz i
  /ft/ctl/max i   /ft/ctl/active i   /ft/ctl/device s   /ft/ctl/quit
"""

import argparse
import sys
import threading
import time
from pathlib import Path

import numpy as np
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

# Con la salida redirigida a facetrack.log, Windows usa cp1252: forzar UTF-8.
try:
	sys.stdout.reconfigure(encoding='utf-8')
except Exception:
	pass

HERE = Path(__file__).resolve().parent
MODELS = {
	'face': HERE / 'models' / 'yolov12n-face.pt',
	'body': HERE / 'models' / 'yolo11n.pt',
	'head': HERE / 'models' / 'yolo11n-pose.pt',
}

# Sello de frame: 16 bits en celdas de STAMP_CELL px en la fila superior izquierda.
STAMP_BITS = 16
STAMP_CELL = 8


def log(*a):
	print(time.strftime('%H:%M:%S'), *a, flush=True)


# ===========================================================================
#  Estado de control (lo modifica el hilo OSC, lo lee el bucle principal)
# ===========================================================================
class Control:
	def __init__(self, args):
		self.lock = threading.Lock()
		self.target = args.target
		self.conf = args.conf
		self.imgsz = args.imgsz
		self.max = args.max
		self.device = args.device
		self.active = True
		self.quit = False

	def snapshot(self):
		with self.lock:
			return (self.target, self.conf, self.imgsz, self.max, self.device, self.active, self.quit)


def start_control_server(ctl, port):
	d = Dispatcher()

	def setter(attr, cast):
		def h(_addr, *a):
			if not a:
				return
			try:
				v = cast(a[0])
			except (TypeError, ValueError):
				log('ctl: valor inválido', attr, a)
				return
			if attr == 'target' and v not in MODELS:
				log('ctl: target desconocido', v)
				return
			with ctl.lock:
				setattr(ctl, attr, v)
			log('ctl:', attr, '=', v)
		return h

	d.map('/ft/ctl/target', setter('target', str))
	d.map('/ft/ctl/conf', setter('conf', float))
	d.map('/ft/ctl/imgsz', setter('imgsz', int))
	d.map('/ft/ctl/max', setter('max', int))
	d.map('/ft/ctl/device', setter('device', str))
	d.map('/ft/ctl/active', setter('active', lambda x: bool(int(x))))

	def on_quit(_addr, *a):
		with ctl.lock:
			ctl.quit = True
		log('ctl: quit')
	d.map('/ft/ctl/quit', on_quit)

	srv = ThreadingOSCUDPServer(('127.0.0.1', port), d)
	threading.Thread(target=srv.serve_forever, daemon=True).start()
	log('control OSC escuchando en 127.0.0.1:%d' % port)
	return srv


# ===========================================================================
#  Fuentes de vídeo: read() -> (frame BGR uint8 HxWx3, es_nuevo) o (None, False)
# ===========================================================================
class NDISource:
	def __init__(self, name):
		from cyndilib.finder import Finder
		from cyndilib.receiver import Receiver
		from cyndilib.video_frame import VideoFrameSync
		from cyndilib.wrapper.ndi_recv import RecvBandwidth, RecvColorFormat

		self.name = name
		self.finder = Finder()
		self.finder.open()
		src = None
		t0 = time.time()
		while src is None and time.time() - t0 < 5.0:
			self.finder.wait_for_sources(0.5)
			for n in self.finder.get_source_names():
				if name.lower() in n.lower():
					src = self.finder.get_source(n)
					break
		if src is None:
			self.finder.close()
			raise RuntimeError('NDI: no encuentro ninguna fuente que contenga "%s"' % name)
		log('NDI conectado:', src.name)
		self.receiver = Receiver(color_format=RecvColorFormat.BGRX_BGRA, bandwidth=RecvBandwidth.highest)
		self.vf = VideoFrameSync()
		self.receiver.frame_sync.set_video_frame(self.vf)
		self.receiver.set_source(src)
		self.last_ts = None

	def read(self):
		self.receiver.frame_sync.capture_video()
		xres, yres = self.vf.get_resolution()
		if xres <= 0 or yres <= 0 or self.vf.get_data_size() <= 0:
			return None, False
		ts = self.vf.get_timestamp_posix()
		new = ts != self.last_ts
		self.last_ts = ts
		arr = np.asarray(self.vf.get_array(), dtype=np.uint8).reshape(yres, xres, 4)
		return arr[:, :, :3], new

	def close(self):
		try:
			self.finder.close()
		except Exception:
			pass


class SpoutSource:
	GL_BGRA = 0x80E1

	def __init__(self, name):
		import SpoutGL
		self.r = SpoutGL.SpoutReceiver()
		if not self.r.createOpenGL():
			raise RuntimeError('Spout: no pude crear el contexto OpenGL')
		self.r.setReceiverName(name)
		self.name = name
		self.buf = None
		self.shape = None
		log('Spout esperando emisor:', name)

	def read(self):
		ok = self.r.receiveImage(self.buf, self.GL_BGRA, False, 0)
		if self.r.isUpdated():
			w, h = self.r.getSenderWidth(), self.r.getSenderHeight()
			self.buf = bytearray(w * h * 4)
			self.shape = (h, w, 4)
			log('Spout conectado: %s %dx%d' % (self.name, w, h))
			return None, False
		if not ok or self.buf is None:
			return None, False
		if not self.r.isFrameNew():
			return None, False
		arr = np.frombuffer(self.buf, dtype=np.uint8).reshape(self.shape)
		return arr[:, :, :3], True

	def close(self):
		try:
			self.r.releaseReceiver()
			self.r.closeOpenGL()
		except Exception:
			pass


def open_source(kind, name):
	return NDISource(name) if kind == 'ndi' else SpoutSource(name)


# ===========================================================================
#  Sello de frame (lo graba stamp_frame en TD) y modo Head
# ===========================================================================
def read_stamp(frame):
	"""Lee los 16 bits de la fila superior. -1 si no parece un sello válido."""
	h, w = frame.shape[:2]
	if w < STAMP_BITS * STAMP_CELL or h < STAMP_CELL:
		return -1
	c = STAMP_CELL // 2
	val = 0
	for b in range(STAMP_BITS):
		px = frame[c, b * STAMP_CELL + c]
		lum = int(px[0]) + int(px[1]) + int(px[2])
		if 120 < lum < 645:          # gris: no es un sello limpio
			return -1
		if lum >= 645:
			val |= (1 << b)
	return val


def head_boxes(r, maxn):
	"""Caja de cabeza desde keypoints COCO (0 nariz, 1-2 ojos, 3-4 orejas)."""
	out = []
	if r.boxes is None or r.keypoints is None or len(r.boxes) == 0:
		return out
	ih, iw = r.orig_shape
	kp = r.keypoints.data.cpu().numpy()            # [N,17,3] px
	bx = r.boxes.xywh.cpu().numpy()
	cf = r.boxes.conf.cpu().numpy()
	ids = r.boxes.id.cpu().numpy().astype(int) if r.boxes.id is not None else np.full(len(bx), -1)
	for k in np.argsort(-cf)[:maxn]:
		pts = kp[k, :5]
		vis = pts[pts[:, 2] > 0.3]
		if len(vis) >= 2:
			cx, cy = vis[:, 0].mean(), vis[:, 1].mean()
			span = max(vis[:, 0].max() - vis[:, 0].min(), vis[:, 1].max() - vis[:, 1].min())
			size = max(span * 1.8, bx[k, 2] * 0.25)
		else:                                       # sin cara visible: franja alta del cuerpo
			size = bx[k, 2] * 0.45
			cx, cy = bx[k, 0], bx[k, 1] - bx[k, 3] * 0.5 + size * 0.6
		w, h = size, size * 1.2
		out.append((int(ids[k]), float(cx / iw), float(cy / ih), float(w / iw), float(h / ih), float(cf[k])))
	return out


def plain_boxes(r, maxn):
	out = []
	if r.boxes is None or len(r.boxes) == 0:
		return out
	xywhn = r.boxes.xywhn.cpu().numpy()
	cf = r.boxes.conf.cpu().numpy()
	ids = r.boxes.id.cpu().numpy().astype(int) if r.boxes.id is not None else np.full(len(xywhn), -1)
	for k in np.argsort(-cf)[:maxn]:
		xc, yc, w, h = xywhn[k]
		out.append((int(ids[k]), float(xc), float(yc), float(w), float(h), float(cf[k])))
	return out


# ===========================================================================
#  MAIN
# ===========================================================================
def main():
	ap = argparse.ArgumentParser(description='faceTrackGEN detector')
	ap.add_argument('--transport', choices=['ndi', 'spout'], default='ndi')
	ap.add_argument('--source-name', default='TD-DETECT')
	ap.add_argument('--target', choices=list(MODELS), default='face')
	ap.add_argument('--conf', type=float, default=0.35)
	ap.add_argument('--imgsz', type=int, default=640)
	ap.add_argument('--max', type=int, default=64)
	ap.add_argument('--device', default='0', help="'0' = GPU, 'cpu' = CPU")
	ap.add_argument('--data-port', type=int, default=7000)
	ap.add_argument('--ctl-port', type=int, default=7001)
	args = ap.parse_args()

	from ultralytics import YOLO   # import tardío: el arranque de torch tarda

	ctl = Control(args)
	start_control_server(ctl, args.ctl_port)
	out = SimpleUDPClient('127.0.0.1', args.data_port)
	log('enviando a TD en 127.0.0.1:%d' % args.data_port)

	model, model_target = None, None
	src, src_ok, last_frame_t = None, False, 0.0
	t_stat, n_stat, infer_acc, fps, infer_ms = time.time(), 0, 0.0, 0.0, 0.0

	while True:
		target, conf, imgsz, maxn, device, active, quit_ = ctl.snapshot()
		if quit_:
			break

		# Modelo (se recarga al cambiar de target: tracker nuevo, ids limpios)
		if model_target != target:
			log('cargando modelo', MODELS[target].name)
			model = YOLO(str(MODELS[target]))
			model_target = target

		# Fuente de vídeo con reconexión
		if src is None:
			try:
				src = open_source(args.transport, args.source_name)
				last_frame_t = time.time()
			except Exception as e:
				log('fuente no disponible:', e)
				src = None
				src_ok = False
				out.send_message('/ft/status', [0.0, 0.0, target, args.transport, 0])
				time.sleep(1.0)
				continue

		frame, new = src.read()
		now = time.time()
		if frame is None or not new:
			if now - last_frame_t > 3.0 and src_ok:
				log('sin frames desde hace 3 s')
				src_ok = False
			if now - last_frame_t > 10.0:
				log('reabriendo fuente')
				src.close()
				src = None
			time.sleep(0.002)
		else:
			last_frame_t = now
			src_ok = True
			if active:
				stamp = read_stamp(frame)
				t0 = time.perf_counter()
				kw = {'classes': [0]} if target == 'body' else {}
				r = model.track(np.ascontiguousarray(frame), persist=True, conf=conf, imgsz=imgsz,
								tracker='bytetrack.yaml', device=device, verbose=False, **kw)[0]
				infer_acc += (time.perf_counter() - t0) * 1000.0
				boxes = head_boxes(r, maxn) if target == 'head' else plain_boxes(r, maxn)
				msg = [stamp, len(boxes)]
				for b in boxes:
					msg += list(b)
				out.send_message('/ft/faces', msg)
				n_stat += 1

		if now - t_stat >= 1.0:
			dt = now - t_stat
			fps = n_stat / dt
			infer_ms = infer_acc / n_stat if n_stat else 0.0
			out.send_message('/ft/status', [float(fps), float(infer_ms), target, args.transport, int(src_ok)])
			t_stat, n_stat, infer_acc = now, 0, 0.0

	log('saliendo')
	if src is not None:
		src.close()


if __name__ == '__main__':
	try:
		main()
	except KeyboardInterrupt:
		pass
	except Exception as e:
		log('ERROR FATAL:', repr(e))
		raise

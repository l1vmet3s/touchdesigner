# engine de cutoutFX: recorta la persona con MODNet (cv2.dnn, CPU) en un hilo que no toca nada de TouchDesigner.
#   tick(comp)   cada frame (Execute DAT tick): vigila la foto por su miniatura y recoge el resultado
#   cut(comp)    recorta ya lo que haya en in1 (botón Cut)
#   draw(top)    cook del Script TOP cut: copia el último resultado (color sin fondo + alfa, sin premultiplicar)
# El modelo va en el VFS del COMP (modnet16.bin, ver pack_model.py): no hay archivos ni procesos fuera.
import hashlib, json, threading, zlib
from collections import OrderedDict
import cv2
import numpy as np

S = {}             # estado por COMP: aquí y no en el storage, que viaja en el .toe
MODEL = {}         # bytes del modelo ya abierto y última red
LOCK = threading.Lock()
SETTLE = 6         # lecturas seguidas iguales de la miniatura para dar la foto por quieta
MOVING = 90        # frames sin quedarse quieta para avisar
KEEP = 8           # recortes guardados en memoria


# ---- sin TouchDesigner ------------------------------------------------------
def _unpack(b):
	n = int.from_bytes(b[:4], 'little')
	h = json.loads(bytes(b[4:4 + n]).decode())
	d = zlib.decompress(bytes(b[4 + n:]))
	count = sum(l for _, l in h['reg'])
	w = np.frombuffer(d, np.uint8, offset=h['size'] - count).view(np.float16).astype(np.float32).view(np.uint8)
	rest = np.frombuffer(d, np.uint8, count=h['size'] - count)
	out = np.empty(h['size'], np.uint8)
	p = q = r = 0
	for a, l in h['reg']:
		out[p:a] = rest[q:q + a - p]
		q += a - p
		out[a:a + l] = w[r:r + l]
		r += l
		p = a + l
	out[p:] = rest[q:]
	return out, h['patch']


def _net(raw, h, w):
	if MODEL.get('size') != (h, w):
		if 'buf' not in MODEL:
			MODEL['buf'], MODEL['patch'] = _unpack(raw)
		b = MODEL['buf']
		for ax, kind, i in MODEL['patch']:
			v = h if ax == 'h' else w
			if kind == 'div32':
				b[i] = v // 32
			else:
				b[i], b[i + 1] = v & 127 | 128, v >> 7
		MODEL['net'], MODEL['size'] = cv2.dnn.readNetFromONNX(b), (h, w)
	return MODEL['net']


def net_size(w, h):
	"""Lado corto a 512 sin pasar de 1024 en el largo; múltiplos de 32."""
	k = min(512.0 / min(w, h), 1024.0 / max(w, h))
	return tuple(int(min(1024, max(128, round(v * k / 32.0) * 32))) for v in (w, h))


def matte(raw, rgb):
	h, w = rgb.shape[:2]
	nw, nh = net_size(w, h)
	x = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1.0
	with LOCK:
		net = _net(raw, nh, nw)
		net.setInput(x.transpose(2, 0, 1)[None])
		m = net.forward()[0, 0].copy()
	return np.clip(cv2.resize(m, (w, h), interpolation=cv2.INTER_CUBIC), 0.0, 1.0)


def clean(rgb, m):
	"""Color de la persona sin el del fondo en los bordes (blur fusion, dos pasadas)."""
	img = rgb.astype(np.float32) / 255.0
	a = m[..., None]
	F = B = img
	big = max(8, int(round(min(m.shape) * 0.12)))
	for k in (big, 6):
		blur = lambda z: cv2.blur(z, (k, k)).reshape(z.shape)
		ba = blur(a)
		f = blur(F * a) / (ba + 1e-5)
		B = blur(B * (1 - a)) / (1 - ba + 1e-5)
		F = np.clip(f + a * (img - a * f - (1 - a) * B), 0, 1)
	return F


def process(raw, px):
	"""px: RGBA uint8 con la primera fila arriba. Devuelve RGBA uint8 (sin premultiplicar) y cuánto cubre la persona."""
	al = px[..., 3:].astype(np.float32) / 255.0
	rgb = px[..., :3]
	if al.min() < 1.0:      # TouchDesigner trae el color premultiplicado
		rgb = np.clip(rgb / np.maximum(al, 1 / 255.0), 0, 255).astype(np.uint8)
	m = matte(raw, rgb)
	F = clean(rgb, m)
	return np.dstack([F * 255.0, m[..., None] * al * 255.0]).round().astype(np.uint8), float(m.mean())


def _work(job, raw, px):
	try:
		job['out'], job['cover'] = process(raw, px)
	except Exception as e:
		job['error'] = '{}: {}'.format(type(e).__name__, str(e)[:160])
	job['done'] = True


# ---- con TouchDesigner (hilo principal) --------------------------------------
def state(comp):
	return S.setdefault(comp.path, {'out': None, 'job': None, 'cache': OrderedDict(), 'thumb': None, 'same': 0,
		'moving': 0, 'cooks': -1, 'read': 0, 'done': False, 'force': False})


def status(comp, txt):
	if comp.par.Status.eval() != txt:
		comp.par.Status = txt


def show(comp, s, out):
	s['out'] = out
	comp.op('cut').cook(force=True)


def cut(comp):
	state(comp)['force'] = True


def _start(comp, s):
	a = comp.op('photo').numpyArray(delayed=False)
	if a is None:
		return
	s['done'] = True
	px = np.ascontiguousarray(a[::-1])
	if px.dtype != np.uint8:
		px = (np.clip(px, 0, 1) * 255.0).round().astype(np.uint8)
	key = (px.shape, hashlib.blake2b(px, digest_size=16).digest())
	hit = s['cache'].get(key)
	if hit is not None:
		s['cache'].move_to_end(key)
		_finish(comp, s, *hit)
		return
	f = next((f for f in comp.vfs if f.name == 'modnet16.bin'), None)
	if f is None:
		status(comp, 'Error: model missing')
		return
	job = {'key': key, 'done': False}
	s['job'] = job
	status(comp, 'Cutting...')
	raw = None if 'buf' in MODEL else bytes(f.byteArray)
	threading.Thread(target=_work, args=(job, raw, px), daemon=True).start()


def _finish(comp, s, out, cover):
	show(comp, s, out)
	status(comp, 'Ready' if cover > 0.003 else 'No person found')


def tick(comp):
	s = state(comp)
	job = s['job']
	if job is not None:
		if not job['done']:
			return
		s['job'] = None
		if 'error' in job:
			status(comp, 'Error: ' + job['error'])
			print(comp.path, job['error'])
		else:
			s['cache'][job['key']] = (job['out'], job['cover'])
			while len(s['cache']) > KEEP:
				s['cache'].popitem(last=False)
			_finish(comp, s, job['out'], job['cover'])
	if not comp.inputConnectors[0].connections:
		if s['out'] is not None or s['thumb'] is not None:
			s.update(thumb=None, same=0, done=False)
			show(comp, s, None)
		s['force'] = False
		status(comp, 'No input')
		return
	if s['force']:
		s['force'] = False
		_start(comp, s)
		return
	if not comp.par.Auto.eval():
		if not s['done']:
			status(comp, 'Press Cut')
		return
	t = comp.op('thumb')
	t.cook()
	if t.totalCooks != s['cooks']:
		s['cooks'], s['read'] = t.totalCooks, SETTLE + 4      # la lectura va un frame por detrás: seguir unos cuantos
	if s['read'] <= 0:
		return
	s['read'] -= 1
	a = t.numpyArray(delayed=True)
	if a is None:
		return
	a = a[..., :4].astype(np.float32) / (255.0 if a.dtype == np.uint8 else 1.0)
	b = s['thumb']
	p = comp.op('photo')
	size = (p.width, p.height)
	if b is None or b.shape != a.shape or s.get('size') != size or np.abs(a - b).max() > 0.02:
		s.update(thumb=a.copy(), size=size, same=0, done=False, read=SETTLE + 4)
		s['moving'] += 1
		if s['moving'] > MOVING:
			status(comp, 'Moving image: press Cut')
		return
	s['same'] += 1
	if s['same'] >= SETTLE:
		s['moving'] = 0
		if not s['done']:
			_start(comp, s)


def draw(top, comp):
	out = state(comp)['out']
	if out is None:
		p = comp.op('photo')
		out = np.zeros((max(p.height, 16), max(p.width, 16), 4), np.uint8)
	top.copyNumpyArray(np.ascontiguousarray(out[::-1]))

# partsFX — build2: reglas. Hasta seis, una encima de otra: qué partes, y qué pasa en ellas (Fill, Stamp, Color, Hide).
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente; conserva los valores del panel.
# build2.py se monta con assemble.py (build2_src.py + engine.py + rules.glsl).
#
#   photo ─┐
#   still ─┴→ hold ─┬→ rules (data, zone0-2, in2-in4) → null_fx ─┐
#                   ├→ view (partes en colores) ─────────────────┴→ viewsw → cross1 → switch1 → out1
#                   └→ rules_mask → masksw → null_mask → out2
comp = me.parent()
VERSION = '0.2.0'

ENGINE = '''# engine de partsFX: reconoce las partes de la cara y del cuerpo (cv2.dnn, CPU) en un hilo que no toca TouchDesigner.
#   tick(comp)       cada frame (Execute DAT tick): vigila la foto por su miniatura y recoge el resultado
#   detect(comp)     analiza ya lo que haya en in1 (botón Detect)
#   draw(top, i)     cook de los Script TOP parts0-2: máscaras suaves de las 10 partes, cuatro por textura
#   draw_still       la foto analizada: lo que se ve no cambia hasta tener las partes de la foto nueva
#   draw_zone(i)     zonas de las reglas, dos por textura: (máscara suave, distancia al borde) de cada una
#   draw_data        una fila por regla: ajustes y sellos (Stamp); la fila 6, los símbolos conectados
# Los modelos van en el VFS del COMP (parts16.bin, ver pack_model.py): no hay archivos ni procesos fuera.
import hashlib, json, math, threading, zlib
from collections import OrderedDict
import cv2
import numpy as np

PARTS = ('background', 'hair', 'face', 'body', 'clothes', 'accessories', 'eyes', 'brows', 'nose', 'mouth')
FILE = 'parts16.bin'
S = {}             # estado por COMP: aquí y no en el storage, que viaja en el .toe
MODEL = {}
LOCK = threading.Lock()
SETTLE = 6         # lecturas seguidas iguales de la miniatura para dar la foto por quieta
MOVING = 90        # frames sin quedarse quieta para avisar
KEEP = 8           # fotos guardadas en memoria
SIDE = 1280        # lado largo máximo de las máscaras
RULES = 6
STAMPS = 24        # sellos por regla
KEYS = ('Background', 'Hair', 'Face', 'Body', 'Clothes', 'Accessories', 'Eyes', 'Brows', 'Nose', 'Mouth')      # pares: Hair1, Hair2…
HOLD = 45          # lecturas que cuenta el recorte de un símbolo animado

# Contornos en la malla de 478 puntos de MediaPipe
EYES = ((33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7),
		(263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249))
BROWS = ((70, 63, 105, 66, 107, 55, 65, 52, 53, 46), (300, 293, 334, 296, 336, 285, 295, 282, 283, 276))
NOSE = ((168, 193, 122, 174, 198, 49, 48, 64, 98, 97, 2, 326, 327, 294, 278, 279, 420, 399, 351, 417),)
MOUTH = ((61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146),)


# ---- sin TouchDesigner ------------------------------------------------------
def load(b):
	if 'seg' in MODEL:
		return
	n = int.from_bytes(b[:4], 'little')
	h = json.loads(bytes(b[4:4 + n]).decode())
	d = np.frombuffer(zlib.decompress(bytes(b[4 + n:])), np.uint8)
	cut = np.cumsum([0] + h['parts'])
	rest, w16, det, mesh = [d[cut[i]:cut[i + 1]] for i in range(4)]
	w = np.frombuffer(w16.tobytes(), np.float16).astype(np.float32).view(np.uint8)
	out = np.empty(h['size'], np.uint8)
	p = q = r = 0
	for a, l in h['reg']:
		out[p:a] = rest[q:q + a - p]
		q += a - p
		out[a:a + l] = w[r:r + l]
		r += l
		p = a + l
	out[p:] = rest[q:]
	MODEL['det'] = cv2.dnn.readNetFromTFLite(det.copy())
	MODEL['mesh'] = cv2.dnn.readNetFromTFLite(mesh.copy())
	MODEL['seg'] = cv2.dnn.readNetFromONNX(out)


def _seg(rgb):
	x = cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1.0
	MODEL['seg'].setInput(x.transpose(2, 0, 1)[None])
	m = MODEL['seg'].forward()[0]
	m = np.exp(m - m.max(0))
	return (m / m.sum(0)).transpose(1, 2, 0)


def segment(rgb):
	"""Seis clases (fondo, pelo, cuerpo, cara, ropa, accesorios), 0-1. Si la persona ocupa poco, segunda pasada de cerca."""
	h, w = rgb.shape[:2]
	m = cv2.resize(_seg(rgb), (w, h), interpolation=cv2.INTER_CUBIC)
	ys, xs = np.nonzero(m[::4, ::4, 0] < 0.5)
	if len(xs) > 20:
		x0, x1 = np.percentile(xs, (0.5, 99.5)) * 4
		y0, y1 = np.percentile(ys, (0.5, 99.5)) * 4
		mx, my = 0.12 * (x1 - x0) + 8, 0.12 * (y1 - y0) + 8
		x0, x1, y0, y1 = int(max(0, x0 - mx)), int(min(w, x1 + mx)), int(max(0, y0 - my)), int(min(h, y1 + my))
		if (x1 - x0) * (y1 - y0) < 0.6 * w * h:
			c = cv2.resize(_seg(rgb[y0:y1, x0:x1]), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC)
			m[y0:y1, x0:x1] = c
	return np.clip(m, 0, 1)


def islands(m):
	"""Manchas pequeñas de una clase metidas dentro de otra (un trozo de flequillo visto como piel) pasan a la que las rodea."""
	h, w = m.shape[:2]
	k = min(1.0, 384.0 / max(h, w))
	lab = np.dstack([cv2.resize(m[..., i], None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR) for i in range(6)]).argmax(2).astype(np.uint8)
	ker = np.ones((3, 3), np.uint8)
	for c in (1, 2, 3, 4):      # los accesorios y el fondo pueden ser pequeños de verdad
		n, ids, st, _ = cv2.connectedComponentsWithStats((lab == c).astype(np.uint8))
		if n < 3:
			continue
		big = st[1:, 4].max()
		for i in range(1, n):
			if st[i, 4] > 0.08 * big or st[i, 4] > 0.01 * lab.size:
				continue
			a = (ids == i).astype(np.uint8)
			ring = lab[(cv2.dilate(a, ker) - a) > 0]
			if not len(ring):
				continue
			to = np.bincount(ring, minlength=6)
			if to.max() < 0.75 * len(ring) or to.argmax() == 0:      # un mechón suelto sobre el fondo se queda
				continue
			g = cv2.resize(cv2.dilate(a, ker, iterations=2).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
			t = int(to.argmax())
			m[..., t] += m[..., c] * g
			m[..., c] *= 1 - g
	return m


def refine(rgb, m):
	"""Ajusta las máscaras a los bordes de la foto (filtro guiado en color, a media resolución)."""
	h, w = m.shape[:2]
	sw, sh = max(1, w // 2), max(1, h // 2)
	I = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
	P = np.dstack([cv2.resize(m[..., i:i + 3], (sw, sh), interpolation=cv2.INTER_AREA) for i in (0, 3)])      # INTER_AREA: 4 canales como mucho
	k = 2 * max(2, int(round(min(sw, sh) * 0.012))) + 1
	box = lambda z: cv2.blur(z, (k, k)).reshape(z.shape)
	mi, mp = box(I), box(P)
	cov = box((I[..., :, None] * I[..., None, :]).reshape(sh, sw, 9)).reshape(sh, sw, 3, 3) - mi[..., :, None] * mi[..., None, :]
	inv = np.linalg.inv(cov + np.eye(3, dtype=np.float32) * 4e-4)
	full = rgb.astype(np.float32) / 255.0
	out = np.empty_like(m)
	for c in range(m.shape[2]):
		p = P[..., c:c + 1]
		cip = box(I * p) - mi * mp[..., c:c + 1]
		a = np.einsum('hwij,hwj->hwi', inv, cip)
		b = mp[..., c] - (a * mi).sum(-1)
		a = cv2.resize(box(a), (w, h))
		b = cv2.resize(box(b), (w, h))
		out[..., c] = (a * full).sum(-1) + b
	out = np.clip((out - 0.12) / 0.76, 0, 1)      # el modelo casi nunca llega a 1: sin esto Hide deja un velo
	return out / np.maximum(out.sum(2, keepdims=True), 1e-4)


def _square(rgb, cx, cy, side, n, ang=0.0):
	"""Recorte cuadrado girado de n x n y la matriz que lleva del recorte a la foto."""
	c, s = np.cos(ang) * side / n, np.sin(ang) * side / n
	M = np.array([[c, -s, cx - (c - s) * n / 2], [s, c, cy - (s + c) * n / 2]], np.float32)
	return cv2.warpAffine(rgb, M, (n, n), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE), M


def _anchors():
	a = [((x + .5) / 16, (y + .5) / 16) for y in range(16) for x in range(16) for _ in range(2)]
	return np.array(a + [((x + .5) / 8, (y + .5) / 8) for y in range(8) for x in range(8) for _ in range(6)], np.float32)


ANCH = _anchors()


def _detect(rgb, cx, cy, side):
	"""Caras en un cuadrado de la foto: (nota, centro, ojo derecho, ojo izquierdo, lado de la cara)."""
	# el cuadrado se reduce antes para que el muestreo no salte píxeles
	k = min(1.0, 256.0 / side)
	small = cv2.resize(rgb, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else rgb
	im, M = _square(small, cx * k, cy * k, side * k, 128)
	MODEL['det'].setInput((im.astype(np.float32) / 127.5 - 1.0).transpose(2, 0, 1)[None])
	o = {v.shape[-1]: v[0] for v in MODEL['det'].forward(MODEL['det'].getUnconnectedOutLayersNames())}
	sc = 1 / (1 + np.exp(-np.clip(o[1][:, 0], -50, 50)))
	out = []
	for i in np.argsort(-sc)[:40]:
		if sc[i] < 0.5:
			break
		r = o[16][i]
		pts = np.array([r[0:2], r[4:6], r[6:8]]) + ANCH[i] * 128
		pts = (pts @ M[:, :2].T + M[:, 2]) / k
		size = float(max(r[2], r[3])) * side / 128
		if all(np.hypot(*(pts[0] - q[1])) > 0.5 * min(size, q[4]) for q in out):
			out.append((float(sc[i]), pts[0], pts[1], pts[2], size))
	return out


def _mesh(rgb, cx, cy, side, ang):
	im, M = _square(rgb, cx, cy, side, 256, ang)
	MODEL['mesh'].setInput((im.astype(np.float32) / 255.0).transpose(2, 0, 1)[None])
	o = MODEL['mesh'].forward(MODEL['mesh'].getUnconnectedOutLayersNames())
	pts = next(v for v in o if v.size == 1434).reshape(478, 3)[:, :2]
	return pts @ M[:, :2].T + M[:, 2], [float(v.ravel()[0]) for v in o if v.size == 1]


def _angle(a, b):
	return float(np.arctan2(b[1] - a[1], b[0] - a[0]))


def faces(rgb, skin):
	"""Malla de 478 puntos de cada cara; se busca de cerca donde la segmentación ha visto piel de cara."""
	h, w = skin.shape
	n, _, st, _ = cv2.connectedComponentsWithStats((skin > 0.5).astype(np.uint8))
	out = []
	for i in sorted(range(1, n), key=lambda i: -st[i, 4])[:12]:
		x, y, bw, bh, area = st[i]
		if area < 0.0004 * h * w or max(bw, bh) < 24:
			continue
		for z in (1.5, 2.2, 1.1):
			found = _detect(rgb, x + bw / 2, y + bh / 2, max(bw, bh) * z)
			if found:
				break
		for sc, c, e0, e1, size in found:
			if any(np.hypot(*(c - q.mean(0))) < 0.4 * np.ptp(q[:, 1]) for q in out):
				continue
			ang = _angle(e0, e1)
			pts, flag = _mesh(rgb, c[0], c[1], size * 1.5, ang)
			if max(flag) < 0.5:
				continue
			for _ in range(2):      # se vuelve a encuadrar con la propia malla
				ang = _angle(pts[33], pts[263])
				R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
				q = pts @ R
				lo, hi = q.min(0), q.max(0)
				cc = R @ ((lo + hi) / 2)
				pts, flag = _mesh(rgb, cc[0], cc[1], float((hi - lo).max()) * 1.5, ang)
			out.append(pts)
	return out


def _fill(shape, meshes, polys):
	m = np.zeros(shape, np.uint8)
	for pts in meshes:
		for p in polys:
			cv2.fillPoly(m, [np.round(pts[list(p)] * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
	return m.astype(np.float32) / 255.0


def analyse(raw, px):
	"""px: RGBA uint8, primera fila arriba. Devuelve máscaras uint8 (h, w, 12) en el orden de PARTS y las mallas (0-1)."""
	al = px[..., 3:].astype(np.float32) / 255.0
	rgb = px[..., :3]
	if al.min() < 1.0:      # TouchDesigner trae el color premultiplicado: sobre gris, para que el hueco no parezca pelo negro
		rgb = np.clip(rgb + (1 - al) * 128, 0, 255).astype(np.uint8)
	h, w = rgb.shape[:2]
	k = min(1.0, SIDE / max(h, w))
	if k < 1:
		rgb = cv2.resize(rgb, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA)
	rgb = np.ascontiguousarray(rgb)
	h, w = rgb.shape[:2]
	with LOCK:
		load(raw)
		m = segment(rgb)
		m = islands(m)
		fs = faces(rgb, m[..., 3])
	m = refine(rgb, m)
	mouth, nose = _fill((h, w), fs, MOUTH), _fill((h, w), fs, NOSE)
	eyes, brows = _fill((h, w), fs, EYES), _fill((h, w), fs, BROWS) * (1 - m[..., 1])
	mouth = mouth * (1 - eyes)      # sin solapes: cada píxel es de una sola parte
	nose = nose * (1 - mouth) * (1 - eyes)
	brows = brows * (1 - eyes) * (1 - nose)
	keep = (1 - eyes) * (1 - brows) * (1 - nose) * (1 - mouth)
	out = np.zeros((h, w, 12), np.float32)
	for i, c in enumerate((0, 1, 3, 2, 4, 5)):
		out[..., i] = m[..., c] * keep
	out[..., 6], out[..., 7], out[..., 8], out[..., 9] = eyes, brows, nose, mouth
	return (out * 255).round().astype(np.uint8), [f / (w, h) for f in fs]


def zone(out, bits):
	"""Máscara suave y distancia con signo al borde (dentro > 0, en partes del lado corto) de un conjunto de partes."""
	z = out['zones'].get(bits)
	if z is None:
		m = out['m']
		h, w = m.shape[:2]
		on = [i for i in range(10) if bits >> i & 1]
		# entre el total del píxel: con Invert no queda rastro por el redondeo
		soft = m[..., on].sum(2, dtype=np.float32) / np.maximum(m[..., :10].sum(2, dtype=np.float32), 1) if on else np.zeros((h, w), np.float32)
		b = (soft > 0.5).astype(np.uint8)
		if b.all() or not b.any():
			d = np.full((h, w), 9.0 if b.all() else -9.0, np.float32)
		else:
			d = (cv2.distanceTransform(b, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - b, cv2.DIST_L2, 5)) / min(h, w)
		z = out['zones'][bits] = np.dstack([soft, d]).astype(np.float32)
		while len(out['zones']) > 24:
			out['zones'].popitem(last=False)
	return z


def stamps(out, bits):
	"""Un sello por parte: (x, y de 0 a 1 con y hacia arriba, ancho y alto en partes del lado corto, giro)."""
	r = out['stamps'].get(bits)
	if r is not None:
		return r
	m = out['m']
	h, w = m.shape[:2]
	s = min(h, w)
	r = []
	for i, polys in ((2, None), (6, EYES), (7, BROWS), (8, NOSE), (9, MOUTH)):
		if not bits >> i & 1:
			continue
		for f in out['faces']:
			q = f * (w, h)
			ang = _angle(q[33], q[263])
			rot = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
			for p in polys or (range(468),):
				a = q[list(p)] @ rot
				lo, hi = a.min(0), a.max(0)
				c = rot @ ((lo + hi) / 2)
				r.append((c[0] / w, 1 - c[1] / h, (hi[0] - lo[0]) / s, (hi[1] - lo[1]) / s, -ang))
	for i in (0, 1, 3, 4, 5):
		if bits >> i & 1:
			n, _, st, _ = cv2.connectedComponentsWithStats((m[..., i] > 127).astype(np.uint8))
			for k in sorted(range(1, n), key=lambda k: -st[k, 4])[:8]:
				x, y, bw, bh, area = st[k]
				if area > 0.002 * h * w:
					r.append(((x + bw / 2) / w, 1 - (y + bh / 2) / h, bw / s, bh / s, 0.0))
	r = out['stamps'][bits] = r[:STAMPS]
	return r


def _work(job, raw, px):
	try:
		m, fs = analyse(raw, px)
		job['out'] = {'m': m, 'faces': fs, 'px': px, 'zones': OrderedDict(), 'stamps': {}}
	except Exception as e:
		job['error'] = '{}: {}'.format(type(e).__name__, str(e)[:160])
	job['done'] = True


# ---- con TouchDesigner (hilo principal) --------------------------------------
def state(comp):
	return S.setdefault(comp.path, {'out': None, 'job': None, 'cache': OrderedDict(), 'thumb': None, 'same': 0,
		'moving': 0, 'cooks': -1, 'read': 0, 'done': False, 'force': False, 'sym': [None] * 3})


def status(comp, txt):
	if comp.par.Status.eval() != txt:
		comp.par.Status = txt


def show(comp, s, out):
	s['out'] = out
	for n in ('still', 'parts0', 'parts1', 'parts2', 'zone0', 'zone1', 'zone2', 'data'):
		comp.op(n).cook(force=True)


def detect(comp):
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
		_finish(comp, s, hit)
		return
	f = next((f for f in comp.vfs if f.name == FILE), None)
	if f is None:
		status(comp, 'Error: model missing')
		return
	job = {'key': key, 'done': False}
	s['job'] = job
	status(comp, 'Detecting...')
	raw = None if 'seg' in MODEL else bytes(f.byteArray)
	threading.Thread(target=_work, args=(job, raw, px), daemon=True).start()


def _finish(comp, s, out):
	show(comp, s, out)
	n = len(out['faces'])
	if out['m'][..., 0].mean() > 254:
		status(comp, 'No person found')
	else:
		status(comp, 'Ready: {} face{}'.format(n, '' if n == 1 else 's') if n else 'Ready: no face, body only')


def _symbols(comp, s):
	"""Qué símbolos hay y qué trozo ocupan (sin el margen transparente). Solo lee los que han cambiado."""
	new = []
	for i in range(3):
		old = s['sym'][i]
		if not comp.inputConnectors[i + 1].connections:
			new.append(None)
			continue
		t = comp.op('sym%d' % i)
		t.cook()
		src = comp.op('in%d' % (i + 2))
		size = (src.width, src.height)
		if old is None or old['size'] != size:
			old = {'size': size, 'cooks': -1, 'read': 0, 'boxes': [], 'box': (0.0, 0.0, 1.0, 1.0)}
		new.append(old)
		if t.totalCooks != old['cooks']:
			old['cooks'], old['read'] = t.totalCooks, 4
		if old['read'] <= 0:
			continue
		old['read'] -= 1
		a = t.numpyArray(delayed=True)
		if a is None:
			continue
		a = a[..., 3] > (8 if a.dtype == np.uint8 else 0.03)
		if a.any():
			x, y = np.flatnonzero(a.any(0)), np.flatnonzero(a.any(1))
			h, w = a.shape
			old['boxes'] = (old['boxes'] + [(max(0, x[0] - 1) / w, max(0, y[0] - 1) / h, min(w, x[-1] + 2) / w, min(h, y[-1] + 2) / h)])[-HOLD:]
			b = np.array(old['boxes'])
			old['box'] = tuple(b[:, :2].min(0)) + tuple(b[:, 2:].max(0))
	s['sym'] = new
	key = [q and (q['size'], q['box']) for q in new]
	if key != s.get('symkey'):
		s['symkey'] = key
		comp.op('data').cook(force=True)


def tick(comp):
	s = state(comp)
	_symbols(comp, s)
	hold = int(s['out'] is not None)      # sin resultado todavía, pasa la foto tal cual
	if comp.op('hold').par.index.eval() != hold:
		comp.op('hold').par.index = hold
	job = s['job']
	if job is not None:
		if not job['done']:
			return
		s['job'] = None
		if 'error' in job:
			status(comp, 'Error: ' + job['error'])
			print(comp.path, job['error'])
		else:
			s['cache'][job['key']] = job['out']
			while len(s['cache']) > KEEP:
				s['cache'].popitem(last=False)
			_finish(comp, s, job['out'])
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
			status(comp, 'Press Detect')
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
			status(comp, 'Moving image: press Detect')
		return
	s['same'] += 1
	if s['same'] >= SETTLE:
		s['moving'] = 0
		if not s['done']:
			_start(comp, s)


def draw(top, comp, i):
	out = state(comp)['out']
	if out is None:
		a = np.zeros((16, 16, 4), np.uint8)
		if i == 0:
			a[..., 0] = 255      # todo es fondo
	else:
		a = out['m'][::-1, :, i * 4:i * 4 + 4]
	top.copyNumpyArray(np.ascontiguousarray(a))


def draw_still(top, comp):
	out = state(comp)['out']
	top.copyNumpyArray(np.zeros((16, 16, 4), np.uint8) if out is None else np.ascontiguousarray(out['px'][::-1]))


def _bits(comp, r):
	"""Partes que toca la regla r (1-6), con Invert ya aplicado."""
	b = sum(1 << i for i, k in enumerate(KEYS) if comp.par[k + str(r)].eval())
	return 1023 - b if comp.par['Invert%d' % r].eval() else b


def draw_zone(top, comp, i):
	out = state(comp)['out']
	rs = [r for r in (2 * i + 1, 2 * i + 2)]
	on = [comp.par['On%d' % r].eval() for r in rs]
	bits = [_bits(comp, r) for r in rs]
	if out is None or not any(on):
		a = np.zeros((16, 16, 4), np.float32)
		a[..., 1::2] = -9
	else:
		h, w = out['m'].shape[:2]
		off = np.zeros((h, w, 2), np.float32)
		a = np.dstack([zone(out, b) if o else off for b, o in zip(bits, on)])[::-1]
	top.copyNumpyArray(np.ascontiguousarray(a))


def draw_data(top, comp):
	s = state(comp)
	out = s['out']
	a = np.zeros((RULES + 1, 8 + 2 * STAMPS, 4), np.float32)
	for r in range(1, RULES + 1):
		P = lambda n: comp.par[n + str(r)]
		v = lambda n: float(P(n).eval())
		rgb = lambda n: [comp.par['%s%d%s' % (n, r, c)].eval() for c in 'rgb']
		d = a[r - 1]
		on, act, bits = P('On').eval(), P('Action').menuIndex, _bits(comp, r)
		d[0] = (act + 1 if on and out is not None else 0, P('Symbol').menuIndex, P('Edge').menuIndex, P('Colormode').menuIndex)
		d[1] = (v('Size') / 100, v('Spacing'), math.radians(v('Rotate')), math.radians(v('Rotrandom')))
		d[2] = (v('Sizerandom'), v('Posrandom'), P('Layout').menuIndex, v('Seed'))
		d[3] = (*rgb('Color'), v('Opacity'))
		d[4] = (*rgb('Backcolor'), P('Behind').menuIndex)
		d[5] = (v('Grow') / 100, v('Feather') / 100, 0, v('Stampscale'))
		if on and out is not None and act == 1:
			st = stamps(out, bits)
			d[5, 2] = len(st)
			for k, q in enumerate(st):
				d[8 + 2 * k] = q[:4]
				d[9 + 2 * k, 0] = q[4]
	trim = comp.par.Trim.eval()
	have = [i for i in range(3) if s['sym'][i]]
	for i in have:
		a[RULES, i] = s['sym'][i]['box'] if trim else (0, 0, 1, 1)
	for k, i in enumerate(have):
		a[RULES, 4, k] = i
	a[RULES, 3] = [i in have for i in range(3)] + [len(have)]
	top.copyNumpyArray(a)
'''

RULES_GLSL = '''// 0 foto · 1 datos (una fila por regla) · 2-4 zonas (máscara suave, distancia; dos reglas por textura) · 5-7 símbolos
out vec4 fragColor;
#define T(x, r) texelFetch(sTD2DInputs[1], ivec2(x, r), 0)
const float PI = 3.14159265;

uvec3 pcg(uvec3 v) {
	v = v * 1664525u + 1013904223u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	v ^= v >> 16u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	return v;
}
vec3 rnd(ivec2 c, float seed, uint k) { return vec3(pcg(uvec3(c + 40000, uint(int(seed) + 20000) * 8u + k)) >> 8u) / 16777216.; }

vec2 zone(int r, vec2 uv) {
	vec4 z = r < 2 ? textureLod(sTD2DInputs[2], uv, 0.) : r < 4 ? textureLod(sTD2DInputs[3], uv, 0.) : textureLod(sTD2DInputs[4], uv, 0.);
	return (r & 1) == 0 ? z.xy : z.zw;
}

// Zona con Grow y Feather. Sin ellos, la máscara suave tal cual (conserva los pelos sueltos)
float cover(vec2 z, float grow, float feather, float px) {
	float d = z.y + grow;
	float hard = clamp(d / px + .5, 0., 1.);
	float m = grow > 0. ? max(z.x, hard) : grow < 0. ? min(z.x, hard) : z.x;
	float w = max(feather, px);
	return mix(m, smoothstep(-.5 * w, .5 * w, d), clamp(feather / (4. * px), 0., 1.));
}

// Símbolo i en su cuadrado (q de -0,5 a 0,5), sin deformarlo; sz = lado en px. 3 = triángulo propio
vec4 symbol(int i, vec2 q, float sz) {
	if (i > 2) {
		vec2 t = vec2(abs(q.x), q.y + .433);                       // equilátero de lado 1
		float d = max(-t.y, dot(t - vec2(.5, 0.), vec2(.8660254, .5)));
		return vec4(clamp(.5 - d * sz, 0., 1.));
	}
	vec4 b = T(i, 6);
	vec2 res = i == 0 ? vec2(textureSize(sTD2DInputs[5], 0)) : i == 1 ? vec2(textureSize(sTD2DInputs[6], 0)) : vec2(textureSize(sTD2DInputs[7], 0));
	vec2 s = (b.zw - b.xy) * res;
	float big = max(s.x, s.y);
	q *= big / s;
	vec2 e = (.5 - abs(q)) * s / big * sz + .5;
	float in_ = clamp(min(e.x, e.y), 0., 1.);
	if (in_ <= 0.) return vec4(0.);
	vec2 uv = mix(b.xy, b.zw, q + .5);
	float lod = max(0., log2(big / max(sz, 1.)));
	vec4 c = i == 0 ? textureLod(sTD2DInputs[5], uv, lod) : i == 1 ? textureLod(sTD2DInputs[6], uv, lod) : textureLod(sTD2DInputs[7], uv, lod);
	return c * in_;
}

// Qué símbolo toca: el pedido; si no está conectado, el primero que haya; sin ninguno, el triángulo
int pick(int want, float h) {
	vec4 have = T(3, 6), list = T(4, 6);
	int n = int(have.w + .5);
	if (n == 0) return 3;
	if (want < 3 && have[want] > .5) return want;
	return int(list[want < 3 ? 0 : min(int(h * float(n)), n - 1)] + .5);
}

vec4 paint(vec4 c, int mode, vec3 tint, vec2 at, vec2 res, float sz) {
	if (mode == 1) return vec4(tint * c.a, c.a);
	if (mode == 2) {
		vec4 f = textureLod(sTD2DInputs[0], clamp(at / res, 0., 1.), max(0., log2(sz) - 1.));
		return vec4(f.rgb / max(f.a, 1e-3) * c.a, c.a);
	}
	return c;
}

vec2 turn(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x + s * v.y, c * v.y - s * v.x); }

void main() {
	vec2 res = vec2(textureSize(sTD2DInputs[0], 0));
	vec2 p = vUV.st * res;
	float side = min(res.x, res.y), px = 1. / side;
	vec4 acc = textureLod(sTD2DInputs[0], vUV.st, 0.);
	float touched = 0.;
	for (int r = 0; r < 6; r++) {
		vec4 a = T(0, r);
		int act = int(a.x + .5);
		if (act == 0) continue;
		vec4 col = T(3, r), g = T(5, r), t1 = T(1, r), t2 = T(2, r);
		float op = col.a;
		int want = int(a.y + .5), mode = int(a.w + .5);
		if (act == 2) {                                              // Stamp
			for (int k = 0; k < int(g.z + .5); k++) {
				vec4 s = T(8 + 2 * k, r);
				float sz = max(s.z, s.w) * g.w * side;
				vec2 at = s.xy * res, d = p - at;
				if (dot(d, d) > sz * sz) continue;
				vec3 h = rnd(ivec2(k, 0), t2.w, 0u);
				vec4 c = symbol(pick(want, h.x), turn(d, T(9 + 2 * k, r).x + t1.z + (h.y * 2. - 1.) * t1.w) / sz, sz);
				c = paint(c, mode, col.rgb, at, res, sz) * op;
				acc = c + acc * (1. - c.a);
				touched = max(touched, c.a);
			}
			continue;
		}
		float m = cover(zone(r, vUV.st), g.x, g.y, px) * op;
		if (act == 3) { acc = vec4(col.rgb, 1.) * m + acc * (1. - m); touched = max(touched, m); continue; }
		if (act == 4) { acc *= 1. - m; touched = max(touched, m); continue; }
		vec4 back = T(4, r);                                         // Fill
		int bm = int(back.w + .5);
		if (bm == 1) acc = vec4(back.rgb, 1.) * m + acc * (1. - m);
		if (bm == 2) acc *= 1. - m;
		if (bm > 0) touched = max(touched, m);
		bool whole = a.z > .5;
		if (!whole && m <= 0.) continue;
		float size = max(t1.x * side, 1.), step_ = size * max(t1.y, .3);
		int N = clamp(int(ceil((.7072 * size + .5 * t2.y * step_) / step_ + .5 * t2.z - .01)), 1, 4);
		vec2 o = (p - .5 * res) / step_;
		int cy = int(floor(o.y));
		vec4 f = vec4(0.);
		for (int j = N; j >= -N; j--) {                              // de arriba abajo: cada fila tapa la anterior, como tejas
			int y = cy + j;
			float shift = t2.z > .5 && (y & 1) != 0 ? .5 : 0.;
			int cx = int(floor(o.x - shift));
			for (int i = -N; i <= N; i++) {
				ivec2 cell = ivec2(cx + i, y);
				vec3 h = rnd(cell, t2.w, 0u), h2 = rnd(cell, t2.w, 1u);
				vec2 at = (vec2(cell) + .5 + vec2(shift, 0.) + (h.xy - .5) * t2.y) * step_ + .5 * res;
				float sz = size * (1. - t2.x * h.z);
				vec2 d = p - at;
				if (sz < .5 || dot(d, d) > .52 * sz * sz) continue;
				if (whole && zone(r, clamp(at / res, 0., 1.)).y + g.x <= 0.) continue;
				vec4 c = symbol(pick(want, h2.y), turn(d, t1.z + (h2.x * 2. - 1.) * t1.w) / sz, sz);
				if (c.a <= 0.) continue;
				c = paint(c, mode, col.rgb, at, res, sz);
				f = c + f * (1. - c.a);
			}
		}
		f *= whole ? op : m;
		acc = f + acc * (1. - f.a);
		touched = max(touched, f.a);
	}
#ifdef MASK
	fragColor = TDOutputSwizzle(vec4(vec3(touched), 1.));
#else
	fragColor = TDOutputSwizzle(acc);
#endif
}
'''

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.name, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.name, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.name, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def dat(name, x, y, txt):
	d = make(textDAT, name, x, y)
	setpar(d, 'language', 'python')
	d.text = txt
	return d

def page(name):
	return next((x for x in comp.customPages if x.name == name), None) or comp.appendCustomPage(name)

def par(name, create, default=None, **kw):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = create()[0]
	for k, v in kw.items():
		setattr(p, k, v)
	if default is not None:
		p.default = default
		if new:
			p.val = default
	return p


def rewire(o, srcs):
	# en un OP de varias entradas, desconectar una corre las demás: se rehacen todas
	if [k.connections[0].owner if k.connections else None for k in o.inputConnectors][:len(srcs)] != srcs:
		for k in reversed(o.inputConnectors):
			if k.connections:
				k.disconnect()
		for i, x in enumerate(srcs):
			o.inputConnectors[i].connect(x)

# 1. Parámetros
pg = page('Parts')
v = par('View', lambda: pg.appendMenu('View', label='View'))
was = v.eval() if len(v.menuNames) == 3 else 'result'
v.menuNames, v.menuLabels = ['result', 'all', 'one'], ['Result', 'All Parts', 'One Part']
v.default = 'result'
v.val = was
par('Trim', lambda: pg.appendToggle('Trim', label='Trim Symbols'), True, startSection=True)

KEYS = [('Hair', 'Hair'), ('Face', 'Face Skin'), ('Eyes', 'Eyes'), ('Brows', 'Eyebrows'), ('Nose', 'Nose'), ('Mouth', 'Mouth'),
		('Body', 'Body Skin'), ('Clothes', 'Clothes'), ('Accessories', 'Accessories'), ('Background', 'Background')]
#        partes, invertir, acción
START = [(['Hair'], False, 'fill'), (['Eyes'], False, 'stamp'), (['Mouth'], True, 'color'), (['Clothes'], False, 'fill'),
		 (['Background'], False, 'hide'), (['Face'], False, 'fill')]
COLORS = [(1, .92, .1), (1, .15, .35), (.05, .05, .05), (.1, .9, .55), (1, 1, 1), (.35, .4, 1)]
def rule(r):
	n = str(r)
	pg = page('Rule ' + n)
	on, inv, act = START[r - 1]
	F = lambda name, label, d, lo, hi, cmin=True, cmax=False, **k: par(name + n, lambda: pg.appendFloat(name + n, label=label), d,
		normMin=lo, normMax=hi, min=lo, max=hi, clampMin=cmin, clampMax=cmax, **k)
	def M(name, label, d, names, labels, **k):
		new = getattr(comp.par, name + n, None) is None
		p = par(name + n, lambda: pg.appendMenu(name + n, label=label), menuNames=names, menuLabels=labels, **k)
		p.default = d
		if new:
			p.val = d
	def RGB(name, label, d):
		new = getattr(comp.par, name + n + 'r', None) is None
		if new:
			pg.appendRGB(name + n, label=label)
		for c, x in zip('rgb', d):
			p = getattr(comp.par, name + n + c)
			p.default = x
			if new:
				p.val = x
	T = lambda name, label, d, **k: par(name + n, lambda: pg.appendToggle(name + n, label=label), d, **k)
	T('On', 'Rule On', r == 1)
	M('Action', 'Action', act, ['fill', 'stamp', 'color', 'hide'], ['Fill with Symbols', 'Stamp on Each Part', 'Solid Color', 'Hide'])
	F('Opacity', 'Opacity', 1.0, 0, 1, cmax=True)
	for i, (k, lab) in enumerate(KEYS):
		T(k, lab, k in on, startSection=i == 0)
	T('Invert', 'Invert (All But These)', inv)
	F('Grow', 'Grow / Shrink %', 0.0, -10, 10, cmin=False, startSection=True)
	F('Feather', 'Feather %', 0.0, 0, 10)
	M('Symbol', 'Symbol', 'a', ['a', 'b', 'c', 'mix'], ['A', 'B', 'C', 'Mix'], startSection=True)
	F('Size', 'Size %', 5.0, 1, 30)
	F('Spacing', 'Spacing', 0.8, 0.4, 3)
	M('Layout', 'Layout', 'brick', ['grid', 'brick'], ['Grid', 'Brick'])
	M('Edge', 'Edge', 'cut', ['cut', 'whole'], ['Cut at the Edge', 'Whole Symbols'])
	F('Stampscale', 'Stamp Scale', 1.4, 0.2, 4)
	F('Rotate', 'Rotate', 0.0, -180, 180, cmin=False)
	F('Rotrandom', 'Random Rotate', 0.0, 0, 180, startSection=True)
	F('Sizerandom', 'Random Size', 0.0, 0, 1, cmax=True)
	F('Posrandom', 'Random Position', 0.0, 0, 1, cmax=True)
	par('Seed' + n, lambda: pg.appendInt('Seed' + n, label='Seed'), r, normMin=0, normMax=100)
	M('Colormode', 'Symbol Color', 'tint', ['original', 'tint', 'photo'], ['Original', 'Color', 'From Photo'], startSection=True)
	RGB('Color', 'Color', COLORS[r - 1])
	M('Behind', 'Behind Symbols', 'photo', ['photo', 'color', 'none'], ['Photo', 'Color', 'Transparent'])
	RGB('Backcolor', 'Behind Color', (.05, .05, .05))
	a = 'me.par.Action%s' % n
	fill, sym = a + " == 'fill'", a + " in ('fill', 'stamp')"
	for names, e in ((('Size', 'Spacing', 'Layout', 'Edge', 'Sizerandom', 'Posrandom'), fill), (('Stampscale',), a + " == 'stamp'"),
			(('Symbol', 'Rotate', 'Rotrandom', 'Seed', 'Colormode'), sym), (('Behind',), fill), (('Grow', 'Feather'), a + " != 'stamp'")):
		for q in names:
			getattr(comp.par, q + n).enableExpr = e
	for c in 'rgb':
		getattr(comp.par, 'Color' + n + c).enableExpr = "%s == 'color' or (%s and me.par.Colormode%s == 'tint')" % (a, sym, n)
		getattr(comp.par, 'Backcolor' + n + c).enableExpr = "%s and me.par.Behind%s == 'color'" % (fill, n)
for r in range(1, 7):
	rule(r)
comp.sortCustomPages('Parts', *['Rule %d' % r for r in range(1, 7)], 'About')
p = comp.par.Version
p.readOnly = False
p.val = p.default = VERSION
p.readOnly = True

# 2. Entradas y datos
ph = comp.op('photo')
ins = []
for i, L in enumerate('ABC'):
	o = make(inTOP, 'in%d' % (i + 2), 0, 600 - 150 * i)
	o.par.label = 'Symbol ' + L
	setpar(o, 'connectorder', i + 1)
	t = make(resolutionTOP, 'sym%d' % i, 175, 600 - 150 * i)
	connect(t, 0, o)
	for n, v in (('outputresolution', 'custom'), ('resolutionw', 128), ('resolutionh', 128), ('outputaspect', 'resolution')):
		setpar(t, n, v)
	ins.append(o)
dat('engine', 0, -300, ENGINE)
def script(name, x, y, call):
	t = make(scriptTOP, name, x, y)
	cb = dat(name + '_code', x - 175, y, "def onCook(scriptOp):\n\tme.parent().op('engine').module.%s\n\treturn\n" % call)
	setpar(t, 'callbacks', cb.name)
	for d in list(t.docked):
		if d.name != cb.name:
			d.destroy()
	return t
st = script('still', 350, -600, 'draw_still(scriptOp, me.parent())')
da = script('data', 350, -750, 'draw_data(scriptOp, me.parent())')
zs = [script('zone%d' % i, 350, -900 - 150 * i, 'draw_zone(scriptOp, me.parent(), %d)' % i) for i in range(3)]
ho = make(switchTOP, 'hold', 525, 150)
connect(ho, 0, ph)
connect(ho, 1, st)

# 3. Shader de reglas
def glsl(name, x, y, txt):
	g = make(glslmultiTOP, name, x, y)
	rewire(g, [ho, da] + zs + ins)
	c = make(textDAT, name + '_code', x, y - 150)
	setpar(c, 'language', 'glsl')
	c.text = txt
	setpar(g, 'pixeldat', c.name)
	setpar(g, 'inputfiltertype', 'mipmap')
	setpar(g, 'format', 'rgba8fixed')
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	return g
g = glsl('rules', 525, -600, RULES_GLSL)
gm = glsl('rules_mask', 525, -900, '#define MASK\n' + RULES_GLSL)
vw, mk = comp.op('view'), comp.op('mask')
for o in (vw, mk):
	rewire(o, [ho] + [comp.op('parts%d' % i) for i in range(3)])
	setexpr(o, 'vec0valuex', 'max(parent().par.View.menuIndex - 1, 0)')
vs = make(switchTOP, 'viewsw', 700, 0)
ms = make(switchTOP, 'masksw', 700, -300)
nf, nm = comp.op('null_fx'), comp.op('null_mask')
nf.nodeX = nm.nodeX = 875
for s, a, b, n in ((vs, g, vw, nf), (ms, gm, mk, nm)):
	connect(s, 0, a)
	connect(s, 1, b)
	setexpr(s, 'index', 'min(parent().par.View.menuIndex, 1)')
	connect(n, 0, s)
cr = comp.op('cross1')
connect(cr, 0, ho)
for n, x in (('cross1', 1050), ('switch1', 1225), ('out1', 1400), ('out2', 1400)):
	comp.op(n).nodeX = x
print('build2: hecho')

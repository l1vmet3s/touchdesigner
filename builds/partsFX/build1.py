# partsFX — build1: motor. Foto de una persona por in1 → máscaras suaves de 10 partes (fase 1: se ven en colores).
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta con assemble.py (build1_src.py + engine.py). Los modelos (parts16.bin, en esta carpeta) se guardan en
# el VFS del COMP y viajan en el .tox: si aún no están dentro, el build pide el archivo (o lo toma de MODEL_FILE).
#
#   in1 → photo ┬→ thumb (64 × 64: solo para saber si la foto ha cambiado)
#               └ (lectura única) → engine, en un hilo → parts0-2 (Script TOP) → view / mask → cross1 → switch1 → out1, out2
comp = me.parent()
VERSION = '0.1.0'
MODEL_FILE = globals().get('MODEL_FILE', '')

ENGINE = '''# engine de partsFX: reconoce las partes de la cara y del cuerpo (cv2.dnn, CPU) en un hilo que no toca TouchDesigner.
#   tick(comp)       cada frame (Execute DAT tick): vigila la foto por su miniatura y recoge el resultado
#   detect(comp)     analiza ya lo que haya en in1 (botón Detect)
#   draw(top, i)     cook de los Script TOP parts0-2: máscaras suaves de las 10 partes, cuatro por textura
# Los modelos van en el VFS del COMP (parts16.bin, ver pack_model.py): no hay archivos ni procesos fuera.
import hashlib, json, threading, zlib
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
	out = np.clip(out, 0, 1)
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


def _work(job, raw, px):
	try:
		job['out'] = analyse(raw, px)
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
	for i in range(3):
		comp.op('parts%d' % i).cook(force=True)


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
	n = len(out[1])
	if out[0][..., 0].mean() > 254:
		status(comp, 'No person found')
	else:
		status(comp, 'Ready: {} face{}'.format(n, '' if n == 1 else 's') if n else 'Ready: no face, body only')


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
		a = out[0][::-1, :, i * 4:i * 4 + 4]
	top.copyNumpyArray(np.ascontiguousarray(a))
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

# 1. Parámetros
NAMES = ['background', 'hair', 'face', 'body', 'clothes', 'accessories', 'eyes', 'brows', 'nose', 'mouth']
LABELS = ['Background', 'Hair', 'Face Skin', 'Body Skin', 'Clothes', 'Accessories', 'Eyes', 'Eyebrows', 'Nose', 'Mouth']
pg = page('Parts')
par('Drywet', lambda: pg.appendFloat('Drywet', label='Dry/Wet'), 1.0, min=0, max=1, normMin=0, normMax=1, clampMin=True, clampMax=True)
par('Bypass', lambda: pg.appendToggle('Bypass', label='Bypass'), False)
par('Auto', lambda: pg.appendToggle('Auto', label='Detect on New Photo'), True, startSection=True)
par('Detect', lambda: pg.appendPulse('Detect', label='Detect Now'))
par('Status', lambda: pg.appendStr('Status', label='Status'), '', readOnly=True)
par('View', lambda: pg.appendMenu('View', label='View'), 'all', menuNames=['all', 'one'], menuLabels=['All Parts', 'One Part'], startSection=True)
par('Part', lambda: pg.appendMenu('Part', label='Part'), 'hair', menuNames=NAMES, menuLabels=LABELS)
comp.par.Part.enableExpr = "me.par.View == 'one'"
pg = page('About')
for n, v in (('Version', VERSION), ('Module', 'partsFX · Módulo 77 · FX'), ('Docs', 'docs/modulos/partsFX_documentacion.md'),
			 ('Model', 'MediaPipe Multiclass Segmentation + Face Landmarker (Google), Apache License 2.0')):
	p = par(n, lambda: pg.appendStr(n, label=n), readOnly=False)
	p.val = p.default = v
	p.readOnly = True

# 2. Modelos en el VFS
if not any(f.name == 'parts16.bin' for f in comp.vfs):
	path = MODEL_FILE or ui.chooseFile(load=True, fileTypes=['bin'], title='parts16.bin')
	if path:
		with open(str(path), 'rb') as fh:
			comp.vfs.addByteArray(bytearray(fh.read()), 'parts16.bin')

# 3. Red
i1 = make(inTOP, 'in1', 0, 0)
i1.par.label = 'Photo'
ph = make(nullTOP, 'photo', 175, 0)
connect(ph, 0, i1)
th = make(resolutionTOP, 'thumb', 350, 150)
connect(th, 0, ph)
for n, v in (('outputresolution', 'custom'), ('resolutionw', 64), ('resolutionh', 64), ('outputaspect', 'resolution')):
	setpar(th, n, v)
dat('engine', 0, -300, ENGINE)
sc = []
for i in range(3):
	t = make(scriptTOP, 'parts%d' % i, 350, -150 * (i + 1))
	cb = dat('parts%d_code' % i, 175, -300 - 150 * i,
		"def onCook(scriptOp):\n\tme.parent().op('engine').module.draw(scriptOp, me.parent(), %d)\n\treturn\n" % i)
	setpar(t, 'callbacks', cb.name)
	for d in list(t.docked):
		if d.name != cb.name:
			d.destroy()
	sc.append(t)

GL = '''out vec4 fragColor;
uniform vec2 uView;      // x: 0 todas / 1 una sola; y: parte
void main() {
	vec4 src = texture(sTD2DInputs[0], vUV.st);
	vec4 a = texture(sTD2DInputs[1], vUV.st), b = texture(sTD2DInputs[2], vUV.st), c = texture(sTD2DInputs[3], vUV.st);
	float w[12] = float[12](a.r, a.g, a.b, a.a, b.r, b.g, b.b, b.a, c.r, c.g, c.b, c.a);
	float m = w[int(uView.y)];
#ifdef MASK
	fragColor = TDOutputSwizzle(vec4(vec3(uView.x > .5 ? m : 1. - w[0]), 1.));
#else
	vec3 K[10] = vec3[10](vec3(.10), vec3(1., .22, .22), vec3(.98, .82, .24), vec3(.24, .78, .36), vec3(.27, .47, 1.),
		vec3(.9, .3, .9), vec3(0., 1., 1.), vec3(1.), vec3(1., .55, 0.), vec3(.65, 0., .25));
	vec3 col = vec3(0.);
	for (int i = 0; i < 10; i++) col += K[i] * w[i];
	col = mix(src.rgb, col, .7);
	if (uView.x > .5) col = mix(src.rgb * .15, src.rgb, m);
	fragColor = TDOutputSwizzle(vec4(col, 1.));
#endif
}
'''
def glsl(name, x, y, txt):
	g = make(glslmultiTOP, name, x, y)
	for k, o in enumerate([ph] + sc):
		connect(g, k, o)
	c = make(textDAT, name + '_code', x, y - 150)
	setpar(c, 'language', 'glsl')
	c.text = txt
	setpar(g, 'pixeldat', c.name)
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	setpar(g, 'vec0name', 'uView')
	setexpr(g, 'vec0valuex', 'parent().par.View.menuIndex')
	setexpr(g, 'vec0valuey', 'parent().par.Part.menuIndex')
	return g
g = glsl('view', 525, 0, GL)
m = glsl('mask', 525, -300, '#define MASK\n' + GL)
nf = make(nullTOP, 'null_fx', 700, 0)
connect(nf, 0, g)
nm = make(nullTOP, 'null_mask', 700, -300)
connect(nm, 0, m)
cr = make(crossTOP, 'cross1', 875, 0)
connect(cr, 0, ph)
connect(cr, 1, nf)
setexpr(cr, 'cross', 'parent().par.Drywet')
sw = make(switchTOP, 'switch1', 1050, 0)
connect(sw, 0, cr)
connect(sw, 1, ph)
setexpr(sw, 'index', 'int(parent().par.Bypass)')
for n, src, x, y, lab in (('out1', sw, 1225, 0, 'Image'), ('out2', nm, 1225, -300, 'Mask')):
	o = make(outTOP, n, x, y)
	connect(o, 0, src)
	o.par.label = lab

# 4. Vigilancia y botón
tk = make(executeDAT, 'tick', 0, -150)
tk.text = '''def onStart():
	return
def onCreate():
	return
def onExit():
	return
def onFrameStart(frame):
	me.parent().op('engine').module.tick(me.parent())
	return
def onFrameEnd(frame):
	return
def onPlayStateChange(state):
	return
def onDeviceChange():
	return
def onProjectPreSave():
	return
def onProjectPostSave():
	return
'''
setpar(tk, 'framestart', True)
setpar(tk, 'active', True)
pe = make(parameterexecuteDAT, 'panel', 175, -150)
pe.text = '''def onValueChange(par, prev):
	return
def onPulse(par):
	me.parent().op('engine').module.detect(me.parent())
	return
def onExpressionChange(par, val, prev):
	return
def onExportChange(par, val, prev):
	return
def onEnableChange(par, val, prev):
	return
def onModeChange(par, val, prev):
	return
'''
for n, v in (('op', '..'), ('pars', 'Detect'), ('valuechange', False), ('onpulse', True), ('custom', True), ('builtin', False), ('active', True)):
	setpar(pe, n, v)
comp.par.opviewer = './out1'
comp.viewer = True
comp.showCustomOnly = True
print('build1: hecho, modelo en el VFS:', [(f.name, f.size) for f in comp.vfs])

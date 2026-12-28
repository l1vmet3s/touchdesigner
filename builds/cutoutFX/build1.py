# cutoutFX — build1: motor. Foto fija de una persona por in1 → la persona sobre fondo transparente.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta con assemble.py (build1_src.py + engine.py). El modelo (modnet16.bin, en esta carpeta) se guarda en
# el VFS del COMP y viaja en el .tox: si aún no está dentro, el build pide el archivo (o lo toma de MODEL_FILE).
#
#   in1 → photo ┬→ thumb (64 × 64: solo para saber si la foto ha cambiado)
#               └ (lectura única) → engine, en un hilo → cut (Script TOP) → premult → null_fx → cross1 → switch1 → out1
#                                                                        └→ mask → null_mask → out2
comp = me.parent()
VERSION = '0.1.0'
MODEL_FILE = globals().get('MODEL_FILE', '')

ENGINE = '''# engine de cutoutFX: recorta la persona con MODNet (cv2.dnn, CPU) en un hilo que no toca nada de TouchDesigner.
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
pg = page('Cutout')
par('Drywet', lambda: pg.appendFloat('Drywet', label='Dry/Wet'), 1.0, min=0, max=1, normMin=0, normMax=1, clampMin=True, clampMax=True)
par('Bypass', lambda: pg.appendToggle('Bypass', label='Bypass'), False)
par('Auto', lambda: pg.appendToggle('Auto', label='Cut on New Photo'), True, startSection=True)
par('Cut', lambda: pg.appendPulse('Cut', label='Cut Now'))
par('Status', lambda: pg.appendStr('Status', label='Status'), '', readOnly=True)
pg = page('About')
for n, v in (('Version', VERSION), ('Module', 'cutoutFX · Módulo 76 · FX'), ('Docs', 'docs/modulos/cutoutFX_documentacion.md'),
			 ('Model', 'MODNet (Ke et al.), Apache License 2.0, github.com/ZHKKKe/MODNet')):
	p = par(n, lambda: pg.appendStr(n, label=n), readOnly=False)
	p.val = p.default = v
	p.readOnly = True

# 2. Modelo en el VFS
if not any(f.name == 'modnet16.bin' for f in comp.vfs):
	path = MODEL_FILE or ui.chooseFile(load=True, fileTypes=['bin'], title='modnet16.bin')
	if path:
		with open(str(path), 'rb') as fh:
			comp.vfs.addByteArray(bytearray(fh.read()), 'modnet16.bin')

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
ct = make(scriptTOP, 'cut', 350, 0)
cb = dat('cut_code', 350, -300, "def onCook(scriptOp):\n\tme.parent().op('engine').module.draw(scriptOp, me.parent())\n\treturn\n")
setpar(ct, 'callbacks', 'cut_code')
for d in list(ct.docked):
	if d.name != 'cut_code':
		d.destroy()

PRE = 'out vec4 fragColor;\nvoid main() {\n\tvec4 c = texture(sTD2DInputs[0], vUV.st);\n\tfragColor = TDOutputSwizzle(%s);\n}\n'
def glsl(name, x, y, expr):
	g = make(glslTOP, name, x, y)
	connect(g, 0, ct)
	c = make(textDAT, name + '_code', x, y - 300)
	setpar(c, 'language', 'glsl')
	c.text = PRE % expr
	setpar(g, 'pixeldat', c.name)
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	return g
g = glsl('premult', 525, 0, 'vec4(c.rgb * c.a, c.a)')
m = glsl('mask', 525, -150, 'vec4(vec3(c.a), 1.0)')
nf = make(nullTOP, 'null_fx', 700, 0)
connect(nf, 0, g)
nm = make(nullTOP, 'null_mask', 700, -150)
connect(nm, 0, m)
cr = make(crossTOP, 'cross1', 875, 0)
connect(cr, 0, ph)
connect(cr, 1, nf)
setexpr(cr, 'cross', 'parent().par.Drywet')
# La salida toma el tamaño del recorte: mientras se calcula la foto siguiente, la anterior no se estira
setpar(cr, 'outputresolution', 'custom')
setexpr(cr, 'resolutionw', "op('cut').width")
setexpr(cr, 'resolutionh', "op('cut').height")
setpar(cr, 'outputaspect', 'resolution')
sw = make(switchTOP, 'switch1', 1050, 0)
connect(sw, 0, cr)
connect(sw, 1, ph)
setexpr(sw, 'index', 'int(parent().par.Bypass)')
for n, src, x, y, lab in (('out1', sw, 1225, 0, 'Image'), ('out2', nm, 1225, -150, 'Mask')):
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
	me.parent().op('engine').module.cut(me.parent())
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
for n, v in (('op', '..'), ('pars', 'Cut'), ('valuechange', False), ('onpulse', True), ('custom', True), ('builtin', False), ('active', True)):
	setpar(pe, n, v)
comp.par.opviewer = './out1'
comp.viewer = True
comp.showCustomOnly = True
print('build1: hecho, modelo en el VFS:', [(f.name, f.size) for f in comp.vfs])

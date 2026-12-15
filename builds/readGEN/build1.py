# readGEN — build1: texto largo, maqueta (marco, columnas, alineación, Max Chars), atlas bitmap + SDF y render estático
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Texto largo en párrafo sobre fondo transparente (premultiplicado). Cada letra es una pieza:
#   util.compose (solo al cambiar un par, el texto o el lienzo) recorta por Max Chars, parte en párrafos / palabras,
#   mide con ancho de carácter + kerning por pares (evalTextSize de metrics0 a 200 px, en caché), coloca las líneas
#   en el marco (voraz; columnas; Left / Center / Right / Justify con Justify Max Gap) y escribe una muestra por
#   glifo en glyph_chop.
#   Atlas: atlas0 (bitmap al tamaño en pantalla, como typeGEN) + sdf_atlas (distancia con signo, celda de 48 px) para el
#   zoom: el shader funde de bitmap a SDF entre zoom 1,5 y 2,5 (spike 1).
#   Render: glyph_geo (Rectangle 1 × 1 instanciado) + glyph_mat (GLSL MAT: px → clip, vista con zoom) → render →
#   cache_out (congelado cuando nada cambia) → null_out → out1.
#   Las fases siguientes (triggers + In/Out, búsqueda + highlight, cámara, audio) amplían el util tras su marca.

comp = me.parent()
VERSION = '0.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	base = parent or comp
	o = base.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = base.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas, #342).
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def ro_text(pg, name, label, val):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
	return p

def pathpar(pg, kind, name, label):
	mk = {'folder': pg.appendFolder, 'file': pg.appendFile, 'dat': pg.appendDAT}[kind]
	p, new = _get(name, lambda: mk(name, label=label))
	p.label = label
	p.default = ''
	return p

def color(pg, name, label, vals):
	"""RGB (3 valores) o RGBA (4)."""
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	if new:
		ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label)
	else:
		ps = list(p0.tuplet)
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 1920
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

def sort_page(pg, names):
	try:
		pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None or getattr(comp.par, n + '1', None) is not None])
	except Exception as e:
		print('build1: AVISO, no pude ordenar {}: {}'.format(pg.name, e))

SAMPLE = ("La ciutat respira de nit quan les llums s'apaguen i el so de les màquines omple els carrers buits. "
		  "Ningú no recorda qui va començar la festa, però tothom sap que l'última cançó mai no acaba del tot: "
		  "es queda a l'aire, entre els murs de l'antiga fàbrica, com una promesa que cada cap de setmana es renova. "
		  "Els artistes arriben amb les maletes plenes de ritme, de silenci i d'il·lusió; les sales s'omplen de cossos que ballen, "
		  "de mirades còmplices i de converses que es perden entre els baixos. Després de la mitjanit, la pista esdevé un organisme viu, "
		  "una sola respiració col·lectiva que puja, cau i torna a començar.")

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Text')
text(pg, 'Text', 'Text (long text; one line = one paragraph)', SAMPLE)
pathpar(pg, 'dat', 'Textdat', 'Text DAT (replaces Text)')
num(pg, 'i', 'Maxchars', 'Max Chars (hard limit 8000)', 3000, 100, 8000, (True, True))
menu(pg, 'Overflow', 'Overflow', ['sentence', 'hard'], ['Cut at Last Full Sentence', 'Cut at Max Chars'], 'sentence')
p = ro_text(pg, 'Status', 'Status', '')
section(p)
sort_page(pg, ['Text', 'Textdat', 'Maxchars', 'Overflow', 'Status'])

pg = page('Layout')
menu(pg, 'Frame', 'Frame', ['padding', 'full'], ['Padding', 'Fullscreen'], 'padding')
p = num(pg, 'f', 'Padding', 'Padding (× short side)', 0.06, 0.0, 0.3)
p.enableExpr = "me.par.Frame == 'padding'"
p = num(pg, 'i', 'Columns', 'Columns', 1, 1, 4, (True, True))
section(p)
num(pg, 'f', 'Gutter', 'Gutter (× size)', 2.0, 0.0, 8.0)
menu(pg, 'Colfill', 'Column Fill', ['balance', 'sequential'], ['Balance', 'Fill First'], 'balance')
p = menu(pg, 'Align', 'Align', ['left', 'center', 'right', 'justify'], ['Left', 'Center', 'Right', 'Justify'], 'left')
section(p)
p = num(pg, 'f', 'Justifymax', 'Justify Max Gap (× space)', 2.0, 1.0, 6.0)
p.enableExpr = "me.par.Align == 'justify'"
menu(pg, 'Valign', 'Vertical Align', ['top', 'center', 'bottom'], ['Top', 'Center', 'Bottom'], 'top')
sort_page(pg, ['Frame', 'Padding', 'Columns', 'Gutter', 'Colfill', 'Align', 'Justifymax', 'Valign'])

pg = page('Style')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Style', 'Regular')
pathpar(pg, 'file', 'Fontfile', 'Font File (optional)')
p = num(pg, 'f', 'Size', 'Size (× height)', 0.035, 0.008, 0.2)
section(p)
color(pg, 'Color', 'Color', (1.0, 1.0, 1.0, 1.0))
num(pg, 'f', 'Tracking', 'Tracking (em)', 0.0, -0.1, 0.5, (False, False))
num(pg, 'f', 'Leading', 'Leading (× size)', 1.35, 0.8, 3.0, (True, False))
sort_page(pg, ['Font', 'Typeface', 'Fontfile', 'Size', 'Color', 'Tracking', 'Leading'])

pg = page('Camera')
p = num(pg, 'f', 'Viewzoom', 'View Zoom', 1.0, 0.25, 16.0, (True, True))
p.normMax = 8.0
num(pg, 'f', 'Viewx', 'View X (canvas fraction)', 0.5, 0.0, 1.0, (False, False))
num(pg, 'f', 'Viewy', 'View Y (canvas fraction)', 0.5, 0.0, 1.0, (False, False))
sort_page(pg, ['Viewzoom', 'Viewx', 'Viewy'])

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1280, 720))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"
p = color(pg, 'Background', 'Background (alpha 0 = transparent)', (0.0, 0.0, 0.0, 0.0))
section(p)
sort_page(pg, ['Outres', 'Outsize', 'Background'])

pg = page('About')
ro_text(pg, 'Version', 'Version', VERSION)
ro_text(pg, 'Module', 'Module', 'readGEN · Módulo 67 · GEN')
ro_text(pg, 'Docs', 'Docs', 'docs/modulos/readGEN_documentacion.md')
ORDER = ['Text', 'Layout', 'Style', 'Highlight', 'Camera', 'Animate', 'Trigger', 'Audio', 'Modulate', 'Output', 'About']
for x in list(comp.customPages):
	if not x.pars:
		x.destroy()
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: texto, medidas, atlas, maqueta, instancias (fuente: util_module.py, insertado con tools/splice_module.py)
# ---------------------------------------------------------------------------
UTIL = '''# util de readGEN: texto largo → palabras → maqueta (marco, columnas, alineación) → atlas bitmap + SDF → instancias.
# DATA[comp.path] = arrays por glifo que lee glyph_chop (Script CHOP) al forzar su cook tras compose.
# Medidas: ancho de cada carácter y kerning de cada par, medidos una vez con evalTextSize de metrics0 a 200 px (en caché):
# cualquier cadena = suma de avances + kerning de sus pares (error < 0,002 px a 200 px, medido en el spike 2).
import math
import unicodedata

import numpy as np

try:
	import cv2
except Exception:
	cv2 = None

DATA = {}                 # comp.path → dict de arrays (un valor por glifo) + tablas de palabras
ATLAS = {}                # comp.path → info del atlas bitmap (celda, tamaño de fuente, mapa de caracteres)
SDF = {}                  # comp.path → {'key', 'arr', 'ok'}: atlas de distancias (Script TOP sdf_atlas)
LAST = {}                 # comp.path → resumen de la última maqueta
ADV = {}                  # (fuente, estilo, archivo) → {carácter: avance a MSIZE}
KRN = {}                  # (fuente, estilo, archivo) → {(a, b): kerning a MSIZE}
WORDS = {}                # (fuente, estilo, archivo, palabra) → (x de cada letra a MSIZE, ancho a MSIZE)
CAP = {}                  # altura de mayúsculas / tamaño por fuente
ATLAS_MAX = 1280          # licencia no comercial: ningún TOP pasa de 1280 px por lado
FONT_K = 0.6              # tamaño de la fuente en el atlas = 0,6 × celda
BASE_K = 0.3              # línea base a 0,3 × celda desde abajo
MSIZE = 200.0             # tamaño fijo de medida
SDF_SRC = 128             # celda del atlas fuente del SDF (px), tamaño de letra 0,6 × celda
SDF_CELL = 64            # celda del atlas SDF
SDF_MARGIN = 0.1          # pluma a 0,1 × celda desde la izquierda
SDF_SPREAD = 6.0         # alcance de la distancia (px del atlas SDF)
SDF_MAXCOLS = 10          # 10 × 128 = 1280: más de 100 caracteres distintos → sin SDF (solo bitmap)
ZOOM0 = 1.5               # con zoom ≤ ZOOM0, solo bitmap; con zoom ≥ ZOOM1, solo SDF; en medio, fundido
ZOOM1 = 2.5
HARD_MAX = 8000           # tope duro de Max Chars (spike 3)
NL = chr(10)
SENT = '.!?' + chr(8230)  # fin de frase: . ! ? …
CHANS = [['gx', 'gy', 'ga', 'gk'], ['ux', 'uy', 'up', 'uv'], ['cr', 'cg', 'cb', 'ca'], ['wd', 'ln', 'sn', 'ix']]


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def set_ro(comp, name, val):
	p = getattr(comp.par, name, None)
	if p is None or p.eval() == val:
		return
	p.readOnly = False
	p.val = val
	p.readOnly = True


def canvas(comp):
	if pv(comp, 'Outres', 'project') == 'custom':
		return max(16, int(comp.par.Outsize1.eval())), max(16, int(comp.par.Outsize2.eval()))
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return max(16, int(c.par.w.eval())), max(16, int(c.par.h.eval()))
	return 1280, 720


def sdf_mix(zoom):
	"""Cuánto SDF (0 = solo bitmap, 1 = solo SDF) según el zoom de la vista."""
	t = (float(zoom) - ZOOM0) / (ZOOM1 - ZOOM0)
	t = min(max(t, 0.0), 1.0)
	return t * t * (3.0 - 2.0 * t)


# ---- texto ----
def source_text(comp):
	"""Text DAT (todo su texto) si está; si no, el par Text."""
	d = pv(comp, 'Textdat', None)
	if d is not None and hasattr(d, 'text'):
		return d.text
	return str(pv(comp, 'Text', ''))


def clean_text(s):
	"""NFC, sin retornos de carro ni tabuladores; cada línea del origen es un párrafo."""
	s = unicodedata.normalize('NFC', s).replace(chr(13), '').replace(chr(9), ' ')
	return s


def clip_text(s, mx, mode):
	"""Recorta a mx caracteres: 'sentence' en la última frase completa, 'hard' justo en mx; añade …"""
	if len(s) <= mx:
		return s, False
	t = s[:mx]
	if mode == 'sentence':
		cut = max(t.rfind(e) for e in SENT)
		if cut > 0.3 * mx:
			return t[:cut + 1] + ' ' + chr(8230), True
		cut = t.rfind(' ')
		if cut > 0.3 * mx:
			return t[:cut].rstrip() + chr(8230), True
	return t.rstrip() + chr(8230), True


def paragraphs(s):
	"""Texto → lista de párrafos (listas de palabras). Una línea vacía es un párrafo vacío."""
	return [p.split() for p in s.split(NL)]


# ---- fuente y medidas ----
def _font_to(t, comp):
	ff = str(pv(comp, 'Fontfile', '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, 'Font', 'Arial')).strip() or 'Arial'
	if t.par.font.eval() != font:
		t.par.font = font
	tf = str(pv(comp, 'Typeface', 'Regular'))
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def font_key(comp):
	"""Pone la fuente en metrics0 y en el atlas y devuelve su clave (fuente, estilo, archivo)."""
	mt = comp.op('metrics0')
	_font_to(comp.op('atlas0'), comp)
	_font_to(mt, comp)
	if mt.par.fontsizex.eval() != MSIZE:
		mt.par.fontsizex = MSIZE
	return (mt.par.font.eval(), mt.par.typeface.eval(), mt.par.fontfile.eval())


def adv(comp, fk, c):
	d = ADV.setdefault(fk, {})
	v = d.get(c)
	if v is None:
		v = d[c] = float(comp.op('metrics0').evalTextSize(c)[0])
	return v


def kern(comp, fk, a, b):
	d = KRN.setdefault(fk, {})
	v = d.get((a, b))
	if v is None:
		v = d[(a, b)] = float(comp.op('metrics0').evalTextSize(a + b)[0]) - adv(comp, fk, a) - adv(comp, fk, b)
	return v


def word_entry(comp, fk, w):
	"""(x de la pluma de cada letra, ancho) de una palabra a MSIZE, kerning incluido."""
	key = fk + (w,)
	e = WORDS.get(key)
	if e is None:
		if len(WORDS) > 60000:
			WORDS.clear()
		xs = np.zeros(len(w))
		x = 0.0
		for j, c in enumerate(w):
			xs[j] = x
			x += adv(comp, fk, c) + (kern(comp, fk, c, w[j + 1]) if j + 1 < len(w) else 0.0)
		e = WORDS[key] = (xs, x)
	return e


def cap_ratio(comp, fk):
	"""Altura de las mayúsculas / tamaño de la fuente, medida con una H (una vez por fuente)."""
	if fk in CAP:
		return CAP[fk]
	m = comp.op('text_measure')
	m.par.fontfile = fk[2]
	m.par.font = fk[0]
	if fk[1] in list(m.par.typeface.menuNames):
		m.par.typeface = fk[1]
	r = 0.72
	try:
		m.cook(force=True)
		a = m.numpyArray(delayed=False)[..., 3]
		rows = np.nonzero((a > 0.5).any(axis=1))[0]
		if len(rows):
			r = (rows.max() - 40 + 1) / 160.0
	except Exception as e:
		print('readGEN: medida de fuente', e)
	r = r if 0.3 < r < 1.2 else 0.72
	CAP[fk] = r
	return r


# ---- atlas bitmap (cada carácter distinto una vez, al tamaño en pantalla: 1 texel = 1 px) ----
def build_atlas(comp, fk, chars, f_want):
	t, sp = comp.op('atlas0'), comp.op('spec_atlas0')
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	rows = max(1, int(math.ceil(max(n, 1) / float(cols))))
	cell = int(ATLAS_MAX // cols) if n else 16
	cell = max(16, min(cell, int(math.ceil(f_want / FONT_K)) + 2))
	f = min(f_want, cell * FONT_K)
	advm = {c: adv(comp, fk, c) for c in chars}
	mx = max(advm.values()) * f / MSIZE if advm else 0.0
	if mx > 0.92 * cell:                            # fuentes muy anchas: que la letra quepa en su celda
		f *= 0.92 * cell / mx
	if t.par.fontsizex.eval() != f:
		t.par.fontsizex = f
	a_px = {c: a * f / MSIZE for c, a in advm.items()}
	bl = float(round(BASE_K * cell))
	cmap = {}
	new = [['x', 'y', 'text']]
	for i, c in enumerate(chars):
		x0, y0 = (i % cols) * cell, (i // cols) * cell
		px = float(round((cell - a_px[c]) / 2.0))
		cmap[c] = (x0, y0, px)
		new.append(['%.2f' % (x0 + px), '%.2f' % (y0 + bl), c])
	w, h = cols * cell, rows * cell
	if t.par.resolutionw.eval() != w:
		t.par.resolutionw = w
	if t.par.resolutionh.eval() != h:
		t.par.resolutionh = h
	old = [[c.val for c in sp.row(r)] for r in range(sp.numRows)]
	if new != old:
		sp.clear()
		for r in new:
			sp.appendRow(r)
	ATLAS[comp.path] = {'cell': cell, 'f': f, 'bl': bl, 'w': w, 'h': h, 'map': cmap, 'n': n, 'cols': cols, 'rows': rows,
						'chars': chars, 'fkey': fk}
	if t.errors():
		print('readGEN: atlas0', t.errors())
	return ATLAS[comp.path]


# ---- atlas SDF (celda de 48 px, letra de 0,6 × celda, pluma a la izquierda; independiente del tamaño en pantalla) ----
def build_sdf(comp, fk, chars):
	"""Distancia con signo de cada carácter (Script TOP sdf_atlas). Solo se rehace si cambia la fuente o el juego de
	caracteres (0,24 ms por carácter en numpy + una pasada del Text TOP). Devuelve True si hay SDF."""
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	key = (fk, tuple(chars))
	cur = SDF.get(comp.path)
	if cur is not None and cur['key'] == key:
		return cur['ok']
	if cv2 is None or n == 0 or cols > SDF_MAXCOLS:
		SDF[comp.path] = {'key': key, 'arr': None, 'ok': False, 'cols': cols}
		comp.op('sdf_atlas').cook(force=True)
		return False
	rows = int(math.ceil(n / float(cols)))
	src = comp.op('atlas_sdfsrc')
	sp = comp.op('spec_sdfsrc')
	_font_to(src, comp)
	fs = SDF_SRC * FONT_K
	if src.par.fontsizex.eval() != fs:
		src.par.fontsizex = fs
	if src.par.resolutionw.eval() != cols * SDF_SRC:
		src.par.resolutionw = cols * SDF_SRC
	if src.par.resolutionh.eval() != rows * SDF_SRC:
		src.par.resolutionh = rows * SDF_SRC
	bl = float(round(BASE_K * SDF_SRC))
	mg = SDF_MARGIN * SDF_SRC
	sp.clear()
	sp.appendRow(['x', 'y', 'text'])
	for i, c in enumerate(chars):
		sp.appendRow(['%.2f' % ((i % cols) * SDF_SRC + mg), '%.2f' % ((i // cols) * SDF_SRC + bl), c])
	src.cook(force=True)
	a = src.numpyArray(delayed=False)[..., 3]
	k = float(SDF_CELL) / SDF_SRC
	out = np.zeros((rows * SDF_CELL, cols * SDF_CELL, 4), dtype=np.float32)
	out[..., 3] = 1.0
	out[..., 0:3] = 0.0                              # 0 = muy fuera
	for i in range(n):
		x0, y0 = (i % cols) * SDF_SRC, (i // cols) * SDF_SRC
		cellp = a[y0:y0 + SDF_SRC, x0:x0 + SDF_SRC]
		m = (cellp > 0.5).astype(np.uint8)
		if m.any():
			din = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
			dout = cv2.distanceTransform(1 - m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
			d = np.where(m > 0, din - 0.5, -(dout - 0.5)).astype(np.float32)
			edge = (cellp > 0.03) & (cellp < 0.97)          # borde: el alfa da la posicion exacta dentro del pixel
			d[edge] = cellp[edge] - 0.5
			d = cv2.resize(d * k, (SDF_CELL, SDF_CELL), interpolation=cv2.INTER_AREA)
			v = np.clip(d / (2.0 * SDF_SPREAD) + 0.5, 0.0, 1.0)
		else:
			v = np.zeros((SDF_CELL, SDF_CELL), dtype=np.float32)
		xs, ys = (i % cols) * SDF_CELL, (i // cols) * SDF_CELL
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 0] = v
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 1] = v
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 2] = v
	SDF[comp.path] = {'key': key, 'arr': out, 'ok': True, 'cols': cols}
	comp.op('sdf_atlas').cook(force=True)
	return True


def fill_sdf(scriptOp):
	"""onCook de sdf_atlas: el atlas de distancias (rgba32f; sin SDF, un texel mínimo)."""
	d = SDF.get(scriptOp.parent().path)
	arr = d['arr'] if d is not None and d['arr'] is not None else np.zeros((8, 8, 4), dtype=np.float32)
	scriptOp.copyNumpyArray(arr.astype(np.float32))


# ---- maqueta ----
def layout(comp, fk, paras, W, H):
	"""Párrafos → glifos colocados. Devuelve (dict de arrays por glifo, resumen)."""
	f = max(4.0, float(pv(comp, 'Size', 0.035)) * H)
	k = f / MSIZE
	lead = float(pv(comp, 'Leading', 1.35)) * f
	t200 = float(pv(comp, 'Tracking', 0.0)) * MSIZE
	pad = 0.0 if pv(comp, 'Frame', 'padding') == 'full' else float(pv(comp, 'Padding', 0.06)) * min(W, H)
	fx0, fy0 = pad, pad
	fw, fh = max(f, W - 2.0 * pad), max(f, H - 2.0 * pad)
	ncol = max(1, int(pv(comp, 'Columns', 1)))
	gpx = float(pv(comp, 'Gutter', 2.0)) * f
	colw = max(f, (fw - gpx * (ncol - 1)) / ncol)
	colw200 = colw / k
	S = adv(comp, fk, ' ') + t200
	align = pv(comp, 'Align', 'left')
	jmax = float(pv(comp, 'Justifymax', 2.0))
	cap = cap_ratio(comp, fk) * f

	# palabras (global): texto, x de sus letras, ancho con tracking
	wtxt, ww, wlen = [], [], []
	xs_list = []
	for words in paras:
		for w in words:
			xs, wd = word_entry(comp, fk, w)
			n = len(w)
			wtxt.append(w)
			xs_list.append(xs)
			wlen.append(n)
			ww.append(wd + t200 * n)
	nw = len(wtxt)

	# líneas: [(primera palabra, última + 1, ¿última de su párrafo?)], voraz; un párrafo vacío = una línea en blanco (-1)
	lines = []
	i = 0
	for words in paras:
		if not words:
			lines.append((-1, -1, True))
			continue
		end = i + len(words)
		while i < end:
			j = i + 1
			tot = ww[i]
			while j < end and tot + S + ww[j] <= colw200:
				tot += S + ww[j]
				j += 1
			lines.append((i, j, j >= end))
			i = j
	nl = len(lines)

	# columnas y filas
	cap_rows = max(1, int((fh - cap) / lead) + 1) if fh > cap else 1
	if pv(comp, 'Colfill', 'balance') == 'balance':
		lpc = max(1, min(cap_rows, int(math.ceil(nl / float(ncol)))))
	else:
		lpc = cap_rows
	line_col = np.arange(nl) // lpc
	line_row = np.arange(nl) % lpc
	shown = int(min(nl, lpc * ncol))
	used_rows = min(lpc, nl)
	block = cap + (used_rows - 1) * lead
	va = pv(comp, 'Valign', 'top')
	voff = 0.0 if va == 'top' else ((fh - block) / 2.0 if va == 'center' else fh - block)

	# x de cada palabra dentro de su línea (a MSIZE)
	wx = np.zeros(nw)
	for li, (a, b, lastp) in enumerate(lines):
		if a < 0:
			continue
		n = b - a
		tot = sum(ww[a:b])
		nat = tot + S * (n - 1)
		gap = S
		x0 = 0.0
		if align == 'justify':
			if n > 1 and not lastp:
				g = (colw200 - tot) / (n - 1)
				if g <= S * jmax:
					gap = g
		elif align == 'center':
			x0 = (colw200 - nat) / 2.0
		elif align == 'right':
			x0 = colw200 - nat
		x = x0
		for q in range(a, b):
			wx[q] = x
			x += ww[q] + gap

	# glifos
	if nw == 0:
		return None, {'lines': 0, 'cols': ncol, 'shown': 0, 'glyphs': 0, 'f': f}
	lens = np.array(wlen)
	N = int(lens.sum())
	starts = np.concatenate(([0], np.cumsum(lens)[:-1]))
	loc = np.arange(N) - np.repeat(starts, lens)
	gx200 = np.concatenate(xs_list) + np.repeat(wx, lens) + t200 * loc
	wline = np.zeros(nw, dtype=np.int64)
	for li, (a, b, lastp) in enumerate(lines):
		if a >= 0:
			wline[a:b] = li
	gline = np.repeat(wline, lens)
	gcol = line_col[gline]
	grow = line_row[gline]
	keep = gcol < ncol
	X = fx0 + gcol * (colw + gpx) + gx200 * k
	Yd = fy0 + voff + cap + grow * lead
	chars = ''.join(wtxt)
	codes = np.frombuffer(chars.encode('utf-32-le'), dtype=np.uint32)
	# frase: una más tras una palabra que termina en . ! ? …
	ends = np.array([1 if (len(w) and w[-1] in SENT) else 0 for w in wtxt])
	sn_w = np.concatenate(([0], np.cumsum(ends)[:-1]))
	out = {'X': X, 'Y': H - Yd, 'codes': codes, 'wd': np.repeat(np.arange(nw), lens), 'ln': gline, 'sn': np.repeat(sn_w, lens),
		   'keep': keep, 'chars': chars}
	info = {'lines': nl, 'cols': ncol, 'shown': shown, 'glyphs': int(keep.sum()), 'f': f, 'words': nw, 'lpc': lpc,
			'wordspan': np.stack([starts, starts + lens], axis=1), 'wordline': wline}
	return out, info


def to_arrays(comp, out, at):
	"""Glifos colocados → arrays por canal (CHANS) para glyph_chop."""
	if out is None or not out['keep'].any():
		a = {ch: np.zeros(1, dtype=np.float32) for blk in CHANS for ch in blk}
		a['ca'][0] = 0.0
		return a
	m = out['keep']
	n = int(m.sum())
	codes = out['codes'][m]
	uniq = np.unique(codes)
	mp = at['map']
	x0 = np.zeros(len(uniq)); y0 = np.zeros(len(uniq)); px = np.zeros(len(uniq))
	for i, cd in enumerate(uniq):
		x0[i], y0[i], px[i] = mp.get(chr(int(cd)), (0.0, 0.0, 0.0))
	idx = np.searchsorted(uniq, codes)
	a = {ch: np.zeros(n, dtype=np.float32) for blk in CHANS for ch in blk}
	a['gx'] = np.round(out['X'][m]).astype(np.float32)           # horizontal y a escala 1: cada texel en su píxel
	a['gy'] = np.round(out['Y'][m]).astype(np.float32)
	a['gk'][:] = 1.0
	a['ux'], a['uy'], a['up'] = x0[idx].astype(np.float32), y0[idx].astype(np.float32), px[idx].astype(np.float32)
	col = (float(pv(comp, 'Colorr', 1.0)), float(pv(comp, 'Colorg', 1.0)), float(pv(comp, 'Colorb', 1.0)), float(pv(comp, 'Colora', 1.0)))
	for ch, v in zip(('cr', 'cg', 'cb', 'ca'), col):
		a[ch][:] = v
	a['wd'], a['ln'], a['sn'] = out['wd'][m].astype(np.float32), out['ln'][m].astype(np.float32), out['sn'][m].astype(np.float32)
	a['ix'] = np.arange(n, dtype=np.float32)
	return a


def fill(scriptOp):
	"""onCook de glyph_chop: una muestra por glifo."""
	comp = scriptOp.parent()
	a = DATA.get(comp.path)
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	if a is None:
		scriptOp.numSamples = 1
		for blk in CHANS:
			for ch in blk:
				scriptOp.appendChan(ch)
		return
	arr = a['arr']
	scriptOp.numSamples = len(arr['gx'])
	for blk in CHANS:
		for ch in blk:
			scriptOp.appendChan(ch).copyNumpyArray(arr[ch])


def status(comp, info, cut, nchars, sdf_ok, at):
	msg = '%d chars%s · %d words · %d lines · %d columns' % (nchars, ' (cut)' if cut else '', info.get('words', 0), info['lines'], info['cols'])
	if info['shown'] < info['lines']:
		msg += ' · %d lines do not fit (reduce Size or add columns)' % (info['lines'] - info['shown'])
	if not sdf_ok and at['n'] > 0:
		msg += ' · no SDF (too many distinct characters): blurry when zoomed'
	set_ro(comp, 'Status', msg)


def compose(comp):
	W, H = canvas(comp)
	fk = font_key(comp)
	mx = min(HARD_MAX, max(1, int(pv(comp, 'Maxchars', 3000))))
	raw = clean_text(source_text(comp))
	txt, cut = clip_text(raw, mx, pv(comp, 'Overflow', 'sentence'))
	paras = paragraphs(txt)
	out, info = layout(comp, fk, paras, W, H)
	chars = out['chars'] if out is not None else ''
	at = build_atlas(comp, fk, chars, info['f'])
	sdf_ok = build_sdf(comp, fk, chars)
	arr = to_arrays(comp, out, at)
	DATA[comp.path] = {'arr': arr, 'info': info, 'text': txt, 'paras': paras, 'out': out}
	gc = comp.op('glyph_chop')
	if gc is not None:
		gc.cook(force=True)
	st = comp.op('state')
	if st is not None:
		vals = (len(txt), info['glyphs'], info['lines'], info['cols'], at['cell'], at['bl'], float(sdf_ok), float(cut), at['f'])
		for j, v in enumerate(vals):
			p = getattr(st.par, 'const%dvalue' % j)
			if p.eval() != v:
				p.val = v
	LAST[comp.path] = info
	status(comp, info, cut, len(txt), sdf_ok, at)
	comp.store('rg_key', watch_key(comp))
	an = comp.op('anim')
	if an is not None:
		an.module.refresh(comp)                    # nº de letras / palabras / líneas / frases para la animación
	wake(comp)
	return out


def moving(comp):
	"""¿Algo se anima? (entra o sale texto)."""
	an = comp.op('anim')
	return an is not None and an.module.active(comp)


def wake(comp, frames=4):
	"""Render en vivo unos frames (los uniforms del GLSL MAT se evalúan una vez por frame) y luego congelado."""
	c = comp.op('cache_out')
	if c is not None and not c.par.active.eval():
		c.par.active = True
	cur = comp.fetch('rg_live', None, search=False)
	comp.store('rg_live', max(cur or 0, absTime.frame + frames))


def watch_key(comp):
	"""Lo que no avisa al Parameter Execute: el contenido del Text DAT y el lienzo del proyecto."""
	d = pv(comp, 'Textdat', None)
	return (d.text if d is not None and hasattr(d, 'text') else None, canvas(comp))


def tick(comp):
	if comp.fetch('rg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:
		compose(comp)
	an = comp.op('anim')
	if an is not None:
		an.module.tick(comp)                       # Beat y fase de la animación (solo con Animate On)
	live = comp.fetch('rg_live', None, search=False)
	c = comp.op('cache_out')
	if moving(comp):
		if c is not None and not c.par.active.eval():
			c.par.active = True
	elif live is not None and absTime.frame >= live and c is not None:
		if c.par.active.eval():
			c.cook(force=True)                      # guarda la última imagen aunque nadie mire la salida
			c.par.active = False
		comp.unstore('rg_live')


def init(comp):
	CAP.clear()
	compose(comp)
	an = comp.op('anim')
	if an is not None:
		an.module.init(comp)
'''
ut = make(textDAT, 'util', 0, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Medidas y atlas: metrics0 (evalTextSize a 200 px), text_measure (altura de mayúsculas), atlas0 (bitmap) y
#    atlas_sdfsrc (fuente del SDF, solo se lee con numpy)
# ---------------------------------------------------------------------------
def text_top(name, x, y, specname=None, w=16, h=16, size=200):
	t = make(textTOP, name, x, y)
	setpar(t, 'text', '')
	if specname:
		sp = make(tableDAT, specname, x - 175, y)
		if sp.numRows == 0 or sp[0, 0].val != 'x':
			sp.clear()
			sp.appendRow(['x', 'y', 'text'])
		setpar(t, 'specdat', sp.name)
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'resolutionw', w)
	setpar(t, 'resolutionh', h)
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'fontsizex', size)
	setpar(t, 'keepfontratio', True)
	setpar(t, 'fontautosize', 'nofit')
	setpar(t, 'bgalpha', 0)
	setpar(t, 'fontalpha', 1)
	for n in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
		setpar(t, n, 1)
	setpar(t, 'wordwrap', False)
	for n in ('trackingx', 'trackingy'):
		if getattr(t.par, n, None) is not None:
			setpar(t, n, 0)
	return t

at = text_top('atlas0', 175, 300, 'spec_atlas0', 16, 16, 20)
setpar(at, 'format', 'rgba8fixed')
mt0 = text_top('metrics0', 350, 150)                 # solo para medir (evalTextSize a tamaño fijo); no se procesa
spm = make(tableDAT, 'spec_measure', 0, 150)
spm.clear()
spm.appendRow(['x', 'y', 'text'])
spm.appendRow([20, 40, 'H'])
tm = text_top('text_measure', 175, 150, None, 256, 256, 160)
setpar(tm, 'specdat', spm.name)
ss = text_top('atlas_sdfsrc', 175, 450, 'spec_sdfsrc', 128, 128, 76.8)   # fuente del SDF: celdas de 128 px
setpar(ss, 'format', 'rgba8fixed')

sdb = make(textDAT, 'sdf_cb', 350, 450)
sdb.par.language = 'python'
sdb.text = '''def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	op('util').module.fill_sdf(scriptOp)
	return
'''
sdt = make(scriptTOP, 'sdf_atlas', 525, 450)
setpar(sdt, 'callbacks', sdb.name)
for d in list(sdt.docked):
	if d != sdb:
		d.destroy()

# ---------------------------------------------------------------------------
# 4. Instancias: una muestra por glifo (Script CHOP que solo cocina al forzarlo tras compose)
# ---------------------------------------------------------------------------
gcb = make(textDAT, 'glyph_cb', 350, 300)
gcb.par.language = 'python'
gcb.text = '''def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	op('util').module.fill(scriptOp)
	return
'''
gc = make(scriptCHOP, 'glyph_chop', 525, 300)
setpar(gc, 'callbacks', gcb.name)
for d in list(gc.docked):
	if d != gcb:
		d.destroy()
ng = make(nullCHOP, 'null_glyphs', 700, 300)
connect(ng, 0, gc)

# ---------------------------------------------------------------------------
# 5. Render: un Rectangle 1 × 1 por glifo, GLSL MAT en px con vista (zoom) y fundido bitmap → SDF
# ---------------------------------------------------------------------------
VERT = '''// glyph_mat: un rectángulo 1 × 1 por glifo = su celda del atlas bitmap, colocada en px, con la vista (centro + zoom).
// Custom attrib 0 = (x, y de la pluma en px del lienzo, giro, escala), 1 = (celda x0, y0 en el atlas, pluma dentro de la celda, variante),
// 2 = color RGBA (recto), 3 = (palabra, línea, frase, índice).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // x = celda (px), y = línea base en la celda, zw = tamaño del atlas bitmap
uniform vec4 uFont;      // x = tamaño de letra del atlas bitmap, y = letra del SDF (px del atlas SDF), z = celda SDF, w = alcance SDF
uniform vec4 uSdf;       // xy = tamaño del atlas SDF, z = pluma en la celda SDF (x), w = línea base en la celda SDF
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom, w = mezcla SDF (0 = bitmap, 1 = SDF)

out Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
} oVert;

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	float Z = uView.z;
	vec2 locA = q * uAtlas0.x - vec2(a1.z, uAtlas0.y);          // px del atlas respecto a la pluma
	vec2 loc = locA * a0.w * Z;
	float c = cos(a0.z);
	float s = sin(a0.z);
	vec2 pen = (a0.xy - uView.xy) * Z + uRes.xy * 0.5;
	vec2 pos = pen + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * uAtlas0.x) / uAtlas0.zw;
	vec2 e = locA / uFont.x;                                    // em respecto a la pluma
	vec2 o = floor(a1.xy / uAtlas0.x + 0.5) * uFont.z;          // celda del mismo carácter en el atlas SDF
	oVert.so = o;
	oVert.sp = o + vec2(uSdf.z, uSdf.w) + e * uFont.y;
	oVert.sk = uFont.x * a0.w * Z / uFont.y;                    // px de pantalla por px del atlas SDF
	oVert.col = a2;
	gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
PIX = '''// glyph_mat: alfa del glifo = mezcla de bitmap y SDF × color; salida premultiplicada.
uniform sampler2D sAtlas0;
uniform sampler2D sSdf;
uniform vec4 uFont;
uniform vec4 uSdf;
uniform vec4 uView;

in Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	float a = texture(sAtlas0, iVert.uv).a;
	if (uView.w > 0.0) {
		vec2 sp = clamp(iVert.sp, iVert.so + 1.0, iVert.so + uFont.z - 1.0);   // sin sangrar a la celda vecina
		float d = (texture(sSdf, sp / uSdf.xy).r - 0.5) * 2.0 * uFont.w;       // px del atlas SDF, + = dentro
		float ad = clamp(d * iVert.sk + 0.5, 0.0, 1.0);
		a = mix(a, ad, uView.w);
	}
	a *= iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
mat = make(glslMAT, 'glyph_mat', 875, 450)
vd = make(textDAT, 'glyph_vertex', 875, 600)
vd.par.language = 'glsl'
vd.text = VERT
pd = make(textDAT, 'glyph_pixel', 1050, 600)
pd.par.language = 'glsl'
pd.text = PIX
for d in list(mat.docked):
	if d not in (vd, pd):
		d.destroy()
vd.dock = mat
pd.dock = mat
setpar(mat, 'vdat', vd.name)
setpar(mat, 'pdat', pd.name)
mat.seq.sampler.numBlocks = 2
setpar(mat, 'sampler0name', 'sAtlas0')
setpar(mat, 'sampler0top', 'atlas0')
setpar(mat, 'sampler0filter', 'mipmaplinear')
setpar(mat, 'sampler1name', 'sSdf')
setpar(mat, 'sampler1top', 'sdf_atlas')
setpar(mat, 'sampler1filter', 'linear')
for k_ in (0, 1):
	for ax_ in 'uvw':
		setpar(mat, 'sampler%dextend%s' % (k_, ax_), 'zero' if k_ == 0 else 'hold')
mat.seq.vec.numBlocks = 5
setpar(mat, 'vec0name', 'uRes')
setexpr(mat, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(mat, 'vec0valuey', U + 'canvas(parent())[1]')
setpar(mat, 'vec1name', 'uAtlas0')
setexpr(mat, 'vec1valuex', "op('state')['atlascell']")                       # se escribe en compose
setexpr(mat, 'vec1valuey', "op('state')['atlasbl']")
setexpr(mat, 'vec1valuez', "op('atlas0').width")
setexpr(mat, 'vec1valuew', "op('atlas0').height")
setpar(mat, 'vec2name', 'uFont')
setexpr(mat, 'vec2valuex', "op('state')['atlasf']")
setexpr(mat, 'vec2valuey', U + 'SDF_SRC * ' + U + 'FONT_K * ' + U + 'SDF_CELL / ' + U + 'SDF_SRC')
setexpr(mat, 'vec2valuez', U + 'SDF_CELL')
setexpr(mat, 'vec2valuew', U + 'SDF_SPREAD')
setpar(mat, 'vec3name', 'uSdf')
setexpr(mat, 'vec3valuex', "op('sdf_atlas').width")
setexpr(mat, 'vec3valuey', "op('sdf_atlas').height")
setexpr(mat, 'vec3valuez', U + 'SDF_MARGIN * ' + U + 'SDF_CELL')
setexpr(mat, 'vec3valuew', 'round(' + U + 'BASE_K * ' + U + 'SDF_SRC) * ' + U + 'SDF_CELL / ' + U + 'SDF_SRC')
setpar(mat, 'vec4name', 'uView')
setexpr(mat, 'vec4valuex', 'parent().par.Viewx * ' + U + 'canvas(parent())[0]')
setexpr(mat, 'vec4valuey', 'parent().par.Viewy * ' + U + 'canvas(parent())[1]')
setexpr(mat, 'vec4valuez', 'parent().par.Viewzoom')
setexpr(mat, 'vec4valuew', U + "sdf_mix(parent().par.Viewzoom) * op('state')['sdfok']")
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'omsa')
setpar(mat, 'srcblenda', 'one')
setpar(mat, 'destblenda', 'omsa')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)
setpar(mat, 'cullface', 'neither')

geo = make(geometryCOMP, 'glyph_geo', 875, 300)
for o in list(geo.children):
	if o.name != 'rect':
		o.destroy()
rc = make(rectangleSOP, 'rect', 0, 0, parent=geo)
setpar(rc, 'sizex', 1)
setpar(rc, 'sizey', 1)
rc.render = True
rc.display = True
setpar(geo, 'material', 'glyph_mat')            # pars de un COMP: rutas desde su padre (el hermano por nombre)
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'oplength')
setpar(geo, 'instanceop', 'null_glyphs')
for a_ in ('instancetx', 'instancety', 'instancetz', 'instancesx', 'instancesy', 'instancesz'):
	setpar(geo, a_, '')
geo.seq.instance.numBlocks = 4
for k_, chs in enumerate((('gx', 'gy', 'ga', 'gk'), ('ux', 'uy', 'up', 'uv'), ('cr', 'cg', 'cb', 'ca'), ('wd', 'ln', 'sn', 'ix'))):
	setpar(geo, 'instance%dcustomop' % k_, 'null_glyphs')
	for cn, ch in zip('xyzw', chs):
		setpar(geo, 'instance%dcustom%s' % (k_, cn), ch)

cam = make(cameraCOMP, 'cam', 875, 150)
setpar(cam, 'projection', 'ortho')
setpar(cam, 'tz', 10)
setpar(cam, 'far', 100)

rd = make(renderTOP, 'render', 1050, 300)
setpar(rd, 'camera', 'cam')
setpar(rd, 'geometry', 'glyph_geo')
setpar(rd, 'lights', '')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(rd, 'resolutionh', U + 'canvas(parent())[1]')
setpar(rd, 'format', 'rgba8fixed')
setpar(rd, 'antialias', 'aa1')                    # las letras van en px enteros y el SDF se suaviza solo: sin MSAA
for ch, n in (('bgcolorr', 'Backgroundr'), ('bgcolorg', 'Backgroundg'), ('bgcolorb', 'Backgroundb')):
	setexpr(rd, ch, 'parent().par.%s * parent().par.Backgrounda' % n)   # fondo premultiplicado
setexpr(rd, 'bgcolora', 'parent().par.Backgrounda')
# El Render TOP se procesa cada frame que alguien lo mira, aunque nada cambie: cache_out lo congela;
# util.wake lo activa unos frames tras cada cambio (y mientras algo se mueva).
cch = make(cacheTOP, 'cache_out', 1225, 300)
connect(cch, 0, rd)
setpar(cch, 'cachesize', 1)
setpar(cch, 'outputindex', 0)
setpar(cch, 'alwayscook', False)
no = make(nullTOP, 'null_out', 1400, 300)
connect(no, 0, cch)
o1 = make(outTOP, 'out1', 1575, 300)
connect(o1, 0, no)
o1.par.label = 'read'

# ---------------------------------------------------------------------------
# 6. Estado
# ---------------------------------------------------------------------------
STATE = ('chars', 'glyphs', 'lines', 'columns', 'atlascell', 'atlasbl', 'sdfok', 'cut', 'atlasf')
stc = make(constantCHOP, 'state', 1050, -100)
stc.seq.const.numBlocks = len(STATE)
for j, ch in enumerate(STATE):
	setpar(stc, 'const%dname' % j, ch)
o2 = make(outCHOP, 'out2', 1225, -100)
connect(o2, 0, stc)
o2.par.label = 'state'

# ---------------------------------------------------------------------------
# 7. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'param_exec', 525, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''SKIP = ('Status', 'Version', 'Module', 'Docs')
VIEW = ('Viewzoom', 'Viewx', 'Viewy')

def onValueChange(par, prev):
	if par.name in SKIP or par.readOnly:
		return
	if par.name in VIEW:                       # solo la vista: los uniforms, sin rehacer la maqueta
		op('util').module.wake(parent())
		return
	op('util').module.compose(parent())
	return

def onPulse(par):
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return
'''
ex = make(executeDAT, 'exec_frame', 700, 600)
setpar(ex, 'start', True)
setpar(ex, 'create', True)
setpar(ex, 'framestart', True)
ex.text = '''def onStart():
	op('util').module.init(parent())
	return

def onCreate():
	op('util').module.init(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.tick(parent())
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

# ---------------------------------------------------------------------------
# 8. Menús de fuente (al final: necesitan que exista el atlas, #157) y arranque
# ---------------------------------------------------------------------------
comp.par.Font.menuSource = "me.op('atlas0').par.font"
comp.par.Typeface.menuSource = "me.op('atlas0').par.typeface"
if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
comp.showCustomOnly = True
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
pe.cook(force=True)
ut.module.init(comp)
print('build1: OK', VERSION)

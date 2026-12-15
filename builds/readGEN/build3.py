# readGEN — build3: búsqueda de palabras y destacados (Color, Font, Size con Reserve / Overlay, Underline, Pill, Oval)
# Ejecutar DENTRO del COMP, después de build1 y build2 (Text DAT build3 → Run Script). Idempotente.
#
#   Página Highlight. Terms (separados por |) se buscan en el texto sin tildes ni mayúsculas (Whole Word, First / All); las
#   palabras con coincidencia llevan color, fuente y tamaño propios. Reserve: el hueco se reserva a Size Max y el resto del texto
#   no se mueve; Overlay: hueco normal y la palabra crece desde su centro. Los adornos van en deco_geo (SDF en el pixel shader).

comp = me.parent()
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


def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p


VERSION = '0.3.0'

# ---------------------------------------------------------------------------
# 1. Parámetros: página Highlight
# ---------------------------------------------------------------------------
pg = page('Highlight')
text(pg, 'Terms', 'Terms (separated by |)', 'ciutat|cançó|llums')
toggle(pg, 'Hlon', 'Highlight', True)
toggle(pg, 'Wholeword', 'Whole Word', True)
menu(pg, 'Occ', 'Occurrences', ['first', 'all'], ['First of Each Term', 'All'], 'all')
p = color(pg, 'Hlcolor', 'Color', (0.86, 1.0, 0.18, 1.0))
section(p)
strmenu(pg, 'Hlfont', 'Font (empty = same)', '')
strmenu(pg, 'Hltypeface', 'Style (empty = same)', '')
p = num(pg, 'f', 'Hlsize', 'Size (× text)', 1.25, 0.5, 2.5, (True, False))
menu(pg, 'Sizemode', 'Size Mode', ['reserve', 'overlay'], ['Reserve (others stay put)', 'Overlay (grows from centre)'], 'reserve')
p = num(pg, 'f', 'Sizemax', 'Size Max (reserved ×)', 1.5, 1.0, 2.5, (True, False))
p.enableExpr = "me.par.Sizemode == 'reserve'"
p = toggle(pg, 'Hlunder', 'Underline', False)
section(p)
num(pg, 'f', 'Ulthick', 'Underline Thickness (em)', 0.07, 0.01, 0.5, (True, False))
num(pg, 'f', 'Uloffset', 'Underline Offset (em)', 0.14, -0.5, 1.0, (False, False))
p = toggle(pg, 'Hlpill', 'Pill', False)
section(p)
color(pg, 'Pillcolor', 'Pill Color', (1.0, 0.36, 0.96, 1.0))
num(pg, 'f', 'Pillpadx', 'Pill Padding X (em)', 0.3, 0.0, 2.0, (True, False))
num(pg, 'f', 'Pillpady', 'Pill Padding Y (em)', 0.2, 0.0, 2.0, (True, False))
num(pg, 'f', 'Pillround', 'Pill Roundness', 1.0, 0.0, 1.0)
p = toggle(pg, 'Hloval', 'Oval', False)
section(p)
num(pg, 'f', 'Ovalpad', 'Oval Padding (em)', 0.15, 0.0, 2.0, (True, False))
num(pg, 'f', 'Ovalthick', 'Oval Thickness (em)', 0.06, 0.01, 0.5, (True, False))
color(pg, 'Orncolor', 'Underline / Oval Color', (0.86, 1.0, 0.18, 1.0))
sort_page(pg, ['Terms', 'Hlon', 'Wholeword', 'Occ', 'Hlcolor', 'Hlfont', 'Hltypeface', 'Hlsize', 'Sizemode', 'Sizemax', 'Hlunder', 'Ulthick',
			   'Uloffset', 'Hlpill', 'Pillcolor', 'Pillpadx', 'Pillpady', 'Pillround', 'Hloval', 'Ovalpad', 'Ovalthick', 'Orncolor'])

ORDER = ['Text', 'Layout', 'Style', 'Highlight', 'Camera', 'Animate', 'Trigger', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
q_ = getattr(comp.par, 'Version', None)
if q_ is not None:
	q_.readOnly = False
	q_.val = VERSION
	q_.readOnly = True
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Módulo util (búsqueda, destacados, dos atlas) y shaders
# ---------------------------------------------------------------------------
UTIL = '''# util de readGEN: texto largo → palabras → maqueta (marco, columnas, alineación) → atlas bitmap + SDF → instancias.
# DATA[comp.path] = arrays por glifo que lee glyph_chop (Script CHOP) al forzar su cook tras compose.
# Medidas: ancho de cada carácter y kerning de cada par, medidos una vez con evalTextSize de metrics0 a 200 px (en caché):
# cualquier cadena = suma de avances + kerning de sus pares (error < 0,002 px a 200 px, medido en el spike 2).
import math
import re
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
NAMES = {0: {'atlas': 'atlas0', 'spec': 'spec_atlas0', 'metrics': 'metrics0', 'ssrc': 'atlas_sdfsrc', 'sspec': 'spec_sdfsrc', 'sdf': 'sdf_atlas'},
		 1: {'atlas': 'atlas1', 'spec': 'spec_atlas1', 'metrics': 'metrics1', 'ssrc': 'atlas_sdfsrc1', 'sspec': 'spec_sdfsrc1', 'sdf': 'sdf_atlas1'}}
MOP = {}                  # comp.path → {clave de fuente: nombre del Text TOP que la mide}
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
def _font_to(t, comp, idx=0):
	"""Pone la fuente del módulo (idx 0) o la del destacado (idx 1: Hl Font / Hl Style; vacío = la del texto) en un Text TOP."""
	ff = str(pv(comp, 'Fontfile', '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, 'Font', 'Arial')).strip() or 'Arial'
	tf = str(pv(comp, 'Typeface', 'Regular'))
	if idx:
		font = str(pv(comp, 'Hlfont', '')).strip() or font
		tf = str(pv(comp, 'Hltypeface', '')).strip() or tf
	if t.par.font.eval() != font:
		t.par.font = font
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def font_key(comp, idx=0):
	"""Pone la fuente en su metrics y en su atlas y devuelve su clave (fuente, estilo, archivo)."""
	nm = NAMES[idx]
	mt = comp.op(nm['metrics'])
	_font_to(comp.op(nm['atlas']), comp, idx)
	_font_to(mt, comp, idx)
	if mt.par.fontsizex.eval() != MSIZE:
		mt.par.fontsizex = MSIZE
	fk = (mt.par.font.eval(), mt.par.typeface.eval(), mt.par.fontfile.eval())
	d = MOP.setdefault(comp.path, {})
	if idx == 0:
		d.clear()
	d.setdefault(fk, nm['metrics'])
	return fk


def adv(comp, fk, c):
	d = ADV.setdefault(fk, {})
	v = d.get(c)
	if v is None:
		v = d[c] = float(comp.op(MOP.get(comp.path, {}).get(fk, 'metrics0')).evalTextSize(c)[0])
	return v


def kern(comp, fk, a, b):
	d = KRN.setdefault(fk, {})
	v = d.get((a, b))
	if v is None:
		v = d[(a, b)] = float(comp.op(MOP.get(comp.path, {}).get(fk, 'metrics0')).evalTextSize(a + b)[0]) - adv(comp, fk, a) - adv(comp, fk, b)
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
def build_atlas(comp, fk, chars, f_want, idx=0):
	t, sp = comp.op(NAMES[idx]['atlas']), comp.op(NAMES[idx]['spec'])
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
	ATLAS[(comp.path, idx)] = {'cell': cell, 'f': f, 'bl': bl, 'w': w, 'h': h, 'map': cmap, 'n': n, 'cols': cols, 'rows': rows,
							   'chars': chars, 'fkey': fk}
	if t.errors():
		print('readGEN: %s' % NAMES[idx]['atlas'], t.errors())
	return ATLAS[(comp.path, idx)]


# ---- atlas SDF (celda de 48 px, letra de 0,6 × celda, pluma a la izquierda; independiente del tamaño en pantalla) ----
def build_sdf(comp, fk, chars, idx=0):
	"""Distancia con signo de cada carácter (Script TOP sdf_atlas). Solo se rehace si cambia la fuente o el juego de
	caracteres (0,24 ms por carácter en numpy + una pasada del Text TOP). Devuelve True si hay SDF."""
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	key = (fk, tuple(chars))
	nm = NAMES[idx]
	cur = SDF.get((comp.path, idx))
	if cur is not None and cur['key'] == key:
		return cur['ok']
	if cv2 is None or n == 0 or cols > SDF_MAXCOLS:
		SDF[(comp.path, idx)] = {'key': key, 'arr': None, 'ok': False, 'cols': cols}
		comp.op(nm['sdf']).cook(force=True)
		return False
	rows = int(math.ceil(n / float(cols)))
	src = comp.op(nm['ssrc'])
	sp = comp.op(nm['sspec'])
	_font_to(src, comp, idx)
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
	SDF[(comp.path, idx)] = {'key': key, 'arr': out, 'ok': True, 'cols': cols}
	comp.op(nm['sdf']).cook(force=True)
	return True


def fill_sdf(scriptOp):
	"""onCook de sdf_atlas: el atlas de distancias (rgba32f; sin SDF, un texel mínimo)."""
	d = SDF.get((scriptOp.parent().path, 1 if scriptOp.name.endswith('1') else 0))
	arr = d['arr'] if d is not None and d['arr'] is not None else np.zeros((8, 8, 4), dtype=np.float32)
	scriptOp.copyNumpyArray(arr.astype(np.float32))


# ---- búsqueda: términos del campo Terms dentro del texto, sin tildes ni mayúsculas (spike 4) ----
FOLD = {'’': "'", 'ʼ': "'", '‘': "'", '`': "'", '´': "'", '•': '·', '⋅': '·', '‧': '·', '∙': '·', '“': '"', '”': '"', '«': '"', '»': '"',
		'–': '-', '—': '-', '‐': '-', '‑': '-', 'ŀ': 'l·', 'Ŀ': 'l·', 'ß': 'ss', 'æ': 'ae', 'Æ': 'ae', 'œ': 'oe', 'Œ': 'oe', 'ø': 'o',
		'Ø': 'o', 'ł': 'l', 'Ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th'}
NCACHE = {}
PREP = {}                 # comp.path → (texto, normalizado, mapa a carácter de origen, glifo de cada carácter)
LLDOT = re.compile('(?<=l)[.](?=l)')       # l.l = l·l (la ela geminada escrita con punto)


def nchar(c):
	r = NCACHE.get(c)
	if r is None:
		r = FOLD.get(c)
		if r is None:
			d = ''.join(x for x in unicodedata.normalize('NFKD', c) if not unicodedata.combining(x))
			r = ''.join(FOLD.get(x, x) for x in d.casefold())
		if c.isspace():
			r = ' '
		NCACHE[c] = r
	return r


def normalize(s):
	"""(texto normalizado, mapa: índice de carácter de origen de cada carácter normalizado)."""
	out, m = [], []
	for i, c in enumerate(s):
		r = nchar(c)
		out.append(r)
		m.extend([i] * len(r))
	return ''.join(out), m


def prepare(comp, txt):
	"""Una vez por texto: normalizado + mapas. glifo[i] = nº de glifo (letras sin espacios) del carácter i."""
	p = PREP.get(comp.path)
	if p is not None and p[0] == txt:
		return p
	n, m = normalize(txt)
	n = LLDOT.sub('·', n)
	nonsp = np.fromiter((not c.isspace() for c in txt), dtype=np.int64, count=len(txt))
	p = PREP[comp.path] = (txt, n, m, np.cumsum(nonsp) - 1)
	return p


def _wordish(n, i):
	if i < 0 or i >= len(n):
		return False
	ch = n[i]
	if ch.isalnum():
		return True
	return ch == '·' and 0 < i < len(n) - 1 and n[i - 1].isalnum() and n[i + 1].isalnum()


def find_matches(comp, txt, terms, whole, first):
	"""[(término, nº de aparición, glifo inicial, glifo final + 1)], por término y en orden del texto."""
	if not terms or not txt:
		return []
	_, n, m, gl = prepare(comp, txt)
	res = []
	for ti, term in enumerate(terms):
		q, _ = normalize(term.strip())
		q = LLDOT.sub('·', re.sub(' +', ' ', q)).strip()
		if not q:
			continue
		i, occ = 0, 0
		while True:
			k = n.find(q, i)
			if k < 0:
				break
			e = k + len(q)
			if not whole or (not (_wordish(n, k - 1) and _wordish(n, k)) and not (_wordish(n, e) and _wordish(n, e - 1))):
				res.append((ti, occ, int(gl[m[k]]), int(gl[m[e - 1]]) + 1))
				occ += 1
				if first:
					break
				i = e
			else:
				i = k + 1
	return res


# ---- maqueta ----
def layout(comp, fk, fk2, paras, W, H, matches):
	"""Párrafos → glifos colocados. Las palabras con una coincidencia llevan la fuente y el tamaño del destacado.
	Reserve: su hueco se reserva a Size Max (el resto del texto no se mueve); Overlay: hueco normal, la palabra crece desde su centro."""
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

	# palabras destacadas: la palabra que contiene el primer y el último glifo de cada coincidencia y las de en medio
	flat = [w for words in paras for w in words]
	nw = len(flat)
	hw = np.zeros(nw, dtype=bool)
	hits = []
	if matches and nw:
		wend = np.cumsum([len(w) for w in flat])
		for (ti, occ, g0, g1) in matches:
			w0 = int(np.searchsorted(wend, g0, side='right'))
			w1 = int(np.searchsorted(wend, g1 - 1, side='right'))
			hw[w0:w1 + 1] = True
			hits.append({'term': ti, 'occ': occ, 'w0': w0, 'w1': w1})
	reserve = pv(comp, 'Sizemode', 'reserve') == 'reserve'
	smax = max(1.0, float(pv(comp, 'Sizemax', 1.5)))
	hs = max(0.3, float(pv(comp, 'Hlsize', 1.2)))
	seff = min(hs, smax) if reserve else hs

	# palabras (global): texto, x de sus letras, ancho natural con tracking, hueco, escala
	wtxt, wlen, wnat, wslot, wsv = [], [], [], [], []
	xs_list = []
	for w in flat:
		h = bool(hw[len(wtxt)])
		xs, wd = word_entry(comp, fk2 if h else fk, w)
		n = len(w)
		nat = wd + t200 * n
		sv = seff if h else 1.0
		wtxt.append(w)
		xs_list.append(xs)
		wlen.append(n)
		wnat.append(nat)
		wsv.append(sv)
		wslot.append(nat * max(smax, sv) if (h and reserve) else nat)
	ww = wslot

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

	# x del hueco de cada palabra dentro de su línea (a MSIZE)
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
		return None, {'lines': 0, 'cols': ncol, 'shown': 0, 'glyphs': 0, 'f': f, 'seff': seff, 'hits': [], 'nhw': 0}
	lens = np.array(wlen)
	N = int(lens.sum())
	starts = np.concatenate(([0], np.cumsum(lens)[:-1]))
	loc = np.arange(N) - np.repeat(starts, lens)
	slot_a, nat_a, sv_a = np.array(ww), np.array(wnat), np.array(wsv)
	svg = np.repeat(sv_a, lens)
	gx200 = np.repeat(wx + slot_a / 2.0, lens) + (np.concatenate(xs_list) + t200 * loc - np.repeat(nat_a / 2.0, lens)) * svg
	wline = np.zeros(nw, dtype=np.int64)
	for li, (a, b, lastp) in enumerate(lines):
		if a >= 0:
			wline[a:b] = li
	gline = np.repeat(wline, lens)
	gcol = line_col[gline]
	grow = line_row[gline]
	keep = gcol < ncol
	X = fx0 + gcol * (colw + gpx) + gx200 * k
	Yd = fy0 + voff + cap + grow * lead + 0.35 * f * (svg - 1.0)       # lo grande crece desde el centro de la x: la base baja
	chars = ''.join(wtxt)
	codes = np.frombuffer(chars.encode('utf-32-le'), dtype=np.uint32)
	# frase: una más tras una palabra que termina en . ! ? …
	ends = np.array([1 if (len(w) and w[-1] in SENT) else 0 for w in wtxt])
	sn_w = np.concatenate(([0], np.cumsum(ends)[:-1]))
	hwg = np.repeat(hw, lens)
	out = {'X': X, 'Y': H - Yd, 'codes': codes, 'wd': np.repeat(np.arange(nw), lens), 'ln': gline, 'sn': np.repeat(sn_w, lens),
		   'keep': keep, 'chars': chars, 'hwg': hwg}
	# cajas de las palabras (px del lienzo, y hacia arriba) para los adornos y la cámara
	wcol = line_col[wline]
	wcx = fx0 + wcol * (colw + gpx) + (wx + slot_a / 2.0) * k
	whalf = nat_a * sv_a * k / 2.0
	wbase = H - (fy0 + voff + cap + line_row[wline] * lead + 0.35 * f * (sv_a - 1.0))
	for h in hits:                                                   # un trozo por línea (y columna) de cada coincidencia
		segs = []
		w = h['w0']
		while w <= h['w1']:
			e = w
			while e + 1 <= h['w1'] and wline[e + 1] == wline[w]:
				e += 1
			if wcol[w] < ncol:
				segs.append({'x0': float(wcx[w] - whalf[w]), 'x1': float(wcx[e] + whalf[e]), 'base': float(wbase[w]), 'sv': float(sv_a[w]),
							 'line': int(wline[w]), 'col': int(wcol[w])})
			w = e + 1
		h['segs'] = segs
	info = {'lines': nl, 'cols': ncol, 'shown': shown, 'glyphs': int(keep.sum()), 'f': f, 'words': nw, 'lpc': lpc,
			'wordspan': np.stack([starts, starts + lens], axis=1), 'wordline': wline, 'seff': seff, 'hits': hits, 'nhw': int(hw.sum()),
			'cap': cap, 'capr': cap / f}
	out['chars0'] = ''.join(w for w, h in zip(wtxt, hw) if not h)
	out['chars1'] = ''.join(w for w, h in zip(wtxt, hw) if h)
	return out, info


def to_arrays(comp, out, ats):
	"""Glifos colocados → arrays por canal (CHANS) para glyph_chop. ats = (atlas del texto, atlas del destacado)."""
	if out is None or not out['keep'].any():
		a = {ch: np.zeros(1, dtype=np.float32) for blk in CHANS for ch in blk}
		a['ca'][0] = 0.0
		return a
	m = out['keep']
	n = int(m.sum())
	codes = out['codes'][m]
	var = out['hwg'][m]
	x0 = np.zeros(n); y0 = np.zeros(n); px = np.zeros(n)
	for v in (0, 1):
		sel = var == bool(v)
		if not sel.any():
			continue
		mp = ats[v]['map']
		cs = codes[sel]
		uniq = np.unique(cs)
		tx = np.zeros((len(uniq), 3))
		for i, cd in enumerate(uniq):
			tx[i] = mp.get(chr(int(cd)), (0.0, 0.0, 0.0))
		ii = np.searchsorted(uniq, cs)
		x0[sel], y0[sel], px[sel] = tx[ii, 0], tx[ii, 1], tx[ii, 2]
	a = {ch: np.zeros(n, dtype=np.float32) for blk in CHANS for ch in blk}
	a['gx'] = np.round(out['X'][m]).astype(np.float32)           # horizontal y a escala 1: cada texel en su píxel
	a['gy'] = np.round(out['Y'][m]).astype(np.float32)
	a['gk'][:] = 1.0
	a['ux'], a['uy'], a['up'] = x0.astype(np.float32), y0.astype(np.float32), px.astype(np.float32)
	a['uv'] = var.astype(np.float32)
	col = (float(pv(comp, 'Colorr', 1.0)), float(pv(comp, 'Colorg', 1.0)), float(pv(comp, 'Colorb', 1.0)), float(pv(comp, 'Colora', 1.0)))
	hcol = (float(pv(comp, 'Hlcolorr', 1.0)), float(pv(comp, 'Hlcolorg', 1.0)), float(pv(comp, 'Hlcolorb', 1.0)), float(pv(comp, 'Hlcolora', 1.0)))
	for ch, v, hv in zip(('cr', 'cg', 'cb', 'ca'), col, hcol):
		a[ch][:] = np.where(var, hv, v)
	a['wd'], a['ln'], a['sn'] = out['wd'][m].astype(np.float32), out['ln'][m].astype(np.float32), out['sn'][m].astype(np.float32)
	a['ix'] = np.arange(n, dtype=np.float32)
	return a


def build_deco(comp, info):
	"""Adornos de los destacados (Pill, Underline, Oval): una instancia por trozo y adorno, en px del lienzo."""
	rows = []
	if info.get('hits'):
		cr = info.get('capr', 0.72)
		pill, ul, ov = pv(comp, 'Hlpill', False), pv(comp, 'Hlunder', False), pv(comp, 'Hloval', False)
		f = info['f']
		pc = (pv(comp, 'Pillcolorr', 1), pv(comp, 'Pillcolorg', 1), pv(comp, 'Pillcolorb', 1), pv(comp, 'Pillcolora', 1))
		oc = (pv(comp, 'Orncolorr', 1), pv(comp, 'Orncolorg', 1), pv(comp, 'Orncolorb', 1), pv(comp, 'Orncolora', 1))
		for h in info['hits']:
			for sg in h['segs']:
				em = f * sg['sv']
				cx, hx = (sg['x0'] + sg['x1']) / 2.0, (sg['x1'] - sg['x0']) / 2.0
				cy = sg['base'] + cr * em / 2.0
				if pill:
					rows.append((cx, cy, hx + float(pv(comp, 'Pillpadx', 0.3)) * em, cr * em / 2.0 + float(pv(comp, 'Pillpady', 0.2)) * em,
								 0, 0, float(pv(comp, 'Pillround', 1.0))) + pc)
				if ul:
					th = max(1.0, float(pv(comp, 'Ulthick', 0.07)) * em)
					rows.append((cx, sg['base'] - float(pv(comp, 'Uloffset', 0.14)) * em - th / 2.0, hx, th / 2.0, 0, 0, 1.0) + oc)
				if ov:
					pd = float(pv(comp, 'Ovalpad', 0.25)) * em
					rows.append((cx, cy, hx * 1.1 + pd * 1.3, cr * em / 2.0 * 1.15 + pd * 0.9, 1, max(1.0, float(pv(comp, 'Ovalthick', 0.06)) * em), 1.0) + oc)
	if not rows:
		rows = [(0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0)]
	return np.array(rows, dtype=np.float32)


DECOCH = ('dx', 'dy', 'dhx', 'dhy', 'dt', 'dth', 'drd', 'dr', 'dg', 'db', 'da')


def fill_deco(scriptOp):
	"""onCook de deco_chop: una muestra por adorno."""
	comp = scriptOp.parent()
	d = DATA.get(comp.path)
	arr = d['deco'] if d is not None and 'deco' in d else np.zeros((1, len(DECOCH)), dtype=np.float32)
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = len(arr)
	for j, ch in enumerate(DECOCH):
		scriptOp.appendChan(ch).copyNumpyArray(arr[:, j].astype(np.float32))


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


def status(comp, info, cut, nchars, sdf_ok, at, nterms=0):
	msg = '%d chars%s · %d words · %d lines · %d columns' % (nchars, ' (cut)' if cut else '', info.get('words', 0), info['lines'], info['cols'])
	if nterms:
		msg += ' · %d matches of %d terms' % (len(info.get('hits', [])), nterms)
	if info['shown'] < info['lines']:
		msg += ' · %d lines do not fit (reduce Size or add columns)' % (info['lines'] - info['shown'])
	if not sdf_ok and at['n'] > 0:
		msg += ' · no SDF (too many distinct characters): blurry when zoomed'
	set_ro(comp, 'Status', msg)


def setch(comp, name, val):
	st = comp.op('state')
	if st is None:
		return
	for j in range(st.seq.const.numBlocks):
		if getattr(st.par, 'const%dname' % j).eval() == name:
			p = getattr(st.par, 'const%dvalue' % j)
			if abs(float(p.eval()) - float(val)) > 1e-9:
				p.val = float(val)
			return


def terms_of(comp):
	return [t.strip() for t in str(pv(comp, 'Terms', '')).split('|') if t.strip()]


def compose(comp):
	W, H = canvas(comp)
	fk = font_key(comp)
	mx = min(HARD_MAX, max(1, int(pv(comp, 'Maxchars', 3000))))
	raw = clean_text(source_text(comp))
	txt, cut = clip_text(raw, mx, pv(comp, 'Overflow', 'sentence'))
	paras = paragraphs(txt)
	terms = terms_of(comp) if pv(comp, 'Hlon', True) else []
	matches = find_matches(comp, txt, terms, bool(pv(comp, 'Wholeword', True)), pv(comp, 'Occ', 'all') == 'first')
	fk2 = font_key(comp, 1)
	out, info = layout(comp, fk, fk2, paras, W, H, matches)
	c0 = out['chars0'] if out is not None else ''
	c1 = out['chars1'] if out is not None else ''
	at0 = build_atlas(comp, fk, c0, info['f'], 0)
	at1 = build_atlas(comp, fk2, c1, info['f'] * info['seff'], 1)
	sdf0 = build_sdf(comp, fk, c0, 0)
	sdf1 = build_sdf(comp, fk2, c1, 1)
	arr = to_arrays(comp, out, (at0, at1))
	DATA[comp.path] = {'arr': arr, 'info': info, 'text': txt, 'paras': paras, 'out': out, 'deco': build_deco(comp, info)}
	for nme in ('glyph_chop', 'deco_chop'):
		gc = comp.op(nme)
		if gc is not None:
			gc.cook(force=True)
	st = comp.op('state')
	if st is not None:
		vals = (len(txt), info['glyphs'], info['lines'], info['cols'], at0['cell'], at0['bl'], float(sdf0), float(cut), at0['f'])
		for j, v in enumerate(vals):
			p = getattr(st.par, 'const%dvalue' % j)
			if p.eval() != v:
				p.val = v
		for nme, v in (('atlascell1', at1['cell']), ('atlasbl1', at1['bl']), ('atlasf1', at1['f']), ('sdfok1', float(sdf1)),
					   ('nhits', len(info.get('hits', [])))):
			setch(comp, nme, v)
	LAST[comp.path] = info
	status(comp, info, cut, len(txt), sdf0, at0, len(terms))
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
GV = '''// glyph_mat: un rectángulo 1 × 1 por glifo = su celda del atlas bitmap, colocada en px, con la vista (centro + zoom)
// y la animación In / Out por unidad (letra, palabra, línea o frase).
// Custom attrib 0 = (x, y de la pluma en px del lienzo, giro, escala), 1 = (celda x0, y0 en el atlas, pluma dentro de la celda,
// atlas: 0 = texto, 1 = destacado), 2 = color RGBA (recto), 3 = (palabra, línea, frase, índice de letra).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // x = celda (px), y = línea base en la celda, zw = tamaño del atlas bitmap del texto
uniform vec4 uFont;      // x = tamaño de letra del atlas del texto, y = letra del SDF (px del atlas SDF), z = celda SDF, w = alcance SDF
uniform vec4 uSdf;       // xy = tamaño del atlas SDF del texto, z = pluma en la celda SDF (x), w = línea base en la celda SDF
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom, w = hay SDF del texto (0 / 1)
uniform vec4 uAnim;      // x = modo (0 entero, 1 entra, 2 sale, 3 oculto), y = fase (s), z = duración de cada pieza (s), w = reparto (s)
uniform vec4 uAnim2;     // x = efecto de entrada, y = efecto de salida, z = distancia (px), w = nº de unidades
uniform vec4 uAnim3;     // x = unidad (0 letra, 1 palabra, 2 línea, 3 frase), y = orden, z = semilla
uniform vec4 uAtlas1;    // como uAtlas0, para el atlas del destacado
uniform vec4 uFont1;     // x = tamaño de letra del atlas del destacado
uniform vec4 uSdf1;      // xy = tamaño del atlas SDF del destacado, z = hay SDF del destacado (0 / 1)

out Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
	flat float vv;
	flat float mx;
} oVert;

float hash1(float n)
{
	return fract(sin(n * 12.9898 + uAnim3.z * 78.233) * 43758.5453);
}

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 a3 = TDInstanceCustomAttrib3();
	float Z = uView.z;
	float v1 = a1.w > 0.5 ? 1.0 : 0.0;
	float cell = v1 > 0.5 ? uAtlas1.x : uAtlas0.x;
	float bl = v1 > 0.5 ? uAtlas1.y : uAtlas0.y;
	vec2 asz = v1 > 0.5 ? uAtlas1.zw : uAtlas0.zw;
	float fb = v1 > 0.5 ? uFont1.x : uFont.x;
	float sdfok = v1 > 0.5 ? uSdf1.z : uView.w;

	// progreso de este glifo: su unidad, su posición en el orden y la fase global
	float vis = 1.0;
	float fx = 0.0;
	if (uAnim.x > 0.5) {
		if (uAnim.x > 2.5) {
			vis = 0.0;
		} else {
			float u = uAnim3.x < 0.5 ? a3.w : (uAnim3.x < 1.5 ? a3.x : (uAnim3.x < 2.5 ? a3.y : a3.z));
			float pos = u / max(uAnim2.w - 1.0, 1.0);
			if (uAnim3.y > 2.5) pos = hash1(u);
			else if (uAnim3.y > 1.5) pos = abs(pos * 2.0 - 1.0);
			else if (uAnim3.y > 0.5) pos = 1.0 - pos;
			float pr = clamp((uAnim.y - pos * uAnim.w) / max(uAnim.z, 0.0001), 0.0, 1.0);
			if (uAnim.x < 1.5) {
				vis = 1.0 - pow(1.0 - pr, 3.0);
				fx = uAnim2.x;
			} else {
				vis = 1.0 - pr * pr;
				fx = uAnim2.y;
			}
		}
	}
	float am = 1.0 - vis;                                         // cuánto falta para estar entero
	vec2 off = vec2(0.0);
	float sc = 1.0;
	float alpha = 1.0;
	if (uAnim.x > 0.5) {
		if (fx < 0.5) alpha = vis;                                // Fade
		else if (fx < 1.5) { off.y = -am * uAnim2.z; alpha = vis; }   // Rise
		else if (fx < 2.5) { off.y = am * uAnim2.z; alpha = vis; }    // Drop
		else if (fx < 3.5) { off.x = -am * uAnim2.z; alpha = vis; }   // Slide Left
		else if (fx < 4.5) { off.x = am * uAnim2.z; alpha = vis; }    // Slide Right
		else if (fx < 5.5) { sc = vis; alpha = step(0.002, vis); }    // Scale
		else alpha = step(0.002, vis);                                // Cut
	}

	vec2 locA = q * cell - vec2(a1.z, bl);                       // px del atlas respecto a la pluma
	vec2 cc = vec2(0.5 * cell - a1.z, 0.5 * cell - bl);          // centro de la celda
	vec2 loc = (cc + (locA - cc) * sc) * a0.w * Z;
	float c = cos(a0.z);
	float s = sin(a0.z);
	vec2 pen = (a0.xy + off - uView.xy) * Z + uRes.xy * 0.5;
	vec2 pos2 = pen + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * cell) / asz;
	vec2 e = locA / fb;                                          // em respecto a la pluma
	vec2 o = floor(a1.xy / cell + 0.5) * uFont.z;                // celda del mismo carácter en el atlas SDF
	oVert.so = o;
	oVert.sp = o + vec2(uSdf.z, uSdf.w) + e * uFont.y;
	oVert.sk = fb * a0.w * Z * max(sc, 0.0001) / uFont.y;        // px de pantalla por px del atlas SDF
	oVert.mx = smoothstep(1.5, 2.5, Z * a0.w) * sdfok;           // 0 = bitmap, 1 = SDF
	oVert.vv = v1;
	oVert.col = vec4(a2.rgb, a2.a * alpha);
	gl_Position = vec4(pos2 / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
GP = '''// glyph_mat: alfa del glifo = mezcla de bitmap y SDF × color; salida premultiplicada.
uniform sampler2D sAtlas0;
uniform sampler2D sSdf;
uniform sampler2D sAtlas1;
uniform sampler2D sSdf1;
uniform vec4 uFont;
uniform vec4 uSdf;
uniform vec4 uSdf1;

in Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
	flat float vv;
	flat float mx;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	bool v1 = iVert.vv > 0.5;
	float a = v1 ? texture(sAtlas1, iVert.uv).a : texture(sAtlas0, iVert.uv).a;
	if (iVert.mx > 0.0) {
		vec2 sp = clamp(iVert.sp, iVert.so + 1.0, iVert.so + uFont.z - 1.0);   // sin sangrar a la celda vecina
		float r = v1 ? texture(sSdf1, sp / uSdf1.xy).r : texture(sSdf, sp / uSdf.xy).r;
		float d = (r - 0.5) * 2.0 * uFont.w;                                    // px del atlas SDF, + = dentro
		float ad = clamp(d * iVert.sk + 0.5, 0.0, 1.0);
		a = mix(a, ad, iVert.mx);
	}
	a *= iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
DV = '''// deco_mat: adornos de los destacados (Pill, Underline, Oval), un rectángulo por adorno con su forma por distancia en el pixel shader.
// Custom attrib 0 = (x, y del centro en px del lienzo, semiancho, semialto), 1 = (forma 0 rect. redondeado / 1 elipse en trazo,
// grosor del trazo en px, redondeo 0..1, -), 2 = color RGBA.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom

out Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} oVert;

void main()
{
	vec3 p = TDPos();
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	float Z = uView.z;
	vec2 hs = a0.zw * Z;
	float th = a1.y * Z;
	vec2 ext = hs + vec2(th * 0.5 + 2.0);                        // la forma + el trazo + el borde suave
	vec2 lp = p.xy * 2.0 * ext;
	vec2 c = (a0.xy - uView.xy) * Z + uRes.xy * 0.5;
	oVert.lp = lp;
	oVert.hs = hs;
	oVert.par = vec4(a1.x, th, a1.z, 0.0);
	oVert.col = a2;
	gl_Position = vec4((c + lp) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
DP = '''// deco_mat: cobertura por distancia con signo (px de pantalla); salida premultiplicada.
in Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} iVert;

out vec4 oFragColor;

float sdRoundBox(vec2 p, vec2 b, float r)
{
	vec2 q = abs(p) - b + vec2(r);
	return length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
}

void main()
{
	TDCheckDiscard();
	float cov;
	if (iVert.par.x < 0.5) {
		float r = clamp(iVert.par.z, 0.0, 1.0) * min(iVert.hs.x, iVert.hs.y);
		float d = sdRoundBox(iVert.lp, iVert.hs, r);
		cov = clamp(0.5 - d, 0.0, 1.0);
	} else {
		vec2 h = max(iVert.hs, vec2(0.5));
		float k0 = length(iVert.lp / h);
		float k1 = length(iVert.lp / (h * h));
		float d = k1 > 1e-6 ? k0 * (k0 - 1.0) / k1 : -min(h.x, h.y);   // distancia aproximada a la elipse
		cov = clamp(iVert.par.y * 0.5 - abs(d) + 0.5, 0.0, 1.0);
	}
	float a = cov * iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
if comp.op('anim') is None or comp.op('state') is None:
	print('build3: ERROR, faltan build1 y build2')
	raise SystemExit
ut = make(textDAT, 'util', 0, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Atlas del destacado (bitmap + SDF) y medidas de su fuente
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

at1 = text_top('atlas1', 175, 750, 'spec_atlas1', 16, 16, 20)
setpar(at1, 'format', 'rgba8fixed')
text_top('metrics1', 350, 900)
ss1 = text_top('atlas_sdfsrc1', 175, 900, 'spec_sdfsrc1', 128, 128, 76.8)
setpar(ss1, 'format', 'rgba8fixed')
sd1 = make(scriptTOP, 'sdf_atlas1', 525, 750)
setpar(sd1, 'callbacks', 'sdf_cb')
for d in list(sd1.docked):
	d.destroy()
if sd1.par.callbacks.eval() != comp.op('sdf_cb'):
	setpar(sd1, 'callbacks', comp.op('sdf_cb').name)

# ---------------------------------------------------------------------------
# 4. Adornos: una instancia por trozo y adorno (Pill, Underline, Oval)
# ---------------------------------------------------------------------------
dcb = make(textDAT, 'deco_cb', 350, 1050)
dcb.par.language = 'python'
dcb.text = '''def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	op('util').module.fill_deco(scriptOp)
	return
'''
dc = make(scriptCHOP, 'deco_chop', 525, 1050)
setpar(dc, 'callbacks', dcb.name)
for d in list(dc.docked):
	if d != dcb:
		d.destroy()
nd = make(nullCHOP, 'null_deco', 700, 1050)
connect(nd, 0, dc)

dm = make(glslMAT, 'deco_mat', 875, 1050)
dvd = make(textDAT, 'deco_vertex', 875, 1200)
dvd.par.language = 'glsl'
dvd.text = DV
dpd = make(textDAT, 'deco_pixel', 1050, 1200)
dpd.par.language = 'glsl'
dpd.text = DP
for d in list(dm.docked):
	if d not in (dvd, dpd):
		d.destroy()
dvd.dock = dm
dpd.dock = dm
setpar(dm, 'vdat', dvd.name)
setpar(dm, 'pdat', dpd.name)
dm.seq.vec.numBlocks = 2
setpar(dm, 'vec0name', 'uRes')
setexpr(dm, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(dm, 'vec0valuey', U + 'canvas(parent())[1]')
setpar(dm, 'vec1name', 'uView')
setexpr(dm, 'vec1valuex', 'parent().par.Viewx * ' + U + 'canvas(parent())[0]')
setexpr(dm, 'vec1valuey', 'parent().par.Viewy * ' + U + 'canvas(parent())[1]')
setexpr(dm, 'vec1valuez', 'parent().par.Viewzoom')
setpar(dm, 'blending', True)
setpar(dm, 'srcblend', 'one')
setpar(dm, 'destblend', 'omsa')
setpar(dm, 'srcblenda', 'one')
setpar(dm, 'destblenda', 'omsa')
setpar(dm, 'depthtest', False)
setpar(dm, 'depthwriting', False)
setpar(dm, 'cullface', 'neither')

dg = make(geometryCOMP, 'deco_geo', 875, 900)
for o in list(dg.children):
	if o.name != 'rect':
		o.destroy()
rc = make(rectangleSOP, 'rect', 0, 0, parent=dg)
setpar(rc, 'sizex', 1)
setpar(rc, 'sizey', 1)
rc.render = True
rc.display = True
setpar(dg, 'material', 'deco_mat')
setpar(dg, 'instancing', True)
setpar(dg, 'instancecountmode', 'oplength')
setpar(dg, 'instanceop', 'null_deco')
for a_ in ('instancetx', 'instancety', 'instancetz', 'instancesx', 'instancesy', 'instancesz'):
	setpar(dg, a_, '')
dg.seq.instance.numBlocks = 3
for k_, chs in enumerate((('dx', 'dy', 'dhx', 'dhy'), ('dt', 'dth', 'drd', 'dt'), ('dr', 'dg', 'db', 'da'))):
	setpar(dg, 'instance%dcustomop' % k_, 'null_deco')
	for cn, ch in zip('xyzw', chs):
		setpar(dg, 'instance%dcustom%s' % (k_, cn), ch)
setpar(dg, 'drawpriority', 10)                      # el número más alto se dibuja antes: los adornos quedan detrás del texto
comp.op('glyph_geo').par.drawpriority = 0
setpar(comp.op('render'), 'geometry', 'glyph_geo deco_geo')

# ---------------------------------------------------------------------------
# 5. Estado y uniforms del material de las letras
# ---------------------------------------------------------------------------
stc = comp.op('state')
have = [getattr(stc.par, 'const%dname' % j).eval() for j in range(stc.seq.const.numBlocks)]
for ch in ('atlascell1', 'atlasbl1', 'atlasf1', 'sdfok1', 'nhits'):
	if ch not in have:
		stc.seq.const.numBlocks = stc.seq.const.numBlocks + 1
		setpar(stc, 'const%dname' % (stc.seq.const.numBlocks - 1), ch)

comp.op('glyph_vertex').text = GV
comp.op('glyph_pixel').text = GP
mat = comp.op('glyph_mat')
mat.seq.sampler.numBlocks = 4
setpar(mat, 'sampler2name', 'sAtlas1')
setpar(mat, 'sampler2top', 'atlas1')
setpar(mat, 'sampler2filter', 'mipmaplinear')
setpar(mat, 'sampler3name', 'sSdf1')
setpar(mat, 'sampler3top', 'sdf_atlas1')
setpar(mat, 'sampler3filter', 'linear')
for k_ in (2, 3):
	for ax_ in 'uvw':
		setpar(mat, 'sampler%dextend%s' % (k_, ax_), 'zero' if k_ == 2 else 'hold')
mat.seq.vec.numBlocks = 11
setexpr(mat, 'vec4valuew', "op('state')['sdfok']")                 # la mezcla bitmap → SDF la hace ahora el vertex por glifo
setpar(mat, 'vec8name', 'uAtlas1')
setexpr(mat, 'vec8valuex', "op('state')['atlascell1']")
setexpr(mat, 'vec8valuey', "op('state')['atlasbl1']")
setexpr(mat, 'vec8valuez', "op('atlas1').width")
setexpr(mat, 'vec8valuew', "op('atlas1').height")
setpar(mat, 'vec9name', 'uFont1')
setexpr(mat, 'vec9valuex', "op('state')['atlasf1']")
setpar(mat, 'vec10name', 'uSdf1')
setexpr(mat, 'vec10valuex', "op('sdf_atlas1').width")
setexpr(mat, 'vec10valuey', "op('sdf_atlas1').height")
setexpr(mat, 'vec10valuez', "op('state')['sdfok1']")

# menús de fuente del destacado (al final: necesitan los Text TOP)
comp.par.Hlfont.menuSource = "me.op('atlas1').par.font"
comp.par.Hltypeface.menuSource = "me.op('atlas1').par.typeface"
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
comp.op('param_exec').cook(force=True)
ut.module.init(comp)
print('build3: OK', VERSION)

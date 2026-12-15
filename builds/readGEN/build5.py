# readGEN — build5: audio común (audiomod: Audio Hit como disparador de la animación y de la cámara) y compatibilidad con textbankCTRL
# Ejecutar DENTRO del COMP, después de build1 a build4 (Text DAT build5 → Run Script). Idempotente.
#
#   Página Audio (in1 o audioCTRL sin cable, 4 bandas, Hit Band, Every N Hits); Audio Hit Trigger (Trigger) y Auto Next on Audio Hit
#   (Camera). textbankCTRL: Target = readGEN (escribe Text; un | es un salto de párrafo; su Auto lee lg_beats).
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


VERSION = '0.5.0'

# ---------------------------------------------------------------------------
# 1. Módulos: audiomod (audio común de la librería) y util (Audio Hit, reloj para textbankCTRL, | = salto de párrafo)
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
	"""NFC, sin retornos de carro ni tabuladores; cada línea del origen es un párrafo. Un | (los segmentos de textbankCTRL) es un salto de párrafo."""
	s = unicodedata.normalize('NFC', s).replace(chr(13), '').replace(chr(9), ' ').replace('|', chr(10))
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
	cm = comp.op('camera')
	if cm is not None:
		cm.module.refresh(comp)                    # la cámara sigue a su destacado
	wake(comp)
	return out


def moving(comp):
	"""¿Algo se anima? (entra o sale texto)."""
	an = comp.op('anim')
	if an is not None and an.module.active(comp):
		return True
	cm = comp.op('camera')
	return cm is not None and cm.module.active(comp)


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


def on_hit_extra(comp):
	"""Desde audiomod.on_hit (ya ha contado el golpe: CHOP hit, Hits, mínimo 0,12 s): cada Every N Hits dispara la animación
	(Audio Hit Trigger) y la cámara (Auto Next on Audio Hit)."""
	if not pv(comp, 'Audio', False):
		return
	am = comp.op('audiomod')
	n = am.module.state(comp).get('hits', 0) if am is not None else 0
	if n % max(int(pv(comp, 'Hitevery', 1)), 1):
		return
	an = comp.op('anim')
	if an is not None and pv(comp, 'Audiotrig', False):
		an.module.fire(comp, 'toggle' if pv(comp, 'Beataction', 'toggle') == 'toggle' else 'in')
	cm = comp.op('camera')
	if cm is not None and pv(comp, 'Camaudio', False):
		cm.module.fire(comp, 'next')


def tick(comp):
	lc = comp.op('libclock')
	if lc is not None:
		comp.store('lg_beats', float(lc.module.beats()))   # textbankCTRL (Auto) lee el reloj de aquí
	if comp.fetch('rg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:
		compose(comp)
	an = comp.op('anim')
	if an is not None:
		an.module.tick(comp)                       # Beat y fase de la animación (solo con Animate On)
	cm = comp.op('camera')
	if cm is not None:
		cm.module.tick(comp)                       # viaje de la cámara (solo en modo Tour)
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
	cm = comp.op('camera')
	if cm is not None:
		cm.module.init(comp)
'''
AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''
if comp.op('camera') is None or comp.op('anim') is None:
	print('build5: ERROR, faltan build1 a build4')
	raise SystemExit
ut = comp.op('util')
ut.text = UTIL
amd = make(textDAT, 'audiomod', 800, -1150)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False
amod = amd.module

i1 = make(inCHOP, 'in1', -600, -1350)
i1.par.label = 'audio'

# ---------------------------------------------------------------------------
# 2. Parámetros: Audio Hit como disparador de la animación y de la cámara
# ---------------------------------------------------------------------------
pg = page('Trigger')
toggle(pg, 'Audiotrig', 'Audio Hit Trigger', False)
sort_page(pg, ['Playin', 'Playout', 'Toggle', 'Beattrig', 'Beatevery', 'Beataction', 'Audiotrig'])
pg = page('Camera')
toggle(pg, 'Camaudio', 'Auto Next on Audio Hit', False)
sort_page(pg, ['Cammode', 'Camnext', 'Camprev', 'Camreset', 'Camauto', 'Camevery', 'Camaudio', 'Camloop', 'Camoverview', 'Camtravel',
			   'Camease', 'Camminzoom', 'Cammaxzoom', 'Campad', 'Camstate', 'Viewzoom', 'Viewx', 'Viewy'])

# Audio: página común + red am_* (solo golpes: sin Modulate)
pa = amod._page(comp, 'Audio')
amod._num(pa, 'Hitevery', 'Every N Hits', 1, 1, 32, (True, False), kind='Int')
comp.par.Hitevery.enableExpr = 'me.par.Audio'
amod.install(comp, {'modulate': False, 'input': 'in1', 'targets': [], 'pos': (-600, -1350), 'audio_extra': ['Hitevery']})

ORDER = ['Text', 'Layout', 'Style', 'Highlight', 'Camera', 'Animate', 'Trigger', 'Audio', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)
for q_ in comp.par.Version, :
	q_.readOnly = False
	q_.val = VERSION
	q_.readOnly = True

# ---------------------------------------------------------------------------
# 3. Parameter Execute: lo de las páginas Audio y Modulate no rehace la maqueta
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
t_ = pe.text
if 'AMOD_SKIP' not in t_:
	t_ = t_.replace("def route(par):\n\tif par.name in SKIP or par.readOnly:\n\t\treturn",
					"AMOD_SKIP = ('Audiotrig', 'Camaudio', 'Hitevery')\n\ndef route(par):\n\tif par.name in SKIP or par.readOnly:\n\t\treturn\n"
					"\tif par.name in AMOD_SKIP or (par.page is not None and par.page.name in ('Audio', 'Modulate')):   # lo lee audiomod\n\t\treturn")
	pe.text = t_
if 'AMOD_SKIP' not in pe.text:
	print('build5: AVISO, param_exec no se pudo parchear')
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
pe.cook(force=True)
ut.module.init(comp)
print('build5: OK', VERSION)

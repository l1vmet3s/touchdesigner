# typeGEN — build1: texto (| y destacados * / **), estilo, atlas de glifos, maqueta y render instanciado
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Composiciones tipográficas sobre fondo transparente (premultiplicado). Cada letra es una pieza:
#   util.compose (solo al cambiar un par, el texto o el lienzo) parte el texto en segmentos ("|"), tramos
#   destacados (*…* = estilo 1, **…** = estilo 2), palabras y letras; mide la posición de cada letra con
#   evalTextSize de metrics0 a 200 px (kerning incluido, en caché) y escribe una muestra por letra en glyph_chop.
#   Atlas: atlas0 (Text TOP + Spec DAT spec_atlas0) pinta cada carácter distinto una vez en su celda.
#   Render: glyph_geo (Rectangle 1 × 1 instanciado) + glyph_mat (GLSL MAT: posición en px → clip, giro por
#   letra, celda del atlas) → render → null_out → out1. Sin Python por frame salvo el vigilante (µs).
#   Reloj: beats (libclock / Manual / Free) → null_beats; storage['lg_beats'] para el Auto de textbankCTRL.
#   Las fases siguientes (Path, Highlight / Pill, Grid) amplían el util tras su marca y redefinen accesores.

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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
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

COMPOSITIONS = (
	['center', 'flagleft', 'flagright', 'corners', 'spread', 'topbottom', 'spreadv', 'staircase', 'diagonal',
	 'justify', 'path'],
	['Center (stacked)', 'Flag Left', 'Flag Right', 'Corners', 'Spread (full width)', 'Top / Bottom',
	 'Spread Vertical', 'Staircase', 'Diagonal', 'Justify (full-width lines)', 'Path (shape)'])

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Text')
text(pg, 'Text', 'Text (| split · *hl 1* · **hl 2**)', 'TYPE | *COMPOSITION* | **GENERATOR**')
pathpar(pg, 'dat', 'Textdat', 'Text DAT (one segment per line)')
menu(pg, 'Case', 'Case', ['astyped', 'upper', 'lower'], ['As Typed', 'UPPERCASE', 'lowercase'], 'astyped')
p = ro_text(pg, 'Status', 'Status', '')
section(p)
sort_page(pg, ['Text', 'Textdat', 'Case', 'Status'])

pg = page('Style')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Style', 'Bold')
pathpar(pg, 'file', 'Fontfile', 'Font File (optional)')
p = num(pg, 'f', 'Size', 'Size (× height)', 0.1, 0.01, 0.5)
section(p)
color(pg, 'Color', 'Color', (1.0, 1.0, 1.0, 1.0))
num(pg, 'f', 'Tracking', 'Tracking (em)', 0.0, -0.2, 1.0, (False, False))
num(pg, 'f', 'Linespacing', 'Line Spacing (× size)', 1.2, 0.5, 3.0, (True, False))
sort_page(pg, ['Font', 'Typeface', 'Fontfile', 'Size', 'Color', 'Tracking', 'Linespacing'])

pg = page('Layout')
menu(pg, 'Composition', 'Composition', COMPOSITIONS[0], COMPOSITIONS[1], 'center')
p = menu(pg, 'Align', 'Align', ['left', 'center', 'right'], ['Left', 'Center', 'Right'], 'center')
p.enableExpr = "me.par.Composition in ('topbottom', 'spreadv', 'diagonal')"
p = menu(pg, 'Spreadby', 'Spread By', ['segments', 'words', 'letters'], ['Segments', 'Words', 'Letters'], 'segments')
p.enableExpr = "me.par.Composition in ('spread', 'spreadv')"
p = toggle(pg, 'Diagauto', 'Diagonal Angle = Canvas', True)
p.enableExpr = "me.par.Composition == 'diagonal'"
p = num(pg, 'f', 'Diagangle', 'Diagonal Angle (°)', 30.0, -90.0, 90.0, (False, False))
p.enableExpr = "me.par.Composition == 'diagonal' and not me.par.Diagauto"
p = num(pg, 'f', 'Margin', 'Margin (× short side)', 0.06, 0.0, 0.3)
section(p)
num(pg, 'f', 'Rotate', 'Rotate (°, + = counterclockwise)', 0.0, -180.0, 180.0, (False, False))
num(pg, 'f', 'Posx', 'Position X', 0.0, -0.5, 0.5, (False, False))
num(pg, 'f', 'Posy', 'Position Y', 0.0, -0.5, 0.5, (False, False))
sort_page(pg, ['Composition', 'Align', 'Spreadby', 'Diagauto', 'Diagangle', 'Margin', 'Rotate', 'Posx', 'Posy'])

pg = page('Time')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
p = num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
p.enableExpr = "me.par.Sync == 'manual'"
pulse(pg, 'Resync', 'Resync (Timeline: all modules)')
sort_page(pg, ['Sync', 'Bpm', 'Resync'])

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
ro_text(pg, 'Module', 'Module', 'typeGEN · Módulo 53 · GEN')
ro_text(pg, 'Docs', 'Docs', 'docs/modulos/typeGEN_documentacion.md')
ORDER = ['Text', 'Style', 'Layout', 'Path', 'Highlight 1', 'Highlight 2', 'Pill', 'Grid', 'Time', 'Audio', 'Modulate', 'Output', 'About']
for x in list(comp.customPages):
	if not x.pars:
		x.destroy()
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: texto, atlas, maqueta, instancias
# ---------------------------------------------------------------------------
UTIL = '''# util de typeGEN: texto → segmentos / tramos destacados → atlas de glifos → maqueta → instancias.
# DATA[comp.path] = arrays por letra que lee glyph_chop (Script CHOP) al forzar su cook tras compose.
import math

import numpy as np

CAP = {}                  # altura de mayúsculas / tamaño, por (fuente, estilo, archivo)
DATA = {}                 # comp.path → dict de arrays (un valor por letra)
ATLAS = {}                # (comp.path, variante) → info del atlas: celda, tamaño de fuente, mapa de caracteres
ADV = {}                  # (comp.path, variante) → {carácter: avance al tamaño del atlas}
LAST = {}                 # comp.path → resumen de la última maqueta (para el Status)
ATLAS_MAX = 1280          # licencia no comercial: ningún TOP pasa de 1280 px por lado
FONT_K = 0.6              # tamaño de la fuente en el atlas = 0,6 × celda
BASE_K = 0.3              # línea base a 0,3 × celda desde abajo
CHANS = [['gx', 'gy', 'ga', 'gk'], ['ux', 'uy', 'up', 'uv'], ['cr', 'cg', 'cb', 'ca'], ['st', 'sg', 'wd', 'ix']]
NL = chr(10)
MSIZE = 200.0             # tamaño fijo de medida (metricsN): evalTextSize es ~100 veces más lento tras cambiar el tamaño
MW = {}                   # caché de anchos a MSIZE por (fuente, estilo, archivo, texto)


def mwidth(comp, v, s):
	"""Avance de un texto a MSIZE px, kerning incluido (Text TOP metricsN, siempre al mismo tamaño)."""
	fk = ATLAS.get((comp.path, v), {}).get('fkey')
	key = (fk, s)
	w = MW.get(key)
	if w is None:
		if len(MW) > 50000:
			MW.clear()
		w = MW[key] = float(comp.op('metrics%d' % v).evalTextSize(s)[0])
	return w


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


def rate(comp):
	"""Beats por segundo del reloj propio (Manual / Free; Timeline usa libclock)."""
	mode = pv(comp, 'Sync', 'timeline')
	if mode == 'manual':
		return max(float(pv(comp, 'Bpm', 120.0)), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- texto ----
def source_text(comp):
	"""Text DAT (una línea o fila = un segmento) si está; si no, el par Text."""
	d = pv(comp, 'Textdat', None)
	if d is not None and hasattr(d, 'text'):
		if getattr(d, 'isTable', False):
			rows = [' '.join(c.val for c in d.row(r) if c.val.strip()) for r in range(d.numRows)]
		else:
			rows = d.text.split(NL)
		return ' | '.join(r.strip() for r in rows if r.strip())
	return str(pv(comp, 'Text', ''))


def apply_case(s, case):
	if case == 'upper':
		return s.upper()
	if case == 'lower':
		return s.lower()
	return s


def parse(comp):
	"""→ lista de segmentos; cada segmento = lista de tramos (texto, estilo 0 / 1 / 2)."""
	raw = apply_case(source_text(comp), pv(comp, 'Case', 'astyped')).replace(chr(13), '').replace(NL, ' ')
	segs = []
	for part in raw.split('|'):
		runs, buf, s1, s2, i = [], '', False, False, 0

		def flush():
			if buf:
				st = 2 if s2 else (1 if s1 else 0)
				if runs and runs[-1][1] == st:
					runs[-1] = (runs[-1][0] + buf, st)
				else:
					runs.append((buf, st))

		while i < len(part):
			if part.startswith('**', i):
				flush()
				buf = ''
				s2 = not s2
				i += 2
				continue
			if part[i] == '*':
				flush()
				buf = ''
				s1 = not s1
				i += 1
				continue
			buf += part[i]
			i += 1
		flush()
		if runs:                                    # sin espacios al principio ni al final del segmento
			runs[0] = (runs[0][0].lstrip(), runs[0][1])
			runs[-1] = (runs[-1][0].rstrip(), runs[-1][1])
			runs = [r for r in runs if r[0]]
		if runs and any(r[0].strip() for r in runs):
			segs.append(runs)
	return segs


# ---- estilos (accesores que redefine la fase de destacados) ----
def style_var(comp, st):
	"""Atlas (fuente) de un estilo: 0 = la fuente base."""
	return 0


def style_size(comp, st):
	return 1.0


def style_color(comp, st):
	return (float(pv(comp, 'Colorr', 1.0)), float(pv(comp, 'Colorg', 1.0)), float(pv(comp, 'Colorb', 1.0)),
			float(pv(comp, 'Colora', 1.0)))


def font_prefix(v):
	return ''


# ---- atlas de glifos ----
def _font_to(t, comp, P):
	ff = str(pv(comp, P + 'Fontfile', '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, P + 'Font', 'Arial')).strip() or 'Arial'
	if t.par.font.eval() != font:
		t.par.font = font
	tf = str(pv(comp, P + 'Typeface', 'Regular'))
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def build_atlas(comp, v, chars, want=None):
	"""Cada carácter distinto una vez, centrado en su celda (rejilla cuadrada de hasta 1280 px).
	want = tamaño de la letra más grande en pantalla: la celda se ajusta a él (1 texel = 1 px, como un
	Text TOP directo); sin want, la celda más grande que cabe."""
	t, sp, mt = comp.op('atlas%d' % v), comp.op('spec_atlas%d' % v), comp.op('metrics%d' % v)
	_font_to(t, comp, font_prefix(v))
	_font_to(mt, comp, font_prefix(v))
	if mt.par.fontsizex.eval() != MSIZE:
		mt.par.fontsizex = MSIZE
	fkey = (mt.par.font.eval(), mt.par.typeface.eval(), mt.par.fontfile.eval())
	ATLAS.setdefault((comp.path, v), {})['fkey'] = fkey
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	rows = max(1, int(math.ceil(max(n, 1) / float(cols))))
	cell = int(ATLAS_MAX // cols) if n else 16       # sin letras, un atlas mínimo
	f = cell * FONT_K
	if want:
		cell = max(16, min(cell, int(math.ceil(want / FONT_K)) + 2))
		f = min(want, cell * FONT_K)                # escala 1 exacta en pantalla para la letra más grande
	if t.par.fontsizex.eval() != f:
		t.par.fontsizex = f
	advm = {c: mwidth(comp, v, c) for c in chars}  # a MSIZE
	mx = max(advm.values()) * f / MSIZE if advm else 0.0
	if mx > 0.92 * cell:                            # fuentes muy anchas: que la letra quepa en su celda
		f *= 0.92 * cell / mx
		t.par.fontsizex = f
	adv = {c: a * f / MSIZE for c, a in advm.items()}
	bl = float(round(BASE_K * cell))                # en píxeles enteros: texel = píxel
	cmap = {}
	new = [['x', 'y', 'text']]
	for i, c in enumerate(chars):
		x0, y0 = (i % cols) * cell, (i // cols) * cell
		px = float(round((cell - adv[c]) / 2.0))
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
	ATLAS[(comp.path, v)] = {'cell': cell, 'f': f, 'bl': bl, 'w': w, 'h': h, 'map': cmap, 'n': n, 'fkey': fkey}
	ADV[(comp.path, v)] = adv
	if t.errors():
		print('typeGEN: atlas%d' % v, t.errors())
	return ATLAS[(comp.path, v)]


def atlas_info(comp, v):
	return ATLAS.get((comp.path, v), {'cell': 16, 'f': 9.6, 'bl': 4.8, 'w': 16, 'h': 16, 'map': {}, 'n': 0})


def cap_ratio(comp, v=0):
	"""Altura de las mayúsculas / tamaño de la fuente, medida con una H (una vez por fuente)."""
	t = comp.op('atlas%d' % v)
	key = (t.par.font.eval(), t.par.typeface.eval(), t.par.fontfile.eval())
	if key in CAP:
		return CAP[key]
	m = comp.op('text_measure')
	m.par.fontfile = key[2]
	m.par.font = key[0]
	if key[1] in list(m.par.typeface.menuNames):
		m.par.typeface = key[1]
	r = 0.72
	try:
		m.cook(force=True)
		a = m.numpyArray(delayed=False)[..., 3]
		rows = np.nonzero((a > 0.5).any(axis=1))[0]
		if len(rows):
			r = (rows.max() - 40 + 1) / 160.0
	except Exception as e:
		print('typeGEN: medida de fuente', e)
	r = r if 0.3 < r < 1.2 else 0.72
	CAP[key] = r
	return r


# ---- maqueta ----
def build_line(comp, runs, size, track, seg):
	"""Tramos → letras con su x de pluma (px desde el inicio de la línea, kerning incluido) y el ancho."""
	g = []
	x = 0.0
	nch = 0
	word = 0
	prev_space = False
	for txt, st in runs:
		v = style_var(comp, st)
		info = atlas_info(comp, v)
		sz = size * style_size(comp, st)
		k = sz / max(info['f'], 1e-3)                # escala pantalla / atlas
		km = sz / MSIZE                              # escala pantalla / medida
		for i, c in enumerate(txt):
			if c.isspace():
				if not prev_space:
					word += 1
				prev_space = True
			else:
				prev_space = False
				ac = mwidth(comp, v, c)
				pen = mwidth(comp, v, txt[:i + 1]) - ac             # pluma = prefijo − su propio avance
				g.append({'c': c, 'st': st, 'v': v, 'x': x + pen * km + nch * track * size, 'k': k,
						  'adv': ac * km, 'word': word, 'seg': seg, 'size': sz, 'ci': nch})
			nch += 1
		x += mwidth(comp, v, txt) * km
	width = x + max(nch - 1, 0) * track * size
	return {'g': g, 'w': width, 'size': size, 'n': nch}


def split_words(runs):
	"""Tramos de un segmento → lista de palabras (cada una, sus tramos)."""
	words, cur = [], []
	for txt, st in runs:
		parts = txt.split(' ')
		for j, p in enumerate(parts):
			if j > 0 and cur:
				words.append(cur)
				cur = []
			if p:
				cur.append((p, st))
	if cur:
		words.append(cur)
	return words


def place(out, line, x, base, ang=0.0):
	"""Añade las letras de una línea con la pluma en (x, línea base) y giro ang alrededor de ese punto."""
	c, s = math.cos(ang), math.sin(ang)
	for g in line['g']:
		out.append(dict(g, X=x + g['x'] * c, Y=base + g['x'] * s, A=ang))


def scale_line(line, f):
	line = dict(line, g=[dict(g, x=g['x'] * f, k=g['k'] * f, adv=g['adv'] * f, size=g['size'] * f) for g in line['g']])
	line['w'] *= f
	line['size'] *= f
	return line


def layout(comp, segs, W, H):
	"""Segmentos → letras colocadas (X, Y = pluma y línea base en px, origen abajo-izquierda; A = giro)."""
	size = float(pv(comp, 'Size', 0.1)) * H
	track = float(pv(comp, 'Tracking', 0.0))
	ls = float(pv(comp, 'Linespacing', 1.2))
	m = float(pv(comp, 'Margin', 0.06)) * min(W, H)
	mode = pv(comp, 'Composition', 'center')
	al = pv(comp, 'Align', 'center')
	by = pv(comp, 'Spreadby', 'segments')
	capr = cap_ratio(comp, 0)
	cap = capr * size
	pitch = size * ls
	cx, cy = W / 2.0, H / 2.0
	top, bot = H - m - cap / 2.0, m + cap / 2.0      # centros de línea pegados a los márgenes
	out = []
	lines = [build_line(comp, r, size, track, i) for i, r in enumerate(segs)]
	n = len(lines)
	if n == 0:
		return out

	def put(line, x, yc):                           # yc = centro visual de la línea (mayúsculas)
		place(out, line, x, yc - cap / 2.0)

	def stacked(i, k):
		return cy + ((k - 1) / 2.0 - i) * pitch

	def ax(line):
		if al == 'left':
			return m
		if al == 'right':
			return W - m - line['w']
		return cx - line['w'] / 2.0

	def letters_spread(line, x0, x1, yc):          # letras de lado a lado (justificado forzado)
		if line['w'] > (x1 - x0):                   # no cabe: se reduce hasta caber
			line = scale_line(line, (x1 - x0) / line['w'])
		g = line['g']
		if len(g) == 1:
			put(line, cx - line['w'] / 2.0, yc)
			return
		last = g[-1]
		span = (last['x'] + last['adv']) - g[0]['x']
		extra = ((x1 - x0) - span) / (len(g) - 1.0)
		for j, gg in enumerate(g):
			out.append(dict(gg, X=x0 + (gg['x'] - g[0]['x']) + j * extra, Y=yc - cap / 2.0, A=0.0))

	if mode == 'flagleft':
		for i, L in enumerate(lines):
			put(L, m, stacked(i, n))
	elif mode == 'flagright':
		for i, L in enumerate(lines):
			put(L, W - m - L['w'], stacked(i, n))
	elif mode == 'corners':
		for c in range(4):
			grp = [i for i in range(n) if i % 4 == c]
			for r, i in enumerate(grp):
				L = lines[i]
				x = m if c in (0, 2) else W - m - L['w']
				yc = top - r * pitch if c < 2 else bot + (len(grp) - 1 - r) * pitch
				put(L, x, yc)
	elif mode == 'spread' and by == 'letters':
		for i, L in enumerate(lines):
			letters_spread(L, m, W - m, stacked(i, n))
	elif mode == 'spread':
		units = lines
		if by == 'words':
			units = [build_line(comp, w, size, track, i) for i, r in enumerate(segs) for w in split_words(r)]
		k = len(units)
		mingap = 0.5 * size                         # si no caben con medio cuerpo entre ellos, se reducen
		tot = sum(u['w'] for u in units)
		f = min(1.0, (W - 2.0 * m - mingap * (k - 1)) / max(tot, 1e-3))
		if f < 1.0:
			units = [scale_line(u, f) for u in units]
		if k == 1:
			put(units[0], cx - units[0]['w'] / 2.0, cy)
		else:
			gap = (W - 2.0 * m - sum(u['w'] for u in units)) / (k - 1)
			x = m
			for u in units:
				put(u, x, cy)
				x += u['w'] + gap
	elif mode == 'topbottom':
		put(lines[0], ax(lines[0]), top)
		rest = lines[1:]
		for r, L in enumerate(rest):
			put(L, ax(L), bot + (len(rest) - 1 - r) * pitch)
	elif mode == 'spreadv' and by == 'letters':
		most = max(L['n'] for L in lines)             # los espacios cuentan como hueco
		f = 1.0
		if most > 1:                                # letras que se tocarían en vertical: se reducen
			f = min(1.0, (H - 2.0 * m) / (cap * (1.15 * (most - 1) + 1.0)))
		if f < 1.0:
			lines = [scale_line(L, f) for L in lines]
			cap *= f
			top, bot = H - m - cap / 2.0, m + cap / 2.0
		colw = max([max([g['adv'] for g in L['g']] or [0.0]) for L in lines] or [0.0])
		for i, L in enumerate(lines):
			if n == 1:
				xc = m + colw / 2.0 if al == 'left' else (W - m - colw / 2.0 if al == 'right' else cx)
			else:
				xc = m + colw / 2.0 + (W - 2.0 * m - colw) * i / (n - 1.0)
			g = L['g']
			for gg in g:
				yc = cy if L['n'] == 1 else top + (bot - top) * gg['ci'] / (L['n'] - 1.0)
				out.append(dict(gg, X=xc - gg['adv'] / 2.0, Y=yc - cap / 2.0, A=0.0))
	elif mode == 'spreadv':
		units = lines
		if by == 'words':
			units = [build_line(comp, w, size, track, i) for i, r in enumerate(segs) for w in split_words(r)]
		k = len(units)
		for i, u in enumerate(units):
			yc = cy if k == 1 else top + (bot - top) * i / (k - 1.0)
			put(u, ax(u), yc)
	elif mode == 'staircase':
		for i, L in enumerate(lines):
			f = 0.5 if n == 1 else i / (n - 1.0)
			put(L, m + f * (W - 2.0 * m - L['w']), stacked(i, n))
	elif mode == 'justify':
		avail = W - 2.0 * m
		js = [scale_line(L, avail / max(L['w'], 1e-3)) for L in lines]
		caps = [capr * L['size'] for L in js]
		gaps = [max(ls - capr, 0.05) * min(js[i]['size'], js[i + 1]['size']) for i in range(n - 1)]
		total = sum(caps) + sum(gaps)
		f = min(1.0, (H - 2.0 * m) / max(total, 1e-3))
		ytop = cy + total * f / 2.0
		for i, L in enumerate(js):
			L = scale_line(L, f) if f < 1.0 else L
			base = ytop - caps[i] * f
			place(out, L, cx - L['w'] / 2.0, base)
			if i < n - 1:
				ytop = base - gaps[i] * f
	elif mode == 'diagonal':
		if pv(comp, 'Diagauto', True):
			ang = math.atan2(H - 2.0 * m, W - 2.0 * m)
		else:
			ang = math.radians(float(pv(comp, 'Diagangle', 30.0)))
		blockw = max(L['w'] for L in lines)
		c, s = math.cos(ang), math.sin(ang)
		for i, L in enumerate(lines):
			if al == 'left':
				lx = -blockw / 2.0
			elif al == 'right':
				lx = blockw / 2.0 - L['w']
			else:
				lx = -L['w'] / 2.0
			ly = ((n - 1) / 2.0 - i) * pitch - cap / 2.0          # línea base, relativo al centro del bloque
			place(out, L, cx + lx * c - ly * s, cy + lx * s + ly * c, ang)
	else:                                           # center (y path hasta la fase 2)
		for i, L in enumerate(lines):
			put(L, cx - L['w'] / 2.0, stacked(i, n))
	return out


def transform(comp, out, W, H):
	"""Rotate alrededor del centro del lienzo y Position X / Y (× lienzo)."""
	r = math.radians(float(pv(comp, 'Rotate', 0.0)))
	ox, oy = float(pv(comp, 'Posx', 0.0)) * W, float(pv(comp, 'Posy', 0.0)) * H
	cx, cy = W / 2.0, H / 2.0
	c, s = math.cos(r), math.sin(r)
	for g in out:
		if g.get('P'):                              # letras sobre un trazado: las coloca el shader
			continue
		dx, dy = g['X'] - cx, g['Y'] - cy
		g['X'] = cx + dx * c - dy * s + ox
		g['Y'] = cy + dx * s + dy * c + oy
		g['A'] = g.get('A', 0.0) + r
	return out


def to_arrays(comp, out):
	"""Letras colocadas → arrays por canal (CHANS) para glyph_chop."""
	n = max(len(out), 1)
	a = {ch: np.zeros(n, dtype=np.float32) for blk in CHANS for ch in blk}
	for i, g in enumerate(out):
		info = atlas_info(comp, g['v'])
		x0, y0, px = info['map'].get(g['c'], (0.0, 0.0, 0.0))
		col = style_color(comp, g['st'])
		a['gx'][i], a['gy'][i], a['ga'][i], a['gk'][i] = g['X'], g['Y'], g['A'], g['k']
		a['ux'][i], a['uy'][i], a['up'][i], a['uv'][i] = x0, y0, px, g['v']
		a['cr'][i], a['cg'][i], a['cb'][i], a['ca'][i] = col
		a['st'][i], a['sg'][i], a['wd'][i], a['ix'][i] = g['st'], g['seg'], g['word'], i
	snap = (np.abs(np.remainder(a['ga'] + math.pi, 2.0 * math.pi) - math.pi) < 1e-6) & (np.abs(a['gk'] - 1.0) < 0.02)
	if out and out[0].get('P'):                     # en un trazado, gx / gy / ga son posición a lo largo, desvío y avance
		snap[:] = False
	a['gx'] = np.where(snap, np.round(a['gx']), a['gx']).astype(np.float32)   # horizontal y a escala 1:
	a['gy'] = np.where(snap, np.round(a['gy']), a['gy']).astype(np.float32)   # cada texel en su píxel
	if not out:
		a['gk'][0] = 0.0
		a['ca'][0] = 0.0
	return a


def fill(scriptOp):
	"""onCook de glyph_chop: una muestra por letra."""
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
	scriptOp.numSamples = len(a['gx'])
	for blk in CHANS:
		for ch in blk:
			scriptOp.appendChan(ch).copyNumpyArray(a[ch])


def variants(comp, segs):
	"""Caracteres que necesita cada atlas (variante → conjunto)."""
	need = {0: set()}
	for runs in segs:
		for txt, st in runs:
			need.setdefault(style_var(comp, st), set()).update(txt)
	return need


def status(comp, nseg, nglyph, maxk=1.0):
	info = atlas_info(comp, 0)
	msg = '%d segments · %d letters · atlas cell %d px' % (nseg, nglyph, info['cell'])
	if nglyph and maxk > 1.3:
		msg += ' · large size + many characters: slightly soft'
	set_ro(comp, 'Status', msg)


def layout_size(comp):
	"""Lienzo en el que se maqueta la composición (la fase de Grid lo cambia por el tamaño de una celda)."""
	return canvas(comp)


def compose(comp):
	W, H = layout_size(comp)
	segs = parse(comp)
	need = variants(comp, segs)
	for v, chars in need.items():                   # 1.ª pasada: celda máxima para medir
		build_atlas(comp, v, chars)
	out = transform(comp, layout(comp, segs, W, H), W, H)
	for v, chars in need.items():                   # 2.ª: el atlas al tamaño de la letra más grande
		big = max([g['size'] for g in out if g['v'] == v] or [0.0])
		if big > 0.0 and big < atlas_info(comp, v)['f'] * 0.97:
			info = build_atlas(comp, v, chars, want=big)
			for g in out:
				if g['v'] == v:
					g['k'] = g['size'] / info['f']
	DATA[comp.path] = to_arrays(comp, out)
	gc = comp.op('glyph_chop')
	if gc is not None:
		gc.cook(force=True)
	st = comp.op('state')
	if st is not None:
		vals = (len(segs), len(out), atlas_info(comp, 0)['cell'], atlas_info(comp, 0)['bl'])
		for j, v in enumerate(vals):
			p = getattr(st.par, 'const%dvalue' % j)
			if p.eval() != v:
				p.val = v
	LAST[comp.path] = {'segs': len(segs), 'glyphs': len(out)}
	status(comp, len(segs), len(out), max([g['k'] for g in out] or [1.0]))
	comp.store('tg_key', watch_key(comp))
	wake(comp)
	return out


def moving(comp):
	"""¿Algo se anima? (la fase 2 lo redefine: recorrido, giro, pulso)."""
	return False


def wake(comp, frames=4):
	"""Render en vivo unos frames (los uniforms del GLSL MAT se evalúan una vez por frame) y luego congelado."""
	c = comp.op('cache_out')
	if c is not None and not c.par.active.eval():
		c.par.active = True
	cur = comp.fetch('tg_live', None, search=False)
	comp.store('tg_live', max(cur or 0, absTime.frame + frames))   # el plazo más largo (un fundido no se corta)


def watch_key(comp):
	"""Lo que no avisa al Parameter Execute: el contenido del Text DAT y el lienzo del proyecto."""
	d = pv(comp, 'Textdat', None)
	return (d.text if d is not None and hasattr(d, 'text') else None, canvas(comp))


def tick(comp):
	nb = comp.op('null_beats')
	if nb is not None and nb.numChans:
		comp.store('lg_beats', float(nb[0].eval()))  # textbankCTRL (Auto) lee el reloj de aquí
	if comp.fetch('tg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:
		compose(comp)
	live = comp.fetch('tg_live', None, search=False)
	c = comp.op('cache_out')
	if moving(comp):
		if c is not None and not c.par.active.eval():
			c.par.active = True
	elif live is not None and absTime.frame >= live and c is not None:
		if c.par.active.eval():
			c.cook(force=True)                      # guarda la última imagen aunque nadie mire la salida
			c.par.active = False
		comp.unstore('tg_live')


def init(comp):
	CAP.clear()
	compose(comp)
'''
ut = make(textDAT, 'util', 0, 600)
ut.par.language = 'python'
ut.text = UTIL

LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', 175, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# ---------------------------------------------------------------------------
# 3. Atlas de glifos y medida de la altura de las mayúsculas
# ---------------------------------------------------------------------------
U = "op('util').module."
sa = make(tableDAT, 'spec_atlas0', 0, 300)
if sa.numRows == 0 or sa[0, 0].val != 'x':              # un Table DAT nuevo trae una celda vacía
	sa.clear()
	sa.appendRow(['x', 'y', 'text'])
at = make(textTOP, 'atlas0', 175, 300)
setpar(at, 'text', '')
setpar(at, 'specdat', sa.name)
setpar(at, 'outputresolution', 'custom')
setpar(at, 'fontsizexunit', 'pixels')
setpar(at, 'keepfontratio', True)
setpar(at, 'fontautosize', 'nofit')
setpar(at, 'bgalpha', 0)
setpar(at, 'fontalpha', 1)
for n in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
	setpar(at, n, 1)
setpar(at, 'wordwrap', False)
setpar(at, 'format', 'rgba8fixed')
for n in ('trackingx', 'trackingy'):
	if getattr(at.par, n, None) is not None:
		setpar(at, n, 0)

mt0 = make(textTOP, 'metrics0', 350, 150)         # solo para medir (evalTextSize a tamaño fijo); no se procesa
setpar(mt0, 'text', '')
setpar(mt0, 'outputresolution', 'custom')
setpar(mt0, 'resolutionw', 16)
setpar(mt0, 'resolutionh', 16)
setpar(mt0, 'fontsizexunit', 'pixels')
setpar(mt0, 'fontsizex', 200)
setpar(mt0, 'keepfontratio', True)
for n in ('trackingx', 'trackingy'):
	if getattr(mt0.par, n, None) is not None:
		setpar(mt0, n, 0)

spm = make(tableDAT, 'spec_measure', 0, 150)
spm.clear()
spm.appendRow(['x', 'y', 'text'])
spm.appendRow([20, 40, 'H'])
tm = make(textTOP, 'text_measure', 175, 150)
setpar(tm, 'text', '')
setpar(tm, 'specdat', spm.name)
setpar(tm, 'outputresolution', 'custom')
setpar(tm, 'resolutionw', 256)
setpar(tm, 'resolutionh', 256)
setpar(tm, 'fontsizexunit', 'pixels')
setpar(tm, 'fontsizex', 160)
setpar(tm, 'keepfontratio', True)
setpar(tm, 'bgalpha', 0)

# ---------------------------------------------------------------------------
# 4. Instancias: una muestra por letra (Script CHOP que solo cocina al forzarlo tras compose)
# ---------------------------------------------------------------------------
gcb = make(textDAT, 'glyph_cb', 350, 450)
gcb.par.language = 'python'
gcb.text = '''def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	op('util').module.fill(scriptOp)
	return
'''
gc = make(scriptCHOP, 'glyph_chop', 350, 300)
setpar(gc, 'callbacks', gcb.name)
for d in list(gc.docked):
	if d != gcb:
		d.destroy()
ng = make(nullCHOP, 'null_glyphs', 525, 300)
connect(ng, 0, gc)

# ---------------------------------------------------------------------------
# 5. Render: un Rectangle 1 × 1 por letra, GLSL MAT en px
# ---------------------------------------------------------------------------
VERT = '''// glyph_mat: un rectángulo 1 × 1 por letra = su celda del atlas, colocada en px y girada en la pluma.
// Custom attrib 0 = (x, y de la pluma en px, giro, escala lienzo / atlas), 1 = (celda x0, y0 en el atlas,
// pluma dentro de la celda, variante), 2 = color RGBA (recto), 3 = (estilo, segmento, palabra, índice).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // celda px, línea base en la celda, ancho y alto del atlas

out Vertex {
	vec2 uv;
	vec4 col;
} oVert;

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 at = uAtlas0;
	vec2 loc = (q * at.x - vec2(a1.z, at.y)) * a0.w;
	float c = cos(a0.z);
	float s = sin(a0.z);
	vec2 pos = a0.xy + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * at.x) / at.zw;
	oVert.col = a2;
	gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
PIX = '''// glyph_mat: alfa del glifo en el atlas × color; salida premultiplicada.
uniform sampler2D sAtlas0;

in Vertex {
	vec2 uv;
	vec4 col;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	float a = texture(sAtlas0, iVert.uv).a * iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
mat = make(glslMAT, 'glyph_mat', 700, 450)
vd = make(textDAT, 'glyph_vertex', 700, 600)
vd.par.language = 'glsl'
vd.text = VERT
pd = make(textDAT, 'glyph_pixel', 875, 600)
pd.par.language = 'glsl'
pd.text = PIX
for d in list(mat.docked):
	if d not in (vd, pd):
		d.destroy()
vd.dock = mat
pd.dock = mat
setpar(mat, 'vdat', vd.name)
setpar(mat, 'pdat', pd.name)
mat.seq.sampler.numBlocks = 1
setpar(mat, 'sampler0name', 'sAtlas0')
setpar(mat, 'sampler0top', 'atlas0')
setpar(mat, 'sampler0filter', 'mipmaplinear')
for ax_ in 'uvw':
	setpar(mat, 'sampler0extend%s' % ax_, 'zero')
mat.seq.vec.numBlocks = 2
setpar(mat, 'vec0name', 'uRes')
setexpr(mat, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(mat, 'vec0valuey', U + 'canvas(parent())[1]')
setpar(mat, 'vec1name', 'uAtlas0')
setexpr(mat, 'vec1valuex', "op('state')['atlascell']")                       # se escribe en compose
setexpr(mat, 'vec1valuey', "op('state')['atlasbl']")
setexpr(mat, 'vec1valuez', "op('atlas0').width")
setexpr(mat, 'vec1valuew', "op('atlas0').height")
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'omsa')
setpar(mat, 'srcblenda', 'one')
setpar(mat, 'destblenda', 'omsa')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)
setpar(mat, 'cullface', 'neither')

geo = make(geometryCOMP, 'glyph_geo', 700, 300)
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
for k_, chs in enumerate((('gx', 'gy', 'ga', 'gk'), ('ux', 'uy', 'up', 'uv'), ('cr', 'cg', 'cb', 'ca'), ('st', 'sg', 'wd', 'ix'))):
	setpar(geo, 'instance%dcustomop' % k_, 'null_glyphs')
	for cn, ch in zip('xyzw', chs):
		setpar(geo, 'instance%dcustom%s' % (k_, cn), ch)

cam = make(cameraCOMP, 'cam', 700, 150)
setpar(cam, 'projection', 'ortho')
setpar(cam, 'tz', 10)
setpar(cam, 'far', 100)

rd = make(renderTOP, 'render', 875, 300)
setpar(rd, 'camera', 'cam')
setpar(rd, 'geometry', 'glyph_geo')
setpar(rd, 'lights', '')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(rd, 'resolutionh', U + 'canvas(parent())[1]')
setpar(rd, 'format', 'rgba8fixed')
for ch, n in (('bgcolorr', 'Backgroundr'), ('bgcolorg', 'Backgroundg'), ('bgcolorb', 'Backgroundb')):
	setexpr(rd, ch, 'parent().par.%s * parent().par.Backgrounda' % n)   # fondo premultiplicado
setexpr(rd, 'bgcolora', 'parent().par.Backgrounda')
# El Render TOP se procesa cada frame que alguien lo mira, aunque nada cambie (0,26 ms CPU + 0,16 GPU medidos):
# cache_out lo congela; util.wake lo activa unos frames tras cada cambio (y mientras algo se mueva).
cch = make(cacheTOP, 'cache_out', 1050, 300)
connect(cch, 0, rd)
setpar(cch, 'cachesize', 1)
setpar(cch, 'outputindex', 0)
setpar(cch, 'alwayscook', False)
no = make(nullTOP, 'null_out', 1225, 300)
connect(no, 0, cch)
o1 = make(outTOP, 'out1', 1400, 300)
connect(o1, 0, no)
o1.par.label = 'type'

# ---------------------------------------------------------------------------
# 6. Reloj (para textbankCTRL ahora; Path y Grid en las fases siguientes) y estado
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -100)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, -100)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', 175, -225)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', 350, -100)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, -100)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

stc = make(constantCHOP, 'state', 875, -100)
stc.seq.const.numBlocks = 4
for j, ch in enumerate(('segments', 'glyphs', 'atlascell', 'atlasbl')):
	setpar(stc, 'const%dname' % j, ch)
o2 = make(outCHOP, 'out2', 1050, -100)
connect(o2, 0, stc)
o2.par.label = 'state'

# ---------------------------------------------------------------------------
# 7. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'param_exec', 350, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''SKIP = ('Status', 'Version', 'Module', 'Docs', 'Sync', 'Bpm')

def onValueChange(par, prev):
	if par.name in SKIP or par.readOnly:
		return
	op('util').module.compose(parent())
	return

def onPulse(par):
	if par.name == 'Resync':
		if parent().par.Sync.eval() == 'timeline':
			op('libclock').module.resync()
		else:
			op('beat_speed').par.resetpulse.pulse()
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
ex = make(executeDAT, 'exec_frame', 525, 600)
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

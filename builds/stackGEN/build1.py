# stackGEN — build1: colocación y dibujo (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente: crea los parámetros que faltan y actualiza
# los que existen (no destruye páginas).
#
#   in1 … in6 (TOP): las imágenes; las entradas sin conectar no cuentan. Ninguna se recorta ni se deforma: cada una
#   con su proporción, todas al mismo tamaño (Size Rule: misma altura, anchura o área).
#   util.layout(): colocación desde Origin (Rows: filas que crecen desde el origen; Free: cada pieza en el hueco libre
#   más cercano al origen), Inputs Once o Repeat to Fill (se repiten hasta cubrir el lienzo) → pieces (Table DAT:
#   tx ty sx sy idx w h, en px con el origen en el centro del lienzo) → pieces_chop (DAT to CHOP).
#   layout_watch (Execute DAT, onFrameStart): util.check() compara una clave barata (entradas conectadas, sus
#   resoluciones, la del lienzo y los pars de colocación) y solo recoloca si cambia.
#   piece_geo (Geometry COMP, un rectángulo 1 × 1 instanciado por pieza; custom attrib 0 = entrada, ancho, alto)
#   + piece_mat (GLSL MAT: dibuja la entrada que toca, sin recortar, y el borde) + cam (ortográfica, 1 unidad = 1 px)
#   → render (Render TOP, fondo) → null_out → out1

comp = me.parent()
VERSION = '1.0.0'
NIN = 6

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
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se crean si faltan y se actualizan si existen (#342)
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

def color(pg, name, label, rgba, alpha=False):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, rgba):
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
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
ORIG = (['center', 'left', 'right', 'top', 'bottom', 'topleft', 'topright', 'bottomleft', 'bottomright'],
		['Center (outwards)', 'Left', 'Right', 'Top', 'Bottom', 'Top Left', 'Top Right', 'Bottom Left', 'Bottom Right'])
pg = page('Layout')
menu(pg, 'Origin', 'Origin', ORIG[0], ORIG[1], 'center')
menu(pg, 'Packing', 'Packing', ['rows', 'free', 'organic'],
	 ['Rows (gallery)', 'Free (nearest gap to the origin)', 'Organic (grows around, offset)'], 'rows')
num(pg, 'f', 'Disorder', 'Disorder', 0.5, 0.0, 1.0, (True, True))
comp.par.Disorder.enableExpr = "me.par.Packing == 'organic'"
menu(pg, 'Sizerule', 'Size Rule', ['height', 'width', 'area'], ['Same Height', 'Same Width', 'Same Area'], 'area')
num(pg, 'f', 'Size', 'Size (fraction of the canvas height)', 0.3, 0.02, 1.0, (True, False))
num(pg, 'f', 'Gap', 'Gap (px)', 8.0, 0.0, 100.0, (True, False))
num(pg, 'f', 'Margin', 'Margin (px)', 0.0, 0.0, 400.0, (True, False))
p = menu(pg, 'Fill', 'Fill', ['repeat', 'once'], ['Repeat to Fill', 'Inputs Once'], 'repeat')
p.startSection = True
menu(pg, 'Order', 'Order', ['sequential', 'random'], ['Sequential (1, 2 … 6, 1 …)', 'Random'], 'sequential')
num(pg, 'i', 'Seed', 'Seed', 0, 0, 999, (True, False))
num(pg, 'i', 'Maxpieces', 'Max Pieces', 300, 1, 2000, (True, True))
p = num(pg, 'i', 'Pieces', 'Pieces', 0, 0, 2000)
p.readOnly = True
comp.par.Seed.enableExpr = "me.par.Order == 'random' or me.par.Packing == 'organic'"

pg = page('Style')
color(pg, 'Background', 'Background', (0.043, 0.043, 0.043, 1.0), alpha=True)
num(pg, 'f', 'Borderwidth', 'Border Width (px)', 0.0, 0.0, 40.0, (True, False))
color(pg, 'Bordercolor', 'Border Color', (0.929, 0.929, 0.918))

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'stackGEN · Módulo 40 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/stackGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Layout', 'Motion', 'Audio', 'Modulate', 'Style', 'Output', 'Tempo', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: colocación
# ---------------------------------------------------------------------------
UTIL = '''# util de stackGEN: entradas activas, tamaños iguales con su proporción y colocación (Rows / Free) desde el origen.
# Coordenadas en px con el (0, 0) en el centro del lienzo, y hacia arriba. Solo se recalcula si cambia la clave.
import math
import random

import numpy as np

NIN = 6
ANCHOR = {'center': (0, 0), 'left': (-1, 0), 'right': (1, 0), 'top': (0, 1), 'bottom': (0, -1),
		  'topleft': (-1, 1), 'topright': (1, 1), 'bottomleft': (-1, -1), 'bottomright': (1, -1)}
KEYPARS = ('Origin', 'Packing', 'Disorder', 'Sizerule', 'Size', 'Gap', 'Margin', 'Fill', 'Order', 'Seed', 'Maxpieces',
		   'Outres', 'Outsize1', 'Outsize2')
STATE = {}
ORIGINS = list(ANCHOR.keys())


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def val(comp, name):
	"""El par o su Modulate (audio común, 1.1): audiomod reescribe las lecturas de los destinos a val()."""
	d = comp.op('audiomod')
	return d.module.val(comp, name) if d is not None else comp.par[name].eval()


def st_of(comp):
	return STATE.setdefault(comp.path, {'var': 0, 'rot': 0, 'origin': None, 'userorigin': None, 'rows': [],
										'key': None, 'hits': 0, 'hitc': 0, 'hit_t': -1e9})


def origin(comp):
	"""Origin efectivo: el del par, o el que eligió Rearrange = New Origin (hasta que se toque el par)."""
	st = st_of(comp)
	u = comp.par.Origin.eval()
	if st['userorigin'] != u:
		st['userorigin'] = u
		st['origin'] = None
	return st['origin'] or u


def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080


def inputs(comp):
	"""[(índice 0..5, aspecto ancho / alto)] de las entradas conectadas."""
	out = []
	for k in range(NIN):
		ic = comp.inputConnectors[k] if k < len(comp.inputConnectors) else None
		if ic is None or not ic.connections:
			continue
		t = comp.op('in%d' % (k + 1))
		if t is None or t.width < 1 or t.height < 1:
			continue
		out.append((k, t.width / float(t.height)))
	return out


def key(comp):
	ins = tuple((k, round(a, 4)) for k, a in inputs(comp))
	st = st_of(comp)
	return (ins, canvas(comp), origin(comp), st['var'], st['rot']) + tuple(getattr(comp.par, n).eval() for n in KEYPARS)


def sizes(comp, ins, H):
	"""Ancho y alto de cada entrada con Size Rule (todas iguales: misma altura, anchura o área)."""
	u = max(float(comp.par.Size.eval()) * H, 2.0)
	rule = comp.par.Sizerule.eval()
	out = {}
	for k, a in ins:
		if rule == 'height':
			w, h = u * a, u
		elif rule == 'width':
			w, h = u, u / a
		else:
			w, h = u * math.sqrt(a), u / math.sqrt(a)
		out[k] = (w, h)
	return out


def sequence(comp, ins, n):
	"""Orden de las entradas para n piezas: 1, 2 … 6, 1 … o al azar (una permutación nueva por vuelta)."""
	ks = [k for k, a in ins]
	st = st_of(comp)
	r = st['rot'] % len(ks)
	ks = ks[r:] + ks[:r]                                  # Rotate: cada pieza pasa al sitio de la siguiente
	if comp.par.Order.eval() == 'sequential' and st['var'] == 0:
		return [ks[i % len(ks)] for i in range(n)]
	rnd = random.Random(int(comp.par.Seed.eval()) + st['var'])   # Shuffle: otra semilla en cada recolocación
	out = []
	while len(out) < n:
		p = list(ks)
		rnd.shuffle(p)
		out += p
	return out[:n]


def layout_rows(comp, ins, W, H):
	sz = sizes(comp, ins, H)
	g = float(comp.par.Gap.eval())
	m = float(comp.par.Margin.eval())
	ax, ay = ANCHOR[origin(comp)]
	rep = comp.par.Fill.eval() == 'repeat'
	maxn = int(comp.par.Maxpieces.eval())
	avw, avh = W - 2 * m, H - 2 * m
	seq = sequence(comp, ins, maxn if rep else len(ins))
	rows, row, rw = [], [], 0.0
	for k in seq:
		w, h = sz[k]
		if row and not rep and rw + g + w > avw + 1e-6:   # Inputs Once: salta de fila sin pasarse del ancho
			rows.append(row)
			row, rw = [], 0.0
		row.append(k)
		rw += w + (g if len(row) > 1 else 0.0)
		if rep and _rows_cover([sz[x][0] for x in row], g, avw, ax):   # Repeat: la fila cubre el ancho
			rows.append(row)
			row, rw = [], 0.0
			if _rows_cover([max(sz[x][1] for x in r) for r in rows], g, avh, ay):
				break
	if row:
		rows.append(row)
	pieces = []
	ys = _stack(rows, sz, g, m, H, ay)
	for r, cy in zip(rows, ys):
		ws = [sz[k][0] for k in r]
		xs = _line(ws, g, m, W, ax)
		for k, cx in zip(r, xs):
			pieces.append((cx, cy, sz[k][0], sz[k][1], k))
	return pieces[:maxn]


def _rows_cover(hs, g, avh, ay):
	"""¿Cubren los tamaños hs (alternando a los dos lados si el origen está en el centro) la longitud avh?
	Sirve para el alto de las filas apiladas y para el ancho de una fila."""
	if ay != 0:
		return sum(hs) + g * (len(hs) - 1) >= avh
	up = down = hs[0] / 2.0
	for i, h in enumerate(hs[1:]):
		if i % 2 == 0:
			up += g + h
		else:
			down += g + h
	return up >= avh / 2.0 and down >= avh / 2.0


def _line(ws, g, m, W, ax):
	"""Centros x de una fila: desde la izquierda, desde la derecha o del centro hacia los lados (alternando)."""
	if ax < 0:
		x, out = -W / 2.0 + m, []
		for w in ws:
			out.append(x + w / 2.0)
			x += w + g
		return out
	if ax > 0:
		x, out = W / 2.0 - m, []
		for w in ws:
			out.append(x - w / 2.0)
			x -= w + g
		return out
	out = [0.0]
	right = ws[0] / 2.0
	left = -ws[0] / 2.0
	for i, w in enumerate(ws[1:]):
		if i % 2 == 0:
			out.append(right + g + w / 2.0)
			right += g + w
		else:
			out.append(left - g - w / 2.0)
			left -= g + w
	if len(ws) <= NIN:                                 # una sola pasada de entradas: fila centrada de verdad
		tot = sum(ws) + g * (len(ws) - 1)
		x, out2 = -tot / 2.0, []
		order = sorted(range(len(ws)), key=lambda i: out[i])
		for i in order:
			out2.append((i, x + ws[i] / 2.0))
			x += ws[i] + g
		out = [c for i, c in sorted(out2)]
	return out


def _stack(rows, sz, g, m, H, ay):
	"""Centros y de las filas (y hacia arriba): desde arriba, desde abajo o del centro hacia fuera."""
	hs = [max(sz[k][1] for k in r) for r in rows]
	if ay > 0:
		y, out = H / 2.0 - m, []
		for h in hs:
			out.append(y - h / 2.0)
			y -= h + g
		return out
	if ay < 0:
		y, out = -H / 2.0 + m, []
		for h in hs:
			out.append(y + h / 2.0)
			y += h + g
		return out
	out = [0.0]
	up, down = hs[0] / 2.0, -hs[0] / 2.0
	for i, h in enumerate(hs[1:]):
		if i % 2 == 0:
			out.append(up + g + h / 2.0)
			up += g + h
		else:
			out.append(down - g - h / 2.0)
			down -= g + h
	return out


def layout_free(comp, ins, W, H, organic=False):
	"""Cada pieza en el hueco libre más cercano al origen (pegada a una ya puesta, sin solaparse, con Gap).
	Organic: pegada en un punto al azar de cada lado (no alineada) y con Disorder el azar pesa en la elección:
	crece alrededor del origen como una mancha irregular."""
	sz = sizes(comp, ins, H)
	rnd = np.random.default_rng(int(comp.par.Seed.eval()) + st_of(comp)['var'])
	dis = float(comp.par.Disorder.eval()) if organic else 0.0
	K = 4                                              # posiciones al azar por lado (Organic)
	g = float(comp.par.Gap.eval())
	m = float(comp.par.Margin.eval())
	ax, ay = ANCHOR[origin(comp)]
	rep = comp.par.Fill.eval() == 'repeat'
	maxn = int(comp.par.Maxpieces.eval())
	px, py = ax * (W / 2.0 - m), ay * (H / 2.0 - m)    # el punto de origen
	x0l, x1l, y0l, y1l = -W / 2.0 + m, W / 2.0 - m, -H / 2.0 + m, H / 2.0 - m
	seq = sequence(comp, ins, maxn if rep else len(ins))
	R = np.zeros((0, 4))                              # x0 y0 x1 y1 de las colocadas
	OPEN = np.zeros(0, bool)                          # piezas del borde (con algún hueco libre); las demás no proponen
	pieces = []
	for k in seq:
		w, h = sz[k]
		if len(R) == 0:
			cx = px - ax * w / 2.0
			cy = py - ay * h / 2.0
		else:
			oi = np.nonzero(OPEN)[0]
			if not len(oi):
				break
			Ro = R[oi]
			x0, y0, x1, y1 = Ro[:, 0], Ro[:, 1], Ro[:, 2], Ro[:, 3]
			mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
			n = len(oi)
			if organic:
				# a cada lado, K puntos al azar a lo largo de todo el lado (pueden asomar por las esquinas)
				hy = (y1 - y0) / 2.0 + h / 2.0
				hx = (x1 - x0) / 2.0 + w / 2.0
				cand = []
				for cx_ in (x1 + g + w / 2.0, x0 - g - w / 2.0):
					for _ in range(K):
						cand.append(np.stack((cx_, my + rnd.uniform(-1, 1, n) * hy * 0.9), 1))
				for cy_ in (y1 + g + h / 2.0, y0 - g - h / 2.0):
					for _ in range(K):
						cand.append(np.stack((mx + rnd.uniform(-1, 1, n) * hx * 0.9, cy_), 1))
			else:
				# a cada lado, alineados al centro y a los dos bordes
				cxs = [x1 + g + w / 2.0, x0 - g - w / 2.0]
				cys = [my, y0 + h / 2.0, y1 - h / 2.0]
				cand = [np.stack((cx_, cy_), 1) for cx_ in cxs for cy_ in cys]
				cxs2 = [mx, x0 + w / 2.0, x1 - w / 2.0]
				cys2 = [y1 + g + h / 2.0, y0 - g - h / 2.0]
				cand += [np.stack((cx_, cy_), 1) for cx_ in cxs2 for cy_ in cys2]
			C = np.concatenate(cand, 0)
			src = np.tile(oi, len(cand))                  # de qué pieza sale cada candidato
			# que no salgan por los lados del origen (Left: nada a la izquierda del margen…) y que se vean
			ok = (C[:, 0] + w / 2.0 > x0l) & (C[:, 0] - w / 2.0 < x1l) & (C[:, 1] + h / 2.0 > y0l) & (C[:, 1] - h / 2.0 < y1l)
			if ax < 0: ok &= C[:, 0] - w / 2.0 >= x0l - 1e-6
			if ax > 0: ok &= C[:, 0] + w / 2.0 <= x1l + 1e-6
			if ay < 0: ok &= C[:, 1] - h / 2.0 >= y0l - 1e-6
			if ay > 0: ok &= C[:, 1] + h / 2.0 <= y1l + 1e-6
			# sin solaparse (con Gap): solo los candidatos de las piezas del borde, contra todas
			cx0 = C[:, 0:1] - w / 2.0 - g + 1e-3
			cx1 = C[:, 0:1] + w / 2.0 + g - 1e-3
			cy0 = C[:, 1:2] - h / 2.0 - g + 1e-3
			cy1 = C[:, 1:2] + h / 2.0 + g - 1e-3
			hit = ((cx0 < R[None, :, 2]) & (cx1 > R[None, :, 0]) & (cy0 < R[None, :, 3]) & (cy1 > R[None, :, 1])).any(axis=1)
			ok &= ~hit
			# una pieza sin ningún hueco válido deja de proponer (queda dentro de la mancha)
			alive = np.bincount(src[ok], minlength=len(R)) > 0
			OPEN[oi] = alive[oi]
			if not ok.any():
				break                                       # sin hueco visible: lleno
			Cv = C[ok]
			d = np.sqrt((Cv[:, 0] - px) ** 2 + (Cv[:, 1] - py) ** 2)
			if dis > 0.0:                                # Disorder: el azar pesa en la elección
				d = d * (1.0 + dis * 2.0 * rnd.random(len(d)))
			i = int(np.argmin(d))
			cx, cy = float(Cv[i, 0]), float(Cv[i, 1])
		R = np.vstack((R, [[cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]]))
		OPEN = np.append(OPEN, True)
		pieces.append((cx, cy, w, h, k))
	return pieces


def layout(comp):
	ins = inputs(comp)
	W, H = canvas(comp)
	if not ins:
		return []
	pk = comp.par.Packing.eval()
	if pk in ('free', 'organic'):
		return layout_free(comp, ins, W, H, organic=(pk == 'organic'))
	return layout_rows(comp, ins, W, H)


def now(comp):
	n = comp.op('null_time')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def ease(x, o):
	"""0..1 → 0..1 con salida suave; Overshoot o > 0 se pasa un poco y vuelve (igual en el shader)."""
	x = min(max(x, 0.0), 1.0)
	s = 1.70158 * o
	x1 = x - 1.0
	return 1.0 + (s + 1.0) * x1 ** 3 + s * x1 ** 2


def current(r, t, o):
	if r['dur'] <= 0.0:
		e = 1.0 if t >= r['t0'] else 0.0
	else:
		e = ease((t - r['t0']) / r['dur'], o)
	return tuple(a + (b - a) * e for a, b in zip(r['f'], r['t']))


def animate(comp, pieces, first=False):
	"""Nuevo layout: cada pieza (entrada k, aparición j) va de donde está ahora a su sitio nuevo; las que sobran se
	encogen en su sitio y las nuevas crecen desde 0. Retraso por pieza con Stagger (desde el origen, al azar o en
	orden). La interpolación la hace el shader de vértices; Python solo aquí."""
	st = st_of(comp)
	T = now(comp)
	o = float(pv(comp, 'Overshoot', 0.0))
	glide = float(pv(comp, 'Glide', 0.6))
	stag = float(pv(comp, 'Stagger', 0.3))
	sfrom = pv(comp, 'Staggerfrom', 'origin')
	old = {}
	for r in st['rows']:
		cur = current(r, T, o)
		if cur[2] > 0.5 and cur[3] > 0.5:
			old.setdefault(r['k'], []).append((cur, vis_now(r, T)))
	W, H = canvas(comp)
	ax, ay = ANCHOR[origin(comp)]
	px, py = ax * W / 2.0, ay * H / 2.0
	cnt = {}
	rows = []
	n = max(len(pieces), 1)
	rnd = random.Random(st['var'] * 7919 + 13)
	maxd = max((math.hypot(cx - px, cy - py) for cx, cy, w, h, k in pieces), default=1.0) or 1.0
	for i, (cx, cy, w, h, k) in enumerate(pieces):
		j = cnt.get(k, 0)
		cnt[k] = j + 1
		lst = old.get(k, [])
		f, v = lst[j] if j < len(lst) else ((cx, cy, 0.0, 0.0), 0.0)
		if sfrom == 'random':
			dl = rnd.random() * stag
		elif sfrom == 'sequence':
			dl = i / float(n) * stag
		else:
			dl = math.hypot(cx - px, cy - py) / maxd * stag
		rows.append({'k': k, 'f': f, 't': (cx, cy, w, h), 't0': T + dl, 'dur': glide,
					 'v': (v, v, T, 0.0), 'dist': math.hypot(cx - px, cy - py), 'seq': i, 'rnd': rnd.random()})
	for k, lst in old.items():                         # las que sobran: se encogen donde están
		for cur, v in lst[cnt.get(k, 0):]:
			rows.append({'k': k, 'f': cur, 't': (cur[0], cur[1], 0.0, 0.0), 't0': T, 'dur': glide,
						 'v': (v, v, T, 0.0), 'dying': True})
	st['rows'] = rows
	st['covk'] = None
	coverage(comp, force=True)
	write(comp)


def vis_now(r, T):
	vf, vt, tv0, fd = r.get('v', (1.0, 1.0, 0.0, 0.0))
	if fd <= 0.0:
		return vt if T >= tv0 else vf
	return vf + (vt - vf) * min(max((T - tv0) / fd, 0.0), 1.0)


def cov_rank(r, order):
	"""Orden de Coverage (las primeras se ven): Far from the Origin First (cerca del origen visibles), Near the
	Origin First (lejos visibles), Sequence (las primeras colocadas) o Random."""
	if order == 'origin':
		return r['dist']
	if order == 'edges':
		return -r['dist']
	if order == 'sequence':
		return float(r['seq'])
	return r['rnd']


def coverage(comp, force=False):
	"""Coverage (+ Level → Coverage × nivel): las k primeras piezas (según Order) se ven; k con histéresis de ±0,6
	piezas (no parpadea si Coverage oscila en un límite). Cada pieza que cambia funde de su visibilidad actual a la
	nueva en Fade s (lo hace el shader). Devuelve True si hay que reescribir la tabla."""
	st = st_of(comp)
	alive = [r for r in st['rows'] if not r.get('dying')]
	n = len(alive)
	cov = float(pv(comp, 'Coverage', 1.0))              # 1.1: con Modulate (audio común), val() en lugar de Level → Coverage
	cov = min(max(cov, 0.0), 1.0)
	raw = cov * n
	k = st.get('covk')
	ck = (pv(comp, 'Coverageorder', 'random'), pv(comp, 'Coveragefade', 0.3))
	if not force and k is not None and abs(raw - k) <= 0.6 and st.get('covcfg') == ck:
		return False
	k = int(round(raw))
	st['covk'] = k
	st['covcfg'] = ck
	T = now(comp)
	fd = float(pv(comp, 'Coveragefade', 0.3))
	order = pv(comp, 'Coverageorder', 'random')
	ranked = sorted(range(n), key=lambda i: cov_rank(alive[i], order))
	changed = False
	for pos, i in enumerate(ranked):
		r = alive[i]
		tgt = 1.0 if pos < k else 0.0
		if r['v'][1] != tgt:
			r['v'] = (vis_now(r, T), tgt, T, fd)
			changed = True
	return changed


def write(comp):
	st = st_of(comp)
	t = comp.op('pieces')
	t.clear()
	t.appendRow(['idx', 't0', 'dur', 'fx', 'fy', 'fw', 'fh', 'tx', 'ty', 'tw', 'th', 'vf', 'vt', 'tv0', 'fd'])
	for r in st['rows']:
		t.appendRow([r['k'], round(r['t0'], 4), round(r['dur'], 4)] + [round(v, 3) for v in r['f']] +
					[round(v, 3) for v in r['t']] + [round(x, 4) for x in r['v']])
	if not st['rows']:                                 # sin entradas: una pieza invisible (el CHOP no puede quedar vacío)
		t.appendRow([-1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
	try:
		comp.par.Pieces.val = sum(1 for r in st['rows'] if r['t'][2] > 0)
	except Exception:
		pass


def check(comp, force=False):
	"""Desde layout_watch (cada frame): recoloca (animando) solo si cambió la clave."""
	k = key(comp)
	st = st_of(comp)
	if force or st.get('key') != k:
		first = st.get('key') is None
		st['key'] = k
		animate(comp, layout(comp), first)
	elif coverage(comp):
		write(comp)


def rearrange(comp):
	"""Rearrange (beats, pulso o golpe): Shuffle (otra semilla), Rotate (orden desplazado) o New Origin."""
	st = st_of(comp)
	mode = pv(comp, 'Rearrangemode', 'shuffle')
	if mode == 'rotate':
		st['rot'] += 1
	elif mode == 'origin':
		cur = origin(comp)
		st['origin'] = random.Random(st['var'] * 31 + st['rot'] + 5).choice([x for x in ORIGINS if x != cur])
		st['var'] += 1
	else:
		st['var'] += 1
	check(comp)


def on_step(comp):
	"""Desde rearr_exec: Rearrange Every (cambio del contador de pasos)."""
	if pv(comp, 'Rearrangeevery', 'off') != 'off':
		rearrange(comp)


def on_hit_extra(comp):
	"""Desde audiomod.on_hit (1.1: audio común; ya ha contado el golpe: CHOP hit, Hits, mínimo 0,12 s).
	Cada Every N Hits, Rearrange."""
	if not pv(comp, 'Audio', False):
		return
	st = st_of(comp)
	st['hitc'] += 1
	if st['hitc'] >= max(int(pv(comp, 'Hitevery', 1)), 1):
		st['hitc'] = 0
		rearrange(comp)
'''
ut = make(textDAT, 'util', -600, 450)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
ins = []
for k in range(NIN):
	t = make(inTOP, 'in%d' % (k + 1), -600, 200 - k * 120)
	ins.append(t)
tr = make(constantCHOP, 'time_rate', -600, -700)
setpar(tr, 'const0name', 'sec')
setpar(tr, 'const0value', 1.0)
ts = make(speedCHOP, 'time_speed', -425, -700)
connect(ts, 0, tr)
nt = make(nullCHOP, 'null_time', -250, -700)
connect(nt, 0, ts)
setpar(nt, 'cooktype', 'always')                # el reloj avanza aunque no se mire la salida (si no, Python y el
#                                                 shader leen un tiempo viejo y los fundidos quedan a medias)
pt = make(tableDAT, 'pieces', -350, 450)
pc = make(dattoCHOP, 'pieces_chop', -175, 450)
setpar(pc, 'dat', 'pieces')
setpar(pc, 'output', 'chanpercol')
setpar(pc, 'firstrow', 'names')
setpar(pc, 'firstcolumn', 'values')
lw = make(executeDAT, 'layout_watch', -350, 600)
setpar(lw, 'framestart', True)
setpar(lw, 'start', True)
setpar(lw, 'create', True)
lw.text = '''def onFrameStart(frame):
	op('util').module.check(parent())
	return

def onStart():
	op('util').module.check(parent(), force=True)
	return

def onCreate():
	op('util').module.check(parent(), force=True)
	return

def onExit():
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

VERT = '''// piece_mat: un rectángulo 1 × 1 por pieza; la animación entre layouts se hace aquí (Python solo al recolocar).
// Custom attrib 0 = (entrada, t0, duración, ·), 1 = de dónde viene (x, y, ancho, alto px), 2 = a dónde va.
uniform float uTime[1];   // segundos (null_time)
uniform vec4 uMotion;     // overshoot, Hide Style (0 fade, 1 shrink), ·, ·

out Vertex {
	vec2 uv;
	flat int idx;
	vec2 size;
	float vis;
} oVert;

float ease(float x, float o)
{
	x = clamp(x, 0.0, 1.0);
	float s = 1.70158 * o;
	float x1 = x - 1.0;
	return 1.0 + (s + 1.0) * x1 * x1 * x1 + s * x1 * x1;
}

void main()
{
	vec3 p = TDPos();
	oVert.uv = p.xy + 0.5;
	vec4 a = TDInstanceCustomAttrib0();
	vec4 f = TDInstanceCustomAttrib1();
	vec4 t = TDInstanceCustomAttrib2();
	float e = a.z <= 0.0 ? step(a.y, uTime[0]) : ease((uTime[0] - a.y) / a.z, uMotion.x);
	vec4 r = mix(f, t, e);
	vec4 v = TDInstanceCustomAttrib3();               // Coverage: de, a, t0, fundido
	float vis = v.w <= 0.0 ? (uTime[0] >= v.z ? v.y : v.x) : mix(v.x, v.y, clamp((uTime[0] - v.z) / v.w, 0.0, 1.0));
	vec2 sz = max(r.zw, vec2(0.0)) * (uMotion.y > 0.5 ? vis : 1.0);
	oVert.vis = uMotion.y > 0.5 ? 1.0 : vis;
	oVert.idx = int(a.x + 0.5);
	oVert.size = sz;
	vec4 worldSpacePos = TDDeform(vec3(r.xy + p.xy * sz, 0.0));
	gl_Position = TDWorldToProj(worldSpacePos);
#ifdef TD_PICKING_ACTIVE
	TDWritePickingValues();
#endif
}
'''
PIX = '''// piece_mat: la entrada de la pieza entera (sin recortar ni deformar: el rectángulo ya tiene su proporción) y el borde.
uniform sampler2D sIn0;
uniform sampler2D sIn1;
uniform sampler2D sIn2;
uniform sampler2D sIn3;
uniform sampler2D sIn4;
uniform sampler2D sIn5;
uniform vec4 uBorder;     // ancho px, r, g, b

in Vertex {
	vec2 uv;
	flat int idx;
	vec2 size;
	float vis;
} iVert;

out vec4 oFragColor;

vec4 sampleIn(int i, vec2 uv)
{
	if (i == 0) return texture(sIn0, uv);
	if (i == 1) return texture(sIn1, uv);
	if (i == 2) return texture(sIn2, uv);
	if (i == 3) return texture(sIn3, uv);
	if (i == 4) return texture(sIn4, uv);
	return texture(sIn5, uv);
}

void main()
{
	TDCheckDiscard();
	if (iVert.idx < 0 || iVert.vis <= 0.001) discard;
	vec4 c = sampleIn(iVert.idx, iVert.uv);
	if (uBorder.x > 0.0) {
		vec2 px = iVert.uv * iVert.size;
		float d = min(min(px.x, iVert.size.x - px.x), min(px.y, iVert.size.y - px.y));
		float b = clamp(uBorder.x - d + 0.5, 0.0, 1.0);
		c = vec4(uBorder.yzw, 1.0) * b + c * (1.0 - b);
	}
	oFragColor = TDOutputSwizzle(c * iVert.vis);       // premultiplicado: Coverage Fade
}
'''
mat = make(glslMAT, 'piece_mat', 0, 300)
vd = make(textDAT, 'piece_vertex', 0, 450)
vd.par.language = 'glsl'
vd.text = VERT
pd = make(textDAT, 'piece_pixel', 175, 450)
pd.par.language = 'glsl'
pd.text = PIX
for d in list(mat.docked):
	if d not in (vd, pd):
		d.destroy()
vd.dock = mat
pd.dock = mat
setpar(mat, 'vdat', 'piece_vertex')
setpar(mat, 'pdat', 'piece_pixel')
mat.seq.sampler.numBlocks = NIN
for k in range(NIN):
	setpar(mat, 'sampler%dname' % k, 'sIn%d' % k)
	setpar(mat, 'sampler%dtop' % k, 'in%d' % (k + 1))
	for ax_ in 'uvw':
		setpar(mat, 'sampler%dextend%s' % (k, ax_), 'hold')
	setpar(mat, 'sampler%dfilter' % k, 'linear')
mat.seq.vec.numBlocks = 2
setpar(mat, 'vec1name', 'uMotion')
setexpr(mat, 'vec1valuex', "parent().par.Overshoot if getattr(parent().par, 'Overshoot', None) is not None else 0")
setexpr(mat, 'vec1valuey', "float(parent().par.Coveragestyle.eval() == 'shrink') if getattr(parent().par, 'Coveragestyle', None) is not None else 0")
mat.seq.array.numBlocks = 1                     # el reloj en segundos, sin Python por frame
setpar(mat, 'array0name', 'uTime')
setpar(mat, 'array0type', 'float')
setpar(mat, 'array0chop', 'null_time')
setpar(mat, 'array0arraytype', 'uniformarray')
setpar(mat, 'vec0name', 'uBorder')
setexpr(mat, 'vec0valuex', P + 'Borderwidth')
setexpr(mat, 'vec0valuey', P + 'Bordercolorr')
setexpr(mat, 'vec0valuez', P + 'Bordercolorg')
setexpr(mat, 'vec0valuew', P + 'Bordercolorb')
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'oneminussrca')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)

geo = make(geometryCOMP, 'piece_geo', 0, 0)
for o in list(geo.children):
	if o.name != 'rect':
		o.destroy()
rc = make(rectangleSOP, 'rect', 0, 0, parent=geo)
setpar(rc, 'sizex', 1)
setpar(rc, 'sizey', 1)
rc.render = True
rc.display = True
setpar(geo, 'material', 'piece_mat')            # pars de un COMP: rutas desde su padre (el hermano por nombre)
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'oplength')
setpar(geo, 'instanceop', 'pieces_chop')
for a in ('instancetx', 'instancety', 'instancesx', 'instancesy'):   # la posición la pone el shader
	setpar(geo, a, '')
geo.seq.instance.numBlocks = 4
for n, chs in enumerate((('idx', 't0', 'dur', ''), ('fx', 'fy', 'fw', 'fh'), ('tx', 'ty', 'tw', 'th'), ('vf', 'vt', 'tv0', 'fd'))):
	setpar(geo, 'instance%dcustomop' % n, 'pieces_chop')
	for cn, ch in zip('xyzw', chs):
		setpar(geo, 'instance%dcustom%s' % (n, cn), ch)

cam = make(cameraCOMP, 'cam', 0, -150)
setpar(cam, 'projection', 'ortho')
setexpr(cam, 'orthowidth', U + 'canvas(parent())[0]')
setpar(cam, 'tz', 10)
setpar(cam, 'far', 100)

rd = make(renderTOP, 'render', 200, 0)
setpar(rd, 'camera', 'cam')
setpar(rd, 'geometry', 'piece_geo')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(rd, 'resolutionh', U + 'canvas(parent())[1]')
setpar(rd, 'format', 'rgba8fixed')
for ch, n in (('bgcolorr', 'Backgroundr'), ('bgcolorg', 'Backgroundg'), ('bgcolorb', 'Backgroundb'), ('bgcolora', 'Backgrounda')):
	setexpr(rd, ch, P + n)
no = make(nullTOP, 'null_out', 375, 0)
connect(no, 0, rd)
o = make(outTOP, 'out1', 550, 0)
connect(o, 0, no)
o.par.label = 'stack'
ut.module.check(comp, force=True)
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build1: hecho')

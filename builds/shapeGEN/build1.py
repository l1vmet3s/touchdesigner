# shapeGEN — build1: motor (30 figuras 2D como contornos), Fill, Stroke (dash y trim) y Morph
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   geo (Script TOP 1024 × 9, 32f: cada figura es uno o dos contornos (x, y, longitud acumulada); solo cocina al
#     cambiar un par de forma o Morph) → shape_glsl (distancia al contorno en px de la salida: relleno, degradado,
#     trazo, discontinuo, trim; premultiplicado) → null_out → out1
#   Figura cerrada: relleno por par / impar. Figura abierta (línea, arco, espiral…): distancia al trazado − grosor.
#   Morph entre dos figuras del mismo tipo: se interpolan los vértices; entre cerrada y abierta, las distancias.
#   in1 (imagen, opcional) → relleno con Fill = Input. La entrada de audio (in2) llega con la animación.

comp = me.parent()
VERSION = '1.0.0'

SHAPES = [
	('circle', 'Circle'), ('ellipse', 'Ellipse'), ('semicircle', 'Semicircle'), ('arc', 'Arc'), ('ring', 'Ring'),
	('sector', 'Sector'), ('line', 'Line'), ('cross', 'Cross'), ('xmark', 'X'),
	('triangle', 'Triangle'), ('square', 'Square'), ('rectangle', 'Rectangle'), ('rhombus', 'Rhombus'),
	('trapezoid', 'Trapezoid'), ('parallelogram', 'Parallelogram'), ('polygon', 'Polygon (Sides)'),
	('star', 'Star'), ('sunburst', 'Sunburst'), ('gear', 'Gear'),
	('superellipse', 'Superellipse'), ('flower', 'Flower'), ('heart', 'Heart'), ('drop', 'Drop'), ('moon', 'Moon'),
	('lens', 'Lens'), ('capsule', 'Capsule'), ('spiral', 'Spiral'), ('infinity', 'Infinity'),
	('arrow', 'Arrow'), ('chevron', 'Chevron'),
]
# qué figuras usan cada control (para atenuar el resto)
USES = {
	'Sides': ['polygon', 'star', 'sunburst', 'gear', 'flower'],
	'Inner': ['ring', 'sector', 'trapezoid', 'star', 'sunburst', 'gear', 'flower', 'moon', 'lens', 'parallelogram'],
	'Thick': ['arc', 'line', 'cross', 'xmark', 'capsule', 'spiral', 'infinity', 'arrow', 'chevron'],
	'Aperture': ['arc', 'sector'],
	'Exponent': ['superellipse'],
	'Turns': ['spiral'],
}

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def rgba(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGBA(name, label=label) if new else list(p0.tuplet)
	if not new:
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
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
names, labels = [s[0] for s in SHAPES], [s[1] for s in SHAPES]
pg = page('Shape')
menu(pg, 'Shape', 'Shape', names, labels, 'star')
num(pg, 'f', 'Size', 'Size', 0.65, 0.0, 1.5, (True, False))
num(pg, 'f', 'Width', 'Width', 1.0, 0.1, 2.0, (True, False))
num(pg, 'f', 'Height', 'Height', 1.0, 0.1, 2.0, (True, False))
num(pg, 'f', 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Posx', 'Position X', 0.0, -1.0, 1.0)
num(pg, 'f', 'Posy', 'Position Y', 0.0, -1.0, 1.0)
num(pg, 'f', 'Round', 'Round Corners', 0.0, 0.0, 1.0, (True, True))
num(pg, 'i', 'Sides', 'Sides / Points', 5, 3, 32, (True, True))
num(pg, 'f', 'Inner', 'Inner', 0.45, 0.0, 1.0, (True, True))
num(pg, 'f', 'Thick', 'Thickness', 0.3, 0.02, 1.0, (True, True))
num(pg, 'f', 'Aperture', 'Aperture (deg)', 270.0, 1.0, 360.0, (True, True))
num(pg, 'f', 'Exponent', 'Exponent', 4.0, 0.4, 10.0, (True, True))
num(pg, 'f', 'Turns', 'Turns', 3.0, 0.5, 8.0, (True, True))
menu(pg, 'Morphto', 'Morph To', names, labels, 'circle')
num(pg, 'f', 'Morph', 'Morph', 0.0, 0.0, 1.0, (True, True))
for pname, shapes in USES.items():
	enable(getattr(comp.par, pname),
		   "me.par.Shape.eval() in {0!r} or (me.par.Morph > 0 and me.par.Morphto.eval() in {0!r})".format(shapes))

pg = page('Fill')
menu(pg, 'Fill', 'Fill', ['none', 'flat', 'gradient', 'input'], ['None', 'Flat', 'Gradient', 'Input (in1)'], 'flat')
rgba(pg, 'Color1', 'Color 1', (0.83, 1.0, 0.18, 1.0))
rgba(pg, 'Color2', 'Color 2', (1.0, 0.36, 0.96, 1.0))
num(pg, 'f', 'Fillopacity', 'Fill Opacity', 1.0, 0.0, 1.0, (True, True))
menu(pg, 'Gradtype', 'Gradient Type', ['linear', 'radial', 'angular', 'edge'],
	 ['Linear', 'Radial', 'Angular', 'From Edge'], 'linear')
num(pg, 'f', 'Gradangle', 'Gradient Angle (deg)', 90.0, -180.0, 180.0)
num(pg, 'f', 'Gradrepeat', 'Gradient Repeat', 1.0, 0.1, 8.0, (True, False))
num(pg, 'f', 'Gradoffset', 'Gradient Offset', 0.0, -1.0, 1.0)
toggle(pg, 'Gradmirror', 'Gradient Mirror', False)
enable(comp.par.Color1r, "me.par.Fill.eval() in ('flat', 'gradient')")
enable(comp.par.Color2r, "me.par.Fill.eval() == 'gradient'")
for n_ in ('Gradtype', 'Gradrepeat', 'Gradoffset', 'Gradmirror'):
	enable(getattr(comp.par, n_), "me.par.Fill.eval() == 'gradient'")
enable(comp.par.Gradangle, "me.par.Fill.eval() == 'gradient' and me.par.Gradtype.eval() in ('linear', 'angular')")

pg = page('Stroke')
toggle(pg, 'Stroke', 'Stroke', True)
num(pg, 'f', 'Strokewidth', 'Width (px)', 4.0, 0.0, 60.0, (True, False))
rgba(pg, 'Strokecolor', 'Color', (0.96, 0.96, 0.94, 1.0))
menu(pg, 'Strokealign', 'Align', ['center', 'inside', 'outside'], ['Center', 'Inside', 'Outside'], 'center')
toggle(pg, 'Dash', 'Dashed', False)
num(pg, 'f', 'Dashcount', 'Dashes', 24.0, 1.0, 120.0, (True, False))
num(pg, 'f', 'Dashlength', 'Dash Length', 0.6, 0.0, 1.0, (True, True))
num(pg, 'f', 'Dashoffset', 'Dash Offset', 0.0, -1.0, 1.0)
num(pg, 'f', 'Trimstart', 'Trim Start', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Trimend', 'Trim End', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Trimoffset', 'Trim Offset', 0.0, -1.0, 1.0)
for n_ in ('Dashcount', 'Dashlength', 'Dashoffset'):
	enable(getattr(comp.par, n_), "me.par.Dash")

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
enable(p, "me.par.Outres == 'custom'")
rgba(pg, 'Bgcolor', 'Background', (0.0, 0.0, 0.0, 0.0))
num(pg, 'f', 'Softness', 'Edge Softness (px)', 1.0, 1.0, 40.0, (True, False))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'shapeGEN · Módulo 63 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/shapeGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Shape', 'Fill', 'Stroke', 'Motion', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util y geometría
# ---------------------------------------------------------------------------
UTIL = '''# util de shapeGEN: lienzo de salida.
def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080
'''

GEO = '''# geo de shapeGEN: cada figura son uno o dos contornos en unidades locales (radio 1). Textura 1024 × 9:
#   filas 0-1 figura A, filas 2-3 figura B; texel 0 = (nº de vértices, longitud, abierta, medio grosor),
#   texel 1.. = (x, y, longitud acumulada, 0). Fila 4: texel 0 = (mezcla A → B por distancia, radio máximo).
#   Filas 5-8: caja (min x, min y, max x, max y) de cada tramo de CH segmentos de las filas 0-3; el shader se
#   salta los tramos que no le tocan.
import math
import numpy as np
W = 1024
TAU = 2.0 * math.pi
OPEN = ('arc', 'line', 'spiral', 'infinity', 'chevron')
MN = 256   # vértices por contorno al hacer Morph
CH = 16    # segmentos por caja (el mismo número que en el shader)

def arr(pts):
	return np.asarray(pts, dtype=np.float64)

def circ(r, a0=90.0, a1=450.0, n=128, cx=0.0, cy=0.0, ry=None):
	a = np.radians(np.linspace(a0, a1, n))
	return np.stack([cx + r * np.cos(a), cy + (r if ry is None else ry) * np.sin(a)], axis=1)

def ring_pts(angles, radii):
	a = np.radians(arr(angles))
	r = arr(radii)
	return np.stack([r * np.cos(a), r * np.sin(a)], axis=1)

def shape_loops(name, P):
	# -> (lista de contornos, medio grosor si es abierta)
	n, inner, th, ap = P['sides'], P['inner'], P['thick'], P['aper']
	hw = 0.02 + 0.3 * th
	if name == 'circle':
		return [circ(1.0)], 0.0
	if name == 'ellipse':
		return [circ(1.0, ry=0.62)], 0.0
	if name == 'semicircle':
		return [circ(1.0, 0.0, 180.0, 96, cy=-0.5)], 0.0
	if name == 'ring':
		return [circ(1.0), circ(min(max(inner, 0.02), 0.98))], 0.0
	if name == 'arc':
		a = min(ap, 360.0)
		return [circ(1.0 - hw, 90.0 - a / 2, 90.0 + a / 2, max(8, int(a / 360.0 * 160) + 2))], hw
	if name == 'sector':
		k = min(inner, 0.98)
		if ap >= 359.9:
			return ([circ(1.0), circ(k)] if k > 0.01 else [circ(1.0)]), 0.0
		m = max(8, int(ap / 360.0 * 128) + 2)
		out = circ(1.0, 90.0 - ap / 2, 90.0 + ap / 2, m)
		back = circ(k, 90.0 + ap / 2, 90.0 - ap / 2, m) if k > 0.01 else arr([[0.0, 0.0]])
		return [np.concatenate([out, back])], 0.0
	if name == 'line':
		return [arr([[-(1.0 - hw), 0.0], [1.0 - hw, 0.0]])], hw
	if name in ('cross', 'xmark'):
		t = 0.04 + 0.45 * th
		p = arr([[-t, t], [-t, 1], [t, 1], [t, t], [1, t], [1, -t], [t, -t], [t, -1], [-t, -1], [-t, -t],
				 [-1, -t], [-1, t]])[::-1]
		if name == 'xmark':
			c = math.sqrt(0.5)
			p = p @ arr([[c, c], [-c, c]])
		return [p], 0.0
	if name == 'triangle':
		p = ring_pts([90, 210, 330], [1, 1, 1])
		p[:, 1] -= 0.25
		return [p], 0.0
	if name == 'square':
		return [arr([[0.8, -0.8], [0.8, 0.8], [-0.8, 0.8], [-0.8, -0.8]])], 0.0
	if name == 'rectangle':
		return [arr([[1, -0.6], [1, 0.6], [-1, 0.6], [-1, -0.6]])], 0.0
	if name == 'rhombus':
		return [arr([[0.7, 0], [0, 1], [-0.7, 0], [0, -1]])], 0.0
	if name == 'trapezoid':
		return [arr([[1, -0.65], [inner, 0.65], [-inner, 0.65], [-1, -0.65]])], 0.0
	if name == 'parallelogram':
		s = inner * 0.8 - 0.0
		return [arr([[1 - s, -0.6], [1, 0.6], [-1 + s, 0.6], [-1, -0.6]])], 0.0
	if name == 'polygon':
		return [ring_pts(90 + np.arange(n) * 360.0 / n, np.ones(n))], 0.0
	if name == 'star':
		a = 90 + np.arange(2 * n) * 180.0 / n
		r = np.where(np.arange(2 * n) % 2 == 0, 1.0, max(inner, 0.03))
		return [ring_pts(a, r)], 0.0
	if name == 'sunburst':
		step = 360.0 / n
		k = min(max(inner, 0.05), 0.95)
		ang, rad = [], []
		for i in range(n):
			c = 90 + i * step
			for d, r in ((-0.34, k), (-0.13, 1.0), (0.0, 1.0), (0.13, 1.0), (0.34, k), (0.5, k)):
				ang.append(c + d * step)
				rad.append(r)
		return [ring_pts(ang, rad)], 0.0
	if name == 'gear':
		step = 360.0 / n
		ang, rad = [], []
		for i in range(n):
			c = 90 + i * step
			for d, r in ((-0.32, 0.78), (-0.2, 1.0), (0.0, 1.0), (0.2, 1.0), (0.32, 0.78), (0.5, 0.78)):
				ang.append(c + d * step)
				rad.append(r)
		loops = [ring_pts(ang, rad)]
		if inner > 0.01:
			loops.append(circ(0.7 * inner))
		return loops, 0.0
	if name == 'superellipse':
		a = np.linspace(0, TAU, 161)[:-1] + math.pi / 2
		e = 2.0 / P['exp']
		c, s = np.cos(a), np.sin(a)
		return [np.stack([np.sign(c) * np.abs(c) ** e, np.sign(s) * np.abs(s) ** e], axis=1)], 0.0
	if name == 'flower':
		m = n * 32
		a = np.arange(m) * TAU / m
		k = min(max(inner, 0.05), 0.95)
		r = k + (1.0 - k) * np.abs(np.cos(a * n / 2.0))
		return [np.stack([r * np.cos(a + math.pi / 2), r * np.sin(a + math.pi / 2)], axis=1)], 0.0
	if name == 'heart':
		t = np.linspace(0, TAU, 161)[:-1]
		x = 16 * np.sin(t) ** 3
		y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
		return [np.stack([-x / 16.0, (y + 2.5) / 16.0], axis=1)], 0.0
	if name == 'drop':
		t = np.linspace(0, TAU, 161)[:-1]
		return [np.stack([-0.92 * np.sin(t) * np.sin(t / 2), np.cos(t)], axis=1)], 0.0
	if name == 'moon':
		d = 0.25 + 1.35 * inner
		a0 = math.degrees(math.acos(d / 2.0))
		out = circ(1.0, a0, 360.0 - a0, 128)
		back = circ(1.0, 180.0 + a0, 180.0 - a0, 96, cx=d)
		p = np.concatenate([out, back[1:-1]])
		p[:, 0] -= (p[:, 0].min() + p[:, 0].max()) / 2.0
		return [p], 0.0
	if name == 'lens':
		w = min(max(inner, 0.08), 1.0)
		R = (1.0 + w * w) / (2.0 * w)
		a = math.degrees(math.asin(1.0 / R)) if w < 1.0 else 90.0
		right = circ(R, -a, a, 80, cx=-(R - w))
		left = circ(R, 180 - a, 180 + a, 80, cx=R - w)
		return [np.concatenate([right, left[1:-1]])], 0.0
	if name == 'capsule':
		h = 0.08 + 0.6 * th
		c = 1.0 - h
		return [np.concatenate([circ(h, -90, 90, 48, cx=c), circ(h, 90, 270, 48, cx=-c)])], 0.0
	if name == 'spiral':
		turns = P['turns']
		hws = hw * min(1.0, 1.4 / turns)
		t = np.linspace(0, 1, int(48 * turns) + 2)
		a = math.pi / 2 + t * turns * TAU
		r = t * (1.0 - hws)
		return [np.stack([r * np.cos(a), r * np.sin(a)], axis=1)], hws
	if name == 'infinity':
		hwi = hw * 0.6
		t = np.linspace(0, TAU, 193) + math.pi / 2
		den = 1.0 + np.sin(t) ** 2
		return [np.stack([np.cos(t) / den, np.sin(t) * np.cos(t) / den], axis=1) * (1.0 - hwi)], hwi
	if name == 'arrow':
		s = 0.05 + 0.4 * th
		hh = min(1.0, s + 0.4)
		return [arr([[-1, -s], [0.15, -s], [0.15, -hh], [1, 0], [0.15, hh], [0.15, s], [-1, s]])], 0.0
	if name == 'chevron':
		k = 1.0 - hw
		return [arr([[-0.5 * k, 0.9 * k], [0.45 * k, 0.0], [-0.5 * k, -0.9 * k]])], hw
	return [circ(1.0)], 0.0

def dedupe(p, closed):
	if len(p) > 1:
		keep = np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > 1e-7])
		p = p[keep]
	if closed and len(p) > 2 and np.hypot(*(p[0] - p[-1])) < 1e-7:
		p = p[:-1]
	return p

def rounded(p, rad, closed):
	# esquinas (giro > 20 grados) cambiadas por una curva; el recorte, como mucho media arista
	if rad <= 0.0 or len(p) < 3:
		return p
	a = np.roll(p, 1, axis=0) - p
	b = np.roll(p, -1, axis=0) - p
	la = np.hypot(a[:, 0], a[:, 1])
	lb = np.hypot(b[:, 0], b[:, 1])
	turn = math.pi - np.arccos(np.clip((a * b).sum(axis=1) / np.maximum(la * lb, 1e-12), -1, 1))
	t = np.linspace(0, 1, 9 if len(p) <= 24 else 5)[:, None]
	out = []
	for i in range(len(p)):
		if turn[i] < 0.35 or (not closed and i in (0, len(p) - 1)):
			out.append(p[i:i + 1])
			continue
		d = min(rad, la[i] * 0.5, lb[i] * 0.5)
		s = p[i] + a[i] / la[i] * d
		e = p[i] + b[i] / lb[i] * d
		out.append((1 - t) ** 2 * s + 2 * (1 - t) * t * p[i] + t ** 2 * e)
	return dedupe(np.concatenate(out), closed)

def build(name, P, sx, sy, rnd):
	raw, hw = shape_loops(name, P)
	isopen = name in OPEN
	loops = []
	for p in raw:
		closed = not isopen
		p = dedupe(p.astype(np.float64), closed)
		p = p * arr([sx, sy])
		p = rounded(p, rnd * 0.45, closed)
		if closed:
			x, y = p[:, 0], p[:, 1]
			if np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) < 0:
				p = p[::-1]
		if closed or name == 'infinity':
			if np.hypot(*(p[0] - p[-1])) > 1e-7:
				p = np.concatenate([p, p[:1]])
		loops.append(p[:W - 1])
	return loops, isopen, hw * min(sx, sy)

def cumlen(p):
	return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])

def from_top(p):
	# contorno cerrado (último = primero): empieza en el corte más alto con la vertical del centro
	q = p[:-1]
	cx = (q[:, 0].min() + q[:, 0].max()) / 2.0
	a, b = p[:-1], p[1:]
	dx = b[:, 0] - a[:, 0]
	hit = ((a[:, 0] - cx) * (b[:, 0] - cx) <= 0) & (np.abs(dx) > 1e-9)
	if not hit.any():
		return p
	idx = np.nonzero(hit)[0]
	t = (cx - a[idx, 0]) / dx[idx]
	pts = a[idx] + (b[idx] - a[idx]) * t[:, None]
	k = int(np.argmax(pts[:, 1]))
	i = idx[k]
	return np.concatenate([pts[k:k + 1], p[i + 1:-1], p[:i + 1], pts[k:k + 1]])

def resample(p, n):
	L = cumlen(p)
	s = np.linspace(0, L[-1], n)
	return np.stack([np.interp(s, L, p[:, 0]), np.interp(s, L, p[:, 1])], axis=1)

def pair(loops_a, loops_b, isopen):
	out_a, out_b = [], []
	for i in range(max(len(loops_a), len(loops_b))):
		both = []
		for mine, other in ((loops_a, loops_b), (loops_b, loops_a)):
			if i < len(mine):
				p = mine[i] if isopen else from_top(mine[i])
				both.append(resample(p, MN))
			else:
				q = other[i]
				both.append(np.tile((q.min(axis=0) + q.max(axis=0)) / 2.0, (MN, 1)))
		out_a.append(both[0])
		out_b.append(both[1])
	return out_a, out_b

def write(tex, row, loops, isopen, hw):
	for i in range(2):
		if i >= len(loops):
			continue
		p = loops[i]
		n = len(p)
		L = cumlen(p)
		tex[row + i, 0] = (n, L[-1], 1.0 if isopen else 0.0, hw)
		tex[row + i, 1:n + 1, 0] = p[:, 0]
		tex[row + i, 1:n + 1, 1] = p[:, 1]
		tex[row + i, 1:n + 1, 2] = L
		for j in range(0, max(n - 1, 0), CH):
			q = p[j:j + CH + 1]
			tex[5 + row + i, j // CH] = (q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max())

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.parent()
	P = {'sides': int(c.par.Sides.eval()), 'inner': float(c.par.Inner.eval()), 'thick': float(c.par.Thick.eval()),
		 'aper': float(c.par.Aperture.eval()), 'exp': float(c.par.Exponent.eval()),
		 'turns': float(c.par.Turns.eval())}
	sx, sy = max(float(c.par.Width.eval()), 0.02), max(float(c.par.Height.eval()), 0.02)
	rnd = float(c.par.Round.eval())
	m = min(max(float(c.par.Morph.eval()), 0.0), 1.0)
	tex = np.zeros((9, W, 4), dtype=np.float32)
	mix = 0.0
	A = build(c.par.Shape.eval(), P, sx, sy, rnd) if m < 1.0 else None
	B = build(c.par.Morphto.eval(), P, sx, sy, rnd) if m > 0.0 else None
	used = []
	if A is None or B is None:
		loops, isopen, hw = A or B
		write(tex, 0, loops, isopen, hw)
		used = [(loops, hw)]
	elif A[1] == B[1]:
		la, lb = pair(A[0], B[0], A[1])
		loops = [a * (1 - m) + b * m for a, b in zip(la, lb)]
		hw = A[2] * (1 - m) + B[2] * m
		write(tex, 0, loops, A[1], hw)
		used = [(loops, hw)]
	else:
		write(tex, 0, A[0], A[1], A[2])
		write(tex, 2, B[0], B[1], B[2])
		mix = m
		used = [(A[0], A[2]), (B[0], B[2])]
	radius = max(float(np.hypot(p[:, 0], p[:, 1]).max()) + hw for loops, hw in used for p in loops)
	tex[4, 0] = (mix, radius, 0.0, 0.0)
	scriptOp.copyNumpyArray(tex)
'''

SHADER = '''// shapeGEN: distancia con signo al contorno (textura geo) en px de la salida → relleno, trazo, dash y trim.
uniform vec4 uT;    // Size, Rotate (rad), Position X, Position Y
uniform vec4 uR;    // alto de salida (px), Edge Softness (px), aspecto, Fill (0 none, 1 flat, 2 gradient, 3 input)
uniform vec4 uG;    // tipo de degradado, ángulo (rad), Repeat, Offset
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uS;    // Stroke on, Width (px), Align (0 center, 1 inside, 2 outside), Fill Opacity
uniform vec4 uSc;
uniform vec4 uD;    // Dash on, Count, Length, Offset
uniform vec4 uTr;   // Trim Start, End, Offset, Gradient Mirror
uniform vec4 uBg;
out vec4 fragColor;

const int CH = 16;

vec4 G(int x, int y) { return texelFetch(sTD2DInputs[0], ivec2(x, y), 0); }

// figura de las filas row, row + 1 en el punto p (unidades locales).
// sdF = relleno; sdS = trazo (con trim); s = posición 0..1 a lo largo; len = longitud de ese contorno
// cap = distancia a partir de la que da igual el valor exacto (fuera del alcance del trazo y del borde)
void Shape(int row, vec2 p, float cap, out float sdF, out float sdS, out float s, out float len) {
	bool inside = false;
	s = 0.0;
	len = 1.0;
	vec4 meta0 = G(0, row);
	bool isOpen = meta0.z > 0.5;
	float hw = meta0.w;
	float dFull = cap + hw, dTrim = cap + hw;
	float span = uTr.y - uTr.x;
	bool whole = span >= 1.0;
	float A = fract(uTr.x + uTr.z);
	float B = A + max(span, 0.0);
	for (int k = 0; k < 2; k++) {
		vec4 meta = G(0, row + k);
		int n = int(meta.x + 0.5);
		float total = meta.y;
		if (n < 2 || total < 1e-5) continue;
		for (int j = 0; j * CH < n - 1; j++) {
			int i0 = 1 + j * CH, i1 = min(i0 + CH, n);
			vec4 box = G(j, 5 + row + k);
			vec2 q = max(max(box.xy - p, p - box.zw), 0.0);
			bool cross = p.y >= box.y && p.y < box.w && p.x < box.z;    // el rayo a la derecha puede cortar el tramo
			if (dot(q, q) >= dTrim * dTrim) {
				if (!cross) continue;
				if (p.x < box.x) {                                       // toda la caja a la derecha: bastan los extremos
					if ((G(i0, row + k).y > p.y) != (G(i1, row + k).y > p.y)) inside = !inside;
					continue;
				}
			}
			vec4 a = G(i0, row + k);
			for (int i = i0 + 1; i <= i1; i++) {
				vec4 b = G(i, row + k);
				vec2 pa = p - a.xy, ba = b.xy - a.xy;
				float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-12), 0.0, 1.0);
				float d = length(pa - ba * h);
				dFull = min(dFull, d);
				if ((a.y > p.y) != (b.y > p.y) && p.x < a.x + ba.x * (p.y - a.y) / ba.y) inside = !inside;
				float s0 = a.z / total, s1 = b.z / total;
				if (whole) {
					if (d < dTrim) { dTrim = d; s = mix(s0, s1, h); len = total; }
				} else if (span > 0.0) {
					for (int w = 0; w < 2; w++) {
						float lo = max(s0, A - float(w)), hi = min(s1, B - float(w));
						if (hi <= lo) continue;
						float ds = max(s1 - s0, 1e-9);
						float h2 = clamp(h, (lo - s0) / ds, (hi - s0) / ds);
						float d2 = length(pa - ba * h2);
						if (d2 < dTrim) { dTrim = d2; s = mix(s0, s1, h2); len = total; }
					}
				}
				a = b;
			}
		}
	}
	if (isOpen) {
		sdF = dTrim - hw;
		sdS = sdF;
	} else {
		sdF = inside ? -dFull : dFull;
		sdS = inside ? -dTrim : dTrim;
	}
}

float Cov(float dpx, float soft) { return clamp(0.5 - dpx / soft, 0.0, 1.0); }

void main() {
	float H = uR.x, soft = max(uR.y, 1.0);
	vec2 p = (vUV.st * 2.0 - 1.0) * vec2(uR.z, 1.0) - vec2(uT.z * uR.z, uT.w);
	float cs = cos(uT.y), sn = sin(uT.y);
	p = vec2(cs * p.x + sn * p.y, -sn * p.x + cs * p.y);
	float size = max(uT.x, 1e-4);
	p /= size;
	float unit = size * H * 0.5;            // px de salida por unidad local
	float fade = clamp(uT.x * H * 0.5, 0.0, 1.0);
	vec4 info = G(0, 4);
	vec4 col = vec4(0.0);
	float margin = (uS.y + soft + 2.0) / max(unit, 1e-3);
	if (length(p) <= info.y + margin) {
		// el degradado From Edge y la mezcla de dos figuras necesitan la distancia en todo el interior
		bool exact = info.x > 0.0 || (uR.w > 1.5 && uR.w < 2.5 && uG.x > 2.5);
		float cap = exact ? 1e5 : margin;
		float sdF, sdS, s, len;
		Shape(0, p, cap, sdF, sdS, s, len);
		if (info.x > 0.0) {
			float sdF2, sdS2, s2, len2;
			Shape(2, p, cap, sdF2, sdS2, s2, len2);
			sdF = mix(sdF, sdF2, info.x);
			sdS = mix(sdS, sdS2, info.x);
			if (info.x > 0.5) { s = s2; len = len2; }
		}
		// dash: distancia en px al borde del guion más cercano
		float dash = 1.0;
		if (uD.x > 0.5 && uD.z < 1.0) {
			float f = fract(s * uD.y - uD.w + uD.z * 0.5);     // s = 0 cae en el centro de un guion (puntas abiertas enteras)
			float e = f < uD.z ? min(f, uD.z - f) : -min(f - uD.z, 1.0 - f);
			dash = uD.z <= 0.0 ? 0.0 : clamp(e * len * unit / uD.y / soft + 0.5, 0.0, 1.0);
		}
		bool isOpen = G(0, 0).z > 0.5;
		float dpF = sdF * unit;
		if (uR.w > 0.5) {
			vec4 fill = uC1;
			if (uR.w > 2.5) {
				fill = texture(sTD2DInputs[1], vUV.st);
			} else {
				if (uR.w > 1.5) {
					int type = int(uG.x + 0.5);
					float t;
					if (type == 0) t = dot(p, vec2(cos(uG.y), sin(uG.y))) * 0.5 + 0.5;
					else if (type == 1) t = length(p);
					else if (type == 2) t = fract((atan(p.y, p.x) - uG.y) / 6.2831853);
					else t = max(-sdF, 0.0) * 2.0;
					t = t * uG.z + uG.w;
					if (uTr.w > 0.5) t = 1.0 - abs(fract(t * 0.5) * 2.0 - 1.0);
					else if (t < 0.0 || t > 1.0) t = fract(t);
					fill = mix(uC1, uC2, t);
				}
				fill = vec4(fill.rgb * fill.a, fill.a);
			}
			float cov = Cov(dpF, soft) * uS.w * fade;
			if (isOpen) cov *= dash;
			col = fill * cov;
		}
		if (uS.x > 0.5 && uS.y > 0.0) {
			float hwp = uS.y * 0.5;
			float off = uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? -hwp : hwp);
			float cov = clamp((hwp - abs(sdS * unit - off)) / soft + 0.5, 0.0, 1.0) * dash * fade;
			float a = uSc.a * cov;
			col = vec4(uSc.rgb * a, a) + col * (1.0 - a);
		}
	}
	vec3 rgb = col.rgb + uBg.rgb * uBg.a * (1.0 - col.a);
	float a = col.a + uBg.a * (1.0 - col.a);
	fragColor = TDOutputSwizzle(vec4(rgb, a));
}
'''

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = max(1, len(unis))
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pvv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pvv.mode = ParMode.CONSTANT
			pvv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

U = "op('util').module."
P = 'parent().par.'

code('util', UTIL, 0, 300)

geo = make(scriptTOP, 'geo', 0, 0)
gs = code('geo_script', GEO, 0, 150)
gs.dock = geo
for o in list(geo.docked):
	if o is not gs:
		o.destroy()
setpar(geo, 'callbacks', 'geo_script')

fe = make(constantTOP, 'fill_empty', 0, -250)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', -175, -125)
inp.par.label = 'Fill Image'
connect(inp, 0, fe)          # sin cable desde fuera, la entrada es el vacío transparente
fsw = make(switchTOP, 'fill_src', 175, -125)
connect(fsw, 0, fe)
connect(fsw, 1, inp)
setexpr(fsw, 'index', "int(parent().par.Fill.eval() == 'input')")

sg = make(glslTOP, 'shape_glsl', 350, 0)
connect(sg, 0, geo)
connect(sg, 1, fsw)
sh = code('shape_shader', SHADER, 350, 150, 'glsl')
sh.dock = sg
for o in list(sg.docked):
	if o is not sh:
		o.destroy()
setpar(sg, 'pixeldat', 'shape_shader')
setpar(sg, 'outputresolution', 'custom')
setexpr(sg, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(sg, 'resolutionh', U + 'canvas(parent())[1]')
setpar(sg, 'format', 'rgba8fixed')
setpar(sg, 'inputfiltertype', 'linear')
idx = lambda par, names_: '{}.index({}{}.eval())'.format(names_, P, par)
glsl_uniforms(sg, [
	('uT', (P + 'Size', 'math.radians(' + P + 'Rotate)', P + 'Posx', P + 'Posy')),
	('uR', (U + 'canvas(parent())[1]', P + 'Softness',
			U + 'canvas(parent())[0] / max(' + U + 'canvas(parent())[1], 1)',
			idx('Fill', ['none', 'flat', 'gradient', 'input']))),
	('uG', (idx('Gradtype', ['linear', 'radial', 'angular', 'edge']), 'math.radians(' + P + 'Gradangle)',
			P + 'Gradrepeat', P + 'Gradoffset')),
	('uC1', (P + 'Color1r', P + 'Color1g', P + 'Color1b', P + 'Color1a')),
	('uC2', (P + 'Color2r', P + 'Color2g', P + 'Color2b', P + 'Color2a')),
	('uS', ('int(' + P + 'Stroke)', P + 'Strokewidth', idx('Strokealign', ['center', 'inside', 'outside']),
			P + 'Fillopacity')),
	('uSc', (P + 'Strokecolorr', P + 'Strokecolorg', P + 'Strokecolorb', P + 'Strokecolora')),
	('uD', ('int(' + P + 'Dash)', P + 'Dashcount', P + 'Dashlength', P + 'Dashoffset')),
	('uTr', (P + 'Trimstart', P + 'Trimend', P + 'Trimoffset', 'int(' + P + 'Gradmirror)')),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgcolora')),
])

no = make(nullTOP, 'null_out', 525, 0)
connect(no, 0, sg)
o = make(outTOP, 'out1', 700, 0)
connect(o, 0, no)
o.par.label = 'Shape'

comp.par.opviewer = './out1'
comp.viewer = True
geo.cook(force=True)
print('build1: hecho')

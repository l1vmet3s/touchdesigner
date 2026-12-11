# building3D — build2: fachadas y paleta (fase 2). Ejecutar DENTRO del COMP después de build1. Idempotente.
#
#   Facade (página nueva): ventanas por SDF en el shader (7 tipos por Chance, bahía, tamaño, línea), planta baja
#            comercial, balcones de verdad (continuos, sueltos, al tresbolillo; losa + barandilla Solid / Bars /
#            Glass), lamas verticales y bandas de forjado. Cada volumen sortea su fachada con su propio azar.
#   Palette (página nueva): 8 colores por tipo de pieza (muros A / B / C, podio, vidrio, balcones, cubiertas,
#            detalles), Load Palette (Pop, Pastel, Concrete, Brick, Blueprint, Neon), Shuffle Colors, Palette Shade.
#   Style: + Palette y Glass Tone.
#   geo_data: 3.ª fila de vértices (u, ventana, bahía, color); balcones y bandas como plantillas repetidas con numpy.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	p = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def pmenu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(pg, name, label, vals):
	for p, v in zip(pg.appendRGB(name, label=label), vals):
		p.default = p.val = v

# ---------------------------------------------------------------------------
# 1. Parámetros: Facade y Palette (páginas nuevas, rehechas con los valores guardados); Style ampliado
# ---------------------------------------------------------------------------
NEW = ('Facade', 'Palette')
saved = snapshot(NEW)
for pg in list(comp.customPages):
	if pg.name in NEW:
		pg.destroy()

WINDOWS = ['punched', 'ribbon', 'tall', 'square', 'round', 'arch', 'curtain']
pf = comp.appendCustomPage('Facade')
num(pf, 'Baywidth', 'Bay Width (m)', 3.6, 1.5, 8, (True, False))
num(pf, 'Winwidth', 'Window Width', 0.6, 0.1, 1, (True, True))
num(pf, 'Winheight', 'Window Height', 0.55, 0.1, 0.95, (True, True))
num(pf, 'Windowline', 'Window Line (px)', 1.0, 0, 4, (True, False))
for w, lb, dv in zip(WINDOWS, ('Punched', 'Ribbon', 'Tall Slit', 'Square', 'Round', 'Arch', 'Curtain Wall'),
					 (1.0, 0.5, 0.4, 0.3, 0.1, 0.15, 0.4)):
	num(pf, 'W' + w, lb + ' Chance', dv, 0, 1, (True, True))
num(pf, 'Storefront', 'Shopfront Chance', 0.6, 0, 1, (True, True))
num(pf, 'Balconies', 'Balconies Chance', 0.6, 0, 1, (True, True))
pmenu(pf, 'Balconystyle', 'Balcony Style', ['mixed', 'continuous', 'individual', 'staggered'],
	  ['Mixed', 'Continuous', 'Individual', 'Staggered'], 'mixed')
num(pf, 'Balconydepth', 'Balcony Depth (m)', 1.4, 0.4, 3, (True, False))
pmenu(pf, 'Railing', 'Railing', ['solid', 'bars', 'glass'], ['Solid', 'Bars', 'Glass'], 'bars')
num(pf, 'Fins', 'Fins Chance', 0.3, 0, 1, (True, True))
num(pf, 'Findepth', 'Fin Depth (m)', 0.8, 0.2, 3, (True, False))
num(pf, 'Bands', 'Floor Bands Chance', 0.4, 0, 1, (True, True))
num(pf, 'Banddepth', 'Band Depth (m)', 0.3, 0.05, 1.5, (True, False))

PALETTES = {
	'pop': [(0.62, 0.88, 0.66), (0.70, 0.36, 0.86), (0.22, 0.47, 0.98), (0.66, 0.60, 0.95),
			(0.70, 0.88, 0.97), (0.97, 0.97, 0.95), (0.80, 0.92, 0.15), (1.00, 0.47, 0.20)],
	'pastel': [(0.75, 0.90, 0.82), (0.98, 0.80, 0.70), (0.70, 0.82, 0.95), (0.85, 0.78, 0.95),
			   (0.82, 0.90, 0.95), (0.98, 0.97, 0.94), (0.98, 0.93, 0.65), (0.97, 0.60, 0.55)],
	'concrete': [(0.78, 0.77, 0.74), (0.62, 0.61, 0.59), (0.70, 0.69, 0.67), (0.55, 0.54, 0.52),
				 (0.32, 0.40, 0.46), (0.88, 0.87, 0.84), (0.50, 0.50, 0.48), (0.25, 0.25, 0.25)],
	'brick': [(0.72, 0.36, 0.25), (0.55, 0.30, 0.24), (0.90, 0.84, 0.72), (0.62, 0.42, 0.32),
			  (0.35, 0.45, 0.50), (0.95, 0.92, 0.86), (0.40, 0.42, 0.38), (0.30, 0.45, 0.35)],
	'blueprint': [(0.12, 0.30, 0.70), (0.10, 0.25, 0.60), (0.15, 0.35, 0.78), (0.09, 0.22, 0.55),
				  (0.60, 0.80, 1.00), (0.90, 0.95, 1.00), (0.20, 0.40, 0.85), (0.95, 0.95, 1.00)],
	'neon': [(0.10, 0.10, 0.14), (0.16, 0.12, 0.22), (0.08, 0.12, 0.20), (0.14, 0.14, 0.18),
			 (1.00, 0.85, 0.35), (0.25, 0.25, 0.30), (0.20, 0.20, 0.26), (1.00, 0.30, 0.70)],
}
pp = comp.appendCustomPage('Palette')
pmenu(pp, 'Loadpalette', 'Load Palette', ['pick'] + list(PALETTES),
	  ['Load…', 'Pop', 'Pastel', 'Concrete', 'Brick', 'Blueprint', 'Neon'], 'pick')
toggle(pp, 'Shufflecolors', 'Shuffle Colors', False)
num(pp, 'Paletteshade', 'Palette Shade', 0.3, 0, 1, (True, True))
for i, lb in enumerate(('Walls A', 'Walls B (Cores)', 'Walls C (Towers)', 'Podium', 'Glass', 'Balconies', 'Roofs', 'Details')):
	rgb(pp, 'Color%d' % (i + 1), lb, PALETTES['pop'][i])
restore(saved)

ps = page('Style')
st = comp.par.Style
cur = st.eval()
st.menuNames, st.menuLabels = ['line', 'shaded', 'palette'], ['Line', 'Shaded', 'Palette']
st.default = 'palette'
st.val = cur if cur in st.menuNames else 'palette'
if getattr(comp.par, 'Glasstone', None) is None:
	g = num(ps, 'Glasstone', 'Glass Tone (Shaded)', 0.55, 0, 1, (True, True))
ps.sort('Style', 'Fillcolor', 'Basecolor', 'Glasstone', 'Shade', 'Lightaz', 'Lightel', 'Linecolor', 'Linewidth')
comp.par.Glasstone.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Shade.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Paletteshade.enableExpr = "me.par.Style.eval() == 'palette'"
comp.par.Findepth.enableExpr = 'me.par.Fins > 0'
comp.par.Banddepth.enableExpr = 'me.par.Bands > 0'
for n in ('Balconystyle', 'Balconydepth', 'Railing'):
	comp.par[n].enableExpr = 'me.par.Balconies > 0'

PE = '''# palette_exec: Load Palette escribe los 8 colores (siguen editables) y vuelve a "Load…" (se puede lanzar desde un pad)
PALETTES = %r


def onValueChange(par, prev):
	if par.name == 'Loadpalette' and par.eval() in PALETTES:
		c = par.owner
		for i, col in enumerate(PALETTES[par.eval()]):
			for ch, v in zip('rgb', col):
				setattr(c.par, 'Color%%d%%s' %% (i + 1, ch), v)
		run("op(args[0]).par.Loadpalette = 'pick'", c.path, delayFrames=1)
	return


def onPulse(par):
	return


def onExpressionChange(par, val, prev):
	return


def onExportChange(par, val, prev):
	return


def onEnableChange(par, val, prev):
	return


def onModeChange(par, val, prev):
	return
''' % PALETTES
pe = make(parameterexecuteDAT, 'palette_exec', -775, 750)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Loadpalette')
setpar(pe, 'valuechange', True)
setpar(pe, 'active', True)

# ---------------------------------------------------------------------------
# 2. Geometría v2
# ---------------------------------------------------------------------------
GEO = '''# geo_script: el edificio entero en numpy → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de las páginas Building / Facade (los lee con .eval() durante el cook).
#
# Filas:  [0, Rv) vértices del relleno: xyz + elemento (0 muro con ventanas, 1 cubierta, 2 losa de balcón,
#                 3 barandilla, 4 lama, 5 banda de forjado, 6 muro liso)
#         [Rv, 2Rv) normales: xyz + nº de volumen
#         [2Rv, 3Rv) fachada: u (m a lo largo del muro), código de ventana (+16 = planta baja comercial),
#                 ancho de bahía (m), color (1–8)
#         [3Rv + 0·Re, +Re) aristas, extremo A: xyz + tipo (0 = viva, 1 = solo silueta, 2 = línea de planta)
#         [3Rv + 1·Re, +Re) extremo B: xyz + nº de volumen
#         [3Rv + 2·Re, +Re) normal de la cara 1 · [3Rv + 3·Re, +Re) normal de la cara 2
# Triángulos sin índices (3 vértices seguidos). Las aristas de superficies curvas solo se dibujan en la silueta.
# Las ventanas no son geometría: el pixel shader las dibuja por SDF en metros desde (u, y) y la bahía.
import math
import random
import numpy as np

W = 1024
SHAPES = ['box', 'chamfer', 'rounded', 'round', 'oval', 'l', 'curved']
PRESETS = ['random', 'slab', 'tower', 'podium', 'twin', 'stepped', 'ziggurat', 'curved', 'cluster']
ROLE = {'main': 0, 'core': 1, 'podium': 2, 'crown': 3, 'bridge': 4, 'tower': 5, 'annex': 6}
WINDOWS = ['punched', 'ribbon', 'tall', 'square', 'round', 'arch', 'curtain']    # código = índice + 1 (0 = sin ventanas)
SLOT = {'main': 1, 'crown': 1, 'core': 2, 'annex': 2, 'tower': 3, 'bridge': 3, 'podium': 4}
E_WALL, E_ROOF, E_SLAB, E_RAIL, E_FIN, E_BAND, E_PLAIN = range(7)
UP, DN = (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return

def rows(n):
	return max(1, -(-n // W))


# ---------------------------------------------------------------------------
# Plantas (huellas): lista de puntos (x, z) con área positiva y si cada vértice es liso (curva) o vivo
# ---------------------------------------------------------------------------
def _area(pts):
	a = 0.0
	n = len(pts)
	for i in range(n):
		x0, z0 = pts[i]
		x1, z1 = pts[(i + 1) % n]
		a += x0 * z1 - x1 * z0
	return a * 0.5


def _arc(cx, cz, rx, rz, a0, a1, n):
	return [(cx + rx * math.cos(a), cz + rz * math.sin(a)) for a in np.linspace(a0, a1, n)]


def footprint(shape, w, d, sp):
	hw, hd = w * 0.5, d * 0.5
	if shape == 'chamfer':
		c = min(hw, hd) * sp['cf']
		pts = [(-hw + c, -hd), (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd), (-hw + c, hd), (-hw, hd - c), (-hw, -hd + c)]
		sm = [False] * 8
	elif shape == 'rounded':
		r = min(hw, hd) * sp['rr']
		pts = []
		for (sx, sz, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
			pts += _arc(sx * (hw - r), sz * (hd - r), r, r, math.radians(a0), math.radians(a0 + 90), 7)
		sm = [True] * len(pts)
	elif shape in ('round', 'oval'):
		rx, rz = (min(hw, hd), min(hw, hd)) if shape == 'round' else (hw, hd)
		n = 48
		pts = [(rx * math.cos(a), rz * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]
		sm = [True] * n
	elif shape == 'l':
		cw, cd = w * sp['la'], d * sp['lb']
		pts = [(-hw, -hd), (hw, -hd), (hw, hd - cd), (hw - cw, hd - cd), (hw - cw, hd), (-hw, hd)]
		sm = [False] * 6
	elif shape == 'curved':
		s = math.radians(sp['span'])
		ro = w / (2.0 * math.sin(s * 0.5))
		ri = max(ro - d, ro * 0.3)
		a0, a1 = -math.pi / 2 - s / 2, -math.pi / 2 + s / 2
		n = 24
		outer = _arc(0, 0, ro, ro, a0, a1, n)
		inner = _arc(0, 0, ri, ri, a1, a0, n)
		pts = outer + inner
		sm = [0 < k < n - 1 for k in range(n)] * 2
		xs = [p[0] for p in pts]
		zs = [p[1] for p in pts]
		ox, oz = (min(xs) + max(xs)) * 0.5, (min(zs) + max(zs)) * 0.5
		pts = [(x - ox, z - oz) for x, z in pts]
	else:
		pts = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
		sm = [False] * 4
	if _area(pts) < 0:
		pts = pts[::-1]
		sm = sm[::-1]
	return pts, sm


def triangulate(pts):
	"""Ear clipping para polígonos simples con área positiva (plantas en L, curvas…)."""
	idx = list(range(len(pts)))
	tris = []

	def cross(o, a, b):
		return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

	guard = 0
	while len(idx) > 3 and guard < 10000:
		guard += 1
		n = len(idx)
		cut = False
		for k in range(n):
			i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
			a, b, c = pts[i0], pts[i1], pts[i2]
			if cross(a, b, c) <= 1e-9:
				continue
			inside = False
			for j in idx:
				if j in (i0, i1, i2):
					continue
				p = pts[j]
				if cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0:
					inside = True
					break
			if inside:
				continue
			tris.append((i0, i1, i2))
			idx.pop(k)
			cut = True
			break
		if not cut:
			break                                              # degenerado: abanico con lo que queda
	for k in range(1, len(idx) - 1):
		tris.append((idx[0], idx[k], idx[k + 1]))
	return tris


# ---------------------------------------------------------------------------
# Malla
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Malla y primitivas
# ---------------------------------------------------------------------------
class Mesh:
	def __init__(self):
		self.vp, self.vn, self.va = [], [], []
		self.ea, self.eb, self.n1, self.n2 = [], [], [], []
		self.reps = []                                         # (plantilla, alturas): lo que se repite planta a planta

	def repeat(self, tmpl, ys):
		"""Copia una plantilla hecha a y = 0 en cada altura de ys (con numpy al empaquetar)."""
		if ys and tmpl.vp:
			self.reps.append((tmpl, list(ys)))

	def arrays(self):
		out = []
		for name in ('vp', 'vn', 'va', 'ea', 'eb', 'n1', 'n2'):
			parts = [np.asarray(getattr(self, name), dtype=np.float32).reshape(-1, 4)]
			for t, ys in self.reps:
				a = np.asarray(getattr(t, name), dtype=np.float32).reshape(-1, 4)
				r = np.tile(a, (len(ys), 1))
				if name in ('vp', 'ea', 'eb'):
					r[:, 1] += np.repeat(np.asarray(ys, dtype=np.float32), len(a))
				parts.append(r)
			out.append(np.concatenate(parts, axis=0))
		return out

	def tri(self, ps, ns, elem, part, attrs):
		for p, n, a in zip(ps, ns, attrs):
			self.vp.append((p[0], p[1], p[2], elem))
			self.vn.append((n[0], n[1], n[2], part))
			self.va.append(a)

	def quad(self, a, b, c, d, na, nb, nc, nd, elem, part, aa, ab, ac, ad):
		self.tri((a, b, c), (na, nb, nc), elem, part, (aa, ab, ac))
		self.tri((a, c, d), (na, nc, nd), elem, part, (aa, ac, ad))

	def edge(self, a, b, kind, part, na, nb, elem=0):
		self.ea.append((a[0], a[1], a[2], kind))
		self.eb.append((b[0], b[1], b[2], part))
		self.n1.append((na[0], na[1], na[2], elem))
		self.n2.append((nb[0], nb[1], nb[2], 0.0))


def _nrm(x, z):
	l = math.hypot(x, z) or 1.0
	return (x / l, 0.0, z / l)


def seg_normals(pts, closed):
	n = len(pts)
	m = n if closed else n - 1
	out = []
	for i in range(m):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		out.append(_nrm(zb - za, -(xb - xa)))                 # hacia fuera (polígono con área positiva)
	return out


def vert_normal(i, seg, sm, segn, closed, n):
	"""Normal del vértice i para la cara del segmento seg: media si el vértice es liso (curva)."""
	if sm[i] and (closed or 0 < i < n - 1):
		a, b = segn[(i - 1) % len(segn)], segn[i % len(segn)]
		return _nrm(a[0] + b[0], a[2] + b[2])
	return segn[seg]


def offset(pts, closed, d, segn):
	"""Desplaza la línea d metros hacia fuera (inglete limitado)."""
	if d == 0:
		return list(pts)
	n = len(pts)
	out = []
	for i in range(n):
		if closed or 0 < i < n - 1:
			a, b = segn[(i - 1) % len(segn)], segn[i % len(segn)]
			m = _nrm(a[0] + b[0], a[2] + b[2])
			c = max(0.35, m[0] * a[0] + m[2] * a[2])
			out.append((pts[i][0] + m[0] * d / c, pts[i][1] + m[2] * d / c))
		else:
			s = segn[0] if i == 0 else segn[-1]
			out.append((pts[i][0] + s[0] * d, pts[i][1] + s[2] * d))
	return out


def arclen(pts, closed):
	u = [0.0]
	n = len(pts)
	m = n if closed else n - 1
	for i in range(m):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		u.append(u[-1] + math.hypot(xb - xa, zb - za))
	return u                                                   # len = segmentos + 1


def runs(sm):
	"""Tramos de muro entre vértices vivos: [(índices, cerrado)]. Sin vértices vivos, un tramo cerrado."""
	n = len(sm)
	hard = [i for i in range(n) if not sm[i]]
	if not hard:
		return [(list(range(n)), True)]
	out = []
	for k, h in enumerate(hard):
		nxt = hard[(k + 1) % len(hard)]
		idx = [h]
		j = h
		while True:
			j = (j + 1) % n
			idx.append(j)
			if j == nxt:
				break
		out.append((idx, False))
	return out


def sub_polyline(pts, u, s0, s1):
	"""Trozo de una polilínea (con su longitud acumulada u) entre s0 y s1 metros."""
	def at(s):
		for k in range(len(u) - 1):
			if s <= u[k + 1] or k == len(u) - 2:
				t = (s - u[k]) / max(1e-6, u[k + 1] - u[k])
				a, b = pts[k], pts[k + 1]
				return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), k
		return pts[-1], len(u) - 2
	p0, k0 = at(s0)
	p1, k1 = at(s1)
	return [p0] + [pts[k] for k in range(k0 + 1, k1 + 1)] + [p1]


def prism(mesh, pts, sm, y0, y1, part, slot, elem=E_PLAIN, cap=E_ROOF, wcode=0, bay_t=0.0, floors=None,
		  under=False, bottom=False, bbox=None):
	"""Volumen extruido de una planta cerrada. Con wcode, los muros llevan (u, bahía) por tramo para las ventanas.
	floors = (lista de y) para las líneas de planta."""
	n = len(pts)
	segn = seg_normals(pts, True)
	uv = [None] * n                                            # (u inicio, u fin, bahía) por segmento
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx]
		u = arclen(poly, closed)
		L = u[-1]
		bay = L / max(1, round(L / bay_t)) if bay_t > 0 else 1.0
		nseg = len(idx) if closed else len(idx) - 1
		for k in range(nseg):
			uv[idx[k]] = (u[k], u[k + 1], bay)
	for i in range(n):
		j = (i + 1) % n
		(xa, za), (xb, zb) = pts[i], pts[j]
		na = vert_normal(i, i, sm, segn, True, n)
		nb = vert_normal(j, i, sm, segn, True, n)
		u0, u1, bay = uv[i]
		A0, B0, B1, A1 = (xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)
		a0, a1 = (u0, wcode, bay, slot), (u1, wcode, bay, slot)
		mesh.quad(A0, B0, B1, A1, na, nb, nb, na, elem, part, a0, a1, a1, a0)
		mesh.edge(A0, A1, 1 if sm[i] else 0, part, segn[i - 1], segn[i], elem)
		mesh.edge(A1, B1, 0, part, segn[i], UP, elem)
		mesh.edge(A0, B0, 0, part, segn[i], DN, elem)
		for y in floors or ():
			mesh.edge((xa, y, za), (xb, y, zb), 2, part, segn[i], segn[i], elem)
	ca = (0.0, 0, 1.0, slot)
	for (a, b, c) in triangulate(pts):
		mesh.tri([(pts[k][0], y1, pts[k][1]) for k in (a, b, c)], (UP, UP, UP), cap, part, (ca, ca, ca))
		if under or bottom:
			mesh.tri([(pts[k][0], y0, pts[k][1]) for k in (a, c, b)], (DN, DN, DN), cap, part, (ca, ca, ca))
	if bbox is not None:
		for x, z in pts:
			bbox[0] = min(bbox[0], x); bbox[3] = max(bbox[3], x)
			bbox[2] = min(bbox[2], z); bbox[5] = max(bbox[5], z)
		bbox[1] = min(bbox[1], y0); bbox[4] = max(bbox[4], y1)


def band(mesh, P, closed, sm, o1, o2, y0, y1, part, slot, elem):
	"""Franja pegada a una línea de fachada, de o1 a o2 metros hacia fuera (losa de balcón, barandilla, banda)."""
	n = len(P)
	segn = seg_normals(P, closed)
	A = offset(P, closed, o1, segn)
	B = offset(P, closed, o2, segn)
	ub = arclen(B, closed)
	m = len(segn)
	inv = lambda v: (-v[0], -v[1], -v[2])
	for i in range(m):
		j = (i + 1) % n
		ni, nj = vert_normal(i, i, sm, segn, closed, n), vert_normal(j, i, sm, segn, closed, n)
		ai, aj = (ub[i], 0, 1.0, slot), (ub[i + 1], 0, 1.0, slot)
		Bi0, Bj0, Bj1, Bi1 = (B[i][0], y0, B[i][1]), (B[j][0], y0, B[j][1]), (B[j][0], y1, B[j][1]), (B[i][0], y1, B[i][1])
		Ai0, Aj0, Aj1, Ai1 = (A[i][0], y0, A[i][1]), (A[j][0], y0, A[j][1]), (A[j][0], y1, A[j][1]), (A[i][0], y1, A[i][1])
		mesh.quad(Bi0, Bj0, Bj1, Bi1, ni, nj, nj, ni, elem, part, ai, aj, aj, ai)
		mesh.quad(Ai1, Bi1, Bj1, Aj1, UP, UP, UP, UP, elem, part, ai, ai, aj, aj)
		mesh.quad(Ai0, Aj0, Bj0, Bi0, DN, DN, DN, DN, elem, part, ai, aj, aj, ai)
		mesh.edge(Bi1, Bj1, 0, part, segn[i], UP, elem)
		rail = elem == E_RAIL                                  # barandilla: solo el borde de arriba por fuera (la losa ya dibuja el resto)
		if not rail:
			mesh.edge(Bi0, Bj0, 0, part, segn[i], DN, elem)
			mesh.edge(Ai1, Aj1, 0, part, inv(segn[i]) if o1 > 0 else segn[i], UP, elem)
		if o1 > 0:
			mesh.quad(Ai0, Aj0, Aj1, Ai1, inv(ni), inv(nj), inv(nj), inv(ni), elem, part, ai, aj, aj, ai)
			if not rail:
				mesh.edge(Ai0, Aj0, 0, part, inv(segn[i]), DN, elem)
		else:
			mesh.edge(Ai0, Aj0, 0, part, segn[i], DN, elem)
	for i in range(n):
		inner = closed or 0 < i < n - 1
		s0, s1 = segn[(i - 1) % m], segn[min(i, m - 1)]
		kind = 1 if (inner and sm[i]) else 0
		mesh.edge((B[i][0], y0, B[i][1]), (B[i][0], y1, B[i][1]), kind, part, s0, s1, elem)
		if o1 > 0 and elem != E_RAIL:
			mesh.edge((A[i][0], y0, A[i][1]), (A[i][0], y1, A[i][1]), kind, part, inv(s0), inv(s1), elem)
	if not closed:                                              # tapas de los extremos
		for i, sgn in ((0, -1.0), (n - 1, 1.0)):
			s = segn[0] if i == 0 else segn[-1]
			t = (-s[2] * sgn, 0.0, s[0] * sgn)                  # normal de la tapa: ± tangente
			a = (ub[i], 0, 1.0, slot)
			c0, c1 = (A[i][0], y0, A[i][1]), (B[i][0], y0, B[i][1])
			c2, c3 = (B[i][0], y1, B[i][1]), (A[i][0], y1, A[i][1])
			mesh.quad(c0, c1, c2, c3, t, t, t, t, elem, part, a, a, a, a)
			mesh.edge(c3, c2, 0, part, t, UP, elem)
			mesh.edge(c0, c1, 0, part, t, DN, elem)
			if o1 > 0:
				mesh.edge(c0, c3, 0, part, t, s, elem)


def box_at(mesh, p, t, nrm, along, out0, out1, y0, y1, part, slot, elem):
	"""Caja pequeña orientada: centro p en la fachada, tangente t, normal nrm; 'along' de ancho, de out0 a out1 fuera."""
	h = along * 0.5
	pts = [(p[0] - t[0] * h + nrm[0] * out0, p[1] - t[2] * h + nrm[2] * out0),
		   (p[0] + t[0] * h + nrm[0] * out0, p[1] + t[2] * h + nrm[2] * out0),
		   (p[0] + t[0] * h + nrm[0] * out1, p[1] + t[2] * h + nrm[2] * out1),
		   (p[0] - t[0] * h + nrm[0] * out1, p[1] - t[2] * h + nrm[2] * out1)]
	if _area(pts) < 0:
		pts = pts[::-1]
	prism(mesh, pts, [False] * 4, y0, y1, part, slot, elem=elem, cap=elem)


def point_on(poly, u, s):
	"""Punto, tangente y normal (hacia fuera) a s metros de una polilínea."""
	for k in range(len(u) - 1):
		if s <= u[k + 1] or k == len(u) - 2:
			t = (s - u[k]) / max(1e-6, u[k + 1] - u[k])
			a, b = poly[k], poly[k + 1]
			tx, tz = b[0] - a[0], b[1] - a[1]
			l = math.hypot(tx, tz) or 1.0
			return (a[0] + tx * t, a[1] + tz * t), (tx / l, 0.0, tz / l), (tz / l, 0.0, -tx / l)
	return poly[-1], (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)

def compose(p):
	rng = random.Random(p['seed'] * 7919 + 17)
	F, Wd, Dp = p['floors'], p['w'], p['d']
	cx, sb = p['complexity'], p['setbacks']
	ch = p['chances']
	ms = []

	def sp():
		return {'cf': rng.uniform(0.18, 0.4), 'rr': rng.uniform(0.25, 0.7), 'la': rng.uniform(0.35, 0.6),
				'lb': rng.uniform(0.35, 0.6), 'span': rng.uniform(45, 110)}

	def pick(allowed=None):
		opts = [(s, ch[s]) for s in SHAPES if (allowed is None or s in allowed) and ch[s] > 0]
		tot = sum(w for _, w in opts)
		if tot <= 0:
			return 'box'
		r = rng.random() * tot
		for s, w in opts:
			r -= w
			if r <= 0:
				return s
		return opts[-1][0]

	def M(shape, x, z, w, d, f0, f1, role='main', rot=0.0, under=False):
		if f1 <= f0 or w <= 0.5 or d <= 0.5:
			return None
		m = {'shape': shape, 'x': x, 'z': z, 'w': w, 'd': d, 'f0': f0, 'f1': f1, 'role': role, 'rot': rot, 'under': under, 'sp': sp()}
		ms.append(m)
		return m

	def tower(x, z, w, d, f0, f1, shape=None, crowns=True):
		"""Torre con remates que se retranquean (según Setbacks)."""
		shape = shape or pick()
		nc = 0
		if crowns and rng.random() < sb:
			nc = 1 + int(rng.random() * sb * 2.99)
		cf = [max(1, int(round((f1 - f0) * rng.uniform(0.06, 0.14)))) for _ in range(nc)]
		top = f1 - sum(cf)
		if top - f0 < 2:
			cf, top = [], f1
		M(shape, x, z, w, d, f0, top, 'main' if f0 == 0 else 'tower')
		f, k = top, rng.uniform(0.72, 0.86)
		for c in cf:
			w, d = w * k, d * k
			M(shape if shape != 'l' else 'box', x, z, w, d, f, f + c, 'crown')
			f += c

	def core(x, z, w, d, f1):
		M(pick(['box', 'round', 'rounded', 'chamfer']), x, z, w, d, 0, f1, 'core')

	preset = p['preset']
	if preset == 'random':
		preset = rng.choice(PRESETS[1:])

	if preset == 'slab':
		s = pick(['box', 'chamfer', 'rounded', 'l', 'curved'])
		top = F
		if rng.random() < sb:
			k = max(1, int(F * rng.uniform(0.08, 0.2)))
			top = F - k
			M('box' if s in ('l', 'curved') else s, 0, -Dp * 0.12, Wd * rng.uniform(0.6, 0.9), Dp * 0.72, top, F, 'crown')
		M(s, 0, 0, Wd, Dp, 0, top)
		if s != 'curved' and rng.random() < 0.55 + 0.45 * cx:
			cw = max(4.0, Wd * 0.12)
			side = rng.choice((-1, 1))
			core(side * (Wd * 0.5 + cw * 0.3), 0, cw, Dp * 0.75, F + rng.randint(1, 2))
			if cx > 0.6 and rng.random() < 0.5:
				core(-side * (Wd * 0.5 + cw * 0.3), 0, cw, Dp * 0.75, F + 1)
		if cx > 0.3:
			M('box', rng.uniform(-0.25, 0.25) * Wd, -Dp * 0.1, Wd * 0.18, Dp * 0.45, F, F + 1, 'annex')
		if cx > 0.5:
			M('box', rng.uniform(-0.3, 0.3) * Wd, Dp * 0.5 + 2.5, Wd * 0.16, 5.0, 0, 1, 'annex')

	elif preset == 'tower':
		tw = max(Dp, Wd * 0.45)
		s = pick()
		td = tw if s in ('round', 'chamfer') or rng.random() < 0.5 else Dp
		tower(0, 0, tw, td, 0, F, s)
		if cx > 0.35 and rng.random() < 0.7:
			cw = max(3.5, tw * 0.22)
			core(tw * 0.5 + cw * 0.25, 0, cw, cw * 1.4, F + rng.randint(1, 3))
		if cx > 0.6:
			M('box', 0, td * 0.5 + 2.5, tw * 0.5, 5.0, 0, 1, 'annex')

	elif preset == 'podium':
		pf = rng.randint(2, 4)
		M(pick(['box', 'chamfer', 'rounded', 'l']), 0, 0, Wd, Dp * 2.0, 0, pf, 'podium')
		tw, td = Wd * rng.uniform(0.3, 0.45), Dp * rng.uniform(0.8, 1.1)
		ox = rng.uniform(-0.25, 0.25) * Wd
		tower(ox, -Dp * 0.3, tw, td, pf, F)
		if cx > 0.5:
			tower(-ox * 1.6 or Wd * 0.3, Dp * 0.35, tw * 0.6, td * 0.6, pf, max(pf + 3, int(F * rng.uniform(0.35, 0.6))), crowns=False)

	elif preset == 'twin':
		tw = Wd * rng.uniform(0.28, 0.36)
		gap = Wd - 2 * tw
		s = pick(['box', 'chamfer', 'rounded', 'round', 'oval'])
		f2 = max(4, int(F * rng.uniform(0.7, 1.0)))
		base = 0
		if cx > 0.4:
			base = rng.randint(1, 3)
			M('box', 0, 0, Wd * 1.08, Dp * 1.5, 0, base, 'podium')
		tower(-(gap + tw) * 0.5, 0, tw, Dp, base, F, s)
		tower((gap + tw) * 0.5, 0, tw, Dp, base, f2, s)
		b = int(min(F, f2) * rng.uniform(0.45, 0.75))
		M('box', 0, 0, gap + tw * 0.6, Dp * 0.38, b, b + rng.randint(1, 2), 'bridge', under=True)

	elif preset == 'stepped':
		n = 2 + int(sb * 2.99) + (1 if cx > 0.6 else 0)
		s = pick(['box', 'chamfer', 'rounded', 'l'])
		w, d, f = Wd, Dp * 1.4, 0
		cuts = sorted(rng.sample(range(2, F), min(n - 1, F - 2)))
		edges = [0] + cuts + [F]
		for k in range(len(edges) - 1):
			M(s, (Wd - w) * 0.5, -(Dp * 1.4 - d) * 0.5, w, d, edges[k], edges[k + 1], 'main' if k == 0 else 'crown')
			w *= rng.uniform(0.6, 0.8)
			d *= rng.uniform(0.75, 0.95)

	elif preset == 'ziggurat':
		n = 3 + int(sb * 3.99)
		s = pick(['box', 'chamfer', 'rounded', 'round', 'oval'])
		f, w, d = 0, Wd, Wd if s == 'round' else max(Dp, Wd * 0.6)
		per = max(1, F // n)
		for k in range(n):
			f1 = F if k == n - 1 else f + per
			M(s, 0, 0, w, d, f, f1, 'main' if k == 0 else 'crown')
			f = f1
			w, d = w * 0.8, d * 0.8
			if f >= F:
				break

	elif preset == 'curved':
		M('curved', 0, 0, Wd * 1.2, Dp, 0, F)
		if rng.random() < 0.5 + 0.5 * cx:
			r = max(5.0, Dp * 0.55)
			core(0, Dp * 0.9, r, r, F + rng.randint(1, 3))
		if cx > 0.5:
			M('box', 0, -Dp * 0.6, Wd * 0.5, 6.0, 0, 2, 'podium')

	else:   # cluster: lámina + torre suelta + núcleo + podio + pabellón (como la referencia)
		s = pick(['box', 'chamfer', 'rounded'])
		M(s, 0, 0, Wd, Dp, 0, F)
		cw = max(4.0, Wd * 0.1)
		core(Wd * 0.5 + cw * 0.35, -Dp * 0.1, cw, Dp * 0.8, F + 1)
		tw = max(6.0, Dp * 0.75)
		tower(-Wd * 0.5 - tw * 0.55 - 1.5, Dp * 0.15, tw, tw * rng.uniform(1.0, 1.4), 0, F + rng.randint(2, 5), pick(['box', 'rounded', 'chamfer', 'round']))
		pf = rng.randint(1, 3)
		M('box', Wd * 0.08, Dp * 0.5 + 4.0, Wd * 0.95, 8.0, 0, pf, 'podium')
		if cx > 0.3:
			M('box', -Wd * 0.5 - tw * 0.55 - 1.5, Dp * 0.15 + tw * 0.9 + 2.5, tw * 0.7, 5.0, 0, 2, 'annex')
		if cx > 0.6:
			M('box', rng.uniform(-0.3, 0.2) * Wd, -Dp * 0.15, Wd * 0.25, Dp * 0.5, F, F + 1, 'annex')

	# separar un poco los volúmenes para que no compartan caras (z-fighting)
	for k, m in enumerate(ms):
		e = 0.03 * (k % 7)
		m['w'] += e
		m['d'] += e
	return ms, preset


# ---------------------------------------------------------------------------
# Fachada de cada volumen: ventanas, balcones, lamas y bandas (azar propio por volumen: no mueve la composición)
# ---------------------------------------------------------------------------
def wpick(r, ch, allowed=None):
	opts = [(k + 1, ch[w]) for k, w in enumerate(WINDOWS) if (allowed is None or w in allowed) and ch[w] > 0]
	tot = sum(w for _, w in opts)
	if tot <= 0:
		return 1
	x = r.random() * tot
	for c, w in opts:
		x -= w
		if x <= 0:
			return c
	return opts[-1][0]


def facades(ms, p):
	fac, last = [], None
	f = p['facade']
	for k, m in enumerate(ms):
		r = random.Random(p['seed'] * 104729 + k * 31 + 5)
		role = m['role']
		if role == 'crown' and last is not None:
			d = dict(last)
			d['balc'] = d['balc'] if r.random() < 0.6 else None
			fac.append(d)
			continue
		if role == 'core':
			wc = wpick(r, f['wch'], ['tall', 'square', 'round']) if r.random() < 0.6 else 0
		elif role in ('annex', 'bridge'):
			wc = wpick(r, f['wch'], ['ribbon', 'curtain', 'punched'])
		elif role == 'podium':
			wc = wpick(r, f['wch'], ['ribbon', 'curtain', 'punched', 'arch'])
		else:
			wc = wpick(r, f['wch'])
		store = role in ('main', 'tower', 'podium') and m['f0'] == 0 and r.random() < f['store']
		balc = None
		if role in ('main', 'tower') and m['f1'] - m['f0'] >= 3 and r.random() < f['balc']:
			st = f['balc_style']
			balc = r.choice(['continuous', 'individual', 'staggered']) if st == 'mixed' else st
		fins = balc is None and role in ('main', 'tower', 'core') and r.random() < f['fins']
		bands = role != 'annex' and r.random() < f['bands']
		slot = SLOT.get(role, 1)
		if f['shuffle']:
			slot = r.choice((1, 2, 3, 4))
		d = {'wcode': wc + (16 if store else 0), 'bay': f['bay'] * r.uniform(0.85, 1.2), 'balc': balc,
			 'fins': fins, 'bands': bands, 'slot': slot, 'face_frac': r.uniform(0.45, 0.8)}
		fac.append(d)
		if role in ('main', 'tower'):
			last = d
	return fac


def dress(mesh, m, fc, part, p, bbox):
	"""Volumen + su fachada."""
	f = p['facade']
	fh = p['fh']
	pts, sm = footprint(m['shape'], m['w'], m['d'], m['sp'])
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	pts = [(m['x'] + x * cr - z * sr, m['z'] + x * sr + z * cr) for x, z in pts]
	f0, f1 = int(m['f0']), int(m['f1'])
	y0, y1 = f0 * fh, f1 * fh
	floors = [k * fh for k in range(f0 + 1, f1)] if p['floor_lines'] and not fc['bands'] else None
	prism(mesh, pts, sm, y0, y1, part, fc['slot'], elem=E_WALL if fc['wcode'] else E_PLAIN, wcode=fc['wcode'],
		  bay_t=fc['bay'], floors=floors, under=m.get('under'), bbox=bbox)
	slot = fc['slot']
	top_mesh = mesh
	if fc['bands']:
		t = Mesh()
		band(t, pts, True, sm, 0.0, f['band_depth'], -0.16, 0.16, part, slot, E_BAND)
		mesh.repeat(t, [k * fh for k in range(f0 + 1, f1 + 1)])
	# tramos de fachada (entre esquinas vivas); los balcones y lamas van en los más largos
	rs = []
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx] + ([pts[idx[0]]] if closed else [])
		smr = [sm[i] for i in idx] + ([sm[idx[0]]] if closed else [])
		if closed:
			smr[0] = smr[-1] = True
		else:
			smr[0] = smr[-1] = False
		rs.append((poly, smr, closed, arclen(poly, False)))
	longest = max(r_[3][-1] for r_ in rs)
	faces = [r_ for r_ in rs if r_[3][-1] >= max(5.0, longest * fc['face_frac'])]
	bay = fc['bay']
	if fc['balc']:
		dep = f['balc_depth']
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			tm = {0: Mesh(), 1: Mesh()}                        # una planta de balcones (par / impar), a y = 0
			for par_, mesh_ in tm.items():
				mesh, y = mesh_, 0.0
				if fc['balc'] == 'continuous' or closed:
					if closed:
						band(mesh, poly[:-1], True, smr[:-1], 0.0, dep, y, y + 0.2, part, slot, E_SLAB)
						band(mesh, poly[:-1], True, smr[:-1], dep - 0.06, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
						continue
					s0, s1 = min(0.4, L * 0.05), L - min(0.4, L * 0.05)
					spans = [(s0, s1)]
				else:
					spans = []
					for b in range(nb):
						if fc['balc'] == 'staggered' and (b + par_) % 2:
							continue
						spans.append((b * bw + bw * 0.12, (b + 1) * bw - bw * 0.12))
				for s0, s1 in spans:
					sub = sub_polyline(poly, u, s0, s1)
					ss = [True] * len(sub)
					ss[0] = ss[-1] = False
					band(mesh, sub, False, ss, 0.0, dep, y, y + 0.2, part, slot, E_SLAB)
					band(mesh, sub, False, ss, dep - 0.06, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
					for s in (s0, s1):                          # barandillas laterales
						pp, t, nn = point_on(poly, u, s)
						sg = 1.0 if s == s0 else -1.0
						q = (pp[0] + t[0] * 0.03 * sg, pp[1] + t[2] * 0.03 * sg)
						box_at(mesh, q, t, nn, 0.06, 0.0, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
			mesh = top_mesh
			ks = list(range(f0 + 1, f1))
			mesh.repeat(tm[0], [k * fh for k in ks if k % 2 == 0])
			mesh.repeat(tm[1], [k * fh for k in ks if k % 2 == 1])
	if fc['fins']:
		fd = f['fin_depth']
		fy0 = y0 + (fh if f0 == 0 else 0.0)
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			for b in range(0 if closed else 1, nb):
				pp, t, nn = point_on(poly, u, b * bw)
				box_at(mesh, pp, t, nn, 0.22, 0.0, fd, fy0, y1, part, slot, E_FIN)

def build(p):
	ms, preset = compose(p)
	fc = facades(ms, p)
	mesh = Mesh()
	bbox = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]
	for k, m in enumerate(ms):
		dress(mesh, m, fc[k], k, p, bbox)
	if not ms:
		bbox = [-1, 0, -1, 1, 1, 1]
	pad = p['facade']['balc_depth'] if any(c['balc'] for c in fc) else 0.0
	pad = max(pad, p['facade']['fin_depth'] if any(c['fins'] for c in fc) else 0.0)
	bbox = [bbox[0] - pad, bbox[1], bbox[2] - pad, bbox[3] + pad, bbox[4], bbox[5] + pad]
	return mesh, bbox, preset, len(ms)


def params(comp):
	c = comp.par
	return {'preset': c.Preset.eval(), 'seed': int(c.Seed.eval()), 'floors': int(c.Floors.eval()),
			'fh': float(c.Floorheight.eval()), 'w': float(c.Width.eval()), 'd': float(c.Depth.eval()),
			'complexity': float(c.Complexity.eval()), 'setbacks': float(c.Setbacks.eval()),
			'floor_lines': bool(c.Floorlines.eval()),
			'chances': {'box': c.Chbox.eval(), 'chamfer': c.Chchamfer.eval(), 'rounded': c.Chrounded.eval(),
						'round': c.Chround.eval(), 'oval': c.Choval.eval(), 'l': c.Chl.eval(), 'curved': c.Chcurved.eval()},
			'facade': {'wch': {w: getattr(c, 'W' + w).eval() for w in WINDOWS}, 'bay': float(c.Baywidth.eval()),
					   'store': float(c.Storefront.eval()), 'balc': float(c.Balconies.eval()),
					   'balc_style': c.Balconystyle.eval(), 'balc_depth': float(c.Balconydepth.eval()),
					   'fins': float(c.Fins.eval()), 'fin_depth': float(c.Findepth.eval()),
					   'bands': float(c.Bands.eval()), 'band_depth': float(c.Banddepth.eval()),
					   'shuffle': bool(c.Shufflecolors.eval())}}


def pack(mesh):
	vp, vn, va, ea, eb, n1, n2 = mesh.arrays()
	nv, ne = len(vp), len(ea)
	rv, re = rows(nv), rows(ne)
	img = np.zeros((3 * rv + 4 * re, W, 4), dtype=np.float32)

	def put(row0, arr, nrows):
		flat = np.zeros((nrows * W, 4), dtype=np.float32)
		if len(arr):
			flat[:len(arr)] = arr
		img[row0:row0 + nrows] = flat.reshape(nrows, W, 4)
	put(0, vp, rv)
	put(rv, vn, rv)
	put(2 * rv, va, rv)
	for k, arr in enumerate((ea, eb, n1, n2)):
		put(3 * rv + k * re, arr, re)
	return img, nv // 3, ne, rv, re


def onCook(scriptOp):
	comp = scriptOp.parent()
	mesh, bbox, preset, nm = build(params(comp))
	img, nt, ne, rv, re = pack(mesh)
	scriptOp.copyNumpyArray(img)
	t = comp.op('geo_info')
	new = [['tris', str(nt)], ['edges', str(ne)], ['rv', str(rv)], ['re', str(re)], ['volumes', str(nm)], ['preset', preset]]
	new += [[k, '%.4f' % v] for k, v in zip(('minx', 'miny', 'minz', 'maxx', 'maxy', 'maxz'), bbox)]
	if [[c.val for c in r] for r in t.rows()] != new:
		t.clear()
		t.appendRows(new)
	return
'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Shaders
# ---------------------------------------------------------------------------
FILL_V = '''// fill_mat (vertex): una instancia = un lote de 256 triángulos; el molde da (esquina, nº en el lote)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de vértices (Rv), y = nº de triángulos, z = triángulos por lote
out vec3 vNrm;          // normal en el mundo
out vec3 vPos;          // posición en el mundo
out float vU;           // metros a lo largo del muro
flat out vec4 vF;       // elemento, código de ventana, bahía (m), color
void main()
{
	vec3 t = TDPos();
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.z + 0.5) + int(t.y + 0.5);
	if (i >= int(uGeo.y + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vNrm = vPos = vec3(0.0);
		vU = 0.0;
		vF = vec4(0.0);
		return;
	}
	int Rv = int(uGeo.x + 0.5);
	int vi = 3 * i + k;
	ivec2 c = ivec2(vi % 1024, vi / 1024);
	vec4 P = texelFetch(sGeo, c, 0);
	vec4 N = texelFetch(sGeo, c + ivec2(0, Rv), 0);
	vec4 A = texelFetch(sGeo, c + ivec2(0, 2 * Rv), 0);
	vNrm = N.xyz;
	vPos = P.xyz;
	vU = A.x;
	vF = vec4(P.w, A.y, A.z, A.w);
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(P.xyz, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): color por estilo y pieza, ventanas por SDF en metros (u a lo largo del muro, y), barandillas.
// Line = relleno plano; Shaded = un color con tono por orientación; Palette = 8 colores por pieza + tono suave.
// LOD: con la bahía o la planta por debajo de ~3–6 px, las ventanas se funden con el tono medio de la fachada.
uniform vec4 uStyle;    // x = estilo (0 Line, 1 Shaded, 2 Palette), y = Shade, z = Palette Shade, w = Glass Tone
uniform vec4 uFill;
uniform vec4 uBase;
uniform vec4 uLight;    // xyz = dirección de la luz (fija en el mundo)
uniform vec4 uLine;     // color de línea (rgba)
uniform vec4 uWin;      // x = alto de planta, y = Window Width, z = Window Height, w = línea de ventana (px)
uniform vec4 uWin2;     // x = barandilla (0 Solid, 1 Bars, 2 Glass)
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uC3;
uniform vec4 uC4;
uniform vec4 uC5;
uniform vec4 uC6;
uniform vec4 uC7;
uniform vec4 uC8;
in vec3 vNrm;
in vec3 vPos;
in float vU;
flat in vec4 vF;
layout(location = 0) out vec4 oFragColor;

vec3 Swatch(int s)
{
	if (s == 2) return uC2.rgb;
	if (s == 3) return uC3.rgb;
	if (s == 4) return uC4.rgb;
	return uC1.rgb;
}

float SdBox(vec2 p, vec2 b)
{
	vec2 d = abs(p) - b;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

// ventana t en la celda (q = centro de la ventana a 0,52 de la planta): distancia en m (< 0 dentro),
// fracción de vidrio de la celda (LOD) y distancia a los montantes
float Win(int t, vec2 q, float bay, float fh, out float area, out float mull)
{
	float ww = bay * uWin.y, wh = fh * uWin.z;
	mull = 1e3;
	if (t == 1)
	{
		area = ww * wh / (bay * fh);
		return SdBox(q, vec2(ww, wh) * 0.5);
	}
	if (t == 2)
	{
		area = wh / fh;
		mull = abs(abs(q.x) - bay * 0.5);
		return abs(q.y) - wh * 0.5;
	}
	if (t == 3)
	{
		float w = ww * 0.45, h = fh * 0.8;
		area = w * h / (bay * fh);
		return SdBox(q + vec2(0.0, 0.02 * fh), vec2(w, h) * 0.5);
	}
	if (t == 4)
	{
		float s = min(ww, wh);
		area = s * s / (bay * fh);
		return SdBox(q, vec2(s) * 0.5);
	}
	if (t == 5)
	{
		float r = min(ww, wh) * 0.5;
		area = 3.1416 * r * r / (bay * fh);
		return length(q) - r;
	}
	if (t == 6)
	{
		float r = min(ww * 0.5, wh * 0.4), hb = wh - r;
		float d1 = SdBox(q - vec2(0.0, -wh * 0.5 + hb * 0.5), vec2(r, hb * 0.5));
		float d2 = length(q - vec2(0.0, -wh * 0.5 + hb)) - r;
		area = (2.0 * r * hb + 1.5708 * r * r) / (bay * fh);
		return min(d1, d2);
	}
	area = 1.0;                                                 // muro cortina: todo vidrio, montantes y travesaños
	mull = min(abs(abs(q.x) - bay * 0.5), min(abs(q.y + 0.52 * fh), abs(q.y - 0.28 * fh)));
	return -1e3;
}

void main()
{
	TDCheckDiscard();
	vec3 n = normalize(vNrm);
	int elem = int(vF.x + 0.5), wc = int(vF.y + 0.5), slot = int(vF.w + 0.5);
	float bay = max(vF.z, 0.1), fh = max(uWin.x, 0.5);
	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)
	int st = int(uStyle.x + 0.5);
	vec3 wallC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb : Swatch(slot));
	vec3 glassC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb * uStyle.w : uC5.rgb);
	vec3 col = wallC;
	if (st == 2)
	{
		if (elem == 1) col = uC7.rgb;
		else if (elem == 2 || elem == 3) col = uC6.rgb;
		else if (elem == 4 || elem == 5) col = uC8.rgb;
	}
	float lw = uWin.w;
	float line = 0.0;
	if (elem == 0 && wc > 0)
	{
		float fl = floor(vPos.y / fh + 1e-4);
		float ly = vPos.y - fl * fh;
		float cx = (fract(vU / bay) - 0.5) * bay;
		int t = wc - 16 * (wc / 16);
		if (wc >= 16 && fl < 0.5)
			t = 7;                                              // planta baja comercial
		if (t > 0)
		{
			float area, mull;
			float d = Win(t, vec2(cx, ly - 0.52 * fh), bay, fh, area, mull);
			float lod = smoothstep(3.0, 6.0, min(bay, fh) * 0.5 / mpp);
			float g = clamp(0.5 - d / mpp, 0.0, 1.0);
			col = mix(col, glassC, mix(clamp(area, 0.0, 1.0), g, lod));
			float ol = clamp(lw * 0.5 + 0.5 - abs(d) / mpp, 0.0, 1.0);
			float ml = clamp(lw * 0.5 + 0.5 - mull / mpp, 0.0, 1.0) * g;
			line = max(ol, ml) * lod * step(0.01, lw);
		}
	}
	if (elem == 3 && abs(n.y) < 0.5)
	{
		int rs = int(uWin2.x + 0.5);
		if (rs == 2)
			col = glassC;
		else if (rs == 1)
		{
			float s = 0.14;
			float dd = abs(fract(vU / s) - 0.5) * s;
			float bar = clamp(0.5 - (dd - 0.012) / mpp, 0.0, 1.0);
			line = max(line, mix(0.12, bar, smoothstep(2.0, 4.0, s / mpp)) * step(0.01, lw));
		}
	}
	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);
	float amt = st == 1 ? uStyle.y : (st == 2 ? uStyle.z : 0.0);
	col *= mix(1.0, l, amt);
	float a = st == 0 ? uFill.a : 1.0;
	vec4 c = vec4(col * a, a);
	float la = line * uLine.a;
	c = vec4(uLine.rgb * la, la) + c * (1.0 - la);
	oFragColor = TDOutputSwizzle(c);
}
'''
fm = comp.op('fill_mat')
comp.op('fill_mat_vertex').text = FILL_V
comp.op('fill_mat_pixel').text = FILL_P
ev = comp.op('edges_mat_vertex')
ev.text = ev.text.replace('ivec2(i % 1024, 2 * Rv + i / 1024)', 'ivec2(i % 1024, 3 * Rv + i / 1024)')
if '3 * Rv + i / 1024' not in ev.text:
	print('build2: AVISO, edges_mat_vertex no tiene el desplazamiento de las aristas')

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

U = "op('util').module."
P = 'parent().par.'
items = [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "tris")', '256')),
		 ('uStyle', ("['line', 'shaded', 'palette'].index(%sStyle.eval())" % P, P + 'Shade', P + 'Paletteshade', P + 'Glasstone')),
		 ('uFill', tuple(P + 'Fillcolor' + c for c in 'rgba')),
		 ('uBase', tuple(P + 'Basecolor' + c for c in 'rgb')),
		 ('uLight', tuple(U + 'light(parent(), %d)' % i for i in range(3))),
		 ('uLine', tuple(P + 'Linecolor' + c for c in 'rgba')),
		 ('uWin', (P + 'Floorheight', P + 'Winwidth', P + 'Winheight', P + 'Windowline')),
		 ('uWin2', ("['solid', 'bars', 'glass'].index(%sRailing.eval())" % P,))]
items += [('uC%d' % i, tuple(P + 'Color%d%s' % (i, c) for c in 'rgb')) for i in range(1, 9)]
uniforms(fm, items)

gt = comp.op('geo_data')
gt.cook(force=True)
gi = comp.op('geo_info')
print('build2: OK  tris=%s edges=%s preset=%s' % (gi['tris', 1], gi['edges', 1], gi['preset', 1]))

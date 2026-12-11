# building3D — build1: motor (fase 1). Categoría 3D: un solo edificio procedural, salida premultiplicada.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   geo_data (Script TOP): gramática de volúmenes en numpy (presets, plantas con forma, retranqueos, núcleos,
#            podios, puentes) → malla + aristas en una textura; solo cocina al cambiar la página Building
#   fill_geo:  molde de 256 triángulos instanciado por lotes; fill_mat lee los vértices de geo_data
#   edges_geo: una tira por arista; edges_mat ensancha en px, oculta las aristas lisas que no son silueta
#   cam1: Isometric / Axonometric / Elevation / Perspective con encuadre automático al edificio
#   render1 (fondo transparente) → null_out → out1  (premultiplicado)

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

def setmenu(o, name, want):
	"""Menú nativo: el primer token que contenga alguno de los textos de want (avisa si no)."""
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	for w in want:
		for t in p.menuNames:
			if w == t or (w.startswith('~') and w[1:] in t):
				p.val = t
				return
	print('build1: AVISO, {}.{} sin {} en {}'.format(o.path, name, want, list(p.menuNames)))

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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Building', 'Camera', 'Style', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	p = (page.appendInt if kind == 'Int' else page.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgba(page, name, label, vals, alpha=True):
	ps = (page.appendRGBA if alpha else page.appendRGB)(name, label=label)
	for p, v in zip(ps, vals):
		p.default = p.val = v
	return ps

PRESETS = ['random', 'slab', 'tower', 'podium', 'twin', 'stepped', 'ziggurat', 'curved', 'cluster']
pb = comp.appendCustomPage('Building')
pmenu(pb, 'Preset', 'Preset', PRESETS, ['Random', 'Slab', 'Tower', 'Podium + Tower', 'Twin Towers', 'Stepped', 'Ziggurat', 'Curved', 'Cluster'], 'cluster')
num(pb, 'Seed', 'Seed', 1, 0, 999, (True, False), 'Int')
num(pb, 'Floors', 'Floors', 24, 2, 80, (True, False), 'Int')
num(pb, 'Floorheight', 'Floor Height (m)', 3.2, 2.5, 5.0, (True, True))
num(pb, 'Width', 'Width (m)', 36, 8, 90, (True, False))
num(pb, 'Depth', 'Depth (m)', 16, 6, 60, (True, False))
num(pb, 'Complexity', 'Complexity', 0.7, 0, 1, (True, True))
num(pb, 'Setbacks', 'Setbacks', 0.5, 0, 1, (True, True))
toggle(pb, 'Floorlines', 'Floor Lines', True)
for nm, lb, dv in (('Chbox', 'Box Chance', 1.0), ('Chchamfer', 'Chamfer Chance', 0.5), ('Chrounded', 'Rounded Chance', 0.5),
				   ('Chround', 'Round Chance', 0.3), ('Choval', 'Oval Chance', 0.2), ('Chl', 'L Chance', 0.4), ('Chcurved', 'Curved Chance', 0.3)):
	num(pb, nm, lb, dv, 0, 1, (True, True))

VIEWS = ['iso', 'axo', 'elevation', 'persp']
pc = comp.appendCustomPage('Camera')
pmenu(pc, 'View', 'View', VIEWS, ['Isometric', 'Axonometric', 'Elevation', 'Perspective'], 'iso')
num(pc, 'Azimuth', 'Azimuth', 45, -180, 180, (False, False))
num(pc, 'Elevation', 'Elevation', 30, 0, 85, (True, True))
num(pc, 'Fov', 'FOV (Perspective)', 35, 10, 100, (True, True))
num(pc, 'Zoom', 'Zoom', 1.0, 0.2, 5, (True, False))
num(pc, 'Panx', 'Pan X', 0, -1, 1, (False, False))
num(pc, 'Pany', 'Pan Y', 0, -1, 1, (False, False))
comp.par.Elevation.enableExpr = "me.par.View.eval() in ('axo', 'persp')"
comp.par.Fov.enableExpr = "me.par.View.eval() == 'persp'"

ps = comp.appendCustomPage('Style')
pmenu(ps, 'Style', 'Style', ['line', 'shaded'], ['Line', 'Shaded'], 'shaded')
rgba(ps, 'Fillcolor', 'Fill Color (Line)', (0.97, 0.96, 0.93, 1.0))
rgba(ps, 'Basecolor', 'Base Color (Shaded)', (0.92, 0.9, 0.86), alpha=False)
num(ps, 'Shade', 'Shade Amount', 0.85, 0, 1, (True, True))
num(ps, 'Lightaz', 'Light Azimuth', 20, -180, 180, (False, False))
num(ps, 'Lightel', 'Light Elevation', 50, 0, 90, (True, True))
rgba(ps, 'Linecolor', 'Line Color', (0.06, 0.06, 0.06, 1.0))
num(ps, 'Linewidth', 'Line Width (px)', 1.5, 0, 6, (True, False))
comp.par.Fillcolorr.enableExpr = "me.par.Style.eval() == 'line'"
comp.par.Basecolorr.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Shade.enableExpr = "me.par.Style.eval() == 'shaded'"

po = comp.appendCustomPage('Output')
pmenu(po, 'Outres', 'Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for p, v in zip(po.appendInt('Outsize', label='Custom Size', size=2), (1280, 720)):
	p.default = p.val = v
	p.clampMin = True
	p.min = p.normMin = 16
	p.normMax = 3840
comp.par.Outsize1.enableExpr = "me.par.Outres.eval() == 'custom'"
num(po, 'Antialias', 'Antialias', 4, 1, 8, (True, True), 'Int')
restore(saved)

# ---------------------------------------------------------------------------
# 2. util: valores para uniforms, cámara y encuadre (Python solo en expresiones; recocinan al cambiar algo)
# ---------------------------------------------------------------------------
UTIL = '''# util: cámara con encuadre automático, resoluciones y datos de la malla para los uniforms.
import math


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def out_size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def info(comp, key, default=0.0):
	t = comp.op('geo_info')
	try:
		return float(t[key, 1].val)
	except Exception:
		return default


def view_angles(comp):
	p = comp.par
	v = p.View.eval()
	az = p.Azimuth.eval()
	if v == 'iso':
		return az, math.degrees(math.atan(1 / math.sqrt(2))), True
	if v == 'elevation':
		return az, 0.0, True
	return az, p.Elevation.eval(), v != 'persp'


def basis(az, el):
	a, e = math.radians(az), math.radians(el)
	d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
	r = (math.cos(a), 0.0, -math.sin(a))
	u = (d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0])
	return d, r, u


def dot(a, b):
	return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cam(comp):
	"""(posición, objetivo, orthowidth, near, far, orto) encuadrando la caja del edificio."""
	p = comp.par
	az, el, ortho = view_angles(comp)
	d, r, u = basis(az, el)
	lo = [info(comp, k, -1.0) for k in ('minx', 'miny', 'minz')]
	hi = [info(comp, k, 1.0) for k in ('maxx', 'maxy', 'maxz')]
	c = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
	R = max(1.0, 0.5 * math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3))))
	corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
	q = [(dot([k[i] - c[i] for i in range(3)], r), dot([k[i] - c[i] for i in range(3)], u),
		  dot([k[i] - c[i] for i in range(3)], d)) for k in corners]
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = max(0.05, p.Zoom.eval())
	margin = 1.12
	xm = (min(k[0] for k in q) + max(k[0] for k in q)) * 0.5
	ym = (min(k[1] for k in q) + max(k[1] for k in q)) * 0.5
	if ortho:
		hx = max(abs(k[0] - xm) for k in q)
		hy = max(abs(k[1] - ym) for k in q)
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		tx = xm + p.Panx.eval() * ow * 0.5
		ty = ym + p.Pany.eval() * oh * 0.5
		t = [c[i] + r[i] * tx + u[i] * ty for i in range(3)]
		dist = 4.0 * R
		pos = [t[i] + d[i] * dist for i in range(3)]
		return pos, t, ow, max(0.1, dist - 2.5 * R), dist + 2.5 * R, True
	th = math.tan(math.radians(p.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(max(k[2] + abs(k[0] - xm) / th * margin, k[2] + abs(k[1] - ym) / tv * margin) for k in q) / zoom
	t = [c[i] + r[i] * (xm + p.Panx.eval() * dist * th) + u[i] * (ym + p.Pany.eval() * dist * tv) for i in range(3)]
	pos = [t[i] + d[i] * dist for i in range(3)]
	return pos, t, 2.0 * dist * th, max(0.1, dist - 2.5 * R), dist + 2.5 * R, False


def cam_pos(comp, i):
	return cam(comp)[0][i]


def cam_target(comp, i):
	return cam(comp)[1][i]


def cam_val(comp, k):
	return cam(comp)[k]


def px_world(comp):
	"""Tamaño de un píxel en el mundo: absoluto en orto, por unidad de distancia en perspectiva."""
	w, h = out_size(comp)
	_, _, ow, _, _, ortho = cam(comp)
	if ortho:
		return ow / max(1, w)
	return 2.0 * math.tan(math.radians(comp.par.Fov.eval()) * 0.5) / max(1, w)


def light(comp, i):
	az = math.radians(comp.par.Lightaz.eval())
	el = math.radians(comp.par.Lightel.eval())
	return (math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az))[i]
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Geometría en numpy → textura (solo al cambiar la página Building)
# ---------------------------------------------------------------------------
GEO = '''# geo_script: el edificio entero en numpy → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de la página Building (los lee con .eval() durante el cook).
#
# Filas:  [0, Rv) vértices del relleno: xyz + material (rol del volumen)
#         [Rv, 2Rv) normales: xyz + nº de volumen
#         [2Rv + 0·Re, +Re) aristas, extremo A: xyz + tipo (0 = arista viva, 1 = solo silueta, 2 = línea de planta)
#         [2Rv + 1·Re, +Re) extremo B: xyz + nº de volumen
#         [2Rv + 2·Re, +Re) normal de la cara 1 · [2Rv + 3·Re, +Re) normal de la cara 2
# Triángulos sin índices (3 vértices seguidos). Las aristas de superficies curvas solo se dibujan en la silueta:
# el vertex compara hacia dónde miran sus dos caras.
import math
import random
import numpy as np

W = 1024
SHAPES = ['box', 'chamfer', 'rounded', 'round', 'oval', 'l', 'curved']
PRESETS = ['random', 'slab', 'tower', 'podium', 'twin', 'stepped', 'ziggurat', 'curved', 'cluster']
ROLE = {'main': 0, 'core': 1, 'podium': 2, 'crown': 3, 'bridge': 4, 'tower': 5, 'annex': 6}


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
class Mesh:
	def __init__(self):
		self.vp, self.vn = [], []      # por vértice: (x, y, z, mat), (nx, ny, nz, part)
		self.ea, self.eb, self.n1, self.n2 = [], [], [], []

	def tri(self, ps, ns, mat, part):
		for p, n in zip(ps, ns):
			self.vp.append((p[0], p[1], p[2], mat))
			self.vn.append((n[0], n[1], n[2], part))

	def edge(self, a, b, kind, part, na, nb, mat):
		self.ea.append((a[0], a[1], a[2], kind))
		self.eb.append((b[0], b[1], b[2], part))
		self.n1.append((na[0], na[1], na[2], mat))
		self.n2.append((nb[0], nb[1], nb[2], 0.0))


def _nrm(x, z):
	l = math.hypot(x, z) or 1.0
	return (x / l, 0.0, z / l)


def extrude(mesh, m, part, fh, floor_lines, bbox):
	pts, sm = footprint(m['shape'], m['w'], m['d'], m['sp'])
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	pts = [(m['x'] + x * cr - z * sr, m['z'] + x * sr + z * cr) for x, z in pts]
	y0, y1 = m['f0'] * fh, m['f1'] * fh
	mat = ROLE[m['role']]
	n = len(pts)
	segn = []
	for i in range(n):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		segn.append(_nrm(zb - za, -(xb - xa)))             # hacia fuera con área positiva
	vn = []
	for i in range(n):
		if sm[i]:
			a, b = segn[i - 1], segn[i]
			vn.append(_nrm(a[0] + b[0], a[2] + b[2]))
		else:
			vn.append(None)
	up, dn = (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)
	for i in range(n):
		j = (i + 1) % n
		(xa, za), (xb, zb) = pts[i], pts[j]
		na = vn[i] if vn[i] is not None else segn[i]
		nb = vn[j] if vn[j] is not None else segn[i]
		A0, B0, B1, A1 = (xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)
		mesh.tri((A0, B0, B1), (na, nb, nb), mat, part)
		mesh.tri((A0, B1, A1), (na, nb, na), mat, part)
		# arista vertical en el vértice i: viva o solo silueta
		mesh.edge(A0, A1, 1 if sm[i] else 0, part, segn[i - 1], segn[i], mat)
		mesh.edge(A1, B1, 0, part, segn[i], up, mat)       # borde de arriba
		mesh.edge(A0, B0, 0, part, segn[i], dn, mat)       # borde de abajo
		if floor_lines:
			for k in range(int(m['f0']) + 1, int(m['f1'])):
				y = k * fh
				mesh.edge((xa, y, za), (xb, y, zb), 2, part, segn[i], segn[i], mat)
	for (a, b, c) in triangulate(pts):
		P = [(pts[k][0], y1, pts[k][1]) for k in (a, b, c)]
		mesh.tri(P, (up, up, up), mat, part)
		if m.get('under'):
			Q = [(pts[k][0], y0, pts[k][1]) for k in (a, c, b)]
			mesh.tri(Q, (dn, dn, dn), mat, part)
	for x, z in pts:
		bbox[0] = min(bbox[0], x); bbox[3] = max(bbox[3], x)
		bbox[2] = min(bbox[2], z); bbox[5] = max(bbox[5], z)
	bbox[1] = min(bbox[1], y0); bbox[4] = max(bbox[4], y1)


# ---------------------------------------------------------------------------
# Composición: presets que combinan volúmenes (todo en plantas enteras y metros)
# ---------------------------------------------------------------------------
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


def build(p):
	ms, preset = compose(p)
	mesh = Mesh()
	bbox = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]
	for k, m in enumerate(ms):
		extrude(mesh, m, k, p['fh'], p['floor_lines'], bbox)
	if not ms:
		bbox = [-1, 0, -1, 1, 1, 1]
	return mesh, bbox, preset, len(ms)


def params(comp):
	c = comp.par
	return {'preset': c.Preset.eval(), 'seed': int(c.Seed.eval()), 'floors': int(c.Floors.eval()),
			'fh': float(c.Floorheight.eval()), 'w': float(c.Width.eval()), 'd': float(c.Depth.eval()),
			'complexity': float(c.Complexity.eval()), 'setbacks': float(c.Setbacks.eval()),
			'floor_lines': bool(c.Floorlines.eval()),
			'chances': {'box': c.Chbox.eval(), 'chamfer': c.Chchamfer.eval(), 'rounded': c.Chrounded.eval(),
						'round': c.Chround.eval(), 'oval': c.Choval.eval(), 'l': c.Chl.eval(), 'curved': c.Chcurved.eval()}}


def pack(mesh):
	nv, ne = len(mesh.vp), len(mesh.ea)
	rv, re = rows(nv), rows(ne)
	img = np.zeros((2 * rv + 4 * re, W, 4), dtype=np.float32)

	def put(row0, arr, nrows):
		flat = np.zeros((nrows * W, 4), dtype=np.float32)
		if len(arr):
			flat[:len(arr)] = np.asarray(arr, dtype=np.float32)
		img[row0:row0 + nrows] = flat.reshape(nrows, W, 4)
	put(0, mesh.vp, rv)
	put(rv, mesh.vn, rv)
	for k, arr in enumerate((mesh.ea, mesh.eb, mesh.n1, mesh.n2)):
		put(2 * rv + k * re, arr, re)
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
gi = make(tableDAT, 'geo_info', -600, 300)
gd = make(textDAT, 'geo_script', -775, 300)
gd.par.language = 'python'
gd.text = GEO
gt = make(scriptTOP, 'geo_data', -425, 300)
setpar(gt, 'callbacks', 'geo_script')
for d in list(gt.docked):
	if d is not gd:
		d.destroy()
setpar(gt, 'format', 'rgba32float')
gt.cook(force=True)

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
FILL_V = '''// fill_mat (vertex): una instancia = un lote de 256 triángulos; el molde da (esquina, nº en el lote)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de vértices (Rv), y = nº de triángulos, z = triángulos por lote
out vec3 vNrm;          // normal en el mundo
flat out float vMat;
void main()
{
	vec3 t = TDPos();
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.z + 0.5) + int(t.y + 0.5);
	if (i >= int(uGeo.y + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vNrm = vec3(0.0);
		vMat = 0.0;
		return;
	}
	int vi = 3 * i + k;
	ivec2 c = ivec2(vi % 1024, vi / 1024);
	vec4 P = texelFetch(sGeo, c, 0);
	vec4 N = texelFetch(sGeo, c + ivec2(0, int(uGeo.x + 0.5)), 0);
	vNrm = N.xyz;
	vMat = P.w;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(P.xyz, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): Line = relleno plano (tapa lo de detrás); Shaded = tono por orientación (luz fija en el mundo)
uniform vec4 uStyle;    // x = estilo (0 Line, 1 Shaded), y = Shade Amount
uniform vec4 uFill;
uniform vec4 uBase;
uniform vec4 uLight;    // xyz = dirección de la luz
in vec3 vNrm;
flat in float vMat;
layout(location = 0) out vec4 oFragColor;
void main()
{
	TDCheckDiscard();
	vec4 c;
	if (uStyle.x < 0.5)
		c = vec4(uFill.rgb * uFill.a, uFill.a);
	else
	{
		vec3 n = normalize(vNrm);
		float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);
		c = vec4(uBase.rgb * mix(1.0, l, uStyle.y), 1.0);
	}
	oFragColor = TDOutputSwizzle(c);
}
'''
EDGE_V = '''// edges_mat (vertex): una instancia = una arista; tira ensanchada en px de pantalla.
// Tipo 0 = viva (siempre), 1 = de superficie curva (solo si es silueta: sus dos caras miran a lados distintos),
// 2 = línea de planta (Floor Lines)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = Rv, y = Re, z = nº de aristas, w = Floor Lines
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (px), z = orto, w = px en el mundo
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int i = TDInstanceID();
	int Rv = int(uGeo.x + 0.5), Re = int(uGeo.y + 0.5);
	ivec2 ci = ivec2(i % 1024, 2 * Rv + i / 1024);
	vec4 A = texelFetch(sGeo, ci, 0);
	vec4 B = texelFetch(sGeo, ci + ivec2(0, Re), 0);
	vec3 N1 = texelFetch(sGeo, ci + ivec2(0, 2 * Re), 0).xyz;
	vec3 N2 = texelFetch(sGeo, ci + ivec2(0, 3 * Re), 0).xyz;
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(A.xyz, 1.0);
	vec4 vb = C * vec4(B.xyz, 1.0);
	int kind = int(A.w + 0.5);
	bool ortho = uEdge.z > 0.5;
	bool hide = i >= int(uGeo.z + 0.5) || uEdge.x <= 0.0 || (kind == 2 && uGeo.w < 0.5);
	if (kind == 1)
	{
		vec3 toCam = ortho ? vec3(0.0, 0.0, 1.0) : -0.5 * (va.xyz + vb.xyz);
		float f1 = dot(mat3(C) * N1, toCam), f2 = dot(mat3(C) * N2, toCam);
		if (f1 * f2 > 0.0)
			hide = true;
	}
	if (hide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	// sesgo hacia la cámara en el espacio de la cámara, en px a la distancia de cada extremo
	float pa = ortho ? uEdge.w : uEdge.w * max(-va.z, 0.01);
	float pb = ortho ? uEdge.w : uEdge.w * max(-vb.z, 0.01);
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * pa * uEdge.y;
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * pb * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uEdge.x * 0.5 + 1.0;
	vec4 c0 = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * side * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	gl_Position = c0;
	vData = vec2(side * hw, hw);
}
'''
EDGE_P = '''// edges_mat (pixel): borde suave de 1 px; premultiplicado
uniform vec4 uLineCol;
in vec2 vData;
layout(location = 0) out vec4 oFragColor;
void main()
{
	TDCheckDiscard();
	float a = clamp(vData.y - abs(vData.x), 0.0, 1.0) * uLineCol.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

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

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

TRI_BATCH = 256
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')

fm = material('fill_mat', FILL_V, FILL_P, -425, 600)
samplers(fm, [('sGeo', 'geo_data')])
uniforms(fm, [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "tris")', str(TRI_BATCH))),
			  ('uStyle', ("['line', 'shaded'].index(%sStyle.eval())" % P, P + 'Shade')),
			  ('uFill', tuple(P + 'Fillcolor' + c for c in 'rgba')),
			  ('uBase', tuple(P + 'Basecolor' + c for c in 'rgb')),
			  ('uLight', tuple(U + 'light(parent(), %d)' % i for i in range(3)))])
setpar(fm, 'cullface', 'neither')

em = material('edges_mat', EDGE_V, EDGE_P, 275, 600)
samplers(em, [('sGeo', 'geo_data')])
uniforms(em, [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "re")', U + 'info(parent(), "edges")', 'float(%sFloorlines)' % P)),
			  ('uEdge', (P + 'Linewidth', '1.5', 'float(%scam_val(parent(), 5))' % U, U + 'px_world(parent())')),
			  ('uRes', RES),
			  ('uLineCol', tuple(P + 'Linecolor' + c for c in 'rgba'))])
setpar(em, 'cullface', 'neither')
setpar(em, 'depthwriting', False)

# relleno: molde de TRI_BATCH triángulos sueltos; punto = (esquina 0..2, nº en el lote, 0)
TRIS = '''# tris: molde del relleno, %d triángulos sueltos (solo cocina una vez)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	for j in range(%d):
		poly = scriptOp.appendPoly(3, closed=True, addPoints=True)
		for k in range(3):
			poly[k].point.P = (float(k), float(j), 0.0)
	return
''' % (TRI_BATCH, TRI_BATCH)
fg = make(geometryCOMP, 'fill_geo', -425, 0)
for o in list(fg.children):
	if o.name not in ('tris', 'tris_script'):
		o.destroy()
tsd = make(textDAT, 'tris_script', -175, 0, fg)
tsd.par.language = 'python'
tsd.text = TRIS
tso = make(scriptSOP, 'tris', 0, 0, fg)
setpar(tso, 'callbacks', 'tris_script')
for d in list(tso.docked):
	if d is not tsd:
		d.destroy()
tso.render = tso.display = True
setpar(fg, 'material', 'fill_mat')
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', 'max(1, -(-int(%sinfo(parent(), "tris")) // %d))' % (U, TRI_BATCH))
setpar(fg, 'drawpriority', 1)

eg = make(geometryCOMP, 'edges_geo', 275, 0)
for o in list(eg.children):
	if o.name != 'strip':
		o.destroy()
st = make(rectangleSOP, 'strip', 0, 0, eg)
setpar(st, 'sizex', 1.0)
setpar(st, 'sizey', 1.0)
st.render = st.display = True
setpar(eg, 'material', 'edges_mat')
setpar(eg, 'instancing', True)
setpar(eg, 'instancecountmode', 'manual')
setexpr(eg, 'numinstances', 'max(1, int(%sinfo(parent(), "edges")))' % U)
setpar(eg, 'drawpriority', 0)

# ---------------------------------------------------------------------------
# 5. Cámara y render
# ---------------------------------------------------------------------------
tg = make(nullCOMP, 'cam_target', 625, 150)
for i, a in enumerate('xyz'):
	setexpr(tg, 't' + a, U + 'cam_target(parent(), %d)' % i)
cam = make(cameraCOMP, 'cam1', 625, 0)
for i, a in enumerate('xyz'):
	setexpr(cam, 't' + a, U + 'cam_pos(parent(), %d)' % i)
setpar(cam, 'lookat', 'cam_target')
setexpr(cam, 'projection', "'ortho' if %scam_val(parent(), 5) else 'perspective'" % U)
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', U + 'cam_val(parent(), 2)')
setexpr(cam, 'near', U + 'cam_val(parent(), 3)')
setexpr(cam, 'far', U + 'cam_val(parent(), 4)')
rd = make(renderTOP, 'render1', 800, 0)
setpar(rd, 'geometry', 'fill_geo edges_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', "{1: 'aa1', 2: 'aa2', 4: 'aa4', 8: 'aa8'}.get(min((1, 2, 4, 8), key=lambda v: abs(v - %sAntialias.eval())), 'aa4')" % P)
setpar(rd, 'format', 'rgba16float')
no = make(nullTOP, 'null_out', 975, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 1150, 0)
o1.inputConnectors[0].connect(no)
comp.par.opviewer = './null_out'
print('build1: OK  tris=%s edges=%s preset=%s' % (gi['tris', 1], gi['edges', 1], gi['preset', 1]))

# building3D — build3: cubiertas y exteriores (fase 3). Ejecutar DENTRO del COMP después de build2. Idempotente.
#
#   Roof (página nueva): Chance por tipo de cubierta en los volúmenes libres por arriba (plana, a dos aguas,
#        a cuatro aguas, bóveda, cúpula con linterna, diente de sierra, aguja / pirámide), Pitch, Dome Height,
#        parapetos, objetos de azotea (aire, depósitos, placas solares, chimeneas, casetón) y antena con rombos.
#   Extras (página nueva): escalera de incendios, escalera de caracol, ascensor de cristal y soportales con columnas.
#   fill_mat: colores de los elementos nuevos (objetos, placas con su rejilla, detalles).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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

def num(pg, name, label, default, lo, hi, clamp=(True, False)):
	p = pg.appendFloat(name, label=label)[0]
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
NEW = ('Roof', 'Extras')
saved = snapshot(NEW)
for pg in list(comp.customPages):
	if pg.name in NEW:
		pg.destroy()

pr = comp.appendCustomPage('Roof')
for k, lb, dv in (('flat', 'Flat', 1.0), ('gable', 'Gable', 0.3), ('hip', 'Hip', 0.3), ('vault', 'Vault', 0.2),
				  ('dome', 'Dome', 0.35), ('saw', 'Sawtooth', 0.15), ('spire', 'Spire', 0.25)):
	num(pr, 'R' + k, lb + ' Chance', dv, 0, 1, (True, True))
num(pr, 'Roofpitch', 'Pitch', 0.35, 0.1, 1.2, (True, False))
num(pr, 'Domeheight', 'Dome Height', 0.6, 0.2, 1.5, (True, False))
num(pr, 'Parapets', 'Parapets Chance', 0.5, 0, 1, (True, True))
num(pr, 'Rooftop', 'Rooftop Objects', 0.6, 0, 2, (True, False))
num(pr, 'Antenna', 'Antenna Chance', 0.5, 0, 1, (True, True))
num(pr, 'Antennaheight', 'Antenna Height', 0.25, 0.05, 0.8, (True, False))

px = comp.appendCustomPage('Extras')
num(px, 'Firestairs', 'Fire Stairs Chance', 0.3, 0, 1, (True, True))
num(px, 'Spiralstairs', 'Spiral Stairs Chance', 0.25, 0, 1, (True, True))
num(px, 'Lifts', 'Glass Lift Chance', 0.25, 0, 1, (True, True))
num(px, 'Porches', 'Porches Chance', 0.4, 0, 1, (True, True))
pmenu(px, 'Columns', 'Columns', ['square', 'round'], ['Square', 'Round'], 'round')
restore(saved)
comp.par.Antennaheight.enableExpr = 'me.par.Antenna > 0'
comp.par.Columns.enableExpr = 'me.par.Porches > 0'
comp.par.Roofpitch.enableExpr = 'me.par.Rgable + me.par.Rhip + me.par.Rspire > 0'
comp.par.Domeheight.enableExpr = 'me.par.Rdome + me.par.Rvault > 0'

# ---------------------------------------------------------------------------
# 2. Geometría v3
# ---------------------------------------------------------------------------
GEO = '''# geo_script: el edificio entero en numpy → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de las páginas Building / Facade / Roof / Extras (los lee con .eval() durante el cook).
#
# Filas:  [0, Rv) vértices del relleno: xyz + elemento (0 muro con ventanas, 1 cubierta, 2 losa de balcón,
#                 3 barandilla, 4 lama, 5 banda de forjado, 6 muro liso)
#                 7 objeto de azotea / columna, 8 placa solar, 9 detalle: tuberías, depósitos, antena)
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
# Primitivas de la fase 3: poliedro (caras planas), torno (cúpulas, cilindros, agujas), perfil extruido (bóveda)
# ---------------------------------------------------------------------------
E_OBJ, E_SOLAR, E_DETAIL = 7, 8, 9


def _sub(a, b):
	return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
	return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
	l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
	return (v[0] / l, v[1] / l, v[2] / l)


def polyhedron(mesh, faces, elem, part, slot, center=None):
	"""Sólido de caras planas convexas (listas de puntos 3D). Normales hacia fuera respecto al centro; aristas
	entre caras no coplanarias, vivas."""
	if center is None:
		allp = [q for f in faces for q in f]
		center = tuple(sum(q[i] for q in allp) / len(allp) for i in range(3))
	att = (0.0, 0, 1.0, slot)
	ed = {}
	for f in faces:
		nx = ny = nz = 0.0
		for i in range(len(f)):                                # Newell
			a, b = f[i], f[(i + 1) % len(f)]
			nx += (a[1] - b[1]) * (a[2] + b[2])
			ny += (a[2] - b[2]) * (a[0] + b[0])
			nz += (a[0] - b[0]) * (a[1] + b[1])
		n = _unit((nx, ny, nz))
		fc = tuple(sum(q[i] for q in f) / len(f) for i in range(3))
		if sum(n[i] * (fc[i] - center[i]) for i in range(3)) < 0:
			n = (-n[0], -n[1], -n[2])
		for k in range(1, len(f) - 1):
			mesh.tri((f[0], f[k], f[k + 1]), (n, n, n), elem, part, (att, att, att))
		for i in range(len(f)):
			a, b = f[i], f[(i + 1) % len(f)]
			key = tuple(sorted((tuple(round(v, 4) for v in a), tuple(round(v, 4) for v in b))))
			ed.setdefault(key, [a, b, []])[2].append(n)
	for a, b, ns in ed.values():
		if len(ns) >= 2 and ns[0][0] * ns[1][0] + ns[0][1] * ns[1][1] + ns[0][2] * ns[1][2] > 0.9995:
			continue                                           # coplanarias: sin línea
		mesh.edge(a, b, 0, part, ns[0], ns[1] if len(ns) > 1 else ns[0], elem)


def frame(m):
	"""Local (a, b) del volumen → mundo (x, z)."""
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	return lambda a, b: (m['x'] + a * cr - b * sr, m['z'] + a * sr + b * cr)


def obox(mesh, to_w, a, b, w, d, y0, y1, elem, part, slot, ang=0.0):
	"""Caja de w × d centrada en (a, b) del marco local, girada ang."""
	c, s = math.cos(ang), math.sin(ang)
	cs = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
	q = [to_w(a + x * c - z * s, b + x * s + z * c) for x, z in cs]
	bot = [(x, y0, z) for x, z in q]
	top = [(x, y1, z) for x, z in q]
	faces = [bot, top] + [[bot[i], bot[(i + 1) % 4], top[(i + 1) % 4], top[i]] for i in range(4)]
	polyhedron(mesh, faces, elem, part, slot)


def lathe(mesh, cx, cz, y0, prof, n, elem, part, slot, sx=1.0, sz=1.0, rot=0.0, phase=0.0, hard=(), top_cap=True,
		  bottom_cap=False):
	"""Sólido de revolución: prof = [(r, y)] de abajo arriba (y desde y0); sx, sz estiran (óvalo).
	Con n < 8, caras planas (pirámide de n lados) y aristas vivas; si no, liso con aristas de silueta."""
	smooth = n >= 8
	cr, sr = math.cos(rot), math.sin(rot)
	angs = [phase + 2 * math.pi * k / n for k in range(n)]
	att = (0.0, 0, 1.0, slot)

	def P(r, y, a):
		lx, lz = r * sx * math.cos(a), r * sz * math.sin(a)
		return (cx + lx * cr - lz * sr, y0 + y, cz + lx * sr + lz * cr)

	def N(nr, ny, a):
		lx, lz = nr * math.cos(a) / sx, nr * math.sin(a) / sz
		return _unit((lx * cr - lz * sr, ny, lx * sr + lz * cr))

	segs = len(prof) - 1
	sn = []
	for j in range(segs):
		dr, dy = prof[j + 1][0] - prof[j][0], prof[j + 1][1] - prof[j][1]
		l = math.hypot(dr, dy) or 1.0
		sn.append((dy / l, -dr / l))                          # normal del perfil (r, y) hacia fuera
	vnorm = []
	for j in range(len(prof)):
		if 0 < j < segs and j not in hard:
			a, b = sn[j - 1], sn[j]
			l = math.hypot(a[0] + b[0], a[1] + b[1]) or 1.0
			vnorm.append(((a[0] + b[0]) / l, (a[1] + b[1]) / l))
		else:
			vnorm.append(None)
	for k in range(n):
		a0, a1 = angs[k], angs[(k + 1) % n] + (2 * math.pi if k == n - 1 else 0.0)
		am = (a0 + a1) * 0.5
		for j in range(segs):
			(r0, yy0), (r1, yy1) = prof[j], prof[j + 1]
			q = [P(r0, yy0, a0), P(r0, yy0, a1), P(r1, yy1, a1), P(r1, yy1, a0)]
			if smooth:
				n0 = vnorm[j] or sn[j]
				n1 = vnorm[j + 1] or sn[j]
				ns = [N(n0[0], n0[1], a0), N(n0[0], n0[1], a1), N(n1[0], n1[1], a1), N(n1[0], n1[1], a0)]
			else:
				f = N(sn[j][0], sn[j][1], am)
				ns = [f, f, f, f]
			if r0 > 1e-6:
				mesh.tri((q[0], q[1], q[2]), (ns[0], ns[1], ns[2]), elem, part, (att, att, att))
			if r1 > 1e-6:
				mesh.tri((q[0], q[2], q[3]), (ns[0], ns[2], ns[3]), elem, part, (att, att, att))
			# meridiano en a0
			nl = N(sn[j][0], sn[j][1], a0 - math.pi / n)
			nr_ = N(sn[j][0], sn[j][1], a0 + math.pi / n)
			mesh.edge(P(r0, yy0, a0), P(r1, yy1, a0), 1 if smooth else 0, part, nl, nr_, elem)
		for j in range(len(prof)):
			r, y = prof[j]
			if r <= 1e-6:
				continue
			pa, pb = P(r, y, a0), P(r, y, a1)
			if j == 0:
				mesh.edge(pa, pb, 0, part, N(sn[0][0], sn[0][1], am), DN, elem)
			elif j == segs:
				mesh.edge(pa, pb, 0, part, N(sn[-1][0], sn[-1][1], am), UP, elem)
			else:
				mesh.edge(pa, pb, 0 if (j in hard or not smooth) else 1, part,
						  N(sn[j - 1][0], sn[j - 1][1], am), N(sn[j][0], sn[j][1], am), elem)
		if top_cap and prof[-1][0] > 1e-6:
			r, y = prof[-1]
			mesh.tri((P(0, y, 0), P(r, y, a0), P(r, y, a1)), (UP, UP, UP), elem, part, (att, att, att))
		if bottom_cap and prof[0][0] > 1e-6:
			r, y = prof[0]
			mesh.tri((P(0, y, 0), P(r, y, a1), P(r, y, a0)), (DN, DN, DN), elem, part, (att, att, att))


def vault(mesh, to_w, L, S, y0, h, elem, part, slot, n=16):
	"""Bóveda de cañón: medio óvalo de ancho S y alto h, a lo largo de L (eje a del marco local)."""
	prof = [(-S / 2 + S * (1 - math.cos(math.pi * k / n)) / 2, h * math.sin(math.pi * k / n)) for k in range(n + 1)]
	att = (0.0, 0, 1.0, slot)
	sn = []
	for k in range(n):
		(s0, v0), (s1, v1) = prof[k], prof[k + 1]
		l = math.hypot(s1 - s0, v1 - v0) or 1.0
		sn.append((-(v1 - v0) / l, (s1 - s0) / l))            # hacia fuera (el perfil va de −S/2 a +S/2 por arriba)

	def W(a, s, v):
		x, z = to_w(a, s)
		return (x, y0 + v, z)
	ax = _unit((to_w(1, 0)[0] - to_w(0, 0)[0], 0.0, to_w(1, 0)[1] - to_w(0, 0)[1]))
	bx = _unit((to_w(0, 1)[0] - to_w(0, 0)[0], 0.0, to_w(0, 1)[1] - to_w(0, 0)[1]))

	def N3(ns, nv):
		return _unit((bx[0] * ns, nv, bx[2] * ns))
	vn = []
	for k in range(n + 1):
		if 0 < k < n:
			a, b = sn[k - 1], sn[k]
			vn.append(N3(a[0] + b[0], a[1] + b[1]))
		else:
			vn.append(N3(*sn[0 if k == 0 else n - 1]))
	for k in range(n):
		(s0, v0), (s1, v1) = prof[k], prof[k + 1]
		q = [W(-L / 2, s0, v0), W(L / 2, s0, v0), W(L / 2, s1, v1), W(-L / 2, s1, v1)]
		mesh.quad(q[0], q[1], q[2], q[3], vn[k], vn[k], vn[k + 1], vn[k + 1], elem, part, att, att, att, att)
		for e, sg in ((-L / 2, -1.0), (L / 2, 1.0)):
			cn = (ax[0] * sg, 0.0, ax[2] * sg)
			mesh.tri((W(e, 0.0, 0.0), W(e, s0, v0), W(e, s1, v1)), (cn, cn, cn), elem, part, (att, att, att))
			mesh.edge(W(e, s0, v0), W(e, s1, v1), 0, part, N3(*sn[k]), cn, elem)
		if 0 < k:
			mesh.edge(W(-L / 2, s0, v0), W(L / 2, s0, v0), 1, part, N3(*sn[k - 1]), N3(*sn[k]), elem)
	for e in (-L / 2, L / 2):
		mesh.edge(W(e, -S / 2, 0.0), W(e, S / 2, 0.0), 0, part, DN, DN, elem)

# ---------------------------------------------------------------------------
# Cubiertas y azoteas
# ---------------------------------------------------------------------------
ROOFS = ['flat', 'gable', 'hip', 'vault', 'dome', 'saw', 'spire']
RECT = ('box', 'chamfer', 'l')


def pip(pts, x, z):
	inside = False
	n = len(pts)
	for i in range(n):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		if (za > z) != (zb > z) and x < (xb - xa) * (z - za) / (zb - za + 1e-12) + xa:
			inside = not inside
	return inside


def rpick(r, ch, allowed):
	opts = [(k, ch[k]) for k in allowed if ch[k] > 0]
	tot = sum(w for _, w in opts)
	if tot <= 0:
		return 'flat'
	x = r.random() * tot
	for k, w in opts:
		x -= w
		if x <= 0:
			return k
	return opts[-1][0]


def roof(mesh, m, k, kind, p, fc, part, bbox):
	"""Cubierta con forma sobre un volumen libre por arriba. Devuelve la altura de la cumbrera."""
	rf = p['roof']
	fh = p['fh']
	y1 = m['f1'] * fh
	to_w = frame(m)
	w, d = m['w'], m['d']
	slot = fc['slot']
	top = y1
	if kind in ('gable', 'hip', 'saw', 'vault'):
		L, S, along = (w, d, True) if w >= d else (d, w, False)
		tw = to_w if along else (lambda a, b: to_w(-b, a))     # eje a = el lado largo
		h = S * rf['pitch']

		def W(a, b, y):
			x, z = tw(a, b)
			return (x, y, z)
		if kind == 'gable':
			b0 = [W(-L / 2, -S / 2, y1), W(L / 2, -S / 2, y1), W(L / 2, S / 2, y1), W(-L / 2, S / 2, y1)]
			r0, r1 = W(-L / 2, 0, y1 + h), W(L / 2, 0, y1 + h)
			polyhedron(mesh, [b0, [b0[0], b0[1], r1, r0], [b0[2], b0[3], r0, r1], [b0[0], r0, b0[3]], [b0[1], b0[2], r1]],
					   E_ROOF, part, slot)
			top = y1 + h
		elif kind == 'hip':
			rl = max(0.0, (L - S) * 0.5)
			b0 = [W(-L / 2, -S / 2, y1), W(L / 2, -S / 2, y1), W(L / 2, S / 2, y1), W(-L / 2, S / 2, y1)]
			r0, r1 = W(-rl, 0, y1 + h), W(rl, 0, y1 + h)
			polyhedron(mesh, [b0, [b0[0], b0[1], r1, r0], [b0[2], b0[3], r0, r1], [b0[0], r0, b0[3]], [b0[1], b0[2], r1]],
					   E_ROOF, part, slot)
			top = y1 + h
		elif kind == 'vault':
			vault(mesh, tw, L, S, y1, S * 0.5 * rf['dome'], E_ROOF, part, slot)
			top = y1 + S * 0.5 * rf['dome']
		else:
			nt = max(2, int(round(L / max(3.0, S * 0.45))))
			t = L / nt
			hs = min(t * 0.8, 3.5)
			for i in range(nt):
				a0 = -L / 2 + i * t
				b0 = [W(a0, -S / 2, y1), W(a0 + t, -S / 2, y1), W(a0 + t, S / 2, y1), W(a0, S / 2, y1)]
				u0, u1 = W(a0, -S / 2, y1 + hs), W(a0, S / 2, y1 + hs)
				polyhedron(mesh, [b0, [b0[0], b0[3], u1, u0], [b0[1], b0[2], u1, u0], [b0[0], b0[1], u0], [b0[3], u1, b0[2]]],
						   E_ROOF, part, slot)
			top = y1 + hs
	elif kind in ('dome', 'spire'):
		shp = m['shape']
		if shp in ('round', 'oval'):
			sx, sz = (min(w, d) / 2, min(w, d) / 2) if shp == 'round' else (w / 2, d / 2)
			base = y1
		else:                                                  # tambor centrado sobre una planta rectangular
			sx = sz = min(w, d) * 0.36
			lathe(mesh, m['x'], m['z'], y1, [(1.0, 0.0), (1.0, fh * 0.9)], 32 if kind == 'dome' else 4, E_PLAIN, part,
				  slot, sx, sz, m['rot'], phase=math.pi / 4)
			base = y1 + fh * 0.9
		if kind == 'dome':
			hd = rf['dome']
			n = 10
			R0 = min(sx, sz)
			prof = [(math.cos(math.pi / 2 * i / n), hd * R0 * math.sin(math.pi / 2 * i / n)) for i in range(n + 1)]
			prof[-1] = (0.0, hd * R0)
			lathe(mesh, m['x'], m['z'], base, prof, 32, E_ROOF, part, slot, sx, sz, m['rot'])
			lathe(mesh, m['x'], m['z'], base + hd * R0, [(0.12, 0.0), (0.12, 0.2 * R0), (0.0, 0.32 * R0)], 8, E_DETAIL,
				  part, slot, R0, R0, m['rot'])                     # linterna
			top = base + hd * R0 + 0.32 * R0
		else:
			hs = max(sx, sz) * 1.4 * (1.0 + rf['pitch'] * 2.0)
			nn = 32 if shp in ('round', 'oval') else 4
			lathe(mesh, m['x'], m['z'], base, [(1.0, 0.0), (0.0, hs)], nn, E_ROOF, part, slot, sx, sz,
				  m['rot'], phase=math.pi / 4 if nn == 4 else 0.0)
			top = base + hs
	bbox[4] = max(bbox[4], top)
	return top


def rooftop(mesh, m, k, p, fc, part, covered, wp, r, parapet):
	"""Objetos sobre una azotea plana: aparatos de aire, depósitos, placas solares, chimeneas y casetón,
	solo donde nada la tapa y dentro de la planta (con margen)."""
	rf = p['roof']
	fh = p['fh']
	y = m['f1'] * fh
	to_w = frame(m)
	w, d = m['w'], m['d']
	slot = fc['slot']
	area = w * d
	nobj = int(round(rf['objects'] * area / 60.0 + r.random() * 0.5))
	placed = []
	inset = 1.2 + (0.4 if parapet else 0.0)

	def free(a, b, hw, hd):
		for (pa, pb, qw, qd) in placed:
			if abs(a - pa) < hw + qw + 0.5 and abs(b - pb) < hd + qd + 0.5:
				return False
		for ca, cb in ((a - hw - inset, b - hd - inset), (a + hw + inset, b - hd - inset),
					   (a + hw + inset, b + hd + inset), (a - hw - inset, b + hd + inset), (a, b)):
			x, z = to_w(ca, cb)
			if not pip(wp, x, z) or covered(x, z):
				return False
		return True
	kinds = ['ac', 'ac', 'tank', 'solar', 'pipes', 'hut']
	for _ in range(nobj * 4):
		if len(placed) >= nobj:
			break
		kind = r.choice(kinds)
		size = {'ac': (1.7, 1.2), 'tank': (1.3, 1.3), 'solar': (3.4, 2.0), 'pipes': (1.4, 1.4), 'hut': (2.2, 1.8)}[kind]
		a = r.uniform(-w / 2, w / 2)
		b = r.uniform(-d / 2, d / 2)
		if not free(a, b, size[0], size[1]):
			continue
		placed.append((a, b, size[0], size[1]))
		x, z = to_w(a, b)
		if kind == 'ac':
			for i in (-1, 1):
				obox(mesh, to_w, a + i * 0.8, b, 1.4, 1.1, y, y + 0.9, E_OBJ, part, slot)
				lathe(mesh, *to_w(a + i * 0.8, b), y + 0.9, [(0.42, 0.0), (0.42, 0.06)], 12, E_DETAIL, part, slot)
		elif kind == 'tank':
			obox(mesh, to_w, a, b, 2.0, 2.0, y, y + 0.5, E_OBJ, part, slot)
			lathe(mesh, x, z, y + 0.5, [(1.0, 0.0), (1.0, 2.0), (0.75, 2.35), (0.0, 2.45)], 16, E_DETAIL, part, slot, hard=(1,))
		elif kind == 'solar':
			for i in (-1, 0, 1):
				bb = b + i * 1.3
				lo, hi = y + 0.35, y + 0.35 + 0.9 * math.sin(math.radians(28))
				c = [(a - 3.2, lo, bb - 0.45), (a + 3.2, lo, bb - 0.45), (a + 3.2, hi, bb + 0.45), (a - 3.2, hi, bb + 0.45)]
				bot = [(to_w(q[0], q[2])[0], q[1], to_w(q[0], q[2])[1]) for q in c]
				top_ = [(q[0], q[1] + 0.07, q[2]) for q in bot]
				polyhedron(mesh, [bot, top_] + [[bot[j], bot[(j + 1) % 4], top_[(j + 1) % 4], top_[j]] for j in range(4)],
						   E_SOLAR, part, slot)
		elif kind == 'pipes':
			for i in range(r.randint(3, 5)):
				rr = r.uniform(0.25, 0.42)
				hh = r.uniform(1.8, 5.0)
				px, pz = to_w(a + r.uniform(-0.9, 0.9), b + r.uniform(-0.9, 0.9))
				lathe(mesh, px, pz, y, [(rr, 0.0), (rr, hh), (rr * 0.75, hh + 0.2), (0.0, hh + 0.25)], 12, E_DETAIL, part,
					  slot, hard=(1,))
		else:
			obox(mesh, to_w, a, b, 4.0, 3.2, y, y + 2.8, E_OBJ, part, slot)


def antenna(mesh, x, z, y, H, part, slot):
	lathe(mesh, x, z, y, [(0.9, 0.0), (0.9, 0.8), (0.5, 1.0)], 6, E_OBJ, part, slot, phase=0.5)
	lathe(mesh, x, z, y + 1.0, [(0.16, 0.0), (0.16, H), (0.0, H + 0.4)], 8, E_DETAIL, part, slot)
	for i in range(4):
		yy = y + 1.0 + H * (0.45 + 0.13 * i)
		lathe(mesh, x, z, yy, [(0.0, 0.0), (0.55, 0.55), (0.0, 1.1)], 4, E_DETAIL, part, slot, phase=math.pi / 4,
			  hard=(1,), top_cap=False)

# ---------------------------------------------------------------------------
# Exteriores: escalera de incendios, escalera de caracol, ascensor de cristal, porche con columnas
# ---------------------------------------------------------------------------
def fire_stairs(mesh, poly, u, s, f0, f1, fh, part, slot):
	"""Rellanos en cada planta y tramos en zigzag (plantillas par / impar repetidas)."""
	pp, t, nn = point_on(poly, u, s)
	tm = {0: Mesh(), 1: Mesh()}
	W = 3.2
	for par_, ms_ in tm.items():
		box_at(ms_, pp, t, nn, W, 0.05, 1.3, 0.0, 0.14, part, slot, E_SLAB)
		box_at(ms_, (pp[0] + nn[0] * 1.27, pp[1] + nn[2] * 1.27), t, nn, W, 0.0, 0.05, 0.14, 1.0, part, slot, E_RAIL)
		sg = 1.0 if par_ == 0 else -1.0
		a0, a1 = -W / 2 * sg, W / 2 * sg

		def Q(a, o, y):
			return (pp[0] + t[0] * a + nn[0] * o, y, pp[1] + t[2] * a + nn[2] * o)
		lo, hi = 0.14, fh
		c = [Q(a0 * 0.85, 0.15, lo), Q(a1 * 0.85, 0.15, hi), Q(a1 * 0.85, 0.75, hi), Q(a0 * 0.85, 0.75, lo)]
		top_ = [(q[0], q[1] + 0.12, q[2]) for q in c]
		polyhedron(ms_, [c, top_] + [[c[j], c[(j + 1) % 4], top_[(j + 1) % 4], top_[j]] for j in range(4)], E_SLAB, part, slot)
		r0, r1 = Q(a0 * 0.85, 0.75, lo + 0.9), Q(a1 * 0.85, 0.75, hi + 0.9)
		mesh_r = [Q(a0 * 0.85, 0.72, lo + 0.12), Q(a1 * 0.85, 0.72, hi + 0.12), r1, r0]
		polyhedron(ms_, [mesh_r, [(q[0] + nn[0] * 0.04, q[1], q[2] + nn[2] * 0.04) for q in mesh_r]] +
				   [[mesh_r[j], mesh_r[(j + 1) % 4], (mesh_r[(j + 1) % 4][0] + nn[0] * 0.04, mesh_r[(j + 1) % 4][1],
					 mesh_r[(j + 1) % 4][2] + nn[2] * 0.04), (mesh_r[j][0] + nn[0] * 0.04, mesh_r[j][1], mesh_r[j][2] + nn[2] * 0.04)]
					for j in range(4)], E_RAIL, part, slot)
	ks = list(range(max(f0, 1) - 1 if f0 == 0 else f0, f1 - 1))
	mesh.repeat(tm[0], [k * fh for k in ks if k % 2 == 0])
	mesh.repeat(tm[1], [k * fh for k in ks if k % 2 == 1])
	box_at(mesh, pp, t, nn, W, 0.05, 1.3, (f1 - 1) * fh, (f1 - 1) * fh + 0.14, part, slot, E_SLAB)


def spiral(mesh, x, z, y0, y1, fh, part, slot):
	"""Escalera de caracol exenta: columna + 14 peldaños por planta (plantilla repetida) + barandilla en anillos."""
	R = 1.35
	lathe(mesh, x, z, y0, [(0.16, 0.0), (0.16, y1 - y0 + 1.0)], 8, E_DETAIL, part, slot)
	t = Mesh()
	n = 14
	for i in range(n):
		a = 2 * math.pi * i / n
		to_w = lambda aa, bb: (x + aa, z + bb)
		ca, sa = math.cos(a), math.sin(a)
		obox(t, to_w, ca * (R * 0.55), sa * (R * 0.55), R * 0.9, 0.5, i * fh / n, i * fh / n + 0.08, E_SLAB, part, slot, ang=a)
	lathe(t, x, z, fh * 0.5, [(R, 0.0), (R, 0.06)], 16, E_RAIL, part, slot)
	nf = int(round((y1 - y0) / fh))
	mesh.repeat(t, [y0 + k * fh for k in range(nf)])


def lift(mesh, poly, u, s, f0, f1, fh, part):
	pp, t, nn = point_on(poly, u, s)
	h = 1.3
	pts = [(pp[0] - t[0] * h, pp[1] - t[2] * h), (pp[0] + t[0] * h, pp[1] + t[2] * h),
		   (pp[0] + t[0] * h + nn[0] * 2.4, pp[1] + t[2] * h + nn[2] * 2.4), (pp[0] - t[0] * h + nn[0] * 2.4, pp[1] - t[2] * h + nn[2] * 2.4)]
	if _area(pts) < 0:
		pts = pts[::-1]
	prism(mesh, pts, [False] * 4, f0 * fh, (f1 + 1) * fh, part, 2, elem=E_WALL, cap=E_ROOF, wcode=7, bay_t=2.6)


def porch(mesh, m, pts, sm, fc, part, p, columns):
	"""Planta baja retranqueada con columnas en el perímetro (soportales). La planta de arriba ya lleva su techo."""
	fh = p['fh']
	segn = seg_normals(pts, True)
	inner = offset(pts, True, -1.8, segn)
	if _area(inner) <= 0:
		return False
	prism(mesh, inner, sm, 0.0, fh, part, fc['slot'], elem=E_WALL, wcode=7, bay_t=fc['bay'])
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx] + ([pts[idx[0]]] if closed else [])
		u = arclen(poly, False)
		L = u[-1]
		nb = max(1, int(round(L / fc['bay'])))
		for b in range(0 if closed else 0, nb + (0 if closed else 1)):
			pp, t, nn = point_on(poly, u, min(L, b * L / nb))
			c = (pp[0] - nn[0] * 0.35, pp[1] - nn[2] * 0.35)
			if columns == 'round':
				lathe(mesh, c[0], c[1], 0.0, [(0.28, 0.0), (0.28, fh)], 12, E_OBJ, part, fc['slot'], top_cap=False)
			else:
				box_at(mesh, c, t, nn, 0.5, -0.25, 0.25, 0.0, fh, part, fc['slot'], E_OBJ)
	return True

def extras(ms, p):
	"""Qué lleva cada volumen por fuera (azar propio: no mueve la composición ni las fachadas)."""
	x = p['extras']
	out = []
	for k, m in enumerate(ms):
		r = random.Random(p['seed'] * 15485863 + k * 97 + 11)
		role = m['role']
		tall = m['f1'] - m['f0'] >= 4
		out.append({'fire': role in ('main', 'tower', 'core') and tall and r.random() < x['fire'],
					'spiral': role in ('main', 'tower', 'podium', 'annex') and r.random() < x['spiral'],
					'lift': role in ('main', 'tower') and tall and r.random() < x['lift'],
					'porch': role in ('main', 'podium', 'annex', 'tower') and m['f0'] == 0 and m['f1'] >= 2
							 and r.random() < x['porch'],
					'parapet': r.random() < p['roof']['parapet'],
					'r': r})
	return out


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
	ex = p['_ex'][part]
	py0 = y0
	if ex['porch'] and f0 == 0 and porch(mesh, m, pts, sm, fc, part, p, p['extras']['columns']):
		py0 = fh                                                # soportales: el volumen empieza en la planta 1
	prism(mesh, pts, sm, py0, y1, part, fc['slot'], elem=E_WALL if fc['wcode'] else E_PLAIN, wcode=fc['wcode'],
		  bay_t=fc['bay'], floors=floors, under=m.get('under') or py0 > y0, bbox=bbox)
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
	# exteriores: primero en los lados cortos (los balcones van en las fachadas largas)
	r = ex['r']
	side = [r_ for r_ in rs if r_ not in faces and not r_[2] and r_[3][-1] >= 4.0]
	pool = side + [r_ for r_ in faces if r_ not in side]
	k_ = 0
	if ex['fire'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		k_ += 1
		fire_stairs(mesh, poly, u, u[-1] * r.uniform(0.35, 0.65), f0, f1, fh, part, slot)
	if ex['lift'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		k_ += 1
		lift(mesh, poly, u, u[-1] * 0.5, f0, f1, fh, part)
	if ex['spiral'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		L = u[-1]
		pp, t, nn = point_on(poly, u, L * (0.12 if r.random() < 0.5 else 0.88))
		o = 1.7 + (f['balc_depth'] if fc['balc'] else 0.0)
		spiral(mesh, pp[0] + nn[0] * o, pp[1] + nn[2] * o, y0, y1, fh, part, slot)
		bbox[0] = min(bbox[0], pp[0] + nn[0] * o - 1.5); bbox[3] = max(bbox[3], pp[0] + nn[0] * o + 1.5)
		bbox[2] = min(bbox[2], pp[1] + nn[2] * o - 1.5); bbox[5] = max(bbox[5], pp[1] + nn[2] * o + 1.5)
	return pts, sm


def build(p):
	ms, preset = compose(p)
	fc = facades(ms, p)
	p['_ex'] = extras(ms, p)
	mesh = Mesh()
	bbox = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]
	WP = []
	for k, m in enumerate(ms):
		WP.append(dress(mesh, m, fc[k], k, p, bbox))
	if not ms:
		return mesh, [-1, 0, -1, 1, 1, 1], preset, 0
	fh = p['fh']
	rf = p['roof']
	hi = max(range(len(ms)), key=lambda k: (ms[k]['f1'], ms[k]['role'] in ('main', 'tower')))
	for k, m in enumerate(ms):
		pts, sm = WP[k]

		def covered(x, z, k=k, m=m):
			return any(j != k and ms[j]['f0'] <= m['f1'] < ms[j]['f1'] and pip(WP[j][0], x, z) for j in range(len(ms)))
		bx = (min(q[0] for q in pts) + 0.5, max(q[0] for q in pts) - 0.5, min(q[1] for q in pts) + 0.5, max(q[1] for q in pts) - 0.5)
		free = True                                             # libre si ninguna caja de encima la toca
		for j in range(len(ms)):
			if j == k or not (ms[j]['f0'] <= m['f1'] < ms[j]['f1']):
				continue
			pj = WP[j][0]
			if (min(q[0] for q in pj) < bx[1] and max(q[0] for q in pj) > bx[0] and
					min(q[1] for q in pj) < bx[3] and max(q[1] for q in pj) > bx[2]):
				free = False
				break
		ex = p['_ex'][k]
		r = ex['r']
		shp = m['shape']
		kind = 'flat'
		if free and m['role'] != 'bridge':
			allowed = (ROOFS if shp == 'box' else ['flat', 'dome', 'spire'] if shp in ('round', 'oval', 'rounded', 'chamfer')
					   else ['flat'])
			kind = rpick(r, rf['ch'], allowed)
		y1 = m['f1'] * fh
		top = y1
		if kind != 'flat':
			top = roof(mesh, m, k, kind, p, fc[k], k, bbox)
		else:
			if ex['parapet'] and m['role'] != 'bridge':
				band(mesh, pts, True, sm, -0.25, 0.0, y1, y1 + 1.0, k, fc[k]['slot'], E_PLAIN)
				bbox[4] = max(bbox[4], y1 + 1.0)
			rooftop(mesh, m, k, p, fc[k], k, covered, pts, r, ex['parapet'])
		if k == hi and free and kind in ('flat', 'gable', 'hip', 'dome') and r.random() < rf['antenna']:
			H = rf['antenna_h'] * y1
			to_w = frame(m)
			ax, az = to_w(0.0, 0.0) if kind != 'flat' else to_w(m['w'] * 0.22, -m['d'] * 0.18)
			antenna(mesh, ax, az, top if kind != 'flat' else y1, H, k, fc[k]['slot'])
			bbox[4] = max(bbox[4], top + H + 1.5)
	pad = p['facade']['balc_depth'] if any(c['balc'] for c in fc) else 0.0
	pad = max(pad, p['facade']['fin_depth'] if any(c['fins'] for c in fc) else 0.0, 1.4)
	bbox[1] = min(bbox[1], 0.0)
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
					   'shuffle': bool(c.Shufflecolors.eval())},
			'roof': {'ch': {k: getattr(c, 'R' + k).eval() for k in ROOFS}, 'pitch': float(c.Roofpitch.eval()),
					 'dome': float(c.Domeheight.eval()), 'parapet': float(c.Parapets.eval()),
					 'objects': float(c.Rooftop.eval()), 'antenna': float(c.Antenna.eval()),
					 'antenna_h': float(c.Antennaheight.eval())},
			'extras': {'fire': float(c.Firestairs.eval()), 'spiral': float(c.Spiralstairs.eval()),
					   'lift': float(c.Lifts.eval()), 'porch': float(c.Porches.eval()), 'columns': c.Columns.eval()}}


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
# 3. fill_mat: colores de los elementos nuevos y rejilla de las placas solares
# ---------------------------------------------------------------------------
fp = comp.op('fill_mat_pixel')
t = fp.text
OLD1 = '''		else if (elem == 4 || elem == 5) col = uC8.rgb;
	}'''
NEW1 = '''		else if (elem == 4 || elem == 5 || elem == 9) col = uC8.rgb;
		else if (elem == 7) col = uC6.rgb;
		else if (elem == 8) col = uC5.rgb;
	}
	else if (elem == 8)
		col = glassC;'''
OLD2 = '''	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);'''
NEW2 = '''	if (elem == 8 && n.y > 0.3)
	{
		float g = min(abs(fract(vPos.x + 0.5) - 0.5), abs(fract(vPos.z / 0.9 + 0.5) - 0.5) * 0.9);   // celdas de ~1 m
		line = max(line, clamp(lw * 0.5 + 0.5 - g / mppS, 0.0, 1.0) * smoothstep(2.0, 4.0, 1.0 / mppS) * step(0.01, lw));
	}
	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);'''
OLD3 = '''	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)'''
NEW3 = '''	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)
	float mppS = max(max(fwidth(vPos.x), fwidth(vPos.z)), 1e-5);   // en superficies horizontales (placas)'''
done = 0
for a, b in ((OLD1, NEW1), (OLD2, NEW2), (OLD3, NEW3)):
	if b in t:
		done += 1
	elif t.count(a) == 1:
		t = t.replace(a, b)
		done += 1
	else:
		print('build3: AVISO, fill_mat_pixel no tiene el texto esperado:', a.strip()[:50])
fp.text = t

gt = comp.op('geo_data')
gt.cook(force=True)
gi = comp.op('geo_info')
print('build3: OK (%d/3 cambios de shader)  tris=%s edges=%s preset=%s' % (done, gi['tris', 1], gi['edges', 1], gi['preset', 1]))

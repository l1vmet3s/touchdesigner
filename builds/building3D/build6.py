# building3D — build6: correcciones antes del export (fase 6). Ejecutar DENTRO del COMP después de build5. Idempotente.
#
#   Rise sin restos: antes, todo lo que era «muro» (también el pretil y las tapas de cubierta) se aplastaba a la altura
#        del corte y dibujaba su contorno dentro del edificio; los tejados inclinados salían como superficies planas.
#        Ahora nada que empiece por encima del corte se dibuja, y la tapa de cada volumen (marcada en la geometría con
#        la altura de su base) baja al corte solo si el volumen ya ha empezado.
#   Parcela (Extras → Ground): losa Rectangle / Round bajo todo el edificio, con Margin, Height y Color; el Grow no
#        la toca (siempre a la vista) y la sombra del suelo se dibuja encima.
#   Escaleras nuevas (geo_script): incendios con rellanos en U, tramos de peldaños y barandillas de panel; caracol
#        con peldaños en abanico y barandilla en hélice. Solo donde caben: tramo recto, sin balcones, sin otro volumen.
#   Choques: balcones, lamas, columnas del porche, ascensores y escaleras se cortan o no se ponen donde caerían
#        dentro de otro volumen (o de las escaleras / ascensores ya colocados).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build6: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def getp(pg, name, kind, label):
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			print('build6: AVISO, %s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': pg.appendFloat, 'Menu': pg.appendMenu}[kind]
		tup = f(name, label=label)
	else:
		tup = p.tuplet
	for q in tup:
		q.label = label
	return tup, new

def num(pg, name, label, default, lo, hi, clamp=(True, False)):
	(p,), new = getp(pg, name, 'Float', label)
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

def pmenu(pg, name, label, names, labels, default):
	(p,), new = getp(pg, name, 'Menu', label)
	old = None if new else str(p.eval())
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	p.val = default if (new or old not in names) else old
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: Extras → Ground
# ---------------------------------------------------------------------------
P = comp.par
px = page('Extras')
g = pmenu(px, 'Ground', 'Ground', ['off', 'rect', 'round'], ['Off', 'Rectangle', 'Round'], 'off')
g.startSection = True
num(px, 'Groundmargin', 'Ground Margin (m)', 3.0, 0.0, 20.0, (True, False))
num(px, 'Groundheight', 'Ground Height (m)', 0.3, 0.05, 2.0, (True, False))
pmenu(px, 'Groundcolor', 'Ground Color', ['1', '2', '3', '4'], ['Color 1', 'Color 2', 'Color 3', 'Color 4'], '4')
for n in ('Groundmargin', 'Groundheight', 'Groundcolor'):
	P[n].enableExpr = "me.par.Ground != 'off'"

# ---------------------------------------------------------------------------
# 2. Geometría (escaleras, choques, parcela, tapas marcadas)
# ---------------------------------------------------------------------------
GEO = '''# geo_script: el edificio entero en numpy → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de las páginas Building / Facade / Roof / Extras (los lee con .eval() durante el cook).
#
# Filas:  [0, Rv) vértices del relleno: xyz + elemento (0 muro con ventanas, 1 cubierta, 2 losa de balcón,
#                 3 barandilla, 4 lama, 5 banda de forjado, 6 muro liso)
#                 7 objeto de azotea / columna, 8 placa solar, 9 detalle: tuberías, depósitos, antena, 10 parcela)
#         [Rv, 2Rv) normales: xyz + nº de volumen
#         [2Rv, 3Rv) fachada: u (m a lo largo del muro), código de ventana (+16 = planta baja comercial; −1 = tapa
#                 de un volumen, con u = su base: Rise la baja al corte si el volumen ya ha empezado),
#                 ancho de bahía (m), color (1–8)
#         [3Rv + 0·Re, +Re) aristas, extremo A: xyz + tipo (0 = viva, 1 = solo silueta, 2 = línea de planta,
#                 3 = borde de la tapa, con la base del volumen en la w de la normal 2: Rise lo baja al corte)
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

	def edge(self, a, b, kind, part, na, nb, elem=0, w=0.0):
		self.ea.append((a[0], a[1], a[2], kind))
		self.eb.append((b[0], b[1], b[2], part))
		self.n1.append((na[0], na[1], na[2], elem))
		self.n2.append((nb[0], nb[1], nb[2], w))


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
		  under=False, bottom=False, bbox=None, lid=False):
	"""Volumen extruido de una planta cerrada. Con wcode, los muros llevan (u, bahía) por tramo para las ventanas.
	floors = (lista de y) para las líneas de planta. lid: la tapa de arriba y su borde son la «tapa» del volumen
	(Rise los baja a la altura del corte; lo demás que queda por encima del corte no se dibuja)."""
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
		mesh.edge(A1, B1, 3 if lid else 0, part, segn[i], UP, elem, y0 if lid else 0.0)
		mesh.edge(A0, B0, 0, part, segn[i], DN, elem)
		for y in floors or ():
			mesh.edge((xa, y, za), (xb, y, zb), 2, part, segn[i], segn[i], elem)
	ca = (y0, -1, 1.0, slot) if lid else (0.0, 0, 1.0, slot)
	cb = (0.0, 0, 1.0, slot)
	for (a, b, c) in triangulate(pts):
		mesh.tri([(pts[k][0], y1, pts[k][1]) for k in (a, b, c)], (UP, UP, UP), cap, part, (ca, ca, ca))
		if under or bottom:
			mesh.tri([(pts[k][0], y0, pts[k][1]) for k in (a, c, b)], (DN, DN, DN), cap, part, (cb, cb, cb))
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
# Choques (fase 6): cada volumen conoce las plantas de los demás (y lo que ya se ha colocado fuera: escaleras,
# ascensores). Lo que va pegado a la fachada se corta, se mueve o no se pone donde caería dentro de otro volumen.
# ---------------------------------------------------------------------------
def seg_dist(pts, x, z):
	"""Distancia del punto (x, z) al contorno cerrado pts."""
	d = 1e9
	n = len(pts)
	for i in range(n):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		dx, dz = xb - xa, zb - za
		l2 = dx * dx + dz * dz
		t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((x - xa) * dx + (z - za) * dz) / l2))
		d = min(d, math.hypot(x - xa - dx * t, z - za - dz * t))
	return d


def ent(pts, y0, y1, pad=0.0):
	xs = [q[0] for q in pts]
	zs = [q[1] for q in pts]
	return {'pts': pts, 'y0': y0, 'y1': y1, 'pad': pad, 'bb': (min(xs), max(xs), min(zs), max(zs))}


def near(e, x, z, mm):
	b = e['bb']
	if x < b[0] - mm or x > b[1] + mm or z < b[2] - mm or z > b[3] + mm:
		return False
	return pip(e['pts'], x, z) or (mm > 0.0 and seg_dist(e['pts'], x, z) < mm)


def others(ctx, k, y0, y1, own=False):
	"""Lo que puede chocar entre y0 e y1: [(entrada, margen extra)]. El propio volumen solo con own."""
	out = []
	for j, e in enumerate(ctx['fps']):
		if (j == k and not own) or e['y1'] <= y0 + 1e-4 or e['y0'] >= y1 - 1e-4:
			continue
		out.append((e, 0.0 if j == k else e['pad']))
	for e in ctx['occ']:
		if e['y1'] > y0 + 1e-4 and e['y0'] < y1 - 1e-4:
			out.append((e, 0.0))
	return out


def hit(lst, x, z, mm):
	return any(near(e, x, z, mm + extra) for e, extra in lst)


def straight(poly):
	(xa, za), (xb, zb) = poly[0], poly[-1]
	L = math.hypot(xb - xa, zb - za)
	if L < 1e-6:
		return False
	return all(abs((q[0] - xa) * (zb - za) - (q[1] - za) * (xb - xa)) / L < 0.05 for q in poly[1:-1])


def local(pp, t, nn):
	"""(a a lo largo, o hacia fuera) → (x, z) del mundo."""
	return lambda a, o: (pp[0] + t[0] * a + nn[0] * o, pp[1] + t[2] * a + nn[2] * o)


def rect_free(lst, L2W, a0, a1, o0, o1, mm):
	"""¿Libre el rectángulo local [a0, a1] × [o0, o1]? (muestras cada ~0,5 m)"""
	na = max(2, int((a1 - a0) / 0.5) + 1)
	no = max(2, int((o1 - o0) / 0.5) + 1)
	for i in range(na):
		a = a0 + (a1 - a0) * i / (na - 1)
		for j in range(no):
			o = o0 + (o1 - o0) * j / (no - 1)
			x, z = L2W(a, o)
			if hit(lst, x, z, mm):
				return False
	return True


def free_spans(lst, poly, u, s0, s1, outs, mm, minlen=0.6):
	"""Trozos libres de [s0, s1] a lo largo de la fachada (probando a varias distancias hacia fuera)."""
	if s1 - s0 < minlen:
		return []
	n = max(2, int((s1 - s0) / 0.2) + 1)
	ss = [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]
	ok = []
	for s in ss:
		pp, t, nn = point_on(poly, u, s)
		ok.append(not any(hit(lst, pp[0] + nn[0] * o, pp[1] + nn[2] * o, mm) for o in outs))
	out, i = [], 0
	h = (s1 - s0) / (n - 1) * 0.5
	while i < n:
		if not ok[i]:
			i += 1
			continue
		j = i
		while j + 1 < n and ok[j + 1]:
			j += 1
		a = ss[i] if i == 0 else ss[i] - h + 0.05
		b = ss[j] if j == n - 1 else ss[j] + h - 0.05
		if b - a >= minlen:
			out.append((a, b))
		i = j + 1
	return out


def free_heights(lst, x, z, y0, y1, mm):
	"""Tramos de altura libres en (x, z): [y0, y1] menos la altura de lo que hay ahí."""
	iv = [(y0, y1)]
	for e, extra in lst:
		if not near(e, x, z, mm + extra):
			continue
		nv = []
		for a, b in iv:
			if e['y1'] <= a or e['y0'] >= b:
				nv.append((a, b))
				continue
			if e['y0'] > a:
				nv.append((a, e['y0']))
			if e['y1'] < b:
				nv.append((e['y1'], b))
		iv = nv
	return iv


# ---------------------------------------------------------------------------
# Piezas limpias: muro fino a lo largo de una polilínea y perfil extruido (tramo de escalera)
# ---------------------------------------------------------------------------
def thin_wall(mesh, pl, th, y0, y1, part, slot, elem):
	"""Panel de grueso th a lo largo de la polilínea pl (x, z): un solo volumen, sin cruces en las esquinas."""
	segn = seg_normals(pl, False)
	A = offset(pl, False, th * 0.5, segn)
	B = offset(pl, False, -th * 0.5, segn)
	poly = A + B[::-1]
	if _area(poly) < 0:
		poly = poly[::-1]
	prism(mesh, poly, [False] * len(poly), y0, y1, part, slot, elem=elem, cap=elem)


def extrude(mesh, prof, W3, o0, o1, elem, part, slot):
	"""Perfil cerrado prof [(s, y)] (sin cruces) extruido de o0 a o1. W3(s, y, o) → punto del mundo; la normal
	del perfil se pasa al mundo con las mismas direcciones (s y o en horizontal, y arriba)."""
	if _area(prof) < 0:
		prof = prof[::-1]
	n = len(prof)
	att = (0.0, 0, 1.0, slot)
	p0, ps, po = W3(0.0, 0.0, 0.0), W3(1.0, 0.0, 0.0), W3(0.0, 0.0, 1.0)
	ds = _unit(_sub(ps, p0))
	do = _unit(_sub(po, p0))
	nO0 = (-do[0], -do[1], -do[2])
	for a, b, c in triangulate(prof):
		mesh.tri([W3(prof[i][0], prof[i][1], o0) for i in (a, b, c)], (nO0, nO0, nO0), elem, part, (att, att, att))
		mesh.tri([W3(prof[i][0], prof[i][1], o1) for i in (a, c, b)], (do, do, do), elem, part, (att, att, att))
	fn = []
	for i in range(n):
		(sa, ya), (sb, yb) = prof[i], prof[(i + 1) % n]
		l = math.hypot(sb - sa, yb - ya) or 1.0
		ns, ny = (yb - ya) / l, -(sb - sa) / l                 # hacia fuera (perfil antihorario)
		fn.append(_unit((ds[0] * ns, ny, ds[2] * ns)))
	for i in range(n):
		j = (i + 1) % n
		(sa, ya), (sb, yb) = prof[i], prof[j]
		q = (W3(sa, ya, o0), W3(sb, yb, o0), W3(sb, yb, o1), W3(sa, ya, o1))
		f = fn[i]
		mesh.quad(q[0], q[1], q[2], q[3], f, f, f, f, elem, part, att, att, att, att)
		mesh.edge(q[0], q[1], 0, part, f, nO0, elem)
		mesh.edge(q[3], q[2], 0, part, f, do, elem)
		g = fn[i - 1]
		if g[0] * f[0] + g[1] * f[1] + g[2] * f[2] < 0.9995:
			mesh.edge(q[0], q[3], 0, part, g, f, elem)


# ---------------------------------------------------------------------------
# Exteriores: escalera de incendios, escalera de caracol, ascensor de cristal, porche con columnas
# ---------------------------------------------------------------------------
FS_W, FS_P, FS_D = 4.2, 0.8, 1.3                               # escalera de incendios: ancho, rellano de los extremos, fondo


def fire_stairs(mesh, L2W, k0, k1, fh, part, slot):
	"""Rellanos en U en cada planta (k0 … k1) y un tramo de peldaños entre cada dos, en zigzag por el carril de
	fuera; barandillas de panel. Plantillas par / impar repetidas planta a planta."""
	hw, hp = FS_W * 0.5, FS_W * 0.5 - FS_P
	land = [(-hw, 0.05), (hw, 0.05), (hw, FS_D), (hp, FS_D), (hp, 0.66), (-hp, 0.66), (-hp, FS_D), (-hw, FS_D)]
	land = [L2W(a, o) for a, o in land]
	if _area(land) < 0:
		land = land[::-1]
	n = max(6, int(round(fh / 0.26)))
	r, Lr = fh / n, 2.0 * hp
	g = Lr / n
	ys = 0.14
	prof = [(0.0, ys)]
	for i in range(n):
		prof += [(i * g, ys + (i + 1) * r), ((i + 1) * g, ys + (i + 1) * r)]
	prof += [(Lr, ys + fh - 1.5 * r), (1.5 * g, ys)]

	def landing(tm):
		prism(tm, land, [False] * len(land), 0.0, 0.14, part, slot, elem=E_SLAB, cap=E_SLAB)
		for sg in (-1.0, 1.0):
			thin_wall(tm, [L2W(sg * hp, FS_D - 0.02), L2W(sg * (hw - 0.02), FS_D - 0.02), L2W(sg * (hw - 0.02), 0.05)],
					  0.04, 0.14, 1.05, part, slot, E_RAIL)
	tm = {}
	for par_ in (0, 1):
		t_ = Mesh()
		landing(t_)
		sg = 1.0 if par_ == 0 else -1.0
		a_lo = -sg * hp
		o_r = 1.235 if par_ == 0 else 1.195

		def W3(s, y, o, a_lo=a_lo, sg=sg):
			x, z = L2W(a_lo + sg * s, o)
			return (x, y, z)
		extrude(t_, prof, W3, 0.68, 1.16, E_SLAB, part, slot)
		b0, b1 = W3(0.0, ys + 0.1, o_r - 0.015), W3(Lr, ys + fh + 0.1, o_r - 0.015)
		c0, c1 = W3(0.0, ys + 0.1, o_r + 0.015), W3(Lr, ys + fh + 0.1, o_r + 0.015)
		up = lambda q: (q[0], q[1] + 0.9, q[2])
		bot, top_ = [b0, b1, c1, c0], [up(b0), up(b1), up(c1), up(c0)]
		polyhedron(t_, [bot, top_] + [[bot[j], bot[(j + 1) % 4], top_[(j + 1) % 4], top_[j]] for j in range(4)],
				   E_RAIL, part, slot)
		tm[par_] = t_
	ks = list(range(k0, k1))
	mesh.repeat(tm[0], [k * fh for k in ks if k % 2 == 0])
	mesh.repeat(tm[1], [k * fh for k in ks if k % 2 == 1])
	t_ = Mesh()
	landing(t_)
	mesh.repeat(t_, [k1 * fh])


SP_R = 1.35


def spiral(mesh, x, z, y0, y1, fh, part, slot):
	"""Escalera de caracol exenta: mástil, 12 peldaños en abanico por planta (una vuelta) y barandilla en hélice."""
	lathe(mesh, x, z, y0, [(0.12, 0.0), (0.12, y1 - y0 + 1.0)], 8, E_DETAIL, part, slot)
	n = 12
	t = Mesh()
	for i in range(n):
		a0 = 2 * math.pi * i / n
		a1 = a0 + 2 * math.pi / n * 0.97
		pts = [(x + 0.12 * math.cos(a0), z + 0.12 * math.sin(a0))]
		pts += [(x + SP_R * math.cos(a0 + (a1 - a0) * j / 2), z + SP_R * math.sin(a0 + (a1 - a0) * j / 2)) for j in range(3)]
		pts += [(x + 0.12 * math.cos(a1), z + 0.12 * math.sin(a1))]
		if _area(pts) < 0:
			pts = pts[::-1]
		yy = (i + 1) * fh / n
		prism(t, pts, [False] * len(pts), yy - 0.07, yy, part, slot, elem=E_SLAB, cap=E_SLAB)
	m = 24
	R = SP_R + 0.03
	ang = lambda j: 2 * math.pi * j / m
	P = lambda j, h: (x + R * math.cos(ang(j)), fh * j / m + h, z + R * math.sin(ang(j)))
	for j in range(m):
		nr0 = (math.cos(ang(j)), 0.0, math.sin(ang(j)))
		nr1 = (math.cos(ang(j + 1)), 0.0, math.sin(ang(j + 1)))
		u0, u1 = R * ang(j), R * ang(j + 1)
		a0_, a1_ = (u0, 0, 1.0, slot), (u1, 0, 1.0, slot)
		lo0, lo1, hi1, hi0 = P(j, fh / n + 0.1), P(j + 1, fh / n + 0.1), P(j + 1, fh / n + 1.0), P(j, fh / n + 1.0)
		t.quad(lo0, lo1, hi1, hi0, nr0, nr1, nr1, nr0, E_RAIL, part, a0_, a1_, a1_, a0_)
		t.edge(hi0, hi1, 0, part, nr0, UP, E_RAIL)
		t.edge(lo0, lo1, 0, part, nr0, DN, E_RAIL)
	nf = int(round((y1 - y0) / fh))
	mesh.repeat(t, [y0 + k * fh for k in range(nf)])


def lift(mesh, L2W, f0, f1, fh, part):
	h = 1.3
	pts = [L2W(-h, 0.0), L2W(h, 0.0), L2W(h, 2.4), L2W(-h, 2.4)]
	if _area(pts) < 0:
		pts = pts[::-1]
	prism(mesh, pts, [False] * 4, f0 * fh, (f1 + 1) * fh, part, 2, elem=E_WALL, cap=E_ROOF, wcode=7, bay_t=2.6, lid=True)
	return pts


def porch(mesh, m, pts, sm, fc, part, p, columns, lst):
	"""Planta baja retranqueada con columnas en el perímetro (soportales). La planta de arriba ya lleva su techo.
	Sin columnas donde caerían dentro de otro volumen."""
	fh = p['fh']
	segn = seg_normals(pts, True)
	inner = offset(pts, True, -1.8, segn)
	if _area(inner) <= 0:
		return False
	prism(mesh, inner, sm, 0.0, fh, part, fc['slot'], elem=E_WALL, wcode=7, bay_t=fc['bay'], lid=True)
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx] + ([pts[idx[0]]] if closed else [])
		u = arclen(poly, False)
		L = u[-1]
		nb = max(1, int(round(L / fc['bay'])))
		for b in range(0, nb + (0 if closed else 1)):
			pp, t, nn = point_on(poly, u, min(L, b * L / nb))
			c = (pp[0] - nn[0] * 0.35, pp[1] - nn[2] * 0.35)
			if hit(lst, c[0], c[1], 0.35):
				continue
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


def world_fp(m):
	pts, sm = footprint(m['shape'], m['w'], m['d'], m['sp'])
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	return [(m['x'] + x * cr - z * sr, m['z'] + x * sr + z * cr) for x, z in pts], sm


def balcony_span(mesh, poly, u, s0, s1, dep, part, slot):
	sub = sub_polyline(poly, u, s0, s1)
	ss = [True] * len(sub)
	ss[0] = ss[-1] = False
	band(mesh, sub, False, ss, 0.0, dep, 0.0, 0.2, part, slot, E_SLAB)
	band(mesh, sub, False, ss, dep - 0.06, dep, 0.2, 1.1, part, slot, E_RAIL)
	for s in (s0, s1):                                          # barandillas laterales
		pp, t, nn = point_on(poly, u, s)
		sg = 1.0 if s == s0 else -1.0
		q = (pp[0] + t[0] * 0.03 * sg, pp[1] + t[2] * 0.03 * sg)
		box_at(mesh, q, t, nn, 0.06, 0.0, dep, 0.2, 1.1, part, slot, E_RAIL)


def dress(mesh, m, fc, part, p, bbox, ctx):
	"""Volumen + su fachada + sus exteriores, sin meterse en los demás volúmenes (ctx)."""
	f = p['facade']
	fh = p['fh']
	pts, sm = ctx['fps'][part]['pts'], ctx['fps'][part]['sm']
	f0, f1 = int(m['f0']), int(m['f1'])
	y0, y1 = f0 * fh, f1 * fh
	floors = [k * fh for k in range(f0 + 1, f1)] if p['floor_lines'] and not fc['bands'] else None
	ex = p['_ex'][part]
	slot = fc['slot']
	py0 = y0
	if ex['porch'] and f0 == 0 and porch(mesh, m, pts, sm, fc, part, p, p['extras']['columns'], others(ctx, part, 0.0, fh)):
		py0 = fh                                                # soportales: el volumen empieza en la planta 1
	prism(mesh, pts, sm, py0, y1, part, slot, elem=E_WALL if fc['wcode'] else E_PLAIN, wcode=fc['wcode'],
		  bay_t=fc['bay'], floors=floors, under=m.get('under') or py0 > y0, bbox=bbox, lid=True)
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
	# exteriores primero (los balcones y lamas de después ya los ven): en lados rectos y libres, sin balcones
	r = ex['r']
	bfaces = faces if fc['balc'] else []
	pool = [r_ for r_ in rs if r_ not in bfaces and not r_[2] and straight(r_[0]) and r_[3][-1] >= 3.0]
	pool.sort(key=lambda r_: (r_ in faces, -r_[3][-1]))         # primero los lados cortos (las fachadas largas lucen)
	fracs = [0.5, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88]
	if ex['fire'] and pool:
		k0, k1 = max(f0, 1), f1 - 1
		done = False
		for poly, smr, closed, u in (pool if k1 - k0 >= 1 else []):
			L = u[-1]
			if L < FS_W + 0.6:
				continue
			lst = others(ctx, part, k0 * fh - 0.1, k1 * fh + 1.2, own=True)
			for fr in fracs:
				s = max(FS_W * 0.5 + 0.3, min(L - FS_W * 0.5 - 0.3, L * fr))
				pp, t, nn = point_on(poly, u, s)
				L2W = local(pp, t, nn)
				if not rect_free(lst, L2W, -FS_W * 0.5 - 0.1, FS_W * 0.5 + 0.1, 0.3, FS_D + 0.15, 0.15):
					continue
				fire_stairs(mesh, L2W, k0, k1, fh, part, slot)
				rect = [L2W(-FS_W * 0.5, 0.0), L2W(FS_W * 0.5, 0.0), L2W(FS_W * 0.5, FS_D + 0.1), L2W(-FS_W * 0.5, FS_D + 0.1)]
				ctx['occ'].append(ent(rect, k0 * fh, k1 * fh + 1.2))
				for x_, z_ in rect:
					bbox[0] = min(bbox[0], x_); bbox[3] = max(bbox[3], x_)
					bbox[2] = min(bbox[2], z_); bbox[5] = max(bbox[5], z_)
				done = True
				break
			if done:
				break
	if ex['lift'] and pool:
		done = False
		lst = others(ctx, part, y0, (f1 + 1) * fh, own=True)
		for poly, smr, closed, u in pool:
			L = u[-1]
			for fr in fracs:
				s = max(1.6, min(L - 1.6, L * fr))
				pp, t, nn = point_on(poly, u, s)
				L2W = local(pp, t, nn)
				if L < 3.2 or not rect_free(lst, L2W, -1.45, 1.45, 0.3, 2.6, 0.15):
					continue
				rect = lift(mesh, L2W, f0, f1, fh, part)
				ctx['occ'].append(ent(rect, y0, (f1 + 1) * fh))
				for x_, z_ in rect:
					bbox[0] = min(bbox[0], x_); bbox[3] = max(bbox[3], x_)
					bbox[2] = min(bbox[2], z_); bbox[5] = max(bbox[5], z_)
				bbox[4] = max(bbox[4], (f1 + 1) * fh)
				done = True
				break
			if done:
				break
	if ex['spiral']:
		cand = list(rs)
		cand.sort(key=lambda r_: (r_ in faces, -r_[3][-1]))
		o = SP_R + 0.4 + (f['balc_depth'] if fc['balc'] else 0.0) + (f['fin_depth'] if fc['fins'] else 0.0)
		lst = others(ctx, part, y0, y1 + 1.0, own=True)
		done = False
		for poly, smr, closed, u in cand:
			L = u[-1]
			for fr in ((0.12, 0.88, 0.3, 0.7, 0.5) if r.random() < 0.5 else (0.88, 0.12, 0.7, 0.3, 0.5)):
				pp, t, nn = point_on(poly, u, L * fr)
				cx, cz = pp[0] + nn[0] * o, pp[1] + nn[2] * o
				ring = [(cx, cz)] + [(cx + (SP_R + 0.2) * math.cos(a), cz + (SP_R + 0.2) * math.sin(a))
									 for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
				if any(hit(lst, x_, z_, 0.1) for x_, z_ in ring):
					continue
				spiral(mesh, cx, cz, y0, y1, fh, part, slot)
				ctx['occ'].append(ent(ring[1:], y0, y1 + 1.0))
				bbox[0] = min(bbox[0], cx - SP_R - 0.2); bbox[3] = max(bbox[3], cx + SP_R + 0.2)
				bbox[2] = min(bbox[2], cz - SP_R - 0.2); bbox[5] = max(bbox[5], cz + SP_R + 0.2)
				done = True
				break
			if done:
				break
	# balcones: por planta, solo donde no hay otro volumen (ni escaleras); plantas con los mismos vecinos, una plantilla
	if fc['balc']:
		dep = f['balc_depth']
		outs = (0.08, dep * 0.5, dep + 0.05)
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			xs = [q[0] for q in poly]
			zs = [q[1] for q in poly]
			fb = (min(xs) - dep - 1.0, max(xs) + dep + 1.0, min(zs) - dep - 1.0, max(zs) + dep + 1.0)
			groups = {}
			for k in range(f0 + 1, f1):
				lst = [(e, ex_) for e, ex_ in others(ctx, part, k * fh, k * fh + 1.2)
					   if not (e['bb'][1] + ex_ < fb[0] or e['bb'][0] - ex_ > fb[1] or e['bb'][3] + ex_ < fb[2] or e['bb'][2] - ex_ > fb[3])]
				key = (tuple(id(e) for e, _ in lst), k % 2)
				groups.setdefault(key, (lst, []))[1].append(k * fh)
			for (sig, par_), (lst, ys) in groups.items():
				tm = Mesh()
				if fc['balc'] == 'continuous' or closed:
					if closed and not lst:
						band(tm, poly[:-1], True, smr[:-1], 0.0, dep, 0.0, 0.2, part, slot, E_SLAB)
						band(tm, poly[:-1], True, smr[:-1], dep - 0.06, dep, 0.2, 1.1, part, slot, E_RAIL)
						mesh.repeat(tm, ys)
						continue
					e0 = 0.0 if closed else min(0.4, L * 0.05)
					spans = [(e0, L - e0)]
				else:
					spans = []
					for b in range(nb):
						if fc['balc'] == 'staggered' and (b + par_) % 2:
							continue
						spans.append((b * bw + bw * 0.12, (b + 1) * bw - bw * 0.12))
				for s0, s1 in spans:
					for a_, b_ in (free_spans(lst, poly, u, s0, s1, outs, 0.15) if lst else [(s0, s1)]):
						balcony_span(tm, poly, u, a_, b_, dep, part, slot)
				mesh.repeat(tm, ys)
	if fc['fins']:
		fd = f['fin_depth']
		fy0 = y0 + (fh if f0 == 0 else 0.0)
		lst = others(ctx, part, fy0, y1)
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			for b in range(0 if closed else 1, nb):
				pp, t, nn = point_on(poly, u, b * bw)
				q = (pp[0] + nn[0] * fd * 0.5, pp[1] + nn[2] * fd * 0.5)
				for a_, b_ in free_heights(lst, q[0], q[1], fy0, y1, fd * 0.5 + 0.12):
					if b_ - a_ >= fh * 0.5:
						box_at(mesh, pp, t, nn, 0.22, 0.0, fd, a_, b_, part, slot, E_FIN)
	return pts, sm


E_GROUND = 10


def ground_plot(mesh, ms, ctx, p, bbox, part):
	"""Parcela: losa bajo todo el edificio (Rectangle o Round), Margin alrededor de todo lo que hay en planta."""
	g = p['ground']
	if g['shape'] == 'off' or not ms:
		return
	mg, h = g['margin'], g['height']
	lo_x, hi_x, lo_z, hi_z = bbox[0] - mg, bbox[3] + mg, bbox[2] - mg, bbox[5] + mg
	if g['shape'] == 'round':
		cx, cz = 0.5 * (bbox[0] + bbox[3]), 0.5 * (bbox[2] + bbox[5])
		R = 0.0
		for e in ctx['fps'] + ctx['occ']:
			for x, z in e['pts']:
				R = max(R, math.hypot(x - cx, z - cz) + e.get('pad', 0.0))
		R += mg
		pts = [(cx + R * math.cos(a), cz + R * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 64, endpoint=False)]
		sm = [True] * 64
		lo_x, hi_x, lo_z, hi_z = cx - R, cx + R, cz - R, cz + R
	else:
		pts = [(lo_x, lo_z), (hi_x, lo_z), (hi_x, hi_z), (lo_x, hi_z)]
		sm = [False] * 4
	if _area(pts) < 0:
		pts, sm = pts[::-1], sm[::-1]
	prism(mesh, pts, sm, -h, 0.0, part, g['slot'], elem=E_GROUND, cap=E_GROUND)
	bbox[0], bbox[3] = min(bbox[0], lo_x), max(bbox[3], hi_x)
	bbox[2], bbox[5] = min(bbox[2], lo_z), max(bbox[5], hi_z)
	bbox[1] = min(bbox[1], -h)


def build(p):
	ms, preset = compose(p)
	fc = facades(ms, p)
	p['_ex'] = extras(ms, p)
	mesh = Mesh()
	bbox = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]
	fh_ = p['fh']
	fd = p['facade']
	fps = []
	for k, m in enumerate(ms):
		pts, sm = world_fp(m)
		pad = max(fd['balc_depth'] if fc[k]['balc'] else 0.0, fd['fin_depth'] if fc[k]['fins'] else 0.0)
		e = ent(pts, m['f0'] * fh_, m['f1'] * fh_ + 1.0, pad)
		e['sm'] = sm
		fps.append(e)
	ctx = {'fps': fps, 'occ': []}
	WP = []
	for k, m in enumerate(ms):
		WP.append(dress(mesh, m, fc[k], k, p, bbox, ctx))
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
	ground_plot(mesh, ms, ctx, p, bbox, len(ms))
	return mesh, bbox, preset, len(ms)


def params(comp):
	c = comp.par
	return {'preset': c.Preset.eval(), 'seed': int(c.Seed.eval()) + reroll(comp), 'floors': int(c.Floors.eval()),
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
					   'lift': float(c.Lifts.eval()), 'porch': float(c.Porches.eval()), 'columns': c.Columns.eval()},
			'ground': ground_params(comp)}


def ground_params(comp):
	c = comp.par
	g = getattr(c, 'Ground', None)
	if g is None:
		return {'shape': 'off', 'margin': 0.0, 'height': 0.3, 'slot': 4}
	return {'shape': g.eval(), 'margin': float(c.Groundmargin.eval()), 'height': float(c.Groundheight.eval()),
			'slot': int(c.Groundcolor.eval())}


def reroll(comp):
	"""Reroll Each Cycle (Grow): nº de ciclo escrito en grow_state solo cuando cambia (1 recálculo por ciclo)."""
	t = comp.op('grow_state')
	try:
		return int(t[0, 0].val) * 7919
	except Exception:
		return 0


def pack(mesh):
	vp, vn, va, ea, eb, n1, n2 = mesh.arrays()
	nv, ne = len(vp), len(ea)
	rv, re = rows(nv), rows(ne)
	img = np.zeros((3 * rv + 4 * re + 1, W, 4), dtype=np.float32)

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
	# volúmenes (Grow): texel k = (base, orden, centro x, centro z); orden por base y nº. Puntos de interés (Tour)
	part = vn[:, 3].astype(np.int32) if nv else np.zeros(0, np.int32)
	n = min(int(part.max()) + 1 if nv else 0, W)
	info, poi = [], []
	vols = []
	for k in range(n):
		sel = part == k
		if not sel.any():
			info.append((0.0, 0.0, 0.0, 0.0))
			continue
		q = vp[sel, :3]
		lo, hi = q.min(axis=0), q.max(axis=0)
		cx, cz = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[2] + hi[2])
		info.append((float(lo[1]), 0.0, float(cx), float(cz)))
		if lo[1] < -0.01:
			continue                                           # parcela: siempre a la vista
		vols.append(k)
		poi.append((float(cx), float(hi[1]), float(cz)))
		poi.append((float(cx), float(0.5 * (lo[1] + hi[1])), float(hi[2])))
	order = sorted(vols, key=lambda k: (round(info[k][0], 2), k))
	for r, k in enumerate(order):
		info[k] = (info[k][0], float(r), info[k][2], info[k][3])
	if n:
		img[3 * rv + 4 * re, :n] = np.asarray(info, dtype=np.float32)
	return img, nv // 3, ne, rv, re, len(vols), poi


# ---------------------------------------------------------------------------
# Recálculo sin tirones: un hilo calcula build + pack con los pars ya leídos (Rebuild Smooth) y geo_poll (Execute,
# encendido solo mientras hay trabajo) lo aplica al terminar. Mientras, se sigue viendo el edificio anterior. Con el
# hilo trabajando, el intervalo de cambio de Python baja a 0,5 ms para que TouchDesigner no espere (0 frames perdidos).
# Reroll Each Cycle: el edificio de la vuelta siguiente se precalcula y el cambio solo copia la textura.
# El estado vive en sys (no en el storage, que se guardaría en el .toe); la clave lleva _VER (nuevo al recargar el código).
# ---------------------------------------------------------------------------
import sys
import threading

CACHE_N = 3
SWITCH = 0.0005
_ST = sys.__dict__.setdefault('_building3d_geo', {})
_VER = '%08x:' % random.getrandbits(32)          # cambia al recargar este código: invalida la caché


def compute(p):
	mesh, bbox, preset, nm = build(p)
	img, nt, ne, rv, re, nparts, poi = pack(mesh)
	return {'img': img, 'nt': nt, 'ne': ne, 'rv': rv, 're': re, 'nparts': nparts, 'poi': poi, 'bbox': bbox,
			'preset': preset, 'nm': nm}


def _state(comp):
	return _ST.setdefault(comp.path, {'cache': [], 'job': None, 'queue': [], 'last': None, 'sw': None})


def _get(st, key):
	for k, r in st['cache']:
		if k == key:
			return r
	return None


def _put(st, key, res, keep=None):
	"""Caché de CACHE_N resultados; nunca se descarta el que está en pantalla (keep)."""
	c = [(k, r) for k, r in st['cache'] if k != key] + [(key, res)]
	while len(c) > CACHE_N:
		j = next((n for n, (k, _) in enumerate(c) if k != keep and k != key), 0)
		c.pop(j)
	st['cache'] = c


def _run(job):
	try:
		job['res'] = compute(job['p'])
	except Exception as e:
		job['err'] = repr(e)
	job['done'] = True


def _start(comp, st):
	while st['job'] is None and st['queue']:
		key, p = st['queue'].pop(0)
		if _get(st, key) is not None:
			continue
		if st['sw'] is None:
			st['sw'] = sys.getswitchinterval()
			sys.setswitchinterval(SWITCH)
		job = {'key': key, 'p': p, 'done': False}
		st['job'] = job
		threading.Thread(target=_run, args=(job,), daemon=True).start()
		pl = comp.op('geo_poll')
		if pl is not None and not pl.par.active.eval():
			pl.par.active = True


def _request(comp, st, key, p, front):
	if _get(st, key) is not None or (st['job'] is not None and st['job']['key'] == key):
		return
	st['queue'] = [(k, q) for k, q in st['queue'] if k != key]
	if front:
		st['queue'].insert(0, (key, p))
	else:
		st['queue'].append((key, p))
	_start(comp, st)


def poll(comp):
	"""geo_poll, al inicio de cada frame mientras hay trabajo: aplica lo terminado y se apaga al acabar."""
	st = _state(comp)
	job = st['job']
	if job is not None and job['done']:
		st['job'] = None
		if 'res' in job:
			_put(st, job['key'], job['res'], st['last'])
			comp.op('geo_data').cook(force=True)
		else:
			print('geo_data: AVISO', job.get('err'))
		_start(comp, st)
	if st['job'] is None and not st['queue']:
		if st['sw'] is not None:
			sys.setswitchinterval(st['sw'])
			st['sw'] = None
		pl = comp.op('geo_poll')
		if pl is not None:
			pl.par.active = False


def next_params(comp, p):
	"""Reroll Each Cycle (Loop o Audio Hit): los pars de la vuelta siguiente (reroll() suma 7919 por vuelta)."""
	c = comp.par
	g = getattr(c, 'Growtrigger', None)
	if g is not None and g.eval() in ('loop', 'hit') and c.Reroll.eval():
		q = dict(p)
		q['seed'] = p['seed'] + 7919
		return q
	return None


def apply(scriptOp, comp, res):
	scriptOp.copyNumpyArray(res['img'])
	rv, re = res['rv'], res['re']
	t = comp.op('geo_info')
	new = [['tris', str(res['nt'])], ['edges', str(res['ne'])], ['rv', str(rv)], ['re', str(re)], ['volumes', str(res['nm'])],
		   ['preset', res['preset']], ['parts', str(res['nparts'])], ['rp', str(3 * rv + 4 * re)]]
	new += [[k, '%.4f' % v] for k, v in zip(('minx', 'miny', 'minz', 'maxx', 'maxy', 'maxz'), res['bbox'])]
	st = _state(comp)
	if st.get('info_rows') != new:
		t.clear()                                              # sin leer sus celdas ni el storage: bucle de cocinado
		t.appendRows(new)
		st['info_rows'] = new
	tp = comp.op('geo_poi')
	if tp is not None:
		txt = ''.join(chr(9).join('%.3f' % v for v in q) + chr(10) for q in res['poi'])
		if st.get('poi_txt') != txt:
			tp.text = txt                                      # sin leer tp.text: crearía una dependencia (recálculo cada frame)
			st['poi_txt'] = txt


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = params(comp)
	ver = _VER
	key = ver + repr(p)
	st = _state(comp)
	rb = getattr(comp.par, 'Rebuildmode', None)
	smooth = rb is None or rb.eval() == 'smooth'
	res = _get(st, key)
	old = _get(st, st['last']) if st['last'] is not None else None
	if res is None and (not smooth or old is None):
		res = compute(p)                                       # Instant, o la primera vez (carga en frío)
		_put(st, key, res, st['last'])
	if res is not None:
		apply(scriptOp, comp, res)
		st['last'] = key
	else:
		scriptOp.copyNumpyArray(old['img'])                    # sigue el anterior hasta que termine el hilo
		_request(comp, st, key, p, True)
	nq = next_params(comp, p)
	if nq is not None:
		_request(comp, st, ver + repr(nq), nq, False)
	return
'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Shaders: Rise baja solo la tapa; la parcela (elemento 10) fuera del crecimiento y de la sombra propia
# ---------------------------------------------------------------------------
NL = chr(10)
SHELL_OLD = ('		bool shell = elem == 0 || elem == 1 || elem == 4 || elem == 6;' + NL +
			 '		if (!shell && minY > H - 1e-3) return false;')
SHELL_NEW = ('		if (minY > H - 1e-3) return false;    // fase 6: nada por encima del corte (la tapa lleva la base de su volumen)')
M0_OLD = '	if (m == 0) return true;'
M0_NEW = '	if (m == 0 || elem == 10) return true;                  // parcela: siempre a la vista'

def patch(dat, pairs, tag):
	t = dat.text
	for old, new in pairs:
		if new in t:
			continue
		if t.count(old) != 1:
			print('build6: AVISO, %s: no encuentro %r' % (tag, old[:60]))
			continue
		t = t.replace(old, new)
	dat.text = t

FILL_CALL = ('	bool vis = Grow(Q, off, int(N.w + 0.5), minY, int(P.w + 0.5), true);',
			 '	bool vis = Grow(Q, off, int(N.w + 0.5), A.y < -0.5 ? A.x : minY, int(P.w + 0.5), true);   // tapa: su base')
for name in ('fill_mat_vertex', 'shadow_mat_vertex'):
	patch(comp.op(name), [(SHELL_OLD, SHELL_NEW), (M0_OLD, M0_NEW), FILL_CALL], name)
patch(comp.op('edges_mat_vertex'), [
	(SHELL_OLD, SHELL_NEW), (M0_OLD, M0_NEW),
	('	bool vis = Grow(a, oa, int(B.w + 0.5), minY, int(N1.w + 0.5), false);' + NL +
	 '	vis = vis && Grow(b, ob, int(B.w + 0.5), minY, int(N1.w + 0.5), false);',
	 '	float gY = kind == 3 ? texelFetch(sGeo, ci + ivec2(0, 3 * Re), 0).w : minY;   // borde de tapa: la base de su volumen' + NL +
	 '	bool vis = Grow(a, oa, int(B.w + 0.5), gY, int(N1.w + 0.5), false);' + NL +
	 '	vis = vis && Grow(b, ob, int(B.w + 0.5), gY, int(N1.w + 0.5), false);'),
	('	if (gm == 2 && vis)' + NL, '	if (gm == 2 && vis && int(N1.w + 0.5) != 10)' + NL)], 'edges_mat_vertex')
patch(comp.op('fill_mat_pixel'), [
	('	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0) discard;',
	 '	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0 && int(vF.x + 0.5) != 10) discard;'),
	('	if (uShadow.x > 0.5)' + NL, '	if (uShadow.x > 0.5 && elem != 10)              // la parcela la sombrea el suelo' + NL)],
	'fill_mat_pixel')
patch(comp.op('ground_mat_vertex'), [
	('vec3(uGround.x + t.x * 2.0 * uGround.w, 0.0, uGround.z + t.y * 2.0 * uGround.w)',
	 'vec3(uGround.x + t.x * 2.0 * uGround.w, uGround.y, uGround.z + t.y * 2.0 * uGround.w)')], 'ground_mat_vertex')

# suelo de la sombra: encima de la parcela (y = 2 cm) y dibujado al final (sobre la parcela ya pintada)
UT = '''# ---- fase 6: parcela ----
def ground_y(comp):
	g = getattr(comp.par, 'Ground', None)
	return 0.02 if (g is not None and g.eval() != 'off') else 0.0
'''
MARK = '# ---- fase 6: parcela ----'
ut = comp.op('util')
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(NL + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UT.rstrip() + NL * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + NL * 3 + UT
gm = comp.op('ground_mat')
found = False
for i in range(gm.seq.vec.numBlocks):
	if getattr(gm.par, 'vec%dname' % i).eval() == 'uGround':
		setexpr(gm, 'vec%dvaluey' % i, "op('util').module.ground_y(parent())")
		found = True
if not found:
	print('build6: AVISO, ground_mat sin uGround')
setpar(comp.op('ground_geo'), 'drawpriority', -1)

# ---------------------------------------------------------------------------
# 4. Comprobación
# ---------------------------------------------------------------------------
gd = comp.op('geo_data')
gd.cook(force=True)
errs = [o.path + ': ' + o.errors() for o in comp.findChildren(depth=1) if o.errors()]
print('build6: ' + ('OK  ' + ' '.join('%s=%s' % (r[0].val, r[1].val) for r in comp.op('geo_info').rows()[:7]) if not errs else 'ERRORES ' + ' | '.join(errs)))

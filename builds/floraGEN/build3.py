# floraGEN — build3: tipos de flor, centros y capullos (fase 3). Ejecutar DENTRO del COMP después de build2. Idempotente.
# build3.py se monta desde build3_src.py + geo_script.py con assemble.py.
#
#   Flowers: Type (Simple, Daisy, Pompom, Thistle, Globe, Bell, Mixed), Center (Dots, Rings, Plain, Stamens) y Buds.
#   Leaves: formas Monstera (seno, cortes y agujeros), Lobed, Palmate, Fern y Mixed.
#   Ground: Rectangle y Circle (un plano que no tapa las raíces), Depth, Detail (Hatch / Stipple) y Ground Color.
#   Roots (página nueva): raíces que cuelgan bajo cada tallo, con ramas; Root Color.
#   geo_script: la versión con los tipos nuevos (con Simple / Dots / Buds 0 la planta es la de la fase 2).
#   Shaders (parches sobre los de build2): tallos sueltos (filamentos, estambres) y puntos (cabezas, cuentas, anteras)
#   con el color del pétalo o del centro; centros de anillos o lisos; los filamentos se recogen antes al marchitarse.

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

# ---------------------------------------------------------------------------
# 1. Parámetros (página Flowers)
# ---------------------------------------------------------------------------
NEW = ('Flowertype', 'Centerstyle', 'Buds')
saved = {}
for n in NEW:
	p = getattr(comp.par, n, None)
	if p is not None:
		saved[n] = (p.mode, p.expr, p.val)
		p.destroy()

pf = page('Flowers')
TYPES = ['simple', 'daisy', 'pompom', 'thistle', 'globe', 'bell', 'mixed']
p = pf.appendMenu('Flowertype', label='Type')[0]
p.menuNames, p.menuLabels = TYPES, ['Simple', 'Daisy', 'Pompom', 'Thistle', 'Globe', 'Bell', 'Mixed']
p.default = p.val = 'simple'
p = pf.appendMenu('Centerstyle', label='Center')[0]
p.menuNames, p.menuLabels = ['dots', 'rings', 'plain', 'stamens'], ['Dots', 'Rings', 'Plain', 'Stamens']
p.default = p.val = 'dots'
p = pf.appendInt('Buds', label='Buds')[0]
p.default = p.val = 0
p.normMin, p.normMax, p.min, p.max = 0, 8, 0, 16
p.clampMin, p.clampMax = True, True

for n, (mode, expr, val) in saved.items():
	p = comp.par[n]
	try:
		if mode == ParMode.EXPRESSION:
			p.expr, p.mode = expr, mode
		elif p.isMenu and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido' % (n, val))
		else:
			p.val = str(val) if p.isMenu else val
	except Exception as e:
		print('restore: AVISO', n, e)

order = []
for q in pf.pars:
	if q.tupletName not in order and q.tupletName not in NEW:
		order.append(q.tupletName)
order.insert(order.index('Flowers') + 1, 'Flowertype')
order.insert(order.index('Centersize') + 1, 'Centerstyle')
order.append('Buds')
pf.sort(*order)
# Leaves: formas nuevas al final del menú (los valores guardados no cambian)
def extend_menu(par, names, labels):
	v = par.eval()
	par.menuNames, par.menuLabels = names, labels
	par.val = v

extend_menu(comp.par.Leafshape,
			['oval', 'lance', 'round', 'heart', 'blade', 'clover3', 'clover4', 'monstera', 'lobed', 'palmate', 'fern', 'mixed'],
			['Oval', 'Lance', 'Round', 'Heart', 'Blade', 'Clover 3', 'Clover 4', 'Monstera', 'Lobed', 'Palmate', 'Fern', 'Mixed'])
extend_menu(comp.par.Ground, ['none', 'line', 'rectangle', 'circle'], ['None', 'Line', 'Rectangle', 'Circle'])

GNEW = ('Grounddepth', 'Grounddetail', 'Groundcolor')
RPAGE = 'Roots'
saved2 = {}
def tup(name):
	"""Los pars de una tupla por su nombre (Groundcolor → r, g, b, a), o None."""
	for q_ in comp.customPars:
		if q_.tupletName == name:
			return q_.tuplet
	return None

for n in GNEW:
	q = tup(n)
	if q is not None:
		for t in q:
			saved2[t.name] = (t.mode, t.expr, t.val)
		try:
			q[0].destroy()
		except Exception:
			pass
for pg_ in list(comp.customPages):
	if pg_.name == RPAGE:
		for q in pg_.pars:
			saved2[q.name] = (q.mode, q.expr, q.val)
		pg_.destroy()

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	q = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	q.default = q.val = default
	q.normMin, q.normMax = lo, hi
	q.min, q.max = lo, hi
	q.clampMin, q.clampMax = clamp
	return q

def rgb(pg, name, label, vals, alpha=False):
	tp = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label)
	for t, v in zip(tp, vals):
		t.default = t.val = v
	return tp

pgg = page('Ground')
num(pgg, 'Grounddepth', 'Depth (Rectangle)', 0.6, 0.1, 1.5, (True, False))
q = pgg.appendMenu('Grounddetail', label='Detail')[0]
q.menuNames, q.menuLabels = ['none', 'hatch', 'stipple'], ['None', 'Hatch', 'Stipple']
q.default = q.val = 'stipple'
rgb(pgg, 'Groundcolor', 'Ground Color (Fill)', (0.62, 0.52, 0.36, 1.0), alpha=True)
comp.par.Grounddepth.enableExpr = "me.par.Ground.eval() == 'rectangle'"
comp.par.Grounddetail.enableExpr = "me.par.Ground.eval() in ('rectangle', 'circle')"
for t in tup('Groundcolor'):
	t.enableExpr = "me.par.Ground.eval() in ('rectangle', 'circle')"

pr = comp.appendCustomPage(RPAGE)
q = pr.appendToggle('Roots', label='Roots')[0]
q.default = q.val = False
num(pr, 'Rootcount', 'Roots per Stem', 3, 1, 8, (True, True), 'Int')
num(pr, 'Rootdepth', 'Depth', 0.5, 0.05, 1.5, (True, False))
num(pr, 'Rootspread', 'Spread', 1.0, 0, 2, (True, False))
num(pr, 'Rootbranches', 'Branches', 0.5, 0, 1, (True, True))
num(pr, 'Rootwidth', 'Width', 1.0, 0.2, 3, (True, False))
rgb(pr, 'Rootcolor', 'Root Color (Fill)', (0.78, 0.68, 0.52))
for q in pr.pars:
	if q.name != 'Roots':
		q.enableExpr = "me.par.Roots.eval()"
for n, (mode, expr, val) in saved2.items():
	q = getattr(comp.par, n, None)
	if q is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			q.expr, q.mode = expr, mode
		elif q.isMenu and str(val) not in q.menuNames:
			print('restore: %s=%r ya no es válido' % (n, val))
		else:
			q.val = str(val) if q.isMenu else val
	except Exception as e:
		print('restore: AVISO', n, e)
# Roots detrás de Ground
names = [pg_.name for pg_ in comp.customPages]
if 'Ground' in names:
	try:
		comp.sortCustomPages(*([n for n in names if n != RPAGE][:names.index('Ground') + 1] + [RPAGE] +
							   [n for n in names if n != RPAGE][names.index('Ground') + 1:]))
	except Exception as e:
		print('build3: AVISO, orden de páginas', e)

# Cup y Petal Shape solo cuentan en las que tienen pétalos sueltos
comp.par.Cup.enableExpr = "me.par.Flowertype.eval() in ('simple', 'daisy', 'mixed')"
comp.par.Petalshape.enableExpr = "me.par.Flowertype.eval() in ('simple', 'bell', 'mixed')"
comp.par.Centerstyle.enableExpr = "me.par.Flowertype.eval() in ('simple', 'daisy', 'mixed')"

# ---------------------------------------------------------------------------
# 2. Generador
# ---------------------------------------------------------------------------
GEO = '''# geo_script: la planta como piezas planas colocadas en 3D → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de las páginas Plant / Leaves / Flowers / Ground (los lee con .eval() en el cook).
#
# Cápsulas (tallos, pecíolos, línea de suelo): 3 texels cada una, en bloques de Rc filas
#   T0 = A.xyz, radio A · T1 = B.xyz, radio B · T2 = nacimiento A, nacimiento B, material, tipo + 4 × enlaces (1 = hay tramo anterior, 2 = siguiente)
#   tipo 0 = tramo de tallo; 2 = línea de suelo (A = centro, B.x = medio largo; se dibuja a lo ancho de la cámara)
# Formas planas (hojas, pétalos, centros): 4 texels cada una, en bloques de Rk filas a partir de 3·Rc
#   T0 = origen.xyz, forma · T1 = eje U.xyz (largo), clase · T2 = eje V.xyz (medio ancho), semilla
#   T3 = nacimiento inicio, nacimiento fin, muesca, 0 · T4 = normal de su flor (pétalos: hacia dónde se abren), 0
# Formas: 0 oval, 1 lanceolada, 2 redonda (ancha arriba), 3 corazón (redonda + muesca), 4 brizna, 6 disco
# Formas nuevas (fase 3): 7 monstera, 8 lobulada, 9 rectángulo (suelo)
# Clases: 0 hoja, 1 pétalo, 2 centro, 3 suelo
import math
import numpy as np

W = 1024
UP = np.array([0.0, 1.0, 0.0])
FRONT = np.array([0.0, 0.0, 1.0])
GOLDEN = math.radians(137.507764)
LEAF_SHAPES = {'oval': (0, 0.3), 'lance': (1, 0.14), 'round': (2, 0.42), 'heart': (3, 0.5), 'blade': (4, 0.05),
			   'clover3': (3, 0.5), 'clover4': (3, 0.5), 'monstera': (7, 0.45), 'lobed': (8, 0.42)}
LEAF_MIX = ('oval', 'lance', 'round', 'heart', 'monstera', 'lobed', 'palmate', 'fern')
PETAL_SHAPES = {'oval': (0, 0.34), 'round': (2, 0.46), 'pointed': (1, 0.24), 'heart': (3, 0.5)}
M_STEM, M_PETAL, M_CENTER, M_GROUND, M_ROOT = 0.0, 1.0, 2.0, 3.0, 4.0
FLOWER_TYPES = ('simple', 'daisy', 'pompom', 'thistle', 'globe', 'bell')


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def rows(n):
	return max(1, -(-n // W))


def nrm(v):
	v = np.asarray(v, dtype=float)
	n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
	return v / n if n > 1e-12 else np.array([0.0, 1.0, 0.0])


def cross(a, b):
	"""Producto vectorial de dos vectores de 3 (np.cross es ~20 veces más lento con vectores sueltos)."""
	return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


def perp_basis(t):
	ref = np.array([1.0, 0.0, 0.0]) if abs(t[0]) < 0.9 else np.array([0.0, 0.0, 1.0])
	n = nrm(ref - np.dot(ref, t) * t)
	return n, cross(t, n)


def spin(t, ang, az):
	n, b = perp_basis(t)
	return nrm(math.cos(ang) * t + math.sin(ang) * (math.cos(az) * n + math.sin(az) * b))


class Flora:
	def __init__(self, p, rng):
		self.p, self.rng = p, rng
		self.H = p['height']
		self.caps = []      # (A, rA, B, rB, bA, bB, mat, kind, links)
		self.cards = []     # (O, U, V, shape, cls, seed, notch, b0, b1, fn, grupo)
		self.grp = 0.0      # flor en curso (fase 7): 1 + 0,4 × su azar; 0 = fuera de una flor
		self.nfl = 0
		self.poi = []       # flores para la cámara (fase 8): (centro, eje, tamaño, nacimiento)

	# -----------------------------------------------------------------------
	def walk(self, p0, d0, L, n, curve, grav=0.0, floor=True):
		"""Camino suave: el ruido cambia la curvatura poco a poco (curvas largas, no zigzag)."""
		rng = self.rng
		step = L / n
		d = nrm(d0)
		bend = np.zeros(3)
		pts = [np.asarray(p0, dtype=float)]
		for k in range(n):
			bend = bend * 0.75 + rng.normal(size=3) * curve * 0.09
			d = nrm(d + bend - UP * grav * 0.04)
			if floor and pts[-1][1] + d[1] * step < 0.0 and d[1] < 0:
				d = nrm(d * np.array([1.0, 0.0, 1.0]) + UP * 0.05)
			pts.append(pts[-1] + d * step)
		return np.array(pts)

	def stem(self, P, r0, r1, b0, bscale, mat=M_STEM):
		seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
		D = np.concatenate([[0.0], np.cumsum(seg)])
		R = r0 + (r1 - r0) * D / max(D[-1], 1e-9)
		B = b0 + D * bscale
		n = len(P) - 1
		for k in range(n):
			link = (1 if k > 0 else 0) + (2 if k < n - 1 else 0)
			self.caps.append((P[k], R[k], P[k + 1], R[k + 1], B[k], B[k + 1], mat, 0.0, link))
		return D, B

	@staticmethod
	def at(P, D, B, u):
		d = u * D[-1]
		k = int(np.clip(np.searchsorted(D, d) - 1, 0, len(D) - 2))
		f = (d - D[k]) / max(D[k + 1] - D[k], 1e-9)
		return P[k] + f * (P[k + 1] - P[k]), nrm(P[k + 1] - P[k]), B[k] + f * (B[k + 1] - B[k])

	def card(self, O, axis, normal, L, Wh, shape, cls, b0, b1, notch=0.0, fn=None):
		a = nrm(axis)
		v = cross(normal, a)
		if float(np.dot(v, v)) < 1e-12:
			v = perp_basis(a)[0]
		v = nrm(v)
		self.cards.append((np.asarray(O, float), a * L, v * Wh, float(shape), float(cls), float(self.rng.uniform()),
						   float(notch), b0, b1, np.zeros(3) if fn is None else np.asarray(fn, float), self.grp))

	def facing(self, axis, amount, jitter=0.0):
		"""Normal de una pieza plana: de mirar arriba (0) a mirar al frente (1), perpendicular a su eje."""
		up = UP - np.dot(UP, axis) * axis
		fr = FRONT - np.dot(FRONT, axis) * axis
		up = nrm(up) if np.linalg.norm(up) > 1e-3 else nrm(fr)
		fr = nrm(fr) if np.linalg.norm(fr) > 1e-3 else up
		n = nrm(up * (1 - amount) + fr * amount + jitter * self.rng.normal(size=3))
		n = nrm(n - np.dot(n, axis) * axis)
		return n

	# -----------------------------------------------------------------------
	def leaf(self, O, axis, size, b0):
		"""Hoja simple o compuesta (trébol) con su base en O."""
		p, rng = self.p, self.rng
		shape = p['leaf_shape']
		if shape == 'mixed':
			shape = LEAF_MIX[int(rng.integers(len(LEAF_MIX)))]
		if shape == 'palmate':
			# palmeada: 5–7 folíolos en abanico desde la punta del pecíolo
			n = 5 + int(rng.integers(3))
			ax = nrm(axis - UP * p['leaf_droop'] * 0.5)
			nv = self.facing(ax, p['leaf_face'], 0.1)
			side = nrm(cross(nv, ax))
			for k in range(n):
				u = k / (n - 1) - 0.5
				a = u * math.radians(160)
				d = nrm(math.cos(a) * ax + math.sin(a) * side - UP * p['leaf_droop'] * 0.3 * abs(u))
				self.card(O, d, nv, size * 0.85 * (1 - 0.45 * abs(u) * 2), size * 0.85 * 0.24, 1, 0,
						  b0 + 0.03 * abs(u), b0 + 0.12)
			return
		if shape == 'fern':
			# helecho: raquis con pares de folíolos que menguan hacia la punta
			ax = nrm(axis - UP * p['leaf_droop'] * 0.4)
			Pr = self.walk(O, ax, size * 1.4, 10, p['curve'] * 0.4, grav=p['leaf_droop'] * 2)
			D, B = self.stem(Pr, self.rs * 0.45, self.rs * 0.2, b0, self.bscale)
			nv0 = self.facing(ax, p['leaf_face'], 0.1)
			npair = 8
			for k in range(npair):
				u = 0.06 + 0.9 * k / npair
				q, t, b = self.at(Pr, D, B, u)
				side = nrm(cross(nv0, t))
				ln = size * 0.45 * (1 - u * 0.7)
				for sg in (-1, 1):
					d = nrm(t * 0.5 + side * sg)
					nv = nrm(nv0 - np.dot(nv0, d) * d)
					self.card(q, d, nv, ln, ln * 0.3, 1, 0, b, b + 0.06)
			return
		sid, asp = LEAF_SHAPES[shape]
		if shape == 'monstera':
			size *= 1.1
		L = size * (2.5 if shape == 'blade' else 1.0)
		if shape in ('clover3', 'clover4'):
			n = 3 if shape == 'clover3' else 4
			nrmv = self.facing(UP, p['leaf_face'], 0.15)        # el plano del trébol mira al frente
			base = perp_basis(nrmv)[0]
			a0 = rng.uniform(0, 2 * math.pi)
			for k in range(n):
				a = a0 + k * 2 * math.pi / n
				d = math.cos(a) * base + math.sin(a) * cross(nrmv, base)
				d = nrm(d - nrmv * p['leaf_droop'] * 0.6)
				self.card(O, d, nrmv, L * 0.55, L * 0.55 * asp, sid, 0, b0, b0 + 0.12, notch=0.55)
			return
		ax = nrm(axis - UP * p['leaf_droop'] * 0.7)
		self.card(O, ax, self.facing(ax, p['leaf_face'], 0.1), L, L * asp, sid, 0, b0, b0 + 0.12)

	def seg(self, A, rA, B, rB, bA, bB, mat, kind=0.0):
		"""Tramo suelto (filamento, estambre) o punto (kind 1: A = B, crece de radio 0)."""
		if self.grp and mat == M_PETAL:
			mat = self.grp                                     # filamentos y cuentas siguen el color de su flor
		self.caps.append((np.asarray(A, float), rA, np.asarray(B, float), rB, bA, bB, mat, kind, 0))

	def group(self):
		"""Azar de una flor (sin gastar sorteos del rng: con Petal Variation 0 nada cambia)."""
		self.nfl += 1
		g = (self.nfl * 0.6180339887 + (int(self.p['seed']) % 9973) * 0.0137) % 1.0
		self.grp = 1.0 + 0.4 * (0.02 + 0.96 * g)

	def flower(self, O, tangent, b0):
		self.group()
		n0, m0 = len(self.cards), len(self.caps)
		try:
			self.flower_(O, tangent, b0)
		finally:
			self.grp = 0.0
		# para la cámara: la caja de lo que dibujó la flor (pétalos, filamentos, cuentas), su eje y su tamaño
		fns = [c[9] for c in self.cards[n0:] if float(np.dot(c[9], c[9])) > 0.5]
		ax = nrm(fns[0]) if fns else nrm(tangent)
		pts = [c[0] for c in self.caps[m0:]] + [c[2] for c in self.caps[m0:]]
		for c in self.cards[n0:]:
			pts += [c[0], c[0] + c[1], c[0] + c[2], c[0] - c[2], c[0] + c[1] + c[2], c[0] + c[1] - c[2]]
		L = self.p['petal_size'] * self.H * 0.12             # lo que ocupa en pantalla una flor de pétalos
		C = np.asarray(O, float) + ax * L * 0.3
		if pts:                                              # filamentos y cuentas pueden llegar más lejos
			a = np.array(pts, float)
			lo, hi = a.min(0), a.max(0)
			C, L = (lo + hi) * 0.5, max(L, float(np.max(hi - lo)) * 0.5)
		self.poi.append((C, ax, max(L, self.H * 0.01), float(b0)))

	def ring(self, O, fn, n, L, asp, sid, cup_deg, b0, b1, notch=0.0, cls=1, a0=None, opens=True, lift=1):
		"""Corona de n piezas alrededor de fn; cup = cuánto se cierran hacia fn (0 = plana, 90 = tubo)."""
		rng = self.rng
		base = perp_basis(fn)[0]
		cup = math.radians(cup_deg)
		eps = L * 0.004
		a0 = rng.uniform(0, 2 * math.pi) if a0 is None else a0
		for k in range(n):
			a = a0 + k * 2 * math.pi / n
			radial = math.cos(a) * base + math.sin(a) * cross(fn, base)
			ax = nrm(math.cos(cup) * radial + math.sin(cup) * fn)
			pn = nrm(cross(cross(ax, fn), ax)) if abs(cup_deg) > 0.5 else fn
			if np.dot(pn, fn) < 0:
				pn = -pn
			self.card(O + fn * eps * (k % 2 + lift), ax, pn, L, L * asp, sid, cls, b0 + 0.04 * k / n, b1,
					  notch=notch, fn=fn if opens else None)

	def sphere_dirs(self, fn, n, z1=1.0, z0=-1.0):
		"""n direcciones repartidas (Fibonacci) en la franja z0..z1 de una esfera con el polo en fn."""
		e1 = perp_basis(fn)[0]
		e2 = cross(fn, e1)
		out = []
		for k in range(n):
			z = z1 - (z1 - z0) * (k + 0.5) / n
			r = math.sqrt(max(0.0, 1 - z * z))
			a = k * GOLDEN
			out.append((nrm(z * fn + r * (math.cos(a) * e1 + math.sin(a) * e2)), z))
		return out

	def center(self, O, fn, L, rc, b0, style=None):
		"""Centro: disco punteado, de anillos o liso, o estambres (filamento + antera)."""
		p, rng = self.p, self.rng
		style = style or p['center_style']
		if rc <= 0:
			return
		eps = L * 0.004
		base = perp_basis(fn)[0]
		code = {'dots': 0, 'rings': 1, 'plain': 2, 'stamens': 2}[style]
		r = rc * (0.45 if style == 'stamens' else 1.0)
		self.card(O + fn * eps * 4 + fn * L * 0.02 - base * r, base, fn, r * 2, r, 6, 2, b0 + 0.08, b0 + 0.22, notch=code)
		if style == 'stamens':
			n = 8 + int(p['petals'])
			for (d, z) in self.sphere_dirs(fn, n, 0.85, 0.35):
				ln = L * (0.48 + 0.14 * rng.uniform())
				A = O + fn * L * 0.02
				B = A + d * ln
				bb = b0 + 0.12 + 0.08 * rng.uniform()
				self.seg(A, self.rs * 0.22, B, self.rs * 0.18, bb, bb + 0.1, M_PETAL)
				self.seg(B, L * 0.055, B, L * 0.055, bb + 0.1, bb + 0.16, M_CENTER, 1.0)

	def flower_(self, O, tangent, b0):
		p, rng = self.p, self.rng
		ftype = p['flower_type']
		if ftype == 'mixed':
			ftype = FLOWER_TYPES[int(rng.integers(len(FLOWER_TYPES)))]
		n = int(p['petals'])
		sid, asp = PETAL_SHAPES[p['petal_shape']]
		notch = 0.5 if p['petal_shape'] == 'heart' else 0.0
		L = p['petal_size'] * self.H * 0.12
		if ftype == 'simple':
			fn = nrm(tangent * (1 - p['flower_face']) + FRONT * p['flower_face'] + rng.normal(size=3) * p['face_jitter'] * 0.5)
			self.ring(O, fn, n, L, asp, sid, p['cup'] * 75.0, b0, b0 + 0.3, notch)
			self.center(O, fn, L, L * p['center_size'] * 0.4, b0)
			return
		face = p['flower_face'] * 0.6
		fn = nrm(tangent * (1 - face) + FRONT * face + rng.normal(size=3) * p['face_jitter'] * 0.4)
		if ftype == 'daisy':
			m = int(min(34, max(13, n * 3)))
			a0 = rng.uniform(0, 6.3)
			self.ring(O, fn, m, L * 1.1, 0.12, 1, p['cup'] * 40.0, b0, b0 + 0.3, a0=a0, lift=3)
			self.ring(O, fn, m, L * 0.85, 0.13, 1, p['cup'] * 40.0 + 12.0, b0 + 0.02, b0 + 0.3, a0=a0 + math.pi / m)
			self.center(O + fn * L * 0.03, fn, L, L * max(p['center_size'], 0.15) * 0.55, b0)
		elif ftype == 'pompom':
			R = L * 0.6
			C = O + fn * R * 0.55
			N = int(min(72, 26 + n * 5))
			e1 = perp_basis(fn)[0]
			for k, (d, z) in enumerate(self.sphere_dirs(fn, N, 1.0, -0.45)):
				t = fn - d * z
				t = -nrm(t) if np.linalg.norm(t) > 1e-3 else e1
				ax = nrm(d * 0.75 + t * 0.65)
				east = cross(d, t)
				pn = nrm(cross(ax, east))
				if np.dot(pn, d) < 0:
					pn = -pn
				bb = b0 + 0.25 * k / N
				self.card(C + d * R * 0.35 + d * L * 0.002 * (k % 3), ax, pn, L * 0.42, L * 0.42 * 0.55, 2, 1,
						  bb, bb + 0.14, fn=fn)
		elif ftype == 'thistle':
			self.ring(O, fn, 11, L * 0.55, 0.16, 1, 68.0, b0, b0 + 0.18, cls=0, opens=False)
			N = int(min(64, 22 + n * 4))
			S0 = O + fn * L * 0.3
			for k, (d, z) in enumerate(self.sphere_dirs(fn, N, 1.0, math.cos(math.radians(62)))):
				ln = L * (0.7 + 0.35 * rng.uniform())
				A = S0 + d * L * 0.08
				B = A + d * ln
				bb = b0 + 0.06 + 0.16 * k / N
				self.seg(A, self.rs * 0.25, B, self.rs * 0.2, bb, bb + 0.1, M_PETAL)
				self.seg(B, L * 0.05, B, L * 0.05, bb + 0.1, bb + 0.16, M_PETAL, 1.0)
		elif ftype == 'globe':
			R = L * 0.55
			C = O + fn * R * 1.05
			self.ring(O + fn * R * 0.3, fn, 9, L * 1.05, 0.14, 1, -15.0, b0, b0 + 0.2, cls=0, opens=False)
			N = int(min(110, 46 + n * 6))
			for k, (d, z) in enumerate(self.sphere_dirs(fn, N, 1.0, -0.7)):
				bb = b0 + 0.05 + 0.2 * (1 - z) / 1.7
				self.seg(C + d * R, R * 0.17, C + d * R, R * 0.17, bb, bb + 0.08, M_PETAL, 1.0)
		elif ftype == 'bell':
			side = nrm(cross(UP, FRONT) * rng.choice([-1, 1]) + FRONT * 0.4)
			pts = []
			lp = L * 1.2
			for k in range(8):
				t = k / 7
				pts.append(O + tangent * lp * 0.7 * math.sin(t * 1.6) + side * lp * 0.8 * t - UP * lp * 0.45 * t * t)
			pts = np.array(pts)
			D, B = self.stem(pts, self.rs * 0.55, self.rs * 0.45, b0, self.bscale)
			O2 = pts[-1]
			fn = nrm(-UP + side * 0.35 + rng.normal(size=3) * p['face_jitter'] * 0.2)
			bb = B[-1]
			self.ring(O2, fn, max(n, 5), L * 1.05, asp * 1.25, sid, 78.0, bb, bb + 0.3, notch)
			self.seg(O2, self.rs * 0.25, O2 + fn * L * 1.15, self.rs * 0.2, bb + 0.15, bb + 0.25, M_PETAL)
			self.seg(O2 + fn * L * 1.15, L * 0.05, O2 + fn * L * 1.15, L * 0.05, bb + 0.25, bb + 0.3, M_CENTER, 1.0)

	def bud(self, O, axis, size, b0):
		"""Capullo cerrado: sépalos verdes y pétalos en punta apretados."""
		self.group()
		self.ring(O, axis, 3, size * 0.75, 0.3, 1, 55.0, b0, b0 + 0.1, cls=0, opens=False)
		self.ring(O, axis, 4, size, 0.36, 1, 84.0, b0 + 0.03, b0 + 0.14, opens=False)
		self.grp = 0.0

	# -----------------------------------------------------------------------
	def build(self):
		p, rng, H = self.p, self.rng, self.H
		ns = int(p['stems'])
		rs = H * 0.006 * p['stem_width']
		bscale = 0.7 / H
		self.rs, self.bscale = rs, bscale
		self.root_b0 = []
		bases = []
		stems = []
		for i in range(max(ns, 1)):
			x = (rng.uniform(-1, 1) if i else 0.0) * H * 0.18 * p['spread']
			z = (rng.uniform(-1, 1) if i else 0.0) * H * 0.06 * p['spread']
			bases.append(np.array([x, 0.0, z]))
		cx = float(np.mean([b[0] for b in bases]))
		order = rng.permutation(ns)                    # Stagger: los tallos empiezan a crecer desfasados
		for i in range(ns):
			h = H * (1.0 if i == 0 else rng.uniform(0.5, 0.95))
			lean = math.radians(p['lean'] * rng.uniform(-1, 1) + (bases[i][0] - cx) / max(H, 1e-6) * 40 * p['spread'])
			d0 = nrm(np.array([math.sin(lean), math.cos(lean), rng.uniform(-0.1, 0.1)]))
			P = self.walk(bases[i], d0, h, 20, p['curve'])
			D, B = self.stem(P, rs, rs * 0.55, p['stagger'] * 0.45 * order[i] / max(ns - 1, 1), bscale)
			stems.append((P, D, B))
			self.root_b0.append(B[0])
			arr = p['arrangement']
			if p['leaves_on'] and arr in ('alternate', 'opposite'):
				c = int(p['leaf_count'])
				az = rng.uniform(0, 6.3)
				for k in range(c):
					u = 0.15 + 0.62 * (k + 0.5) / max(c, 1)
					q, t, b = self.at(P, D, B, u)
					size = p['leaf_size'] * H * 0.2 * (1.1 - 0.5 * u) * (1 + p['leaf_var'] * rng.uniform(-0.5, 0.5))
					sides = (0.0, math.pi) if arr == 'opposite' else (az + k * math.pi,)
					for s in sides:
						a = s + (az if arr == 'opposite' else 0.0)
						ax = spin(t, math.radians(p['leaf_angle']), a)
						if p['petiole'] > 0.01:
							pl = size * p['petiole'] * 0.6
							Pp = self.walk(q, ax, pl, 6, p['curve'] * 0.5)
							self.stem(Pp, rs * 0.6, rs * 0.45, b, bscale)
							q2, ax2 = Pp[-1], nrm(Pp[-1] - Pp[-2])
						else:
							q2, ax2 = q, ax
						self.leaf(q2, ax2, size, b + 0.02)
			if p['flowers_on'] and (i == 0 or rng.uniform() < p['flower_chance']):
				self.flower(P[-1], nrm(P[-1] - P[-2]), B[-1])
			elif p['leaves_on'] and arr != 'basal':
				# tallo sin flor: termina en una hoja pequeña
				self.leaf(P[-1], nrm(P[-1] - P[-2]), p['leaf_size'] * H * 0.11, B[-1])
		if p['leaves_on'] and p['arrangement'] == 'basal':
			c = int(p['leaf_count'])
			for k in range(c):
				a = k * GOLDEN + rng.uniform(-0.3, 0.3)
				el = math.radians(90 - p['leaf_angle'] * rng.uniform(0.6, 1.2))
				ax = nrm(np.array([math.cos(a) * math.cos(el), math.sin(el), math.sin(a) * math.cos(el)]))
				base = bases[k % len(bases)] + np.array([math.cos(a), 0, math.sin(a)]) * H * 0.01
				size = p['leaf_size'] * H * 0.2 * (1 + p['leaf_var'] * rng.uniform(-0.5, 0.5))
				pl = H * p['petiole'] * rng.uniform(0.45, 1.0)
				b = 0.04 * k / max(c, 1)
				if pl > H * 0.01:
					Pp = self.walk(base, ax, pl, 14, p['curve'])
					self.stem(Pp, rs * 0.7, rs * 0.5, b, bscale)
					self.leaf(Pp[-1], nrm(Pp[-1] - Pp[-2]), size, b + pl * bscale)
				else:
					self.leaf(base, ax, size, b)
		# capullos (al final: con Buds 0 los sorteos de lo demás no cambian)
		for k in range(int(p['buds'])):
			P, D, B = stems[int(rng.integers(len(stems)))]
			q, t, b = self.at(P, D, B, rng.uniform(0.5, 0.9))
			ax = spin(t, math.radians(35), rng.uniform(0, 6.3))
			Pp = self.walk(q, ax, H * 0.07, 5, p['curve'] * 0.5)
			D2, B2 = self.stem(Pp, rs * 0.45, rs * 0.35, b, bscale)
			self.bud(Pp[-1], nrm(Pp[-1] - Pp[-2]), H * 0.035 * p['petal_size'], B2[-1])
		# raíces (al final: con Roots Off los sorteos de lo demás no cambian)
		if p['roots_on']:
			for i in range(ns):
				for k in range(int(p['root_count'])):
					a = rng.uniform(0, 2 * math.pi)
					sp = p['root_spread'] * rng.uniform(0.3, 1.0)
					d0 = nrm(np.array([math.cos(a) * sp, -1.0, math.sin(a) * sp * 0.5]))
					L = H * p['root_depth'] * rng.uniform(0.55, 1.0) * (1.0 if k == 0 else 0.8)
					P = self.walk(bases[i], d0, L, 16, p['curve'] * 0.8 + 0.35, grav=0.6, floor=False)
					rr = rs * 0.85 * p['root_width']
					b0 = self.root_b0[i]
					D, B = self.stem(P, rr, rr * 0.18, b0, bscale, M_ROOT)
					for j in range(int(round(p['root_branches'] * 6))):
						q, t, b = self.at(P, D, B, rng.uniform(0.15, 0.85))
						u = D[-1] / max(L, 1e-6)
						ax = nrm(spin(t, math.radians(rng.uniform(35, 75)), rng.uniform(0, 6.3)) - UP * 0.2)
						Lb = L * rng.uniform(0.2, 0.45)
						Pb = self.walk(q, ax, Lb, 8, p['curve'] * 0.8 + 0.5, grav=0.8, floor=False)
						rb = rr * 0.18 + (rr - rr * 0.18) * (1 - rng.uniform(0.15, 0.85)) * 0.45
						self.stem(Pb, rb, rb * 0.25, b, bscale, M_ROOT)
		# estolones (fase 4): corren por el suelo en arcos y echan una plantita y raicillas en cada nudo
		czm = float(np.mean([b_[2] for b_ in bases]))
		for k in range(int(p['runners'])):
			i = k % ns
			a = rng.uniform(0, 2 * math.pi)
			dirh = nrm(np.array([math.cos(a), 0.0, math.sin(a) * 0.6]))
			side = nrm(cross(UP, dirh))
			Lr = H * 0.45 * p['runner_length'] * rng.uniform(0.7, 1.1)
			nodes = 2 + int(p['runner_length'] * 1.5)
			nseg = nodes * 6
			ph = rng.uniform(0, 6.3)
			pts = []
			for j in range(nseg + 1):
				u = j / nseg
				y = abs(math.sin(math.pi * u * nodes)) * H * 0.035 + rs
				pts.append(bases[i] + dirh * Lr * u + side * math.sin(u * 3.0 + ph) * Lr * 0.08 + UP * y)
			pts = np.array(pts)
			D, B = self.stem(pts, rs * 0.55, rs * 0.4, self.root_b0[i] + 0.25, bscale)
			for j in range(1, nodes + 1):
				q, bq = pts[j * 6], B[j * 6]
				if p['plantlets']:
					for m in range(2 + int(rng.integers(2))):
						ax = spin(UP, math.radians(rng.uniform(25, 55)), rng.uniform(0, 6.3))
						lsz = p['leaf_size'] * H * 0.09 * (0.6 + 0.4 * j / nodes)
						pl = lsz * p['petiole'] * 1.5
						if pl > H * 0.005:
							Pp = self.walk(q, ax, pl, 4, p['curve'] * 0.4)
							self.stem(Pp, rs * 0.35, rs * 0.3, bq, bscale)
							self.leaf(Pp[-1], nrm(Pp[-1] - Pp[-2]), lsz, bq + pl * bscale)
						else:
							self.leaf(q, ax, lsz, bq)
				for m in range(3):
					d0 = nrm(np.array([rng.uniform(-0.6, 0.6), -1.0, rng.uniform(-0.6, 0.6)]))
					Pr = self.walk(q, d0, H * 0.05 * rng.uniform(0.6, 1.2), 5, 0.6, grav=0.5, floor=False)
					self.stem(Pr, rs * 0.3, rs * 0.08, bq, bscale, M_ROOT)
		# cayados (fase 4): frondes jóvenes de helecho que terminan enrolladas en espiral
		for k in range(int(p['fiddleheads'])):
			i = k % ns
			a = rng.uniform(0, 2 * math.pi)
			hor = np.array([math.cos(a), 0.0, math.sin(a) * 0.5])
			hf = H * p['fiddle_height'] * rng.uniform(0.6, 1.0)
			base = bases[i] + hor * H * 0.03
			P = self.walk(base, nrm(UP + hor * 0.35), hf, 14, p['curve'] * 0.5)
			d = nrm(P[-1] - P[-2])
			n_ = hor - d * np.dot(hor, d)
			n_ = nrm(n_) if float(np.dot(n_, n_)) > 1e-6 else perp_basis(d)[0]
			r0 = hf * 0.16
			turns = 0.6 + 1.4 * p['curl']
			Cc = P[-1] + n_ * r0
			sp = []
			M = 40
			for j in range(1, M + 1):
				th = turns * 2 * math.pi * j / M
				r = r0 * math.exp(-0.22 * th)
				sp.append(Cc - n_ * r * math.cos(th) + d * r * math.sin(th))
			allP = np.vstack([P, np.array(sp)])
			rr = rs * 0.75
			D, B = self.stem(allP, rr, rr * 0.3, self.root_b0[i] + 0.05, bscale)
			for j in range(len(P) + 1, len(allP) - 2, 3):
				q = allP[j]
				t = nrm(allP[j + 1] - allP[j - 1])
				out = nrm(q - Cc)
				pn = nrm(cross(t, out))
				ln = rr * 3.2 * (1.0 - 0.55 * (j - len(P)) / M)
				for sg in (-1, 1):
					ax = nrm(out * 0.8 + pn * sg * 0.6)
					nn = t - ax * np.dot(t, ax)
					self.card(q, ax, nrm(nn) if float(np.dot(nn, nn)) > 1e-8 else pn, ln, ln * 0.45, 2, 0, B[j], B[j] + 0.04)
		# musgo (fase 4): cojines de tallitos cortos y apretados con la punta en un punto (como un punteado), y esporofitos
		nm = int(p['moss'] * 60)
		Rm = H * 0.35 * p['moss_radius']
		for k in range(nm):
			r = Rm * rng.uniform() ** 0.7
			a = rng.uniform(0, 2 * math.pi)
			O = np.array([cx + r * math.cos(a), 0.0, czm + r * math.sin(a) * 0.8])
			hc = H * 0.05 * rng.uniform(0.6, 1.3) * (1.0 - 0.5 * r / max(Rm, 1e-6))
			b = rng.uniform(0.0, 0.35)
			for j in range(9):
				# hojitas redondas en una cúpula: de cara a la cámara, las de arriba más tarde
				dj = nrm(UP * rng.uniform(0.3, 1.0) + np.array([rng.normal(), 0.0, rng.normal()]) * 0.6)
				q_ = O + dj * hc * 0.55
				sz = hc * rng.uniform(0.55, 0.85)
				ax = nrm(dj + UP * 0.6)
				self.card(q_ - ax * sz * 0.4, ax, self.facing(ax, 1.0, 0.2), sz, sz * 0.5, 2, 0, b + 0.02 * j, b + 0.02 * j + 0.08)
			if rng.uniform() < p['sporophytes'] * 0.5:
				top = O + nrm(UP + rng.normal(size=3) * 0.12) * H * 0.08 * rng.uniform(0.6, 1.2)
				self.seg(O + UP * hc * 0.5, rs * 0.1, top, rs * 0.08, b + 0.1, b + 0.2, M_STEM)
				self.seg(top, H * 0.005, top, H * 0.005, b + 0.2, b + 0.25, M_CENTER, 1.0)
		return self.finish()

	def finish(self):
		"""Caja de encuadre, suelo y nacimientos a 0..1 (también sobre un jardín ya juntado)."""
		p, H, rs = self.p, self.H, self.rs
		# caja (cilindro alrededor del eje vertical: girar no cambia el encuadre)
		pts = [c[0] for c in self.caps] + [c[2] for c in self.caps]
		for c in self.cards:
			O, U, V = c[0], c[1], c[2]
			pts += [O, O + U, O + V, O - V, O + U + V, O + U - V]
		pts = np.array(pts) if pts else np.zeros((1, 3))
		cx = float((pts[:, 0].min() + pts[:, 0].max()) * 0.5)
		cz = float((pts[:, 2].min() + pts[:, 2].max()) * 0.5)
		rad = float(np.max(np.hypot(pts[:, 0] - cx, pts[:, 2] - cz))) + H * 0.01
		ymin, ymax = float(pts[:, 1].min()), float(pts[:, 1].max())
		if p['ground'] in ('rectangle', 'circle'):
			# suelo de plano: no tapa lo de debajo (las raíces se ven a través) ni crece ni se marchita
			hl = max(rad, H * 0.15) * p['ground_width']
			X = np.array([1.0, 0.0, 0.0])
			C = np.array([cx, -rs * 0.5, cz])
			if p['ground'] == 'circle':
				self.card(C - X * hl, X, UP, 2 * hl, hl, 6, 3, -1.0, -0.5)
				rad = max(rad, hl)
			else:
				hd = hl * p['ground_depth']
				self.card(C - X * hl, X, UP, 2 * hl, hd, 9, 3, -1.0, -0.5)
				rad = max(rad, math.hypot(hl, hd))
			ymin = min(ymin, -rs)
		if p['ground'] == 'line':
			hl = max(rad, H * 0.15) * p['ground_width']
			self.caps.append((np.array([cx, 0.0, cz]), rs * 0.35, np.array([hl, 0.0, 0.0]), rs * 0.35, 0.0, 0.0, M_GROUND, 2.0, 0))
			rad = max(rad, hl)
			ymin = min(ymin, -rs)
		# nacimientos a 0..1
		bmax = max([c[5] for c in self.caps if c[7] != 2.0] + [c[8] for c in self.cards] + [1e-6])
		self.caps = [(a, ra, b, rb, ba / bmax, bb / bmax, m, k, l) for (a, ra, b, rb, ba, bb, m, k, l) in self.caps]
		self.cards = [c[:7] + (c[7] / bmax, min(1.0, c[8] / bmax)) + tuple(c[9:]) for c in self.cards]
		self.poi = [(O, ax, L, b / bmax) for (O, ax, L, b) in self.poi]
		return {'cx': cx, 'cz': cz, 'rad': rad, 'ymin': ymin, 'ymax': ymax}


def build(p):
	n = max(1, int(p.get('plants', 1)))
	if p.get('layout', 'single') == 'single' or n == 1:
		f = Flora(p, np.random.default_rng(int(p['seed']) * 7919 + 17))
		box = f.build()
		return f, box
	return garden(p, n)


def garden(p, n):
	"""Varias plantas (fase 5): cada una con su semilla, altura, giro y retraso al crecer; suelo y caja comunes."""
	rng = np.random.default_rng(int(p['seed']) * 104729 + 3)
	H = p['height']
	S = H * 0.45 * p['spacing']
	var = p['plant_var']
	lay = p['layout']
	pos = []
	if lay == 'row':
		pos = [((k - (n - 1) * 0.5) * S, 0.0) for k in range(n)]
	elif lay == 'grid':
		cols = int(math.ceil(math.sqrt(n)))
		rows_ = int(math.ceil(n / cols))
		pos = [((k % cols - (cols - 1) * 0.5) * S, ((k // cols) - (rows_ - 1) * 0.5) * S) for k in range(n)]
	elif lay == 'ring':
		R = max(S * n / (2 * math.pi), S * 0.6)
		pos = [(R * math.sin(2 * math.pi * k / n), R * math.cos(2 * math.pi * k / n)) for k in range(n)]
	else:
		# scatter: al azar en un disco, sin que dos plantas caigan encima (relaja la distancia si no caben)
		R = S * math.sqrt(n) * 0.62
		dmin = S * 0.75
		while len(pos) < n:
			for _ in range(60):
				r, a = R * math.sqrt(rng.uniform()), rng.uniform(0, 2 * math.pi)
				q = (r * math.cos(a), r * math.sin(a))
				if all((q[0] - o[0]) ** 2 + (q[1] - o[1]) ** 2 > dmin * dmin for o in pos):
					pos.append(q)
					break
			else:
				dmin *= 0.85
	jit = S * 0.25 * var
	pos = [(x + rng.uniform(-1, 1) * jit, z + rng.uniform(-1, 1) * jit * 0.6) for (x, z) in pos]
	# orden de crecimiento
	go = p['grow_order']
	if go == 'left':
		key = [x for (x, z) in pos]
	elif go == 'center':
		key = [math.hypot(x, z) for (x, z) in pos]
	elif go == 'random':
		key = list(rng.permutation(n))
	else:
		key = [0.0] * n
	rk = np.argsort(np.argsort(key, kind='stable'), kind='stable')
	stg = p['garden_stagger'] if go != 'together' else 0.0
	span = 1.0 - stg * 0.6
	caps, cards, poi = [], [], []
	for k in range(n):
		q = dict(p)
		q['seed'] = int(p['seed']) + 1013 * k
		q['ground'] = 'none'
		hs = 1.0 if k == 0 else 1.0 + var * rng.uniform(-0.45, 0.25)
		q['height'] = H * hs
		if k and var > 0:
			q['stems'] = max(1, int(round(p['stems'] * (1.0 + var * rng.uniform(-0.6, 0.3)))))
			q['lean'] = p['lean'] * (1.0 + var * rng.uniform(-0.5, 0.5))
		f = Flora(q, np.random.default_rng(int(q['seed']) * 7919 + 17))
		f.build()
		yaw = rng.uniform(0, 2 * math.pi) * p['plant_turn']
		c_, s_ = math.cos(yaw), math.sin(yaw)
		Rm = np.array([[c_, 0.0, s_], [0.0, 1.0, 0.0], [-s_, 0.0, c_]])
		off = np.array([pos[k][0], 0.0, pos[k][1]])
		d0 = stg * 0.6 * (rk[k] / max(n - 1, 1))
		tb = lambda b: b if b < 0 else d0 + b * span
		for (A, ra, B, rb, ba, bb, m, kd, l) in f.caps:
			caps.append((Rm @ A + off, ra, Rm @ B + off, rb, tb(ba), tb(bb), m, kd, l))
		for c in f.cards:
			cards.append((Rm @ c[0] + off, Rm @ c[1], Rm @ c[2]) + tuple(c[3:7]) + (tb(c[7]), tb(c[8]), Rm @ c[9]) + tuple(c[10:]))
		for (O, ax, L, b) in f.poi:
			poi.append((Rm @ O + off, Rm @ ax, L, tb(b)))
	g = Flora(p, rng)
	g.rs = H * 0.006 * p['stem_width']
	g.caps, g.cards, g.poi = caps, cards, poi
	box = g.finish()
	return g, box


def pack(f):
	nc, nk = len(f.caps), len(f.cards)
	rc, rk = rows(nc), rows(nk)
	img = np.zeros((3 * rc + 5 * rk, W, 4), dtype=np.float32)

	def put(row0, arr, nrows):
		flat = np.zeros((nrows * W, 4), dtype=np.float32)
		if len(arr):
			flat[:len(arr)] = np.asarray(arr, dtype=np.float32)
		img[row0:row0 + nrows] = flat.reshape(nrows, W, 4)
	put(0, [list(c[0]) + [c[1]] for c in f.caps], rc)
	put(rc, [list(c[2]) + [c[3]] for c in f.caps], rc)
	put(2 * rc, [[c[4], c[5], c[6], c[7] + 4 * c[8]] for c in f.caps], rc)
	o = 3 * rc
	put(o, [list(c[0]) + [c[3]] for c in f.cards], rk)
	put(o + rk, [list(c[1]) + [c[4]] for c in f.cards], rk)
	put(o + 2 * rk, [list(c[2]) + [c[5]] for c in f.cards], rk)
	put(o + 3 * rk, [[c[7], c[8], c[6], c[10] if len(c) > 10 else 0.0] for c in f.cards], rk)
	put(o + 4 * rk, [list(c[9]) + [0.0] for c in f.cards], rk)
	return img, nc, nk, rc, rk


def opt(c, name, default):
	"""Par de una fase posterior (si aún no existe, su valor neutro)."""
	q = getattr(c, name, None)
	return float(q.eval()) if q is not None else default


def optm(c, name, default):
	q = getattr(c, name, None)
	return str(q.eval()) if q is not None else default


def params(comp):
	c = comp.par
	# Reroll Each Cycle (fase 2): el nº de ciclo en grow_state cambia la semilla (leerlo crea la dependencia)
	cyc = 0
	gs = comp.op('grow_state')
	if gs is not None:
		try:
			cyc = int(gs[0, 0].val)
		except Exception:
			cyc = 0
	stg = getattr(c, 'Stagger', None)
	return {'seed': int(c.Seed.eval()) + 101 * cyc, 'stagger': float(stg.eval()) if stg is not None else 0.0, 'stems': int(c.Stems.eval()), 'height': float(c.Height.eval()),
			'spread': float(c.Spread.eval()), 'curve': float(c.Curve.eval()), 'lean': float(c.Lean.eval()),
			'stem_width': float(c.Stemwidth.eval()),
			'leaves_on': bool(c.Leaves.eval()), 'arrangement': c.Arrangement.eval(), 'leaf_count': int(c.Leafcount.eval()),
			'leaf_shape': c.Leafshape.eval(), 'leaf_size': float(c.Leafsize.eval()), 'leaf_var': float(c.Leafvariation.eval()),
			'petiole': float(c.Petiole.eval()), 'leaf_angle': float(c.Leafangle.eval()), 'leaf_droop': float(c.Leafdroop.eval()),
			'leaf_face': float(c.Leaffacing.eval()),
			'flowers_on': bool(c.Flowers.eval()), 'flower_chance': float(c.Flowerchance.eval()), 'petals': int(c.Petals.eval()),
			'petal_shape': c.Petalshape.eval(), 'petal_size': float(c.Petalsize.eval()), 'cup': float(c.Cup.eval()),
			'flower_face': float(c.Flowerfacing.eval()), 'face_jitter': float(c.Facingjitter.eval()),
			'center_size': float(c.Centersize.eval()),
			'flower_type': str(c.Flowertype.eval()) if getattr(c, 'Flowertype', None) is not None else 'simple',
			'center_style': str(c.Centerstyle.eval()) if getattr(c, 'Centerstyle', None) is not None else 'dots',
			'buds': int(c.Buds.eval()) if getattr(c, 'Buds', None) is not None else 0,
			'ground': c.Ground.eval(), 'ground_width': float(c.Groundwidth.eval()),
			'ground_depth': opt(c, 'Grounddepth', 0.6),
			'roots_on': bool(opt(c, 'Roots', 0)), 'root_count': opt(c, 'Rootcount', 3),
			'root_depth': opt(c, 'Rootdepth', 0.5), 'root_spread': opt(c, 'Rootspread', 1.0),
			'root_branches': opt(c, 'Rootbranches', 0.5), 'root_width': opt(c, 'Rootwidth', 1.0),
			'runners': int(opt(c, 'Runners', 0)), 'runner_length': opt(c, 'Runnerlength', 1.0),
			'plantlets': bool(opt(c, 'Plantlets', 1)), 'fiddleheads': int(opt(c, 'Fiddleheads', 0)),
			'fiddle_height': opt(c, 'Fiddleheight', 0.6), 'curl': opt(c, 'Curl', 0.7),
			'moss': opt(c, 'Moss', 0.0), 'moss_radius': opt(c, 'Mossradius', 1.0), 'sporophytes': opt(c, 'Sporophytes', 0.3),
			'layout': optm(c, 'Layout', 'single'), 'plants': int(opt(c, 'Plants', 1)), 'spacing': opt(c, 'Spacing', 1.0),
			'plant_var': opt(c, 'Plantvariation', 0.5), 'plant_turn': opt(c, 'Plantturn', 1.0),
			'grow_order': optm(c, 'Groworder', 'together'), 'garden_stagger': opt(c, 'Gardenstagger', 0.4)}


# ---------------------------------------------------------------------------
# Recálculo sin tirones (fase 7). La planta se calcula en Python puro (~1 s con un jardín de 16): en un hilo compite
# con TouchDesigner por el intérprete (medido: el cálculo 6,4 s y TD a ~110 ms por frame), así que va a un PROCESO
# aparte con el python.exe de TouchDesigner. Un hilo solo espera su respuesta (sin el intérprete) y geo_poll (Execute,
# encendido solo mientras hay trabajo) aplica el resultado; mientras, se sigue viendo la planta anterior.
# Lo pequeño (planta suelta que tardó < 40 ms) se calcula en el frame. Reroll Each Cycle: la planta de la vuelta
# siguiente se precalcula. Rebuild Instant = siempre en el frame. Estado en sys (no en el storage del COMP).
# ---------------------------------------------------------------------------
import json
import os
import random
import subprocess
import sys
import threading
import time

CACHE_N = 3
SMALL_MS = 40.0
NL = chr(10)
_ST = sys.__dict__.setdefault('_floragen_geo', {})
_VER = '%08x:' % random.getrandbits(32)
# el proceso: lee los pars (JSON) y este mismo código, calcula y devuelve cabecera JSON + la textura en bruto
WORKER = NL.join([
	'import sys, json, time',
	'data = sys.stdin.buffer.read()',
	'head, code = data.split(bytes([10]), 1)',
	'p = json.loads(head)',
	'ns = {"__name__": "floragen_worker"}',
	'exec(compile(code.decode("utf-8"), "geo_script", "exec"), ns)',
	't0 = time.perf_counter()',
	'r = ns["compute"](p)',
	'ms = (time.perf_counter() - t0) * 1000.0',
	'img = r["img"]',
	'h = {"nc": r["nc"], "nk": r["nk"], "rc": r["rc"], "rk": r["rk"], "box": {k: float(v) for k, v in r["box"].items()},',
	'     "shape": list(img.shape), "ms": ms, "poi": r["poi"], "fpts": r["fpts"]}',
	'out = sys.stdout.buffer',
	'out.write(json.dumps(h).encode("utf-8") + bytes([10]))',
	'out.write(img.astype("float32").tobytes())',
	'out.flush()', ''])


def camdata(f):
	"""Para la cámara (fase 8): flores (x, y, z, eje x, y, z, tamaño, nacimiento) de izquierda a derecha y una muestra de
	≤ 3000 puntos (x, y, z, nacimiento) ordenada por nacimiento (sin el suelo)."""
	poi = sorted([[float(v) for v in O] + [float(v) for v in ax] + [float(L), float(b)] for (O, ax, L, b) in f.poi],
				 key=lambda q: q[0])
	pts = []
	for (A, ra, B, rb, ba, bb, m, k, l) in f.caps:
		if k != 2.0 and m != M_GROUND:
			pts.append((A[0], A[1], A[2], ba))
			pts.append((B[0], B[1], B[2], bb))
	for c in f.cards:
		if c[4] != 3.0:
			O, U = c[0], c[1]
			pts.append((O[0], O[1], O[2], c[7]))
			pts.append((O[0] + U[0], O[1] + U[1], O[2] + U[2], c[8]))
	a = np.asarray(pts, dtype=np.float64).reshape(-1, 4)
	if len(a) > 3000:
		a = a[np.random.default_rng(1).choice(len(a), 3000, replace=False)]
	a = a[np.argsort(a[:, 3], kind='stable')]
	return poi, [[float(v) for v in r] for r in a]


def compute(p):
	f, box = build(p)
	img, nc, nk, rc, rk = pack(f)
	poi, fpts = camdata(f)
	return {'img': img, 'nc': nc, 'nk': nk, 'rc': rc, 'rk': rk, 'box': box, 'poi': poi, 'fpts': fpts}


def current(comp):
	"""Lo que se ve ahora (la cámara lee de aquí flores y puntos)."""
	st = _state(comp)
	return _get(st, st['last']) if st['last'] is not None else None


def _state(comp):
	st = _ST.setdefault(comp.path, {'cache': [], 'job': None, 'queue': [], 'last': None})
	st.setdefault('ms', 0.0)
	return st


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


def _exe():
	try:
		e = os.path.join(app.binFolder, 'python.exe')
	except Exception:
		return None
	return e if os.path.isfile(e) else None


def _run(job):
	"""En un hilo: lanza el proceso y espera (sin el intérprete de TD mientras espera)."""
	try:
		pr = subprocess.Popen([job['exe'], '-I', '-c', WORKER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
							  stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
		out, err = pr.communicate(job['payload'])
		i = out.index(10) if out else -1
		if pr.returncode != 0 or i < 0:
			raise RuntimeError(err.decode('utf-8', 'replace').strip()[-300:] or 'sin respuesta')
		h = json.loads(out[:i].decode('utf-8'))
		img = np.frombuffer(out[i + 1:], dtype=np.float32).reshape(h['shape']).copy()
		job['res'] = {'img': img, 'nc': h['nc'], 'nk': h['nk'], 'rc': h['rc'], 'rk': h['rk'], 'box': h['box'],
					  'poi': h['poi'], 'fpts': h['fpts']}
		job['ms'] = h['ms']
	except Exception as e:
		job['err'] = repr(e)
	job['done'] = True


def _start(comp, st):
	while st['job'] is None and st['queue']:
		key, p = st['queue'].pop(0)
		if _get(st, key) is not None:
			continue
		code = comp.op('geo_script').text.encode('utf-8')
		job = {'key': key, 'done': False, 'exe': _exe(), 't0': time.perf_counter(),
			   'payload': json.dumps(p).encode('utf-8') + bytes([10]) + code}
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
			st['ms'] = job.get('ms', st['ms'])
			_put(st, job['key'], job['res'], st['last'])
			comp.op('geo_data').cook(force=True)
		else:
			print('geo_data: AVISO, el cálculo aparte falló (%s); Rebuild Instant lo hace en el frame' % job.get('err'))
			st['fail'] = True
		_start(comp, st)
	if st['job'] is None and not st['queue']:
		pl = comp.op('geo_poll')
		if pl is not None:
			pl.par.active = False


def next_params(comp, p):
	"""Reroll Each Cycle (Loop o Audio Hit): los pars de la vuelta siguiente (params() suma 101 a la semilla por vuelta)."""
	c = comp.par
	g = getattr(c, 'Growtrigger', None)
	r = getattr(c, 'Reroll', None)
	if g is not None and r is not None and g.eval() in ('loop', 'hit') and r.eval():
		q = dict(p)
		q['seed'] = p['seed'] + 101
		return q
	return None


def heavy(st, p):
	"""¿Va aparte? Jardines siempre; una planta suelta si la última tardó más de SMALL_MS."""
	return (p.get('layout', 'single') != 'single' and int(p.get('plants', 1)) > 1) or st['ms'] > SMALL_MS


def apply(scriptOp, comp, res):
	scriptOp.copyNumpyArray(res['img'])
	box = res['box']
	new = [['caps', str(res['nc'])], ['cards', str(res['nk'])], ['rc', str(res['rc'])], ['rk', str(res['rk'])]]
	new += [[k, '%.5f' % box[k]] for k in ('cx', 'cz', 'rad', 'ymin', 'ymax')]
	st = _state(comp)
	if st.get('info_rows') != new:
		t = comp.op('geo_info')
		t.clear()                                              # sin leer sus celdas: evita un bucle de cocinado
		t.appendRows(new)
		st['info_rows'] = new


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = params(comp)
	key = _VER + repr(p)
	st = _state(comp)
	rb = getattr(comp.par, 'Rebuildmode', None)
	smooth = (rb is not None and rb.eval() == 'smooth' and comp.op('geo_poll') is not None
			  and not st.get('fail') and _exe() is not None)        # builds 1–6 o sin python.exe: en el frame
	res = _get(st, key)
	old = _get(st, st['last']) if st['last'] is not None else None
	if res is None and (not smooth or old is None or not heavy(st, p)):
		t0 = time.perf_counter()
		res = compute(p)                                       # Instant, lo pequeño o la primera vez (carga en frío)
		st['ms'] = (time.perf_counter() - t0) * 1000.0
		_put(st, key, res, st['last'])
	if res is not None:
		apply(scriptOp, comp, res)
		st['last'] = key
	else:
		scriptOp.copyNumpyArray(old['img'])                    # sigue la anterior hasta que llegue la nueva
		_request(comp, st, key, p, True)
	nq = next_params(comp, p)
	if nq is not None and smooth and heavy(st, p):
		_request(comp, st, _VER + repr(nq), nq, False)
	return
'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Parches de los shaders (sobre los de build2; se comprueba que cada uno entra una vez)
# ---------------------------------------------------------------------------
def patch(dat, pairs):
	t = dat.text
	for old, new in pairs:
		if new in t:
			continue
		if t.count(old) != 1:
			print('build3: AVISO, no encuentro en %s: %s' % (dat.name, old[:60]))
			continue
		t = t.replace(old, new)
	dat.text = t

patch(comp.op('caps_vertex'), [
	("	float g = uGrow.x * (1.0 - clamp((uGrow.z - 0.55) / 0.45, 0.0, 1.0));",
	 "	// filamentos y puntos (material 1 y 2) se recogen ya al empezar a marchitarse; el tallo, en la segunda mitad\n"
	 "	bool part = D.z > 0.5 && D.z < 2.5;\n"
	 "	float g = uGrow.x * (1.0 - (part ? clamp(uGrow.z / 0.6, 0.0, 1.0) : clamp((uGrow.z - 0.55) / 0.45, 0.0, 1.0)));"),
	("		B = mix(A, B, f);\n",
	 "		B = mix(A, B, f);\n"
	 "		if (kind == 1) { A.w *= f; B.w = A.w; }   // punto: crece de radio\n"),
])
patch(comp.op('caps_pixel'), [
	("uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)\n",
	 "uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)\n"
	 "uniform vec4 uPetalFill;  // material 1 (filamentos, cabezas, cuentas)\n"
	 "uniform vec4 uCenterFill; // material 2 (anteras)\n"
	 "uniform vec4 uMatInk;     // línea del material 1 (tinta en Line, pétalo oscurecido en Fill)\n"
	 "uniform vec4 uRootFill;   // material 4 (raíces)\n"),
	("	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);\n	vec4 c = mix(uStemFill, ic, ink) * cov * uGrow.w;",
	 "	bool m1 = vInfo.x > 0.5 && vInfo.x < 1.5, m2 = vInfo.x > 1.5 && vInfo.x < 2.5, m4 = vInfo.x > 3.5;\n"
	 "	vec4 ic = m1 ? uMatInk : vec4(uInk.rgb * uInk.a, uInk.a);\n"
	 "	vec4 fc = m1 ? uPetalFill : (m2 ? uCenterFill : (m4 ? uRootFill : uStemFill));\n"
	 "	vec4 c = mix(fc, ic, ink) * cov * uGrow.w;"),
])
patch(comp.op('cards_vertex'), [
	("	float wc = clamp((uGrow.z - 0.45 * seed) * 2.2, 0.0, 1.0);",
	 "	float wc = cls == 3 ? 0.0 : clamp((uGrow.z - 0.45 * seed) * 2.2, 0.0, 1.0);   // el suelo no se marchita"),
	("		su = sv = lp * (1.0 + 0.12 * uBloom.x);",
	 "		su = sv = cls == 3 ? 1.0 : lp * (1.0 + 0.12 * uBloom.x);"),
	("	float s = mix(-0.08, 1.08, P0.x + 0.5);",
	 "	float s = mix(abs(T0.w - 7.0) < 0.5 ? -0.3 : -0.08, 1.08, P0.x + 0.5);   // monstera: lóbulos bajo el pecíolo"),
])
patch(comp.op('cards_pixel'), [
	("	if (sh == 4) return pow(1.0 - x, 0.7)",
	 "	if (sh == 7) return sqrt(max(0.0, 1.0 - pow((s - 0.38) / 0.62, 2.0)));\n"
	 "	if (sh == 8) return pow(sin(3.14159 * x), 0.75) * (0.55 + 0.45 * abs(cos(x * 3.14159 * 3.5)));\n"
	 "	if (sh == 4) return pow(1.0 - x, 0.7)"),
	("		f = max(f, max(-s, s - 1.0) * asp);",
	 "		f = max(f, max(sh == 7 ? -s - 0.3 : -s, s - 1.0) * asp);"),
	("			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));\n",
	 "			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));\n"
	 "		if (sh == 7)\n		{\n"
	 "			// monstera: seno en la base, cortes desde el borde y agujeros junto al nervio\n"
	 "			f = max(f, 0.3 - length(vec2(s * asp, t)));\n"
	 "			float N = 5.0 + floor(vShape.z * 3.0);\n"
	 "			float at = abs(t);\n"
	 "			float q = (s - at * 0.12) * N;\n"
	 "			float ds = abs(fract(q) - 0.5) / N * asp;\n"
	 "			float on = step(0.08, s) * step(s, 0.88);\n"
	 "			float sd = sign(t) * 17.0 + vShape.z * 50.0;\n"
	 "			if (at > 0.42 && on > 0.5 && Hash(floor(q) + sd) > 0.2) f = max(f, 0.03 + 0.08 * (at - 0.42) - ds);\n"
	 "			if (on > 0.5 && Hash(floor(q) * 3.0 + sd) > 0.4) f = max(f, 0.075 - length(vec2(ds, (at - 0.25) * 0.7)));\n"
	 "		}\n"),
	("		if (dpx > 0.0 || vFade < 0.999 || uGrow.w < 0.999) discard;",
	 "		if (dpx > 0.0 || vFade < 0.999 || uGrow.w < 0.999 || cls == 3) discard;   // el suelo no tapa (raíces)"),
	("	det *= inside;",
	 "	if (cls == 3 && uDetail.w > 0.5)\n	{\n"
	 "		if (uDetail.w < 1.5)\n		{\n"
	 "			// Hatch: rayas cortas de tierra\n"
	 "			float q = t * 14.0;\n"
	 "			float gq = max(length(vec2(dFdx(q), dFdy(q))), 1e-6);\n"
	 "			det = clamp(dw * 0.5 + 0.5 - abs(fract(q + 0.5) - 0.5) / gq, 0.0, 1.0)\n"
	 "				* step(0.45, Hash(floor(q) * 7.0 + floor(s * asp * 2.0 + Hash(floor(q)) * 3.0)))\n"
	 "				* clamp((0.33 - gq) / 0.1, 0.0, 1.0);   // de canto, sin rayado apelmazado\n"
	 "		}\n		else\n		{\n"
	 "			// Stipple: puntos repartidos\n"
	 "			vec2 g2 = vec2(s * asp, t) * 9.0;\n"
	 "			vec2 cl = floor(g2);\n"
	 "			vec2 fr = fract(g2) - 0.5 - (vec2(Hash(cl.x * 13.0 + cl.y), Hash(cl.y * 7.0 + cl.x * 3.0)) - 0.5) * 0.6;\n"
	 "			float gg = max(length(vec2(dFdx(g2.x), dFdy(g2.x))), 1e-6);\n"
	 "			float gy = max(length(vec2(dFdx(g2.y), dFdy(g2.y))), 1e-6);\n"
	 "			det = clamp(0.5 - (length(fr) - 0.07) / max(gg, gy), 0.0, 1.0) * step(0.45, Hash(cl.x * 31.0 + cl.y * 17.0))\n"
	 "				* clamp((0.3 - max(gg, gy)) / 0.1, 0.0, 1.0);\n"
	 "		}\n	}\n"
	 "	det *= inside;"),
	("		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : uCenter.rgb);",
	 "		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : (cls == 3 ? uGround.rgb : uCenter.rgb));"),
	("		fill = vec4(base, 1.0);",
	 "		fill = cls == 3 ? vec4(base * uGround.a, uGround.a) : vec4(base, 1.0);"),
	("uniform vec4 uCenter;\n", "uniform vec4 uCenter;\nuniform vec4 uGround;   // suelo (Fill): rgb, alfa\n"),

	("	else if (cls == 2)\n	{\n		vec2 q = vec2((s - 0.5) * 2.0, t);",
	 "	else if (cls == 2 && vShape.w > 1.5)\n	{\n		det = 0.0;   // Plain\n	}\n"
	 "	else if (cls == 2 && vShape.w > 0.5)\n	{\n"
	 "		// Rings: anillos concéntricos\n"
	 "		float rr = length(vec2((s - 0.5) * 2.0, t)) * 4.0;\n"
	 "		float dr = abs(fract(rr + 0.5) - 0.5) / 4.0;\n"
	 "		det = clamp(dw * 0.5 + 0.5 - dr / gt, 0.0, 1.0) * step(rr, 3.6) * step(0.5, rr);\n	}\n"
	 "	else if (cls == 2)\n	{\n		vec2 q = vec2((s - 0.5) * 2.0, t);"),
])

P = 'parent().par.'
def fillc(col):
	return tuple("(%s%s%s if %sStyle.eval() == 'fill' else %sPapercolor%s * %sPapercolora)" % (P, col, c, P, P, c, P) for c in 'rgb') + \
		("(1.0 if %sStyle.eval() == 'fill' else %sPapercolora)" % (P, P),)
MATINK = tuple("(%sPetalcolor%s * 0.55 if %sStyle.eval() == 'fill' else %sInkcolor%s * %sInkcolora)" % (P, c, P, P, c, P) for c in 'rgb') + \
	("(1.0 if %sStyle.eval() == 'fill' else %sInkcolora)" % (P, P),)

def set_uniform(m, uname, exprs):
	idx = None
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			idx = i
	if idx is None:
		idx = m.seq.vec.numBlocks
		m.seq.vec.numBlocks = idx + 1
		setpar(m, 'vec%dname' % idx, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(m, 'vec%dvalue%s' % (idx, cn), e)

for name in ('caps_mat', 'caps_depth_mat'):
	m = comp.op(name)
	set_uniform(m, 'uPetalFill', fillc('Petalcolor'))
	set_uniform(m, 'uCenterFill', fillc('Centercolor'))
	set_uniform(m, 'uMatInk', MATINK)
	set_uniform(m, 'uRootFill', fillc('Rootcolor'))
for name in ('cards_mat', 'cards_depth_mat'):
	m = comp.op(name)
	set_uniform(m, 'uGround', tuple(P + 'Groundcolor' + c for c in 'rgba'))
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == 'uDetail':
			setexpr(m, 'vec%dvaluew' % i, "['none', 'hatch', 'stipple'].index(%sGrounddetail.eval())" % P)
g = comp.op('geo_data')
g.cook(force=True)
print('build3: OK  caps=%s cards=%s' % (comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]))

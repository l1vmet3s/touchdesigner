# metroGEN — build1: motor (red procedural, haces de líneas paralelas, curvas, estaciones, correspondencias, encuadre)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Plano de metro 2D. La red sale de una rejilla octilineal (0 / 45 / 90°): cada línea es un paseo desde un borde
#   (o un anillo), que prefiere seguir recto, ir hacia el lado opuesto y, con Bundle, compartir tramos con otras.
#   Donde varias líneas comparten un tramo se dibujan en paralelo (haz), con el orden de la línea de índice más
#   bajo del tramo (así el orden no se cruza a lo largo del haz). Las esquinas se redondean con arcos concéntricos.
#
#   data (Script TOP 1024 × N, 32f; solo cocina al cambiar un par que lee): primitivas (segmento / arco), celdas de
#   una rejilla de búsqueda con sus listas (primitivas ordenadas por línea; estaciones), estaciones y colores.
#   → draw_glsl (por píxel: celda → distancia a cada primitiva de cada línea → composición línea a línea con
#   Opacity / Multiply; después estaciones, finales de línea y correspondencias) → null_out → out1.
#   Cámara: encuadre automático de la red (Margin) + Zoom, Pan X / Y y Rotate en el shader (no recalcula nada).

comp = me.parent()
VERSION = '0.1.0'
TAG = 'build1'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('{}: AVISO, {}.{} = {!r}: {}'.format(TAG, o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, rgb):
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
pg = page('Network')
num(pg, 'i', 'Seed', 'Seed', 1, 0, 999)
pulse(pg, 'Reroll', 'Reroll')
num(pg, 'i', 'Lines', 'Lines', 7, 1, 12, (True, True))
num(pg, 'i', 'Rings', 'Ring Lines', 1, 0, 2, (True, True))
num(pg, 'i', 'Gridsize', 'Grid Size', 26, 8, 60, (True, True))
menu(pg, 'Angles', 'Angles', ['octi', 'ortho'], ['45° + 90°', '90° Only'], 'octi')
num(pg, 'f', 'Length', 'Length', 1.0, 0.3, 2.0, (True, True))
num(pg, 'f', 'Turns', 'Turns', 0.35, 0.0, 1.0, (True, True))
num(pg, 'f', 'Centerpull', 'Center Pull', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Bundle', 'Bundle', 0.5, 0.0, 1.0, (True, True))
num(pg, 'i', 'Stationspacing', 'Station Spacing', 2, 1, 6, (True, True))

pg = page('Lines')
num(pg, 'f', 'Linewidth', 'Line Width', 0.22, 0.02, 0.6)
num(pg, 'f', 'Cornerradius', 'Corner Radius', 0.9, 0.0, 3.0)
num(pg, 'f', 'Bundlegap', 'Bundle Gap', 1.15, 0.0, 2.5)
num(pg, 'f', 'Lineopacity', 'Line Opacity', 1.0, 0.0, 1.0, (True, True))
menu(pg, 'Lineblend', 'Line Blend', ['over', 'multiply'], ['Over', 'Multiply'], 'over')
menu(pg, 'Palette', 'Palette', ['classic', 'soft', 'monoaccent', 'mono'],
	 ['Classic', 'Soft', 'Mono + Accent', 'Mono'], 'classic')
color(pg, 'Monocolor', 'Mono Color', (0.92, 0.92, 0.9))
color(pg, 'Accentcolor', 'Accent Color', (0.93, 0.1, 0.12))
num(pg, 'i', 'Accentlines', 'Accent Lines', 2, 0, 12, (True, True))

pg = page('Stations')
menu(pg, 'Stationstyle', 'Station Style', ['none', 'tick', 'dot', 'linedot', 'circle', 'ring'],
	 ['None', 'Tick', 'Dot', 'Line Color Dot', 'Circle', 'Ring'], 'circle')
num(pg, 'f', 'Stationsize', 'Station Size', 0.75, 0.2, 2.5)
menu(pg, 'Interstyle', 'Interchange Style', ['none', 'capsule', 'ring', 'linedots', 'bigcircle'],
	 ['None', 'Capsule', 'Ring', 'Line Color Dots', 'Big Circle'], 'capsule')
num(pg, 'f', 'Intersize', 'Interchange Size', 0.95, 0.2, 3.0)
menu(pg, 'Terminus', 'Line End', ['none', 'bar', 'circle', 'station'], ['None', 'Bar', 'Circle', 'Like Station'], 'bar')
num(pg, 'f', 'Outlinewidth', 'Outline Width', 0.3, 0.0, 1.0)
color(pg, 'Fillcolor', 'Fill Color', (1.0, 1.0, 1.0))
color(pg, 'Outlinecolor', 'Outline Color', (0.08, 0.08, 0.1))

pg = page('Camera')
num(pg, 'f', 'Zoom', 'Zoom', 1.0, 0.25, 12.0)
num(pg, 'f', 'Panx', 'Pan X', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Pany', 'Pan Y', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Rotate', 'Rotate', 0.0, -180.0, 180.0, (False, False))
num(pg, 'f', 'Margin', 'Margin', 0.06, 0.0, 0.3, (True, True))

pg = page('Look')
color(pg, 'Bgcolor', 'Background', (0.95, 0.94, 0.91))
num(pg, 'f', 'Bgalpha', 'Background Alpha', 1.0, 0.0, 1.0, (True, True))

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'metroGEN · Módulo 60 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/metroGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
for n_, en in (('Monocolor', "me.par.Palette in ('monoaccent', 'mono')"),
			   ('Accentcolor', "me.par.Palette == 'monoaccent'"), ('Accentlines', "me.par.Palette == 'monoaccent'")):
	for sub in getattr(comp.par, n_ + ('r' if n_.endswith('color') else '')).tuplet:
		sub.enableExpr = en
try:
	order = ['Network', 'Lines', 'Stations', 'Camera', 'Look', 'Audio', 'Modulate', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))
print('{}: parámetros OK'.format(TAG))

# ---------------------------------------------------------------------------
# 2. util: red, geometría y textura de datos
# ---------------------------------------------------------------------------
UTIL = r'''# util de metroGEN: red procedural, geometría (haces, curvas, estaciones) y textura de datos para draw_glsl.
# Unidades del mundo = celdas de la rejilla (un nodo por entero). Todo se recalcula solo al cambiar un par que lee
# el Script TOP data (leerlos en el cook crea la dependencia).
import math
import random
import numpy as np

TW = 1024
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
PALETTES = {
	'classic': ['#e5352b', '#2e5fd8', '#2f9e48', '#f4c430', '#f08a24', '#8e44ad', '#ec6aa8', '#3cb6e8',
				'#8b5a2b', '#1d6b44', '#9aa0a6', '#14a5a0'],
	'soft': ['#ee6352', '#4a86d8', '#74bd62', '#ffdc5e', '#f6a93b', '#a984c8', '#f3a5c5', '#84d2f4',
			 '#a8a8a8', '#3b9a6a', '#5f78c4', '#ea7a4a'],
}

def hexrgb(h):
	return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))

def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default

def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def aspect(comp):
	w, h = canvas(comp)
	return w / max(1.0, float(h))

def _turn(a, b):
	t = abs(a - b) % 8
	return min(t, 8 - t)

def _ekey(a, b):
	return (a, b) if a <= b else (b, a)

# ---------------------------------------------------------------------------
# red: líneas como listas de nodos de la rejilla
# ---------------------------------------------------------------------------
def _ring(rng, W, H, k, octi):
	cx = W // 2 + rng.randint(-1, 1)
	cy = H // 2 + rng.randint(-1, 1)
	f = 0.2 + 0.13 * k + rng.uniform(-0.03, 0.03)
	a = max(2, int(round(W * f)))
	b = max(2, int(round(H * f * 1.15)))
	a = min(a, cx - 1, W - cx - 1)
	b = min(b, cy - 1, H - cy - 1)
	c = int(round(min(a, b) * 0.45)) if octi else 0
	corners = [(cx - a + c, cy + b), (cx + a - c, cy + b), (cx + a, cy + b - c), (cx + a, cy - b + c),
			   (cx + a - c, cy - b), (cx - a + c, cy - b), (cx - a, cy - b + c), (cx - a, cy + b - c)]
	nodes = [corners[0]]
	for i in range(8):
		tx, ty = corners[(i + 1) % 8]
		x, y = nodes[-1]
		while (x, y) != (tx, ty):
			x += (tx > x) - (tx < x)
			y += (ty > y) - (ty < y)
			nodes.append((x, y))
	return nodes   # cerrado: el último = el primero

def _walk(rng, W, H, allowed, edges, nlines_edge, P):
	side = rng.randrange(4)
	lo = lambda n: int(round(n * 0.15))
	hi = lambda n: int(round(n * 0.85))
	if side == 0:
		x, y, d = 0, rng.randint(lo(H), hi(H)), 0
		tgt = (W, rng.uniform(0, H))
	elif side == 1:
		x, y, d = W, rng.randint(lo(H), hi(H)), 4
		tgt = (0, rng.uniform(0, H))
	elif side == 2:
		x, y, d = rng.randint(lo(W), hi(W)), 0, 2
		tgt = (rng.uniform(0, W), H)
	else:
		x, y, d = rng.randint(lo(W), hi(W)), H, 6
		tgt = (rng.uniform(0, W), 0)
	nodes = [(x, y)]
	seen = {(x, y)}
	run = 0
	maxsteps = int(P['length'] * (W + H) * 0.8)
	minsteps = int(0.55 * min(W, H))
	cx, cy, half = W * 0.5, H * 0.5, 0.5 * math.hypot(W, H)
	for step in range(maxsteps):
		best, bestd = None, None
		for nd in allowed:
			t = _turn(nd, d)
			if t > 2 or (t and run < 2):
				continue
			dx, dy = DIRS[nd]
			nx, ny = x + dx, y + dy
			if nx < 0 or ny < 0 or nx > W or ny > H or (nx, ny) in seen:
				continue
			if (x in (0, W) and nx == x) or (y in (0, H) and ny == y):
				continue            # no ir por el borde
			e = _ekey((x, y), (nx, ny))
			used = len(edges.get(e, ()))
			if used >= 4:
				continue
			ln = math.hypot(dx, dy)
			ux, uy = dx / ln, dy / ln
			s = (1.0 - P['turns']) * 3.0 + 0.4 if t == 0 else P['turns'] * (2.6 if t == 1 else 1.2)
			vx, vy = tgt[0] - x, tgt[1] - y
			vl = math.hypot(vx, vy) + 1e-6
			s += 1.1 * (ux * vx + uy * vy) / vl
			wx, wy = cx - x, cy - y
			wl = math.hypot(wx, wy) + 1e-6
			s += P['center'] * 1.6 * (ux * wx + uy * wy) / wl * min(1.0, wl / half * 2.0)
			if used:
				s += P['bundle'] * 2.6
			s += rng.random() * 0.9
			if best is None or s > best:
				best, bestd = s, nd
		if bestd is None:
			break
		run = run + 1 if bestd == d else 1
		d = bestd
		x, y = x + DIRS[d][0], y + DIRS[d][1]
		nodes.append((x, y))
		seen.add((x, y))
		if len(nodes) > minsteps and (x in (0, W) or y in (0, H)):
			break
	return nodes

def network(comp):
	"""Red procedural: lista de líneas {'nodes', 'closed'} sobre una rejilla W × H."""
	seed = int(pv(comp, 'Seed', 1))
	n = int(pv(comp, 'Lines', 7))
	rings = min(int(pv(comp, 'Rings', 1)), n)
	W = int(pv(comp, 'Gridsize', 26))
	H = max(6, int(round(W / max(0.3, aspect(comp)))))
	octi = pv(comp, 'Angles', 'octi') == 'octi'
	allowed = list(range(8)) if octi else [0, 2, 4, 6]
	P = {'length': float(pv(comp, 'Length', 1.0)), 'turns': float(pv(comp, 'Turns', 0.35)),
		 'center': float(pv(comp, 'Centerpull', 0.5)), 'bundle': float(pv(comp, 'Bundle', 0.5))}
	rng = random.Random(seed * 7919 + 17)
	edges = {}
	lines = []
	for k in range(n):
		if k < rings:
			nodes = _ring(rng, W, H, k, octi)
			closed = True
		else:
			nodes = []
			for _ in range(6):
				nodes = _walk(rng, W, H, allowed, edges, None, P)
				if len(nodes) >= max(4, int(0.4 * min(W, H))):
					break
			closed = False
		if len(nodes) < 2:
			continue
		for a, b in zip(nodes[:-1], nodes[1:]):
			edges.setdefault(_ekey(a, b), []).append(len(lines))
		lines.append({'nodes': nodes, 'closed': closed})
	return {'lines': lines, 'W': W, 'H': H, 'seed': seed}

# ---------------------------------------------------------------------------
# geometría: haces, esquinas redondeadas, estaciones
# ---------------------------------------------------------------------------
def _unit(v):
	l = math.hypot(v[0], v[1])
	return (v[0] / l, v[1] / l) if l > 1e-9 else (0.0, 0.0)

def _isect(p, d, q, e):
	den = d[0] * e[1] - d[1] * e[0]
	if abs(den) < 1e-9:
		return None
	t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
	return (p[0] + d[0] * t, p[1] + d[1] * t)

def geometry(comp, net):
	w = float(pv(comp, 'Linewidth', 0.22))
	gap = w * float(pv(comp, 'Bundlegap', 1.15))
	R0 = float(pv(comp, 'Cornerradius', 0.9))
	S = int(pv(comp, 'Stationspacing', 2))
	lines = net['lines']
	# tramos: líneas que los usan (orden = índice) y sentido de la primera (líder)
	edge_lines = {}
	for k, L in enumerate(lines):
		nd = L['nodes']
		for i in range(len(nd) - 1):
			edge_lines.setdefault(_ekey(nd[i], nd[i + 1]), []).append((k, nd[i], nd[i + 1]))
	offs = {}
	for e, lst in edge_lines.items():
		ks = sorted(set(x[0] for x in lst))
		lead = min(lst, key=lambda x: x[0])
		dv = _unit((lead[2][0] - lead[1][0], lead[2][1] - lead[1][1]))
		nrm = (-dv[1], dv[0])
		m = len(ks)
		for j, k in enumerate(ks):
			o = (j - (m - 1) * 0.5) * gap
			offs[(k, e)] = (nrm[0] * o, nrm[1] * o)
	# nodos: qué líneas pasan y en qué direcciones (cruces = direcciones de más de una clase)
	node_info = {}
	for k, L in enumerate(lines):
		nd = L['nodes']
		m = len(nd) - 1 if L['closed'] else len(nd)
		for i in range(m):
			node_info.setdefault(nd[i], {'lines': [], 'cls': set(), 'end': False})
			inf = node_info[nd[i]]
			inf['lines'].append((k, i))
			for j in (i - 1, i + 1):
				if L['closed'] or 0 <= j < len(nd):
					q = nd[j % (len(nd) - 1)] if L['closed'] else nd[j]
					dd = _unit((q[0] - nd[i][0], q[1] - nd[i][1]))
					ang = int(round(math.degrees(math.atan2(dd[1], dd[0])) / 45.0)) % 4
					inf['cls'].add(ang)
			if not L['closed'] and i in (0, len(nd) - 1):
				inf['end'] = True
	junction = set(nd for nd, inf in node_info.items()
				   if len(set(x[0] for x in inf['lines'])) > 1 and (len(inf['cls']) > 1 or inf['end']))

	prims, stations = [], []
	line_pts = {}      # (k, nodo) -> punto de la línea en ese nodo
	for k, L in enumerate(lines):
		nd = L['nodes']
		closed = L['closed']
		ne = len(nd) - 1
		E = [_ekey(nd[i], nd[i + 1]) for i in range(ne)]
		D = [_unit((nd[i + 1][0] - nd[i][0], nd[i + 1][1] - nd[i][1])) for i in range(ne)]
		V = [offs[(k, E[i])] for i in range(ne)]
		# puntos de esquina (con el desfase del haz) y su desfase medio (radio concéntrico)
		Q = []
		def node_pt(i, a, b):
			N = nd[i]
			da, db = D[a], D[b]
			va, vb = V[a], V[b]
			if abs(da[0] * db[1] - da[1] * db[0]) < 1e-6:
				if abs(va[0] - vb[0]) + abs(va[1] - vb[1]) < 1e-9:
					return []
				j = 0.5 * math.hypot(vb[0] - va[0], vb[1] - va[1])
				return [((N[0] + va[0] - da[0] * j, N[1] + va[1] - da[1] * j), va),
						((N[0] + vb[0] + da[0] * j, N[1] + vb[1] + da[1] * j), vb)]
			c = _isect((N[0] + va[0], N[1] + va[1]), da, (N[0] + vb[0], N[1] + vb[1]), db)
			return [(c, ((va[0] + vb[0]) * 0.5, (va[1] + vb[1]) * 0.5))]
		if closed:
			for i in range(ne):
				Q += node_pt(i, (i - 1) % ne, i)
		else:
			Q.append(((nd[0][0] + V[0][0], nd[0][1] + V[0][1]), V[0]))
			for i in range(1, ne):
				Q += node_pt(i, i - 1, i)
			Q.append(((nd[-1][0] + V[-1][0], nd[-1][1] + V[-1][1]), V[-1]))
		_fillet(prims, k, Q, closed, R0, w)
		# puntos por nodo y estaciones
		def pt_at(i):
			N = nd[i]
			if closed:
				a, b = (i - 1) % ne, i % ne
			else:
				a, b = max(i - 1, 0), min(i, ne - 1)
			va, vb = V[a], V[b]
			straight = abs(D[a][0] - D[b][0]) + abs(D[a][1] - D[b][1]) < 1e-6 and \
				abs(va[0] - vb[0]) + abs(va[1] - vb[1]) < 1e-9
			return (N[0] + (va[0] + vb[0]) * 0.5, N[1] + (va[1] + vb[1]) * 0.5), straight, D[b]
		count = range(ne) if closed else range(len(nd))
		dist = S // 2 if closed else 0
		marks = []
		for i in count:
			pnt, straight, dv = pt_at(i)
			line_pts[(k, nd[i])] = pnt
			if not closed and i in (0, len(nd) - 1):
				dv0 = D[0] if i == 0 else D[-1]
				stations.append({'kind': 2, 'line': k, 'p': pnt, 'dir': dv0})
				dist = 0
				continue
			if nd[i] in junction:
				dist = 0
				continue
			dist += 1
			if dist >= S and straight:
				marks.append((i, pnt, dv))
				dist = 0
		for i, pnt, dv in marks:
			shared = len(set(x[0] for x in node_info[nd[i]]['lines'])) > 1
			if shared:
				junction.add(nd[i])
			else:
				stations.append({'kind': 0, 'line': k, 'p': pnt, 'dir': dv})
	# correspondencias: cápsula entre los dos puntos más alejados + un punto por línea (Line Color Dots)
	for nd in sorted(junction):
		ks = sorted(set(x[0] for x in node_info[nd]['lines']))
		pts = [line_pts[(k, nd)] for k in ks if (k, nd) in line_pts]
		if not pts:
			continue
		A, B, best = pts[0], pts[0], -1.0
		for i in range(len(pts)):
			for j in range(i + 1, len(pts)):
				dd = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
				if dd > best:
					A, B, best = pts[i], pts[j], dd
		stations.append({'kind': 1, 'line': ks[0], 'p': A, 'p2': B, 'dir': (1.0, 0.0)})
		for k in ks:
			if (k, nd) in line_pts:
				stations.append({'kind': 3, 'line': k, 'p': line_pts[(k, nd)], 'dir': (1.0, 0.0)})
	return prims, stations

def _fillet(prims, k, Q, closed, R0, w):
	"""Polilínea de esquinas → segmentos y arcos. Q: [(punto, desfase medio)]."""
	n = len(Q)
	if n < 2:
		return
	pts = [q[0] for q in Q]
	arcs = {}
	idx = range(n) if closed else range(1, n - 1)
	for i in idx:
		P0, P1, P2 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
		d1 = _unit((P1[0] - P0[0], P1[1] - P0[1]))
		d2 = _unit((P2[0] - P1[0], P2[1] - P1[1]))
		cr = d1[0] * d2[1] - d1[1] * d2[0]
		th = math.atan2(cr, d1[0] * d2[0] + d1[1] * d2[1])
		if abs(th) < 1e-3:
			continue
		out = _unit((d1[0] - d2[0], d1[1] - d2[1]))
		v = Q[i][1]
		R = max(R0 + v[0] * out[0] + v[1] * out[1], 0.0)
		l1 = math.hypot(P1[0] - P0[0], P1[1] - P0[1])
		l2 = math.hypot(P2[0] - P1[0], P2[1] - P1[1])
		f1 = 1.0 if (not closed and i - 1 == 0) else 0.5
		f2 = 1.0 if (not closed and i + 1 == n - 1) else 0.5
		tn = math.tan(abs(th) * 0.5)
		t = R * tn
		tmax = min(l1 * f1, l2 * f2)
		if t > tmax:
			t = tmax
			R = t / max(tn, 1e-6)
		if R < 1e-4:
			continue
		T1 = (P1[0] - d1[0] * t, P1[1] - d1[1] * t)
		T2 = (P1[0] + d2[0] * t, P1[1] + d2[1] * t)
		sg = 1.0 if th > 0 else -1.0
		O = (T1[0] - d1[1] * R * sg, T1[1] + d1[0] * R * sg)
		a0 = math.atan2(T1[1] - O[1], T1[0] - O[0])
		arcs[i] = (T1, T2, O, R, a0, th)
	s = 0.0
	cur = pts[0] if not closed else (arcs[0][1] if 0 in arcs else pts[0])
	order = list(range(1, n)) + ([0] if closed else [])
	for i in order:
		if i in arcs:
			T1, T2, O, R, a0, th = arcs[i]
			L = math.hypot(T1[0] - cur[0], T1[1] - cur[1])
			if L > 1e-6:
				prims.append((0, k, cur[0], cur[1], T1[0], T1[1], s, s + L, 0.0))
				s += L
			L = abs(th) * R
			prims.append((1, k, O[0], O[1], R, a0, s, s + L, th))
			s += L
			cur = T2
		else:
			P = pts[i]
			L = math.hypot(P[0] - cur[0], P[1] - cur[1])
			if L > 1e-6:
				prims.append((0, k, cur[0], cur[1], P[0], P[1], s, s + L, 0.0))
				s += L
			cur = P

# ---------------------------------------------------------------------------
# colores y textura de datos
# ---------------------------------------------------------------------------
def line_colors(comp, n, seed):
	pal = pv(comp, 'Palette', 'classic')
	rng = random.Random(seed * 31 + 5)
	if pal in PALETTES:
		cols = [hexrgb(h) for h in PALETTES[pal]]
		rng.shuffle(cols)
		return [cols[i % len(cols)] for i in range(n)], [i for i in range(n)]
	mono = (float(pv(comp, 'Monocolorr', 0.9)), float(pv(comp, 'Monocolorg', 0.9)), float(pv(comp, 'Monocolorb', 0.9)))
	acc = (float(pv(comp, 'Accentcolorr', 1)), float(pv(comp, 'Accentcolorg', 0)), float(pv(comp, 'Accentcolorb', 0)))
	na = int(pv(comp, 'Accentlines', 2)) if pal == 'monoaccent' else 0
	chosen = set(rng.sample(range(n), min(na, n))) if n else set()
	cols = [acc if i in chosen else mono for i in range(n)]
	z = [i + (100 if i in chosen else 0) for i in range(n)]   # las de acento encima
	return cols, z

def pack(comp):
	net = network(comp)
	prims, stations = geometry(comp, net)
	nl = len(net['lines'])
	cols, z = line_colors(comp, nl, net['seed'])
	w = float(pv(comp, 'Linewidth', 0.22))
	ss = float(pv(comp, 'Stationsize', 0.75))
	si = float(pv(comp, 'Intersize', 0.95))
	pad_l = w * 0.5 + 0.12
	pad_s = max(ss, si, 1.6) * w * 1.7 + w + 0.12
	# orden de dibujo: por z de la línea; estaciones por tipo (estación, final, puntos, cápsula)
	prims.sort(key=lambda p: (z[p[1]], p[1], p[6]))
	korder = {0: 0, 2: 1, 3: 2, 1: 3}
	stations.sort(key=lambda s: (korder[s['kind']], z[s['line']]))
	# caja de la red
	xs, ys = [], []
	for p in prims:
		if p[0] == 0:
			xs += [p[2], p[4]]; ys += [p[3], p[5]]
		else:
			xs += [p[2] - p[4], p[2] + p[4]]; ys += [p[3] - p[4], p[3] + p[4]]
	if not xs:
		xs, ys = [0.0, 1.0], [0.0, 1.0]
	m = w * 1.5
	bb = (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)
	gpad = pad_s + 0.5
	gx0, gy0 = bb[0] - gpad, bb[1] - gpad
	ext = max(bb[2] - bb[0], bb[3] - bb[1]) + 2 * gpad
	cell = max(ext / 40.0, 0.3)
	gx = int(math.ceil((bb[2] - bb[0] + 2 * gpad) / cell))
	gy = int(math.ceil((bb[3] - bb[1] + 2 * gpad) / cell))
	cp = [[] for _ in range(gx * gy)]
	cs = [[] for _ in range(gx * gy)]
	def cells(x0, y0, x1, y1):
		i0 = max(0, int((x0 - gx0) // cell)); i1 = min(gx - 1, int((x1 - gx0) // cell))
		j0 = max(0, int((y0 - gy0) // cell)); j1 = min(gy - 1, int((y1 - gy0) // cell))
		for j in range(j0, j1 + 1):
			for i in range(i0, i1 + 1):
				yield j * gx + i
	for n_, p in enumerate(prims):
		if p[0] == 0:
			box = (min(p[2], p[4]) - pad_l, min(p[3], p[5]) - pad_l, max(p[2], p[4]) + pad_l, max(p[3], p[5]) + pad_l)
		else:
			r = p[4] + pad_l
			box = (p[2] - r, p[3] - r, p[2] + r, p[3] + r)
		for c in cells(*box):
			cp[c].append(n_)
	for n_, s in enumerate(stations):
		p1 = s['p']
		p2 = s.get('p2', p1)
		box = (min(p1[0], p2[0]) - pad_s, min(p1[1], p2[1]) - pad_s, max(p1[0], p2[0]) + pad_s, max(p1[1], p2[1]) + pad_s)
		for c in cells(*box):
			cs[c].append(n_)
	np_, ns = len(prims), len(stations)
	I = [i for lst in cp for i in lst]
	J = [i for lst in cs for i in lst]
	P0 = 8
	C0 = P0 + 3 * np_
	I0 = C0 + gx * gy
	J0 = I0 + len(I)
	S0 = J0 + len(J)
	L0 = S0 + 3 * ns
	total = L0 + 2 * max(nl, 1)
	rows = int(math.ceil(total / float(TW)))
	A = np.zeros((rows * TW, 4), dtype=np.float32)
	A[0] = (gx0, gy0, cell, gx)
	A[1] = (gy, np_, ns, nl)
	A[2] = bb
	A[3] = (P0, C0, I0, S0)
	A[4] = (L0, J0, w, 0)
	for n_, p in enumerate(prims):
		b = P0 + 3 * n_
		if p[0] == 0:
			A[b] = (p[2], p[3], p[4], p[5])
		else:
			A[b] = (p[2], p[3], p[4], p[5])
		A[b + 1] = (p[0], p[1], p[6], p[7])
		A[b + 2] = (p[8], 0, 0, 0)
	ps = 0
	ss_ = 0
	for c in range(gx * gy):
		A[C0 + c] = (ps, len(cp[c]), ss_, len(cs[c]))
		ps += len(cp[c])
		ss_ += len(cs[c])
	if I:
		A[I0:I0 + len(I), 0] = I
	if J:
		A[J0:J0 + len(J), 0] = J
	for n_, s in enumerate(stations):
		b = S0 + 3 * n_
		p2 = s.get('p2', s['p'])
		A[b] = (s['p'][0], s['p'][1], s['kind'], s['line'])
		A[b + 1] = (p2[0], p2[1], s['dir'][0], s['dir'][1])
	for k in range(nl):
		A[L0 + 2 * k] = (cols[k][0], cols[k][1], cols[k][2], 1.0)
		A[L0 + 2 * k + 1] = (z[k], 0, 0, 0)
	comp.store('metro_stats', {'lines': nl, 'prims': np_, 'stations': ns, 'grid': (gx, gy),
							   'maxcell': max(len(x) for x in cp) if cp else 0, 'rows': rows})
	return A.reshape(rows, TW, 4)
'''
ut = make(textDAT, 'util', -175, 300)
ut.par.language = 'python'
ut.text = UTIL

DCB = '''# data (Script TOP): textura de la red (solo cocina al cambiar un par que lee).
def onSetupParameters(scriptOp):
	return
def onPulse(par):
	return
def onCook(scriptOp):
	comp = scriptOp.parent()
	scriptOp.copyNumpyArray(comp.op('util').module.pack(comp))
	return
'''
dcb = make(textDAT, 'data_callbacks', 0, 150)
dcb.par.language = 'python'
dcb.text = DCB
dt = make(scriptTOP, 'data', 0, 0)
for d in list(dt.docked):
	if d is not dcb:
		d.destroy()
setpar(dt, 'callbacks', 'data_callbacks')

# ---------------------------------------------------------------------------
# 3. Shader de dibujo
# ---------------------------------------------------------------------------
DRAW = '''// metroGEN · draw: líneas por SDF (segmentos y arcos, por celdas), estaciones y correspondencias.
// Entrada 0 = data (1024 × N, 32f). Composición premultiplicada desde el fondo, línea a línea.
uniform vec4 uCam;    // pan x, pan y, zoom, giro (rad)
uniform vec4 uView;   // margin, opacidad de línea, blend (0 over / 1 multiply), -
uniform vec4 uSty;    // estilo estación, tamaño, estilo correspondencia, tamaño
uniform vec4 uSty2;   // final de línea, grosor del contorno, -, -
uniform vec4 uFill;
uniform vec4 uOutl;
uniform vec4 uBg;
out vec4 fragColor;

#define TWD 1024
#define TAU 6.2831853
vec4 F(int i) { return texelFetch(sTD2DInputs[0], ivec2(i % TWD, i / TWD), 0); }

float gPx;
float Cov(float d) { return clamp(0.5 - d / gPx, 0.0, 1.0); }

void Comp(inout vec4 acc, vec3 c, float a, float blend)
{
	vec3 s = c * a;
	if (blend < 0.5)
		acc = vec4(s + acc.rgb * (1.0 - a), a + acc.a * (1.0 - a));
	else
		acc = vec4(s * (1.0 - acc.a) + acc.rgb * (1.0 - a) + s * acc.rgb, a + acc.a * (1.0 - a));
}

float SdSeg(vec2 p, vec2 a, vec2 b)
{
	vec2 pa = p - a, ba = b - a;
	float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-9), 0.0, 1.0);
	return length(pa - ba * h);
}

float SdBox(vec2 p, vec2 b)
{
	vec2 d = abs(p) - b;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float PrimDist(int P0, int i, vec2 p, out int line)
{
	vec4 a = F(P0 + i * 3);
	vec4 b = F(P0 + i * 3 + 1);
	line = int(b.y + 0.5);
	if (b.x < 0.5)
		return SdSeg(p, a.xy, a.zw);
	float sw = F(P0 + i * 3 + 2).x;
	vec2 v = p - a.xy;
	float ang = atan(v.y, v.x);
	float rel = sw > 0.0 ? mod(ang - a.w, TAU) : mod(a.w - ang, TAU);
	if (rel <= abs(sw))
		return abs(length(v) - a.z);
	vec2 e0 = a.xy + a.z * vec2(cos(a.w), sin(a.w));
	vec2 e1 = a.xy + a.z * vec2(cos(a.w + sw), sin(a.w + sw));
	return min(length(p - e0), length(p - e1));
}

// círculo con relleno y contorno
void Disc(inout vec4 acc, float d, float r, float ow, vec3 fill, vec3 outl)
{
	Comp(acc, outl, Cov(d - r), 0.0);
	Comp(acc, fill, Cov(d - (r - ow)), 0.0);
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec4 h0 = F(0), h1 = F(1), bb = F(2), bs = F(3), h4 = F(4);
	vec2 bc = (bb.xy + bb.zw) * 0.5;
	vec2 bh = max((bb.zw - bb.xy) * 0.5, vec2(1e-3));
	float m = clamp(uView.x, 0.0, 0.45);
	float s = max(bh.x * 2.0 / (res.x * (1.0 - 2.0 * m)), bh.y * 2.0 / (res.y * (1.0 - 2.0 * m)));
	s /= max(uCam.z, 1e-3);
	vec2 q = (gl_FragCoord.xy - res * 0.5) * s;
	float cr = cos(uCam.w), sr = sin(uCam.w);
	q = vec2(cr * q.x - sr * q.y, sr * q.x + cr * q.y);
	vec2 p = bc + uCam.xy * bh + q;
	gPx = s;

	vec4 acc = vec4(uBg.rgb * uBg.a, uBg.a);
	float w = h4.z, hw = w * 0.5;
	int gx = int(h0.w + 0.5), gy = int(h1.x + 0.5);
	ivec2 c = ivec2(floor((p - h0.xy) / h0.z));
	if (c.x >= 0 && c.y >= 0 && c.x < gx && c.y < gy) {
		int P0 = int(bs.x + 0.5), C0 = int(bs.y + 0.5), I0 = int(bs.z + 0.5), S0 = int(bs.w + 0.5);
		int L0 = int(h4.x + 0.5), J0 = int(h4.y + 0.5);
		vec4 ce = F(C0 + c.y * gx + c.x);
		int ps = int(ce.x + 0.5), pc = int(ce.y + 0.5), ss = int(ce.z + 0.5), sc = int(ce.w + 0.5);
		// líneas: distancia mínima por línea (las primitivas de la celda vienen ordenadas por línea)
		int cur = -1;
		float dmin = 1e9;
		for (int k = 0; k < pc; k++) {
			int i = int(F(I0 + ps + k).x + 0.5);
			int ln;
			float d = PrimDist(P0, i, p, ln);
			if (ln != cur) {
				if (cur >= 0)
					Comp(acc, F(L0 + cur * 2).rgb, Cov(dmin - hw) * uView.y, uView.z);
				cur = ln;
				dmin = 1e9;
			}
			dmin = min(dmin, d);
		}
		if (cur >= 0)
			Comp(acc, F(L0 + cur * 2).rgb, Cov(dmin - hw) * uView.y, uView.z);

		// estaciones, finales, puntos de correspondencia y cápsulas (ordenados por tipo)
		int sst = int(uSty.x + 0.5), ist = int(uSty.z + 0.5), tst = int(uSty2.x + 0.5);
		float rs = uSty.y * w, ri = uSty.w * w, ow = uSty2.y * w;
		for (int k = 0; k < sc; k++) {
			int j = int(F(J0 + ss + k).x + 0.5);
			vec4 t0 = F(S0 + j * 3), t1 = F(S0 + j * 3 + 1);
			int kind = int(t0.z + 0.5);
			vec3 lc = F(L0 + int(t0.w + 0.5) * 2).rgb;
			vec2 dir = t1.zw, nrm = vec2(-dir.y, dir.x);
			vec2 v = p - t0.xy;
			int st = sst;
			if (kind == 2) {
				if (tst == 0) continue;
				if (tst == 1) {            // barra perpendicular (fin en T)
					float d = SdBox(vec2(dot(v, dir), dot(v, nrm)), vec2(hw * 0.75, max(rs, hw) + hw * 1.2));
					Comp(acc, lc, Cov(d), 0.0);
					continue;
				}
				if (tst == 2) { Disc(acc, length(v), max(rs, ri), ow, uFill.rgb, uOutl.rgb); continue; }
			}
			if (kind == 0 || kind == 2) {
				float dc = length(v);
				if (st == 1) {             // tick hacia la izquierda de la línea
					float L = hw + max(rs, hw * 0.6);
					float d = SdBox(vec2(dot(v, dir), dot(v, nrm) - L * 0.5), vec2(hw * 0.7, L * 0.5));
					Comp(acc, lc, Cov(d), 0.0);
				} else if (st == 2) {
					Comp(acc, uFill.rgb, Cov(dc - rs), 0.0);
				} else if (st == 3) {
					Comp(acc, lc, Cov(dc - rs), 0.0);
				} else if (st == 4) {
					Disc(acc, dc, rs, ow, uFill.rgb, uOutl.rgb);
				} else if (st == 5) {
					Comp(acc, uOutl.rgb, Cov(abs(dc - rs + ow * 0.5) - ow * 0.5), 0.0);
				}
			} else if (kind == 3) {
				if (ist == 3)
					Comp(acc, lc, Cov(length(v) - ri * 0.75), 0.0);
			} else if (kind == 1) {
				if (ist == 1) {
					Disc(acc, SdSeg(p, t0.xy, t1.xy), ri, ow, uFill.rgb, uOutl.rgb);
				} else if (ist == 2) {
					float d = SdSeg(p, t0.xy, t1.xy);
					Comp(acc, uOutl.rgb, Cov(abs(d - ri + ow * 0.5) - ow * 0.5), 0.0);
				} else if (ist == 4) {
					vec2 mc = (t0.xy + t1.xy) * 0.5;
					Disc(acc, length(p - mc), length(t1.xy - t0.xy) * 0.5 + ri, ow, uFill.rgb, uOutl.rgb);
				}
			}
		}
	}
	fragColor = TDOutputSwizzle(acc);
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

def shader(g, name, txt, x, y):
	d = comp.op(name)
	if d is None or d.OPType != 'textDAT':
		if d is not None:
			d.destroy()
		d = comp.create(textDAT, name)
	d.nodeX, d.nodeY = x, y
	d.par.language = 'glsl'
	d.text = txt
	d.dock = g
	for o in list(g.docked):
		if o is not d:
			o.destroy()
	setpar(g, 'pixeldat', name)
	return d

U = "op('util').module."
P = 'parent().par.'
def idx(par, names):
	return '{}.index({}{}.eval())'.format(repr(names), P, par)

dg = make(glslTOP, 'draw_glsl', 175, 0)
connect(dg, 0, dt)
shader(dg, 'draw_shader', DRAW, 175, 150)
setpar(dg, 'outputresolution', 'custom')
setexpr(dg, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(dg, 'resolutionh', U + 'canvas(parent())[1]')
setpar(dg, 'format', 'rgba8fixed')
setpar(dg, 'inputfiltertype', 'nearest')
glsl_uniforms(dg, [
	('uCam', (P + 'Panx', P + 'Pany', P + 'Zoom', 'math.radians(' + P + 'Rotate)')),
	('uView', (P + 'Margin', P + 'Lineopacity', idx('Lineblend', ['over', 'multiply']), '0')),
	('uSty', (idx('Stationstyle', ['none', 'tick', 'dot', 'linedot', 'circle', 'ring']), P + 'Stationsize',
			  idx('Interstyle', ['none', 'capsule', 'ring', 'linedots', 'bigcircle']), P + 'Intersize')),
	('uSty2', (idx('Terminus', ['none', 'bar', 'circle', 'station']), P + 'Outlinewidth', '0', '0')),
	('uFill', (P + 'Fillcolorr', P + 'Fillcolorg', P + 'Fillcolorb', '1')),
	('uOutl', (P + 'Outlinecolorr', P + 'Outlinecolorg', P + 'Outlinecolorb', '1')),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgalpha')),
])

no = make(nullTOP, 'null_out', 350, 0)
connect(no, 0, dg)
o = make(outTOP, 'out1', 525, 0)
connect(o, 0, no)
o.par.label = 'Metro'

# ---------------------------------------------------------------------------
# 4. Reroll (pulso) → Seed + 1
# ---------------------------------------------------------------------------
PE = '''# parexec: Reroll → otra red (Seed + 1).
def onValueChange(par, prev):
	return
def onValuesChanged(changes):
	return
def onPulse(par):
	if par.name == 'Reroll':
		par.owner.par.Seed = (int(par.owner.par.Seed.eval()) + 1) % 1000
	return
def onExpressionChange(par, val, prev):
	return
def onExportChange(par, val, prev):
	return
def onEnableChange(par, val, prev):
	return
def onModeChange(par, val, prev):
	return
'''
pe = make(parameterexecuteDAT, 'parexec', 0, -300)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Reroll')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
setpar(pe, 'active', True)

if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
dt.cook(force=True)
print('{}: hecho'.format(TAG), comp.fetch('metro_stats', None))

# metroGEN — build8: paradas sobre el trazo y nombres de parada y de línea
# Ejecutar DENTRO del COMP DESPUÉS de build6 (build1 → … → build6 → build8; build7 = export, el último).
# Re-ejecutar build1–build6 obliga a re-ejecutar build8 (rehacen el util). Idempotente; conserva los valores del panel.
#
#   Paradas: cada marca (parada, final, punto de correspondencia) se coloca en el punto más cercano del trazo dibujado
#   de su línea y la marca Tick se orienta con la dirección del trazo en ese punto (antes, en las ciudades, una parada
#   en una curva o en un haz podía quedar fuera de la línea y el Tick salía en diagonal).
#   Nombres (página Labels): el de cada parada (el real en las ciudades; en las redes inventadas, de una lista) y el de
#   cada línea en sus finales, en una etiqueta de su color. Crecen con el mapa: se colocan una vez, en unidades del
#   mapa, a un lado de la parada sin pisar otros nombres ni las líneas si se puede; por debajo de Min Size en pantalla
#   se esconden. Aparecen con su línea cuando se dibuja (Draw).
#   Red: names_list (lista de fábrica) · lbl_metrics (mide) · lbl_spec → lbl_atlas (atlas de letras) ·
#   data → lbl_data (Script TOP: un quad por letra, caja o etiqueta) → lbl_geo + lbl_mat (instancias) → lbl_render →
#   lbl_over (sobre draw_glsl) → lbl_sw → look_glsl.

comp = me.parent()
TAG = 'build8'

for need in ('util', 'data', 'draw_glsl', 'look_glsl', 'null_cam', 'cities'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1–build6)'.format(TAG, need)
assert '\n# ---- build6: ciudades ----\n' in comp.op('util').text, '{}: ejecutar antes build6'.format(TAG)

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
		return None
	try:
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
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

def make(optype, name, x, y, parent_=None):
	pc = parent_ or comp
	o = pc.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = pc.create(optype, name)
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

def num(pg, name, label, default, lo, hi, clamp_hi=False):
	p, new = _get(name, lambda: pg.appendFloat(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = True, clamp_hi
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

def color(pg, name, label, rgb):
	p = getattr(comp.par, name + 'r', None)
	new = p is None
	if new:
		pg.appendRGB(name, label=label)
	for c_, v in zip('rgb', rgb):
		q = getattr(comp.par, name + c_)
		q.default = v
		if new:
			q.val = v
	getattr(comp.par, name + 'r').tuplet[0].label = label

# ---------------------------------------------------------------------------
# 1. Parámetros: página Labels
# ---------------------------------------------------------------------------
pg = page('Labels')
toggle(pg, 'Stationnames', 'Station Names', True)
menu(pg, 'Showstations', 'Show', ['all', 'major', 'ends'], ['All Stations', 'Interchanges + Ends', 'Ends Only'], 'all')
toggle(pg, 'Linenames', 'Line Names', True)
num(pg, 'Labelsize', 'Label Size', 1.7, 0.3, 5.0)
num(pg, 'Minsize', 'Min Size (px)', 7.0, 0.0, 30.0)
toggle(pg, 'Hideoverlap', 'Hide Overlapping', True)
text(pg, 'Labelfont', 'Font', 'Arial')
toggle(pg, 'Labelbold', 'Bold', False)
menu(pg, 'Labelcolors', 'Colors', ['auto', 'custom'], ['Auto (from Background)', 'Custom'], 'auto')
color(pg, 'Labelcolor', 'Text Color', (0.08, 0.08, 0.08))
menu(pg, 'Labelbg', 'Background', ['none', 'halo', 'box'], ['None', 'Halo', 'Box'], 'halo')
bg0 = tuple(float(getattr(comp.par, 'Bgcolor' + c_).eval()) for c_ in 'rgb') if hasattr(comp.par, 'Bgcolorr') \
	else (0.95, 0.94, 0.91)
color(pg, 'Labelbgcolor', 'Background Color', bg0)
p, new = _get('Namelist', lambda: pg.appendDAT('Namelist', label='Name List (Generate)'))
p.label = 'Name List (Generate)'
text(pg, 'Lineprefix', 'Line Prefix (Generate)', 'L')
for n_ in ('Showstations',):
	getattr(comp.par, n_).enableExpr = 'me.par.Stationnames'
comp.par.Namelist.enableExpr = "me.par.Stationnames and me.par.Source == 'generate'"
comp.par.Lineprefix.enableExpr = "me.par.Linenames and me.par.Source == 'generate'"
comp.par.Labelcolorr.enableExpr = "me.par.Labelcolors == 'custom'"
comp.par.Labelbgcolorr.enableExpr = "me.par.Labelcolors == 'custom' and me.par.Labelbg != 'none'"
try:
	pg.sort('Stationnames', 'Showstations', 'Linenames', 'Labelsize', 'Minsize', 'Hideoverlap', 'Labelfont', 'Labelbold',
			'Labelcolors', 'Labelcolor', 'Labelbg', 'Labelbgcolor', 'Namelist', 'Lineprefix')
except Exception as e:
	print('{}: AVISO, no pude ordenar Labels: {}'.format(TAG, e))
try:
	order = ['Network', 'Lines', 'Stations', 'Labels', 'Draw', 'Trains', 'Camera', 'Look', 'Tempo', 'Audio', 'Modulate',
			 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))

# ---------------------------------------------------------------------------
# 2. Lista de nombres de fábrica (se conserva si ya existe: es editable)
# ---------------------------------------------------------------------------
NAMES = '''Central
Plaça Nova
Riverside
Parc Nord
Mercat
Harbour
Les Arenes
Old Mill
Fontsanta
Universitat
Hospital
Estació Sud
Bellavista
Els Pins
Torre Alta
Camí Ral
Rambla
Mirador
Fira
Aeroport
Docks
Canal
Foundry
Gardens
Market Hall
Westgate
Eastgate
Northfield
Southbank
Museum
Library
Stadium
Theatre
Cathedral
Old Town
New Town
Lighthouse
Quarry
Brewery
Arsenal
Ropewalk
Glassworks
Viaduct
Bridge Road
Palau
Molí
La Farga
Pedrera
Llevant
Ponent
Tramuntana
Garbí
Mestral
Xaloc
Migjorn
Gregal
Plaza Mayor
Puerta Sur
Alameda
Los Álamos
La Estrella
Las Rosas
El Faro
La Fábrica
Mercado Central
Ópera
Ronda
Los Molinos
Valle Alto
Cerro Verde
Prado
Huerta
Olivar
Salinas
Pont Vieux
La Halle
Porte Est
Belvédère
Quai Sud
Les Tilleuls
Clairière
Observatoire
Hafen
Markt
Lindenhof
Nordbahnhof
Kanal
Gasometer
Sternwarte
Ziegelei
Seaview
Hilltop
Kingsway
Queens Park
Elm Grove
Ashfield
Mill Lane
Tannery
Wharf
Ferry Point
Orchard
Fairground
Exchange
Junction
Terminus
Signal Box
Depot
Tower Hill
Clock Square
Sant Roc
Can Vidal
Gasòmetre
Observatori
Fàbrica
Sorrall
Ciutadella
Barri Vell
Les Corts Noves
Mas Blau
Turó
Riera
Pou Nou
Font Freda
'''
nl = comp.op('names_list')
if nl is None:
	nl = comp.create(textDAT, 'names_list')
	nl.text = NAMES
nl.nodeX, nl.nodeY = 0, 650
nl.par.language = 'text'

# ---------------------------------------------------------------------------
# 3. util: paradas sobre el trazo + nombres (tras una marca; re-ejecutable) y la parada guarda su nodo
# ---------------------------------------------------------------------------
MARK = '\n# ---- build8: paradas sobre el trazo y nombres ----\n'
UTIL8 = MARK + r'''
_geometry_b6 = geometry
_city_network_b6 = city_network
_GEO = {}
_LBL = {}
_MW = {}
LBL_MS = 200.0           # tamaño de medida (lbl_metrics): evalTextSize a tamaño fijo, en caché
LBL_TW = 1024
_PI2 = 2.0 * math.pi

def _near_prim(plist, x, y):
	"""Punto más cercano de las primitivas de una línea a (x, y) y la dirección del trazo ahí (sentido de avance)."""
	best, bq, bt = 1e18, None, None
	for p in plist:
		if p[0] == 0:
			ax, ay, bx, by = p[2], p[3], p[4], p[5]
			vx, vy = bx - ax, by - ay
			l2 = vx * vx + vy * vy
			h = 0.0 if l2 < 1e-12 else min(max(((x - ax) * vx + (y - ay) * vy) / l2, 0.0), 1.0)
			qx, qy = ax + vx * h, ay + vy * h
			d = (x - qx) ** 2 + (y - qy) ** 2
			if d < best and l2 > 1e-12:
				l = math.sqrt(l2)
				best, bq, bt = d, (qx, qy), (vx / l, vy / l)
		else:
			cx, cy, R, a0, sw = p[2], p[3], p[4], p[5], p[8]
			ang = math.atan2(y - cy, x - cx)
			rel = (ang - a0) % _PI2 if sw > 0 else (a0 - ang) % _PI2
			if rel <= abs(sw):
				t = ang
			else:
				e0, e1 = a0, a0 + sw
				d0 = (x - cx - R * math.cos(e0)) ** 2 + (y - cy - R * math.sin(e0)) ** 2
				d1 = (x - cx - R * math.cos(e1)) ** 2 + (y - cy - R * math.sin(e1)) ** 2
				t = e0 if d0 <= d1 else e1
			qx, qy = cx + R * math.cos(t), cy + R * math.sin(t)
			d = (x - qx) ** 2 + (y - qy) ** 2
			if d < best:
				sg = 1.0 if sw > 0 else -1.0
				best, bq, bt = d, (qx, qy), (-math.sin(t) * sg, math.cos(t) * sg)
	return bq, bt

def geometry(comp, net):
	"""La de siempre, con cada marca en el punto más cercano del trazo de su línea y el Tick perpendicular a él."""
	prims, stations = _geometry_b6(comp, net)
	byl = {}
	for p in prims:
		byl.setdefault(p[1], []).append(p)
	moved = {}
	for s in stations:
		if s['kind'] == 1:
			continue
		q, t = _near_prim(byl.get(s['line'], []), s['p'][0], s['p'][1])
		if q is None:
			continue
		moved[(round(s['p'][0], 6), round(s['p'][1], 6))] = q
		s['p'] = q
		if s['kind'] in (0, 2):
			if t[0] * s['dir'][0] + t[1] * s['dir'][1] < 0.0:
				t = (-t[0], -t[1])
			s['dir'] = t
	for s in stations:
		if s['kind'] == 1:
			for key in ('p', 'p2'):
				q = s[key]
				s[key] = moved.get((round(q[0], 6), round(q[1], 6)), q)
	_GEO[comp.path] = (net, prims, stations)
	return prims, stations

def city_network(comp):
	"""La de build6 + nombres: net['names'] {punto del nodo: nombre} y net['lnames'] (ref de cada línea del motor)."""
	net = _city_network_b6(comp)
	names, lnames = {}, []
	data = city_data(comp).get('cities', {})
	c = data.get(pv(comp, 'City', 'barcelona')) or (next(iter(data.values())) if data else None)
	if c is not None:
		s = min(max(float(pv(comp, 'Schematic', 1.0)), 0.0), 1.0)
		sts = c.get('stations', [])
		for n in c['nodes']:
			if 0 <= n[0] < len(sts):
				names[(round(n[1] + (n[3] - n[1]) * s, 5), round(n[2] + (n[4] - n[2]) * s, 5))] = sts[n[0]]
		refs = [l.get('ref', '') for l in c['lines']]
		lnames = [refs[g] if 0 <= g < len(refs) else '' for g in net.get('group', [])]
	net['names'] = names
	net['lnames'] = lnames
	return net

# ---- nombres: texto ----
def _clean(s):
	s = ' '.join(str(s).replace(' | ', ' / ').replace('|', '/').split())
	return s

def _wrap(s, maxc=16):
	if len(s) <= maxc or ' ' not in s:
		return [s]
	mid = len(s) / 2.0
	cut = min((i for i, ch in enumerate(s) if ch == ' '), key=lambda i: abs(i - mid))
	return [s[:cut], s[cut + 1:]]

def _font(comp):
	return (str(pv(comp, 'Labelfont', 'Arial')).strip() or 'Arial', 'Bold' if pv(comp, 'Labelbold', False) else 'Regular')

def _font_to(t, fk):
	if t.par.font.eval() != fk[0]:
		t.par.font = fk[0]
	names = list(t.par.typeface.menuNames)
	tf = fk[1] if fk[1] in names else ('Regular' if 'Regular' in names else (names[0] if names else ''))
	if tf and t.par.typeface.eval() != tf:
		t.par.typeface = tf
	return (t.par.font.eval(), t.par.typeface.eval())

def _mw(comp, fk, s):
	"""Ancho de s a LBL_MS px (avance, con el kerning de la fuente)."""
	key = (fk, s)
	w = _MW.get(key)
	if w is None:
		w = _MW[key] = float(comp.op('lbl_metrics').evalTextSize(s)[0]) if s else 0.0
	return w

def _atlas(comp, fk, chars):
	"""Atlas de letras (cada carácter una vez, en una rejilla de ≤ 1280 px): {car: (x0, y0, pluma)}, celda, f, base."""
	t, sp = comp.op('lbl_atlas'), comp.op('lbl_spec')
	key = (fk, ''.join(sorted(chars)))
	a = _LBL.get(comp.path)
	if a is not None and a['key'] == key:
		return a
	_font_to(t, fk)
	chars = sorted(chars)
	n = max(len(chars), 1)
	cols = int(math.ceil(math.sqrt(n)))
	rows = int(math.ceil(n / float(cols)))
	cell = int(min(128, 1280 // cols))
	f = cell * 0.58
	adv = {ch: _mw(comp, fk, ch) * f / LBL_MS for ch in chars}
	mx = max(adv.values()) if adv else 0.0
	if mx > 0.9 * cell:
		f *= 0.9 * cell / mx
		adv = {ch: a_ * 0.9 * cell / mx for ch, a_ in adv.items()}
	bl = round(0.27 * cell)
	cmap = {}
	rowsT = [['x', 'y', 'text']]
	for i, ch in enumerate(chars):
		x0, y0 = (i % cols) * cell, (i // cols) * cell
		px = float(round((cell - adv[ch]) / 2.0))
		cmap[ch] = (x0, y0, px)
		rowsT.append(['%.1f' % (x0 + px), '%.1f' % (y0 + bl), ch])
	W, H = cols * cell, rows * cell
	if t.par.fontsizex.eval() != f:
		t.par.fontsizex = f
	if t.par.resolutionw.eval() != W:
		t.par.resolutionw = W
	if t.par.resolutionh.eval() != H:
		t.par.resolutionh = H
	old = [[c_.val for c_ in sp.row(r)] for r in range(sp.numRows)]
	if old != rowsT:
		sp.clear()
		for r in rowsT:
			sp.appendRow(r)
	a = {'key': key, 'map': cmap, 'cell': cell, 'f': f, 'bl': bl, 'W': W, 'H': H}
	_LBL[comp.path] = a
	return a

# ---- nombres: colocación ----
def _seg_box(ax, ay, bx, by, x0, y0, x1, y1):
	"""¿El segmento a-b toca la caja? (Liang-Barsky)"""
	dx, dy = bx - ax, by - ay
	t0, t1 = 0.0, 1.0
	for p_, q_ in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
		if abs(p_) < 1e-12:
			if q_ < 0:
				return False
		else:
			r = q_ / p_
			if p_ < 0:
				if r > t1:
					return False
				t0 = max(t0, r)
			else:
				if r < t0:
					return False
				t1 = min(t1, r)
	return True

class _Hash:
	def __init__(self, cell):
		self.c = cell
		self.d = {}
	def keys(self, b):
		c = self.c
		for j in range(int(math.floor(b[1] / c)), int(math.floor(b[3] / c)) + 1):
			for i in range(int(math.floor(b[0] / c)), int(math.floor(b[2] / c)) + 1):
				yield (i, j)
	def add(self, b, v):
		for k in self.keys(b):
			self.d.setdefault(k, []).append(v)
	def near(self, b):
		out = set()
		for k in self.keys(b):
			out.update(self.d.get(k, ()))
		return out

def _overlap(a, b):
	return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

def lbl_cols(comp):
	"""(texto r, g, b, halo / caja r, g, b): Auto = negro o blanco según el fondo, y el halo del color del fondo."""
	if pv(comp, 'Labelcolors', 'auto') == 'custom':
		return tuple(float(getattr(comp.par, n + c).eval()) for n in ('Labelcolor', 'Labelbgcolor') for c in 'rgb')
	bg = [float(getattr(comp.par, 'Bgcolor' + c).eval()) for c in 'rgb'] if hasattr(comp.par, 'Bgcolorr') else [1.0] * 3
	if hasattr(comp.par, 'Bgalpha') and comp.par.Bgalpha.eval() < 0.5:
		bg = [0.0, 0.0, 0.0]
	lum = bg[0] * 0.299 + bg[1] * 0.587 + bg[2] * 0.114
	tx = (0.07, 0.07, 0.07) if lum > 0.5 else (0.95, 0.95, 0.93)
	return tx + tuple(bg)

def lbl_pack(comp):
	"""Textura de instancias (4 texels cada una): quad en el mundo, uv del atlas, (tipo, línea, s, -), color.
	Tipos: 0 letra, 1 letra sobre etiqueta de línea, 2 caja, 3 etiqueta de línea, 4 halo de una letra."""
	on_s = bool(pv(comp, 'Stationnames', True))
	on_l = bool(pv(comp, 'Linenames', True))
	show = pv(comp, 'Showstations', 'all')
	w = float(pv(comp, 'Linewidth', 0.22))
	em = max(float(pv(comp, 'Labelsize', 1.7)), 0.05) * w
	hide = bool(pv(comp, 'Hideoverlap', True))
	bgm = pv(comp, 'Labelbg', 'halo')
	prefix = str(pv(comp, 'Lineprefix', 'L'))
	src = pv(comp, 'Source', 'generate')
	nd_ = comp.par.Namelist.eval() if hasattr(comp.par, 'Namelist') else None
	if nd_ is None or not hasattr(nd_, 'text'):
		nd_ = comp.op('names_list')
	name_list = [x.strip() for x in (nd_.text if nd_ is not None else '').splitlines() if x.strip()]
	geo = _GEO.get(comp.path)
	if geo is None:
		comp.op('data').cook(force=True)
		geo = _GEO.get(comp.path)
	empty = np.zeros((1, LBL_TW, 4), dtype=np.float32)
	if geo is None or not (on_s or on_l):
		comp.store('metro_labels', {'stations': 0, 'lines': 0, 'hidden': 0, 'glyphs': 0})
		return empty
	net, prims, stations = geo
	lines = net['lines']
	nl = len(lines)
	cols, z = line_colors(comp, nl, net['seed'])
	hw = w * 0.5
	rs = float(pv(comp, 'Stationsize', 0.75)) * w
	ri = float(pv(comp, 'Intersize', 0.95)) * w
	city = src == 'city' and bool(net.get('city'))
	fk = _font(comp)
	fk = _font_to(comp.op('lbl_metrics'), fk)
	t = comp.op('lbl_metrics')
	if t.par.fontsizex.eval() != LBL_MS:
		t.par.fontsizex = LBL_MS
	# obstáculos: tramos de las líneas (los arcos en cuerdas)
	G = _Hash(max(em * 2.0, 0.25))
	segs = []
	for p in prims:
		if p[0] == 0:
			pts_ = [(p[2], p[3]), (p[4], p[5])]
		else:
			cx, cy, R, a0, sw = p[2], p[3], p[4], p[5], p[8]
			pts_ = [(cx + R * math.cos(a0 + sw * i / 4.0), cy + R * math.sin(a0 + sw * i / 4.0)) for i in range(5)]
		for a_, b_ in zip(pts_[:-1], pts_[1:]):
			segs.append((a_[0], a_[1], b_[0], b_[1]))
			G.add((min(a_[0], b_[0]) - hw, min(a_[1], b_[1]) - hw, max(a_[0], b_[0]) + hw, max(a_[1], b_[1]) + hw),
				  ('s', len(segs) - 1))
	# paradas agrupadas por nodo
	grp = {}
	for s in stations:
		node = s.get('node')
		if node is None:
			continue
		g = grp.setdefault(node, {'kinds': set(), 'box': None, 'ls': None, 'lines': set()})
		g['kinds'].add(s['kind'])
		if s['kind'] == 1:
			r = ri
			pa, pb = s['p'], s.get('p2', s['p'])
		else:
			r = (max(rs, hw) + hw * 1.2) if s['kind'] == 2 else (ri * 0.75 if s['kind'] == 3 else max(rs, hw) + hw * 0.4)
			pa = pb = s['p']
			g['lines'].add(s['line'])
		b = (min(pa[0], pb[0]) - r, min(pa[1], pb[1]) - r, max(pa[0], pb[0]) + r, max(pa[1], pb[1]) + r)
		g['box'] = b if g['box'] is None else (min(b[0], g['box'][0]), min(b[1], g['box'][1]),
											   max(b[2], g['box'][2]), max(b[3], g['box'][3]))
		if g['ls'] is None and s.get('ls'):
			g['ls'] = s['ls'][0]
		if s['kind'] == 2:
			g.setdefault('ends', []).append(s)
	for node, g in grp.items():
		G.add(g['box'], ('m', node))
	# nombres de parada
	keys = sorted(grp.keys(), key=lambda k: (-k[1], k[0]))
	names = {}
	if city:
		for k in keys:
			n_ = net.get('names', {}).get(k)
			if n_:
				names[k] = _clean(n_)
	elif name_list:
		lst = list(name_list)
		random.Random(int(net['seed']) * 7 + 11).shuffle(lst)
		for i, k in enumerate(keys):
			names[k] = lst[i % len(lst)] + ('' if i < len(lst) else ' %d' % (i // len(lst) + 1))
	items = []          # (prioridad, tipo, nodo/clave, líneas de texto, caja de anclaje, (línea, s), color, dir)
	if on_l:
		seen = set()
		for k, L in enumerate(lines):
			ln_ = (net.get('lnames') or [''] * nl)[k] if city else '%s%d' % (prefix, k + 1)
			ln_ = _clean(ln_)
			if not ln_:
				continue
			gk = net['group'][k] if city and net.get('group') else k
			ends = [s for s in stations if s['kind'] == 2 and s['line'] == k]
			if not ends and L['closed'] and L['nodes']:
				nd0 = L['nodes'][0]
				g = grp.get(nd0)
				box = g['box'] if g else (nd0[0] - hw, nd0[1] - hw, nd0[0] + hw, nd0[1] + hw)
				items.append((0, 'line', ('L', gk, nd0), [ln_], box, (k, 0.0), cols[k], None))
			for s in ends:
				key = ('L', gk, s.get('node'))
				if key in seen:
					continue
				seen.add(key)
				first = s.get('node') == L['nodes'][0]
				d = s['dir']
				out = (-d[0], -d[1]) if first else (d[0], d[1])
				g = grp.get(s.get('node'))
				box = g['box'] if g else (s['p'][0] - hw, s['p'][1] - hw, s['p'][0] + hw, s['p'][1] + hw)
				ls = (s['ls'][0] if s.get('ls') else (k, 0.0))
				items.append((0, 'line', key, [ln_], box, ls, cols[k], out))
	if on_s:
		for k in keys:
			g = grp[k]
			n_ = names.get(k)
			if not n_:
				continue
			major = 1 in g['kinds'] or 2 in g['kinds']
			if show == 'major' and not major:
				continue
			if show == 'ends' and 2 not in g['kinds']:
				continue
			pr = 1 if 2 in g['kinds'] else (2 if 1 in g['kinds'] else 3)
			items.append((pr, 'st', k, _wrap(n_), g['box'], g['ls'] or (-1, 0.0), None, None))
	items.sort(key=lambda it: it[0])
	# medidas y caracteres
	chars = set()
	for it in items:
		for line_ in it[3]:
			chars.update(ch for ch in line_ if not ch.isspace())
	A = _atlas(comp, fk, chars)
	k_ = em / LBL_MS
	lh = 1.12 * em
	gap = 0.3 * em
	placed = _Hash(max(em * 3.0, 0.25))
	pboxes = []
	out = []            # (tipo, quad, uv, (línea, s), color)
	nst = nli = nhid = 0
	for pr, kind, key, tl, box, ls, col, odir in items:
		wl = [_mw(comp, fk, line_) * k_ for line_ in tl]
		tw = max(wl) if wl else 0.0
		if kind == 'line':
			bw, bh = tw + 0.7 * em, 1.3 * em
		else:
			bw, bh = tw, len(tl) * lh
		cx, cy = (box[0] + box[2]) * 0.5, (box[1] + box[3]) * 0.5
		hx, hy = (box[2] - box[0]) * 0.5, (box[3] - box[1]) * 0.5
		cands = []
		if odir is not None:
			# etiqueta de línea: más allá del final, en la dirección de la línea
			u = odir
			dd = max(hx, hy) + gap + bw * 0.5 * abs(u[0]) + bh * 0.5 * abs(u[1])
			cands.append(((cx + u[0] * dd, cy + u[1] * dd), 'c', -1.0))
		for ring, extra in ((0, 0.0), (1, 1.4 * em)):
			for ax_, ay_, al, pen in ((1, 0, 'l', 0.0), (-1, 0, 'r', 0.2), (0, 1, 'c', 0.4), (0, -1, 'c', 0.4),
									  (1, 1, 'l', 0.6), (1, -1, 'l', 0.6), (-1, 1, 'r', 0.8), (-1, -1, 'r', 0.8)):
				x = cx + ax_ * (hx + gap + extra + bw * 0.5)
				y = cy + ay_ * (hy + gap * (0.6 if ax_ else 1.0) + extra + bh * 0.5)
				cands.append(((x, y), al, pen + ring * 3.0))
		best = None
		for (x, y), al, pen in cands:
			b = (x - bw * 0.5, y - bh * 0.5, x + bw * 0.5, y + bh * 0.5)
			hitl = any(_overlap(b, pboxes[i]) for i in placed.near(b))
			if hitl and hide:
				continue
			cost = (1000.0 if hitl else 0.0) + pen
			if best is not None and cost >= best[0]:
				continue
			for o in G.near(b):
				if best is not None and cost >= best[0]:
					break
				if o[0] == 's':
					sg = segs[o[1]]
					bb_ = (b[0] - hw, b[1] - hw, b[2] + hw, b[3] + hw)
					if _seg_box(sg[0], sg[1], sg[2], sg[3], *bb_):
						cost += 10.0
				elif o[1] != key and _overlap(b, grp[o[1]]['box']):
					cost += 20.0
			if best is None or cost < best[0]:
				best = (cost, b, al)
			if cost <= pen:                     # sin obstáculos: los siguientes cuestan más
				break
		if best is None or (hide and best[0] >= 10.0):        # solo cabe encima de una línea o de otra parada
			nhid += 1
			continue
		cost, b, al = best
		pad = 0.12 * em
		pb = (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)
		pboxes.append(pb)
		placed.add(pb, len(pboxes) - 1)
		if kind == 'line':
			nli += 1
			lum = col[0] * 0.299 + col[1] * 0.587 + col[2] * 0.114
			tc = (0.06, 0.06, 0.06) if lum > 0.62 else (1.0, 1.0, 1.0)
			m_ = 0.1 * em
			out.append((3, (b[0] - m_, b[1] - m_, bw + 2 * m_, bh + 2 * m_), (bw * 0.5, bh * 0.5, 0.0, 0.0), ls,
						(col[0], col[1], col[2], 0.28 * em)))
			gt, gcol = 1, (tc[0], tc[1], tc[2], 0.0)
			x0 = b[0] + 0.35 * em
			base = [b[1] + 0.29 * em]
			al = 'l'
		else:
			nst += 1
			gt, gcol = 0, (0.0, 0.0, 0.0, 0.0)
			if bgm == 'box':
				m_ = 0.3 * em
				out.append((2, (b[0] - m_ - 0.1 * em, b[1] - m_ * 0.6 - 0.1 * em, bw + 2 * m_ + 0.2 * em,
								bh + 1.2 * m_ + 0.2 * em), ((bw + 2 * m_) * 0.5, (bh + 1.2 * m_) * 0.5, 0.0, 0.0), ls,
							(0.0, 0.0, 0.0, 0.15 * em)))
			x0 = b[0]
			base = [b[3] - 0.84 * em - i * lh for i in range(len(tl))]
		for i, line_ in enumerate(tl):
			lw = wl[i]
			xs = x0 if al == 'l' else (b[2] - lw if al == 'r' else (b[0] + b[2] - lw) * 0.5)
			if kind == 'line':
				xs = (b[0] + b[2] - lw) * 0.5
			for j, ch in enumerate(line_):
				if ch.isspace() or ch not in A['map']:
					continue
				pen = _mw(comp, fk, line_[:j]) * k_
				cx0, cy0, px = A['map'][ch]
				kk = em / A['f']
				q = (xs + pen - px * kk, base[i] - A['bl'] * kk, A['cell'] * kk, A['cell'] * kk)
				uv = (cx0 / float(A['W']), cy0 / float(A['H']), A['cell'] / float(A['W']), A['cell'] / float(A['H']))
				out.append((gt, q, uv, ls, gcol))
	# orden: cajas y etiquetas, halos, letras
	glyphs = [o for o in out if o[0] in (0, 1)]
	halo = []
	if bgm == 'halo':
		rh = 0.14 * A['f']
		halo = [(4, o[1], o[2], o[3], (rh / float(A['W']), rh / float(A['H']), 0.0, 0.0)) for o in glyphs if o[0] == 0]
	allq = [o for o in out if o[0] in (2, 3)] + halo + glyphs
	n = len(allq)
	rows = max(1, int(math.ceil(n * 4 / float(LBL_TW))))
	D = np.zeros((rows * LBL_TW, 4), dtype=np.float32)
	if n:
		D[0:n * 4:4] = [o[1] for o in allq]
		D[1:n * 4:4] = [o[2] for o in allq]
		D[2:n * 4:4] = [(o[0], o[3][0], o[3][1], 0.0) if o[3] else (o[0], -1.0, 0.0, 0.0) for o in allq]
		D[3:n * 4:4] = [o[4] for o in allq]
	comp.store('metro_labels', {'stations': nst, 'lines': nli, 'hidden': nhid, 'glyphs': len(glyphs), 'quads': n,
								'atlas': (A['W'], A['H'], A['cell'])})
	return D.reshape(rows, LBL_TW, 4)
'''

PATCHES = [
	("\t\t\t\tstations.append({'kind': 2, 'line': k, 'p': pnt, 'dir': dv0})\n",
	 "\t\t\t\tstations.append({'kind': 2, 'line': k, 'p': pnt, 'dir': dv0, 'node': nd[i]})\n"),
	("\t\t\t\tstations.append({'kind': 0, 'line': k, 'p': pnt, 'dir': dv})\n",
	 "\t\t\t\tstations.append({'kind': 0, 'line': k, 'p': pnt, 'dir': dv, 'node': nd[i]})\n"),
	("\t\tstations.append({'kind': 1, 'line': ks[0], 'p': A, 'p2': B, 'dir': (1.0, 0.0)})\n",
	 "\t\tstations.append({'kind': 1, 'line': ks[0], 'p': A, 'p2': B, 'dir': (1.0, 0.0), 'node': nd})\n"),
	("\t\t\t\tstations.append({'kind': 3, 'line': k, 'p': line_pts[(k, nd)], 'dir': (1.0, 0.0)})\n",
	 "\t\t\t\tstations.append({'kind': 3, 'line': k, 'p': line_pts[(k, nd)], 'dir': (1.0, 0.0), 'node': nd})\n"),
]

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
for old_, new_ in PATCHES:
	if new_ in txt:
		continue
	assert txt.count(old_) == 1, '{}: no encuentro en el util (¿build1?): {!r}'.format(TAG, old_[:70])
	txt = txt.replace(old_, new_)
ut.text = txt.rstrip('\n') + '\n' + UTIL8

# ---------------------------------------------------------------------------
# 4. Atlas de letras y medida
# ---------------------------------------------------------------------------
sp = make(tableDAT, 'lbl_spec', 175, 650)
if sp.numRows == 0 or sp[0, 0].val != 'x':
	sp.clear()
	sp.appendRow(['x', 'y', 'text'])

def text_top(t, w, h):
	setpar(t, 'text', '')
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'resolutionw', w)
	setpar(t, 'resolutionh', h)
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'keepfontratio', True)
	setpar(t, 'fontautosize', 'nofit')
	setpar(t, 'alignx', 'left')
	setpar(t, 'aligny', 'bottom')
	setpar(t, 'bgalpha', 0)
	setpar(t, 'fontalpha', 1)
	for n_ in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
		setpar(t, n_, 1)
	setpar(t, 'wordwrap', False)
	for n_ in ('trackingx', 'trackingy'):
		if getattr(t.par, n_, None) is not None:
			setpar(t, n_, 0)

at = make(textTOP, 'lbl_atlas', 350, 650)
text_top(at, 128, 128)
setpar(at, 'specdat', 'lbl_spec')
setpar(at, 'format', 'rgba8fixed')
mt = make(textTOP, 'lbl_metrics', 350, 800)        # solo para medir (evalTextSize); no se procesa
text_top(mt, 16, 16)
setpar(mt, 'fontsizex', 200)

# ---------------------------------------------------------------------------
# 5. lbl_data (Script TOP; cocina cuando cambia data o un par de Labels)
# ---------------------------------------------------------------------------
LCB = '''# lbl_data (Script TOP): instancias de los nombres (util.lbl_pack). Entrada = data (cocina después de ella).
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	c = scriptOp.parent()
	scriptOp.copyNumpyArray(c.op('util').module.lbl_pack(c))
	return
'''
lcb = make(textDAT, 'lbl_callbacks', 175, 350)
lcb.par.language = 'python'
lcb.text = LCB
ld = make(scriptTOP, 'lbl_data', 175, 500)
for d in list(ld.docked):
	if d is not lcb:
		d.destroy()
setpar(ld, 'callbacks', 'lbl_callbacks')
connect(ld, 0, comp.op('data'))

# ---------------------------------------------------------------------------
# 6. Render de los nombres: un quad por instancia, en píxeles de la salida (misma cámara que draw_glsl)
# ---------------------------------------------------------------------------
dsh = comp.op('draw_glsl').par.pixeldat.eval()
dtxt = dsh.text if dsh is not None else ''
def _fn(src, head):
	i = src.find(head)
	assert i >= 0, '{}: no encuentro {} en el shader de draw_glsl'.format(TAG, head)
	j = src.find('\n}\n', i)
	return src[i:j + 3]
SHARED = '\n'.join(_fn(dtxt, h) for h in ('vec2 LineHT(int ln, out float L)', 'float UofS(float s, float L)',
										   'float Reveal(int ln, float s, float pop)'))

VERT = '''// metroGEN · nombres: quad de una letra / caja / etiqueta en el mundo → píxeles de la salida (como draw_glsl).
uniform vec4 uCam;    // pan x, pan y, zoom, giro (rad)
uniform vec4 uView;   // margin, -, -, -
uniform vec4 uDraw;   // cabeza, cola, stagger, desde
uniform vec4 uLbl;    // tamaño de la letra (mundo), Min Size (px), -, -
uniform vec4 uRes;    // resolución de la salida
uniform sampler2D sData;
uniform sampler2D sInst;
out Vertex {
	vec2 uv;
	vec2 loc;
	vec2 size;
	flat vec4 t1;
	flat vec4 t2;
	flat vec4 t3;
	float alpha;
} oV;

#define TWD 1024
vec4 F(int i) { return texelFetch(sData, ivec2(i % TWD, i / TWD), 0); }
vec4 G(int i) { return texelFetch(sInst, ivec2(i % TWD, i / TWD), 0); }
int gL0;
float gNL;

''' + SHARED + '''

void main()
{
	int id = TDInstanceID();
	vec4 t0 = G(id * 4), t1 = G(id * 4 + 1), t2 = G(id * 4 + 2), t3 = G(id * 4 + 3);
	vec2 l = TDPos().xy + 0.5;
	vec2 wp = t0.xy + l * t0.zw;
	vec4 h1 = F(1), bb = F(2), h4 = F(4);
	gL0 = int(h4.x + 0.5);
	gNL = h1.w;
	vec2 res = max(uRes.xy, vec2(1.0));
	vec2 bc = (bb.xy + bb.zw) * 0.5;
	vec2 bh = max((bb.zw - bb.xy) * 0.5, vec2(1e-3));
	float m = clamp(uView.x, 0.0, 0.45);
	float s = max(bh.x * 2.0 / (res.x * (1.0 - 2.0 * m)), bh.y * 2.0 / (res.y * (1.0 - 2.0 * m)));
	s /= max(uCam.z, 1e-3);
	vec2 d = wp - bc - uCam.xy * bh;
	float cr = cos(uCam.w), sr = sin(uCam.w);
	vec2 q = vec2(cr * d.x + sr * d.y, -sr * d.x + cr * d.y) / s;
	float a = smoothstep(uLbl.y * 0.7, max(uLbl.y, 1e-3), uLbl.x / s);
	bool full = uDraw.x >= 1.0 && uDraw.y <= 0.0;
	if (!full && t2.y >= 0.0)
		a *= clamp(Reveal(int(t2.y + 0.5), t2.z, h4.z * 2.5) * 4.0, 0.0, 1.0);
	if (t0.z <= 0.0 || a <= 0.001)
		gl_Position = vec4(3.0, 3.0, 0.5, 1.0);
	else
		gl_Position = vec4(q / (res * 0.5), 0.5, 1.0);
	oV.uv = t1.xy + l * t1.zw;
	oV.loc = l;
	oV.size = t0.zw;
	oV.t1 = t1;
	oV.t2 = t2;
	oV.t3 = t3;
	oV.alpha = a;
}
'''

PIX = '''// metroGEN · nombres: letras del atlas (con halo), cajas y etiquetas de línea. Salida premultiplicada.
uniform vec4 uCol;    // color del texto
uniform vec4 uBgc;    // color del halo / caja
uniform sampler2D sAtlas;
in Vertex {
	vec2 uv;
	vec2 loc;
	vec2 size;
	flat vec4 t1;
	flat vec4 t2;
	flat vec4 t3;
	float alpha;
} iV;
layout(location = 0) out vec4 fragColor[TD_NUM_COLOR_BUFFERS];

float SdRound(vec2 p, vec2 b, float r)
{
	vec2 d = abs(p) - b + r;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}

void main()
{
	int ty = int(iV.t2.x + 0.5);
	vec4 c;
	if (ty == 2 || ty == 3) {
		vec2 p = (iV.loc - 0.5) * iV.size;
		vec2 hb = iV.t1.xy;
		float d = SdRound(p, hb, min(iV.t3.w, min(hb.x, hb.y)));
		float aa = max(fwidth(d), 1e-6);
		float cov = clamp(0.5 - d / aa, 0.0, 1.0);
		c = vec4(ty == 2 ? uBgc.rgb : iV.t3.rgb, 1.0) * cov;
	} else if (ty == 4) {
		float h = texture(sAtlas, iV.uv).a;
		for (int k = 0; k < 12; k++) {
			float an = float(k) * 0.5235988;
			vec2 o = vec2(cos(an), sin(an)) * iV.t3.xy;
			h = max(h, texture(sAtlas, iV.uv + o).a);
			h = max(h, texture(sAtlas, iV.uv + o * 0.5).a);
		}
		c = vec4(uBgc.rgb, 1.0) * h;
	} else {
		float g = texture(sAtlas, iV.uv).a;
		c = vec4(ty == 1 ? iV.t3.rgb : uCol.rgb, 1.0) * g;
	}
	fragColor[0] = TDOutputSwizzle(c * iV.alpha);
}
'''

mat = make(glslMAT, 'lbl_mat', 525, 650)
def mdat(name, txt, x, y):
	d = comp.op(name)
	if d is None or d.OPType != 'textDAT':
		if d is not None:
			d.destroy()
		d = comp.create(textDAT, name)
	d.nodeX, d.nodeY = x, y
	d.par.language = 'glsl'
	d.text = txt
	d.dock = mat
	return d
vd = mdat('lbl_vertex', VERT, 525, 800)
pd = mdat('lbl_pixel', PIX, 525, 950)
for o in list(mat.docked):
	if o not in (vd, pd):
		o.destroy()
setpar(mat, 'vdat', 'lbl_vertex') if getattr(mat.par, 'vdat', None) is not None else setpar(mat, 'vertexdat', 'lbl_vertex')
setpar(mat, 'pdat', 'lbl_pixel') if getattr(mat.par, 'pdat', None) is not None else setpar(mat, 'pixeldat', 'lbl_pixel')
setpar(mat, 'glslversion', 'glsl460')
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'omsa')
setpar(mat, 'srcblenda', 'one')
setpar(mat, 'destblenda', 'omsa')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)
setpar(mat, 'cullface', 'neither')
mat.seq.sampler.numBlocks = 3
for i, (sn, top, flt) in enumerate((('sData', 'data', 'nearest'), ('sInst', 'lbl_data', 'nearest'),
									('sAtlas', 'lbl_atlas', 'mipmaplinear'))):
	setpar(mat, 'sampler%dname' % i, sn)
	setpar(mat, 'sampler%dtop' % i, top)
	setpar(mat, 'sampler%dfilter' % i, flt)
	setpar(mat, 'sampler%dextendu' % i, 'zero')
	setpar(mat, 'sampler%dextendv' % i, 'zero')
# uniforms: uCam / uView / uDraw como en draw_glsl (mismas expresiones), y los propios
dg = comp.op('draw_glsl')
src_u = {}
for i in range(dg.seq.vec.numBlocks):
	nm = getattr(dg.par, 'vec%dname' % i).eval()
	src_u[nm] = [getattr(dg.par, 'vec%dvalue%s' % (i, a_)) for a_ in 'xyzw']
U = "op('util').module."
P = 'parent().par.'
unis = []
for nm in ('uCam', 'uView', 'uDraw'):
	assert nm in src_u, '{}: draw_glsl no tiene {}'.format(TAG, nm)
	unis.append((nm, [(p_.expr if p_.mode == ParMode.EXPRESSION else str(p_.eval())) for p_ in src_u[nm]]))
unis.append(('uLbl', [P + 'Labelsize * ' + P + 'Linewidth', P + 'Minsize', '0', '0']))
unis.append(('uRes', [U + 'canvas(parent())[0]', U + 'canvas(parent())[1]', '0', '0']))
unis.append(('uCol', [U + 'lbl_cols(parent())[%d]' % i for i in range(3)] + ['1']))
unis.append(('uBgc', [U + 'lbl_cols(parent())[%d]' % i for i in range(3, 6)] + ['1']))
mat.seq.vec.numBlocks = len(unis)
for n_, (uname, exprs) in enumerate(unis):
	setpar(mat, 'vec%dname' % n_, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(mat, 'vec%dvalue%s' % (n_, cn), e)

geo = make(geometryCOMP, 'lbl_geo', 525, 500)
for o in list(geo.children):
	if o.name != 'rect':
		o.destroy()
rect = geo.op('rect') or geo.create(rectangleSOP, 'rect')
setpar(rect, 'sizex', 1)
setpar(rect, 'sizey', 1)
rect.render = True
rect.display = True
setpar(geo, 'material', 'lbl_mat')
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', "me.parent().op('lbl_data').width * me.parent().op('lbl_data').height // 4")
cam = make(cameraCOMP, 'lbl_cam', 525, 350)
rn = make(renderTOP, 'lbl_render', 700, 500)
setpar(rn, 'geometry', 'lbl_geo')
setpar(rn, 'camera', 'lbl_cam')
setpar(rn, 'outputresolution', 'custom')
setexpr(rn, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(rn, 'resolutionh', U + 'canvas(parent())[1]')
setpar(rn, 'bgcolora', 0)
for n_ in ('bgcolorr', 'bgcolorg', 'bgcolorb'):
	setpar(rn, n_, 0)
setpar(rn, 'antialias', 'aa1')
setpar(rn, 'format', 'rgba8fixed')

ov = make(compositeTOP, 'lbl_over', 700, 300)
connect(ov, 0, rn)
connect(ov, 1, dg)
setpar(ov, 'operand', 'over')
sw = make(switchTOP, 'lbl_sw', 700, 150)
connect(sw, 0, dg)
connect(sw, 1, ov)
setexpr(sw, 'index', '1 if (parent().par.Stationnames or parent().par.Linenames) else 0')
connect(comp.op('look_glsl'), 0, sw)

# ---------------------------------------------------------------------------
# 7. Comprobación
# ---------------------------------------------------------------------------
comp.op('data').cook(force=True)
ld.cook(force=True)
for o in (comp.op('trains_calc'), comp.op('cam_calc')):
	if o is not None:
		o.cook(force=True)
print('{}: nombres {}'.format(TAG, comp.fetch('metro_labels', None)))
print('{}: hecho'.format(TAG))

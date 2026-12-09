# metroGEN — build6: ciudades reales (datos de OpenStreetMap dentro del .tox) y Schematic
# Ejecutar DENTRO del COMP DESPUÉS de build5 (re-ejecutar build1–build5 obliga a re-ejecutar build6: rehacen el util).
# Idempotente; conserva los valores del panel.
#
#   Network → Source: Generate (la red procedural de siempre) o City (Barcelona, Paris, London, New York, Berlin,
#   Madrid). Las ciudades están en el Text DAT 'cities' (JSON de builds/metroGEN/cities.json, sacado de
#   OpenStreetMap con builds/metroGEN/osm/; © OpenStreetMap contributors, ODbL). Cada ciudad trae, por estación y
#   por codo, la posición geográfica y la del esquema octilineal (calculada fuera de TD): Schematic mezcla las dos
#   (0 = mapa real, 1 = plano de metro). Los ramales son líneas aparte con el color de su línea; los finales de
#   verdad llevan su marca y las correspondencias son las estaciones de más de una línea.
#   Lines → Official Colors: con City, los colores de cada línea en vez de la paleta.

comp = me.parent()
TAG = 'build6'

for need in ('util', 'data', 'draw_glsl', 'trains_calc', 'cam_calc', 'audiomod'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1–build5)'.format(TAG, need)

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

def num(pg, name, label, default, lo, hi):
	p, new = _get(name, lambda: pg.appendFloat(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin = p.clampMax = True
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

def readonly(pg, name, label, val):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.readOnly = False
	p.val = val
	p.default = val
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Datos: Text DAT 'cities' (se conserva si ya tiene datos)
# ---------------------------------------------------------------------------
CITY_KEYS = ['barcelona', 'paris', 'london', 'newyork', 'berlin', 'madrid']
CITY_LABELS = ['Barcelona', 'Paris', 'London', 'New York', 'Berlin', 'Madrid']
ATTR = '© OpenStreetMap contributors (ODbL)'

cd = comp.op('cities')
if cd is None:
	cd = comp.create(textDAT, 'cities')
cd.nodeX, cd.nodeY = -350, 300
cd.par.language = 'json'
import json
try:
	have = set(json.loads(cd.text)['cities'].keys())
except Exception:
	have = set()
missing = [k for k in CITY_KEYS if k not in have]
if missing:
	print('{}: AVISO, faltan ciudades en el DAT cities ({}): pegar en él builds/metroGEN/cities.json'.format(
		TAG, ', '.join(missing)))

# ---------------------------------------------------------------------------
# 2. Parámetros
# ---------------------------------------------------------------------------
pn = page('Network')
menu(pn, 'Source', 'Source', ['generate', 'city'], ['Generate', 'City'], 'generate')
menu(pn, 'City', 'City', CITY_KEYS, CITY_LABELS, 'barcelona')
num(pn, 'Schematic', 'Schematic', 1.0, 0.0, 1.0)
readonly(pn, 'Citydata', 'City Data', ATTR)
GEN = ['Seed', 'Reroll', 'Lines', 'Rings', 'Gridsize', 'Angles', 'Length', 'Turns', 'Centerpull', 'Bundle',
	   'Stationspacing']
for n_ in GEN:
	p = getattr(comp.par, n_, None)
	if p is not None:
		p.enableExpr = "me.par.Source == 'generate'"
for n_ in ('City', 'Schematic', 'Citydata'):
	getattr(comp.par, n_).enableExpr = "me.par.Source == 'city'"
comp.par.Seed.enableExpr = ''                # también ordena las líneas (Line Order Random) y el Tour
try:
	pn.sort('Source', 'City', 'Schematic', 'Citydata', *GEN)
except Exception as e:
	print('{}: AVISO, no pude ordenar Network: {}'.format(TAG, e))

pl = page('Lines')
toggle(pl, 'Officialcolors', 'Official Colors', True)
comp.par.Officialcolors.enableExpr = "me.par.Source == 'city'"
try:
	names = [p.tupletName for p in pl.pars]
	seen = []
	for n_ in names:
		if n_ not in seen:
			seen.append(n_)
	seen.remove('Officialcolors')
	i = seen.index('Palette') if 'Palette' in seen else len(seen)
	seen.insert(i, 'Officialcolors')
	pl.sort(*seen)
except Exception as e:
	print('{}: AVISO, no pude ordenar Lines: {}'.format(TAG, e))

fl = getattr(comp.par, 'Followline', None)       # una ciudad tiene hasta ~32 líneas (los ramales cuentan)
if fl is not None:
	fl.max = fl.normMax = 40

pa = page('About')
readonly(pa, 'Citydata2', 'City Data', ATTR + ', openstreetmap.org/copyright')
comp.par.Citydata2.label = 'City Data'

# ---------------------------------------------------------------------------
# 3. util: red de una ciudad (tras una marca; re-ejecutable) + parches de la geometría de build1
# ---------------------------------------------------------------------------
MARK = '\n# ---- build6: ciudades ----\n'
UTIL6 = MARK + r'''
import json as _json
_CITY = {}
_CITY_COLS = {}
_network_gen = network
_line_colors_gen = line_colors

def city_data(comp):
	d = comp.op('cities')
	txt = d.text if d is not None else ''
	c = _CITY.get(comp.path)
	if c is None or c[0] != len(txt):
		try:
			data = _json.loads(txt)
		except Exception:
			data = {'cities': {}}
		c = (len(txt), data)
		_CITY[comp.path] = c
	return c[1]

def _hexrgb(h):
	try:
		return hexrgb(h if h.startswith('#') else '#' + h)
	except Exception:
		return (0.6, 0.6, 0.6)

def city_network(comp):
	"""Red de una ciudad: estaciones y codos entre la posición real (Schematic 0) y la del esquema (1)."""
	data = city_data(comp).get('cities', {})
	key = pv(comp, 'City', 'barcelona')
	c = data.get(key) or (next(iter(data.values())) if data else None)
	seed = int(pv(comp, 'Seed', 1))
	if c is None:
		_CITY_COLS[comp.path] = []
		return {'lines': [], 'W': 1, 'H': 1, 'seed': seed, 'city': True, 'snodes': set(), 'group': []}
	s = min(max(float(pv(comp, 'Schematic', 1.0)), 0.0), 1.0)
	pts = [(round(n[1] + (n[3] - n[1]) * s, 5), round(n[2] + (n[4] - n[2]) * s, 5)) for n in c['nodes']]
	lines, groups, cols = [], [], []
	for p in c['paths']:
		nodes = []
		for i in p['n']:
			q = pts[i]
			if not nodes or abs(q[0] - nodes[-1][0]) + abs(q[1] - nodes[-1][1]) > 1e-4:
				nodes.append(q)
		if len(nodes) < 2 or (p['closed'] and len(nodes) < 4):
			continue
		lines.append({'nodes': nodes, 'closed': bool(p['closed']), 'term': p['term']})
		groups.append(p['line'])
		cols.append(_hexrgb(c['lines'][p['line']]['colour']))
	_CITY_COLS[comp.path] = cols
	snodes = set(pts[i] for i, n in enumerate(c['nodes']) if n[0] >= 0)
	return {'lines': lines, 'W': 1, 'H': 1, 'seed': seed, 'city': True, 'snodes': snodes, 'group': groups}

def network(comp):
	if pv(comp, 'Source', 'generate') == 'city':
		return city_network(comp)
	return _network_gen(comp)

def line_colors(comp, n, seed):
	if pv(comp, 'Source', 'generate') == 'city' and pv(comp, 'Officialcolors', True):
		cols = _CITY_COLS.get(comp.path)
		if cols and len(cols) == n:
			return list(cols), list(range(n))
	return _line_colors_gen(comp, n, seed)
'''

PATCHES = [
	# esquinas casi rectas (ángulos libres de las ciudades): como rectas; y nunca una esquina lejos de su nodo
	("\t\t\tif abs(da[0] * db[1] - da[1] * db[0]) < 1e-6:\n",
	 "\t\t\tif abs(da[0] * db[1] - da[1] * db[0]) < 0.05:\n"),
	("\t\t\tc = _isect((N[0] + va[0], N[1] + va[1]), da, (N[0] + vb[0], N[1] + vb[1]), db)\n",
	 "\t\t\tc = _isect((N[0] + va[0], N[1] + va[1]), da, (N[0] + vb[0], N[1] + vb[1]), db)\n"
	 "\t\t\tif c is None or math.hypot(c[0] - N[0], c[1] - N[1]) > 3.0 * w + 2.0 * gap:\n"
	 "\t\t\t\tc = (N[0] + (va[0] + vb[0]) * 0.5, N[1] + (va[1] + vb[1]) * 0.5)\n"),
	# correspondencias de una ciudad: estaciones de más de una línea (los ramales de una línea no cuentan)
	("\tjunction = set(nd for nd, inf in node_info.items()\n"
	 "\t\t\t\t   if len(set(x[0] for x in inf['lines'])) > 1 and (len(inf['cls']) > 1 or inf['end']))\n",
	 "\tjunction = set(nd for nd, inf in node_info.items()\n"
	 "\t\t\t\t   if len(set(x[0] for x in inf['lines'])) > 1 and (len(inf['cls']) > 1 or inf['end']))\n"
	 "\tcity = bool(net.get('city'))\n"
	 "\tif city:\n"
	 "\t\tgrp = net['group']\n"
	 "\t\tjunction = set(nd for nd, inf in node_info.items()\n"
	 "\t\t\t\t\t   if nd in net['snodes'] and len(set(grp[x[0]] for x in inf['lines'])) > 1)\n"),
	# finales: solo los de verdad (un ramal empieza en una estación de su línea, sin marca)
	("\t\t\tif not closed and i in (0, len(nd) - 1):\n"
	 "\t\t\t\tdv0 = D[0] if i == 0 else D[-1]\n",
	 "\t\t\tif city and not closed and i in (0, len(nd) - 1) and not L['term'][0 if i == 0 else 1]:\n"
	 "\t\t\t\tcontinue\n"
	 "\t\t\tif not closed and i in (0, len(nd) - 1):\n"
	 "\t\t\t\tdv0 = D[0] if i == 0 else D[-1]\n"),
	# estaciones: las de la ciudad (no cada Station Spacing nodos)
	("\t\t\tif dist >= S and straight:\n",
	 "\t\t\tif (nd[i] in net['snodes']) if city else (dist >= S and straight):\n"),
	("\t\t\tif shared:\n\t\t\t\tjunction.add(nd[i])\n",
	 "\t\t\tif shared and not city:\n\t\t\t\tjunction.add(nd[i])\n"),
]

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
for old_, new_ in PATCHES:
	if new_ in txt:
		continue
	assert txt.count(old_) == 1, '{}: no encuentro en el util (¿build1?): {!r}'.format(TAG, old_[:60])
	txt = txt.replace(old_, new_)
ut.text = txt.rstrip('\n') + '\n' + UTIL6

comp.op('data').cook(force=True)
comp.op('trains_calc').cook(force=True)
comp.op('cam_calc').cook(force=True)
print('{}: hecho'.format(TAG))

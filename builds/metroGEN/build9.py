# metroGEN — build9: buscar y cargar ciudades nuevas de OpenStreetMap (con internet)
# Ejecutar DENTRO del COMP DESPUÉS de build8 (build1 → … → build6 → build8 → build9; build7 = export, el último).
# Re-ejecutar build1–build8 obliga a re-ejecutar build9 (rehacen el util). Idempotente; conserva los valores del panel.
#
#   Network → Search City + Transport + Find: busca la ciudad (Nominatim), descarga sus líneas (Overpass) y calcula el
#   esquema en un proceso aparte (el python.exe de TouchDesigner, sin frenar el directo). La ciudad se guarda en
#   City Folder (vacía = Documentos\l1vmet3s_av\metroGEN) y aparece en el menú City con ★; al terminar queda elegida.
#   Status cuenta cómo va; sin internet lo dice y las 6 de fábrica siguen igual. Refresh List relee la carpeta.
#   Red: city_fetch (el script de la búsqueda, fuente en builds/metroGEN/city_fetch.py) · search_exec (Find, Enter en
#   Search City, Refresh) · search_tick (al arrancar relee la carpeta; durante una búsqueda mira cómo va cada 10 frames).
#   build9.py se monta desde build9_src.py + city_fetch.py (tools: ver la nota al final de build9_src.py).

comp = me.parent()
TAG = 'build9'

for need in ('util', 'data', 'cities'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1–build8)'.format(TAG, need)
assert '\n# ---- build8: paradas sobre el trazo y nombres ----\n' in comp.op('util').text, \
	'{}: ejecutar antes build8'.format(TAG)

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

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

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def text(pg, name, label, default, kind='Str'):
	p, new = _get(name, lambda: getattr(pg, 'append' + kind)(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (Network)
# ---------------------------------------------------------------------------
pn = page('Network')
text(pn, 'Searchcity', 'Search City', '')
menu(pn, 'Transport', 'Transport', ['metro', 'light', 'tram', 'rail'],
	 ['Metro', 'Metro + Light Rail', 'Metro + Light Rail + Tram', 'Metro + Light Rail + Rail'], 'metro')
pulse(pn, 'Findcity', 'Find')
st, new = _get('Searchstatus', lambda: pn.appendStr('Searchstatus', label='Status'))
st.label = 'Status'
st.readOnly = True
text(pn, 'Cityfolder', 'City Folder', '', kind='Folder')
pulse(pn, 'Refreshcities', 'Refresh List')
GEN = ['Seed', 'Reroll', 'Lines', 'Rings', 'Gridsize', 'Angles', 'Length', 'Turns', 'Centerpull', 'Bundle',
	   'Stationspacing']
try:
	pn.sort('Source', 'City', 'Schematic', 'Citydata', 'Searchcity', 'Transport', 'Findcity', 'Searchstatus',
			'Cityfolder', 'Refreshcities', *[n for n in GEN if hasattr(comp.par, n)])
except Exception as e:
	print('{}: AVISO, no pude ordenar Network: {}'.format(TAG, e))

# ---------------------------------------------------------------------------
# 2. El script de la búsqueda (se ejecuta fuera de TouchDesigner)
# ---------------------------------------------------------------------------
FETCH = r'''# metroGEN · city_fetch: busca una ciudad en OpenStreetMap y guarda su red de metro como esquema de metroGEN.
# Lo lanza el módulo en un proceso aparte (el python.exe de TouchDesigner), así la búsqueda no frena el directo:
#   python -I city_fetch.py "<ciudad>" <transporte> <carpeta> <archivo de estado>
# transporte: metro | light | tram | rail. Escribe <carpeta>/<clave>.json y va dejando el progreso en el archivo de estado.
# Datos © OpenStreetMap contributors, ODbL 1.0. Geocodificación: Nominatim; líneas: Overpass API.
# Fuente en builds/metroGEN/city_fetch.py; build9 lo lleva dentro (Text DAT city_fetch).
import json, math, sys, os, time, collections, heapq, unicodedata
import urllib.request, urllib.parse, urllib.error
import numpy as np

UA = 'metroGEN-TouchDesigner/1.0'
ATTR = '© OpenStreetMap contributors, ODbL 1.0 (openstreetmap.org/copyright)'
NOMINATIM = 'https://nominatim.openstreetmap.org/search'
OVERPASS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
			'https://overpass.private.coffee/api/interpreter']
ROUTES = {'metro': ['subway'], 'light': ['subway', 'light_rail', 'monorail'],
		  'tram': ['subway', 'light_rail', 'monorail', 'tram'], 'rail': ['subway', 'light_rail', 'monorail', 'train']}
SUFFIX = {'metro': '', 'light': ' + Light Rail', 'tram': ' + Tram', 'rail': ' + Rail'}
MAX_STATIONS = 1100
PALETTE = ['#e4002b', '#0072ce', '#00a650', '#ffcd00', '#9b26b6', '#ff7f00', '#00b2a9', '#a05a2c', '#e5007e',
		   '#7ac143', '#003da5', '#8c8c8c', '#f2a900', '#6d2077', '#00843d', '#d22630']
CSS = {'red': '#e4002b', 'blue': '#0072ce', 'green': '#00a650', 'yellow': '#ffcd00', 'orange': '#ff7f00',
	   'purple': '#9b26b6', 'violet': '#9b26b6', 'brown': '#a05a2c', 'pink': '#e5007e', 'grey': '#8c8c8c',
	   'gray': '#8c8c8c', 'black': '#333333', 'white': '#dddddd', 'cyan': '#00b2a9', 'magenta': '#e5007e',
	   'lime': '#7ac143', 'navy': '#003da5', 'teal': '#00843d', 'gold': '#f2a900', 'maroon': '#8b1a3a',
	   'olive': '#808000', 'silver': '#b0b0b0', 'lightblue': '#5bc2e7', 'darkgreen': '#006633', 'darkblue': '#003da5'}

STATUS = None

def status(state, msg, **kw):
	d = dict(kw)
	d.update({'state': state, 'msg': msg, 't': time.time()})
	tmp = STATUS + '.tmp'
	with open(tmp, 'w', encoding='utf-8') as f:
		json.dump(d, f, ensure_ascii=False)
	os.replace(tmp, STATUS)

def _ctx():
	import ssl
	try:
		import certifi                      # certificados al día (los del sistema a veces fallan con el de Overpass)
		return ssl.create_default_context(cafile=certifi.where())
	except Exception:
		return ssl.create_default_context()

def _curl(url, data, timeout):
	"""Plan B si el SSL de Python falla: el curl de Windows (usa los certificados del sistema)."""
	import subprocess
	exe = os.path.join(os.environ.get('SystemRoot', 'C:' + os.sep + 'Windows'), 'System32', 'curl.exe')
	if not os.path.isfile(exe):
		return None
	cmd = [exe, '-s', '-f', '-m', str(int(timeout)), '-A', UA, '-H', 'Accept-Language: en']
	if data is not None:
		cmd += ['--data-binary', '@-']
	cmd.append(url)
	p = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout + 15,
					   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
	if p.returncode == 22:
		raise urllib.error.HTTPError(url, 503, 'curl http error', None, None)
	if p.returncode != 0:
		raise urllib.error.URLError('curl exit {}'.format(p.returncode))
	return p.stdout

def http(url, data=None, timeout=60):
	req = urllib.request.Request(url, data=data, headers={'User-Agent': UA, 'Accept-Language': 'en'})
	try:
		with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
			return r.read()
	except urllib.error.URLError as ex:
		import ssl
		if isinstance(getattr(ex, 'reason', None), ssl.SSLError):
			out = _curl(url, data, timeout)
			if out is not None:
				return out
		raise

class Fail(Exception):
	def __init__(self, code, msg):
		Exception.__init__(self, msg)
		self.code, self.msg = code, msg

def slug(s):
	s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii').lower()
	s = ''.join(ch if ch.isalnum() else '_' for ch in s)
	return '_'.join(x for x in s.split('_') if x)[:40] or 'city'

def geocode(q):
	url = NOMINATIM + '?' + urllib.parse.urlencode({'q': q, 'format': 'jsonv2', 'limit': 5})
	res = json.loads(http(url, timeout=30).decode('utf-8'))
	if not res:
		raise Fail('notfound', 'Not found: "{}"'.format(q))
	good = [r for r in res if r.get('addresstype') in ('city', 'town', 'municipality', 'county', 'state', 'region',
														 'province', 'borough', 'suburb', 'city_district')]
	r = (good or res)[0]
	s, n, w, e = [float(x) for x in r['boundingbox']]
	title = r.get('name') or r.get('display_name', q).split(',')[0]
	return title.strip(), (s, w, n, e, float(r['lat']), float(r['lon'])), r.get('display_name', title)

def bbox_pad(b, k, km_min, km_max):
	"""Caja de la ciudad agrandada k, centrada en su centro y con la mitad del lado entre km_min y km_max
	(una «ciudad» puede ser una región entera con islas: Tokio)."""
	s, w, n, e, cy, cx = b
	ky = 110.54
	kx = 111.32 * max(math.cos(math.radians(cy)), 0.2)
	hy = min(max(max(n - cy, cy - s) * ky * (1 + k), km_min), km_max) / ky
	hx = min(max(max(e - cx, cx - w) * kx * (1 + k), km_min), km_max) / kx
	return (cy - hy, cx - hx, cy + hy, cx + hx)

def overpass(b, mode):
	rs = ROUTES[mode]
	bb = '{:.5f},{:.5f},{:.5f},{:.5f}'.format(*b)
	parts = ['rel[route~"^({})$"]({});'.format('|'.join(r for r in rs if r != 'train'), bb)]
	if 'train' in rs:
		parts.append('rel[route=train][service~"commuter|regional|suburban"]({});'.format(bb))
	q = '[out:json][timeout:150];({})->.r;.r out body;node(r.r);out body qt;'.format(''.join(parts))
	data = urllib.parse.urlencode({'data': q}).encode('utf-8')
	last, busy = None, False
	for rnd in range(2):
		for url in OVERPASS:
			try:
				return json.loads(http(url, data, timeout=190).decode('utf-8'))
			except urllib.error.HTTPError as ex:
				last = ex
				busy = busy or ex.code in (429, 502, 503, 504)
			except ValueError as ex:            # página de error en vez de datos (servidor saturado o caído)
				last, busy = ex, True
			except (urllib.error.URLError, TimeoutError, OSError) as ex:
				last = ex
		if not busy:
			break
		time.sleep(8)
	if busy:
		raise Fail('busy', 'OpenStreetMap servers busy: try again in a minute')
	raise last

# ---- de aquí abajo, lo mismo que osm/convert.py (las ciudades de fábrica) ----
def norm(s):
	return ''.join(ch for ch in s.lower() if ch.isalnum())

def colour(c, i):
	c = (c or '').strip().lower()
	if c.startswith('#') and len(c) in (4, 7):
		if len(c) == 4:
			c = '#' + ''.join(ch * 2 for ch in c[1:])
		try:
			int(c[1:], 16)
			return c
		except ValueError:
			pass
	if c in CSS:
		return CSS[c]
	if len(c) == 6:
		try:
			int(c, 16)
			return '#' + c
		except ValueError:
			pass
	return PALETTE[i % len(PALETTE)]

def load(d, keep):
	nodes = {e['id']: e for e in d['elements'] if e['type'] == 'node'}
	rels = [e for e in d['elements'] if e['type'] == 'relation']
	s0, w0, n0, e0 = keep
	inside = set(i for i, n in nodes.items() if s0 <= n['lat'] <= n0 and w0 <= n['lon'] <= e0)
	if not inside:
		return [], collections.OrderedDict()
	lat0 = np.mean([nodes[i]['lat'] for i in inside])
	lon0 = np.mean([nodes[i]['lon'] for i in inside])
	kx = 111320.0 * math.cos(math.radians(lat0))
	def xy(n):
		return ((n['lon'] - lon0) * kx, (n['lat'] - lat0) * 110540.0)
	variants = []
	for r in rels:
		t = r.get('tags', {})
		st = [m['ref'] for m in r['members'] if m['type'] == 'node' and m['role'].startswith('stop')
			  and m['ref'] in inside]
		if len(st) < 2:
			continue
		route = t.get('route', 'subway')
		ref = (t.get('ref') or t.get('name') or '?').strip().strip('<>')
		if len(ref) > 12:
			ref = ref[:12].rstrip()
		g = (route, ref)
		variants.append((g, ref, t.get('colour', ''), st))
	ids = sorted(set(i for v in variants for i in v[3]))
	P = {i: xy(nodes[i]) for i in ids}
	name = {i: nodes[i].get('tags', {}).get('name', '') for i in ids}
	parent = {i: i for i in ids}
	def find(a):
		while parent[a] != a:
			parent[a] = parent[parent[a]]
			a = parent[a]
		return a
	byname = collections.defaultdict(list)
	for i in ids:
		byname[norm(name[i])].append(i)
	for nm, lst in byname.items():
		for a in range(len(lst)):
			for b in range(a + 1, len(lst)):
				i, j = lst[a], lst[b]
				if math.dist(P[i], P[j]) < (400.0 if nm else 80.0):
					parent[find(i)] = find(j)
	clusters = collections.defaultdict(list)
	for i in ids:
		clusters[find(i)].append(i)
	sid, stations = {}, []
	for root, mem in clusters.items():
		k = len(stations)
		for i in mem:
			sid[i] = k
		nm = collections.Counter(name[i] for i in mem if name[i]).most_common(1)
		stations.append({'name': nm[0][0] if nm else '', 'p': np.mean([P[i] for i in mem], axis=0)})
	groups = collections.OrderedDict()
	for g, ref, col, st in variants:
		G = groups.setdefault(g, {'refs': [], 'colour': '', 'edges': set()})
		if ref not in G['refs']:
			G['refs'].append(ref)
		if col and not G['colour']:
			G['colour'] = col
		seq = [sid[i] for i in st]
		seq = [s for k, s in enumerate(seq) if k == 0 or s != seq[k - 1]]
		for a, b in zip(seq[:-1], seq[1:]):
			G['edges'].add((min(a, b), max(a, b)))
	return stations, groups

def _dist(stations, a, b):
	return float(np.hypot(*(stations[a]['p'] - stations[b]['p'])))

def prune_shortcuts(stations, edges):
	E = set(edges)
	for e in sorted(E, key=lambda e: -_dist(stations, *e)):
		a, b = e
		adj = collections.defaultdict(list)
		for (u, v) in E:
			if (u, v) == e:
				continue
			w = _dist(stations, u, v)
			adj[u].append((v, w)); adj[v].append((u, w))
		lim = 1.3 * _dist(stations, a, b) + 50.0
		D = {a: 0.0}
		h = [(0.0, a)]
		found = False
		while h:
			d, u = heapq.heappop(h)
			if d > lim:
				break
			if u == b:
				found = True
				break
			if d > D.get(u, 1e18):
				continue
			for v, w in adj[u]:
				nd = d + w
				if nd < D.get(v, 1e18):
					D[v] = nd
					heapq.heappush(h, (nd, v))
		if found:
			E.discard(e)
	return E

def decompose(stations, edges):
	E = set(edges)
	paths = []
	while E:
		adj = collections.defaultdict(set)
		for u, v in E:
			adj[u].add(v); adj[v].add(u)
		seen, comps = set(), []
		for s in adj:
			if s in seen:
				continue
			comp, st = [], [s]
			seen.add(s)
			while st:
				u = st.pop(); comp.append(u)
				for v in adj[u]:
					if v not in seen:
						seen.add(v); st.append(v)
			comps.append(comp)
		comp = max(comps, key=lambda c: sum(_dist(stations, u, v) for u in c for v in adj[u]))
		cedges = [(u, v) for (u, v) in E if u in comp]
		if all(len(adj[u]) == 2 for u in comp) and len(cedges) == len(comp):
			start = min(comp)
			path, prev, cur = [start], None, start
			while True:
				nxt = [v for v in adj[cur] if v != prev]
				nxt = nxt[0] if nxt else None
				if nxt is None or nxt == start:
					break
				path.append(nxt); prev, cur = cur, nxt
			path.append(start)
			paths.append((path, True))
			for e in cedges:
				E.discard(e)
			continue
		def far(src):
			D, par = {src: 0.0}, {src: None}
			h = [(0.0, src)]
			while h:
				d, u = heapq.heappop(h)
				if d > D[u]:
					continue
				for v in adj[u]:
					nd = d + _dist(stations, u, v)
					if nd < D.get(v, 1e18):
						D[v] = nd; par[v] = u
						heapq.heappush(h, (nd, v))
			return max(D, key=D.get), par
		a, _ = far(comp[0])
		b, par = far(a)
		path = [b]
		while par[path[-1]] is not None:
			path.append(par[path[-1]])
		paths.append((path, False))
		for u, v in zip(path[:-1], path[1:]):
			E.discard((min(u, v), max(u, v)))
	return paths

DIR8 = np.array([(math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)) for k in range(8)])
UNIT = 2.0

def schematic(stations, alle, seed_len=2.6 * UNIT, iters=1200, unit=UNIT, report=None):
	n = len(stations)
	G = np.array([s['p'] for s in stations], dtype=np.float64)
	c = np.median(G, axis=0)
	d = G - c
	r = np.hypot(d[:, 0], d[:, 1])
	R = max(r.max(), 1.0)
	f = np.where(r > 1e-6, (r / R) ** 0.62 * R / np.maximum(r, 1e-6), 1.0)
	D0 = d * f[:, None]
	E = np.array(sorted(alle), dtype=np.int64)
	L = np.hypot(*(D0[E[:, 1]] - D0[E[:, 0]]).T)
	sc = seed_len / max(np.median(L), 1e-6)
	A0 = D0 * sc
	L0 = np.clip(L * sc, 2.0 * unit, 4.5 * unit)
	nb = collections.defaultdict(set)
	for a_, b_ in alle:
		nb[a_].add(b_); nb[b_].add(a_)
	deg2 = np.array([i for i in range(n) if len(nb[i]) == 2], dtype=np.int64)
	n2 = np.array([sorted(nb[i]) for i in deg2], dtype=np.int64).reshape(-1, 2)
	pos = A0.copy()
	eye = np.eye(n) * 1e9
	for it in range(iters):
		if report and it % 100 == 0:
			report(it / float(iters))
		a, b = E[:, 0], E[:, 1]
		dv = pos[b] - pos[a]
		ang = np.arctan2(dv[:, 1], dv[:, 0])
		k = np.round(ang / (math.pi / 4)).astype(int) % 8
		w = min(1.0, it / (iters * 0.4))
		tgt_dir = DIR8[k] * w + (dv / np.maximum(np.hypot(*dv.T), 1e-6)[:, None]) * (1 - w)
		tgt = tgt_dir * L0[:, None]
		corr = (tgt - dv) * 0.25
		mv = np.zeros_like(pos)
		np.add.at(mv, a, -corr)
		np.add.at(mv, b, corr)
		pos += mv
		pos += (A0 - pos) * 0.015
		if len(deg2):
			mid = (pos[n2[:, 0]] + pos[n2[:, 1]]) * 0.5
			pos[deg2] += (mid - pos[deg2]) * 0.08 * w
		dd = pos[:, None, :] - pos[None, :, :]
		dist = np.hypot(dd[..., 0], dd[..., 1]) + eye
		push = np.clip(1.8 * unit - dist, 0, None)
		pos += (dd / dist[..., None] * push[..., None]).sum(axis=1) * 0.25
	Q = np.round(pos).astype(int)
	used = {}
	degc = collections.Counter()
	for e in alle:
		degc[e[0]] += 1; degc[e[1]] += 1
	order = np.argsort(-np.array([degc[i] for i in range(n)]))
	out = np.zeros_like(Q)
	for i in order:
		x, y = Q[i]
		best = None
		rr = 0
		while best is None:
			cand = [(x + dx, y + dy) for dx in range(-rr, rr + 1) for dy in range(-rr, rr + 1)
					if max(abs(dx), abs(dy)) == rr and (x + dx, y + dy) not in used]
			if cand:
				best = min(cand, key=lambda q: (q[0] - pos[i][0]) ** 2 + (q[1] - pos[i][1]) ** 2)
			rr += 1
		used[best] = i
		out[i] = best
	return out, sc, c, f

def elbow(qa, qb, used):
	dx, dy = qb[0] - qa[0], qb[1] - qa[1]
	if dx == 0 or dy == 0 or abs(dx) == abs(dy):
		return None
	m = min(abs(dx), abs(dy))
	sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
	e1 = (qa[0] + sx * m, qa[1] + sy * m)
	e2 = (qb[0] - sx * m, qb[1] - sy * m)
	c1, c2 = e1 in used, e2 in used
	if c1 != c2:
		return e2 if c1 else e1
	return e1 if (abs(dx) + abs(dy)) % 2 == 0 else e2

def build_city(d, keep, title, report):
	stations, groups = load(d, keep)
	if not groups:
		return None
	if len(stations) > MAX_STATIONS:
		raise Fail('big', 'Too big ({} stations): try a smaller transport option'.format(len(stations)))
	lines, paths, alle = [], [], set()
	for gi, (g, G) in enumerate(groups.items()):
		E = prune_shortcuts(stations, G['edges'])
		li = len(lines)
		lines.append({'ref': ' '.join(G['refs'][:3]), 'colour': colour(G['colour'], gi)})
		for p, closed in decompose(stations, E):
			paths.append({'line': li, 'closed': closed, 'st': [int(s) for s in p]})
		alle |= E
	usedst = sorted(set(s for p in paths for s in p['st']))
	remap = {s: k for k, s in enumerate(usedst)}
	stations = [stations[s] for s in usedst]
	for p in paths:
		p['st'] = [remap[s] for s in p['st']]
	alle = set((min(remap[a], remap[b]), max(remap[a], remap[b])) for a, b in alle if a in remap and b in remap)
	if len(stations) < 2 or not alle:
		return None
	Q, sc, c, f = schematic(stations, alle, report=report)
	G = np.array([s['p'] for s in stations]) - c
	qmin, qmax = Q.min(axis=0), Q.max(axis=0)
	gmin, gmax = G.min(axis=0), G.max(axis=0)
	k = min((qmax - qmin) / np.maximum(gmax - gmin, 1e-6))
	Gs = (G - (gmin + gmax) / 2) * k + (qmin + qmax) / 2
	used = set(map(tuple, Q.tolist()))
	nodes = [{'s': i, 'g': [round(float(Gs[i][0]), 3), round(float(Gs[i][1]), 3)], 'q': [int(Q[i][0]), int(Q[i][1])]}
			 for i in range(len(stations))]
	elbows = {}
	for p in paths:
		seq = [p['st'][0]]
		for a, b in zip(p['st'][:-1], p['st'][1:]):
			e = (min(a, b), max(a, b))
			if e not in elbows:
				el = elbow(tuple(Q[e[0]]), tuple(Q[e[1]]), used)
				if el is None:
					elbows[e] = None
				else:
					qa, qb = Q[e[0]], Q[e[1]]
					la = math.hypot(el[0] - qa[0], el[1] - qa[1])
					lb = math.hypot(qb[0] - el[0], qb[1] - el[1])
					t = la / max(la + lb, 1e-6)
					g = Gs[e[0]] * (1 - t) + Gs[e[1]] * t
					elbows[e] = len(nodes)
					nodes.append({'s': -1, 'g': [round(float(g[0]), 3), round(float(g[1]), 3)], 'q': [int(el[0]), int(el[1])]})
			if elbows[e] is not None:
				seq.append(elbows[e])
			seq.append(b)
		p['n'] = seq
	deg = collections.Counter()
	for p in paths:
		for a, b in zip(p['st'][:-1], p['st'][1:]):
			deg[(p['line'], a)] += 1; deg[(p['line'], b)] += 1
	out_paths = []
	for p in paths:
		t0 = (not p['closed']) and deg[(p['line'], p['st'][0])] == 1
		t1 = (not p['closed']) and deg[(p['line'], p['st'][-1])] == 1
		out_paths.append({'line': p['line'], 'closed': p['closed'], 'n': p['n'], 'term': [int(t0), int(t1)]})
	out_paths.sort(key=lambda p: -len(p['n']))
	return {'title': title, 'lines': lines, 'paths': out_paths, 'stations': [s['name'] for s in stations],
			'nodes': [[n['s'], round(n['g'][0] / UNIT, 3), round(n['g'][1] / UNIT, 3), n['q'][0] / UNIT, n['q'][1] / UNIT]
					  for n in nodes]}

def main(query, mode, folder, status_path):
	global STATUS
	STATUS = status_path
	mode = mode if mode in ROUTES else 'metro'
	try:
		status('busy', 'Searching "{}"...'.format(query), progress=0.05)
		title, bb, full = geocode(query)
		status('busy', 'Downloading the lines of {}...'.format(title), progress=0.15)
		far = 70.0 if mode == 'rail' else 40.0
		d = overpass(bbox_pad(bb, 0.25, 7.0, far * 0.6), mode)
		status('busy', 'Drawing the map of {}...'.format(title), progress=0.35)
		def report(x):
			status('busy', 'Drawing the map of {}... {}%'.format(title, int(40 + 55 * x)), progress=0.4 + 0.55 * x)
		city = build_city(d, bbox_pad(bb, 1.0, 14.0, far), title + SUFFIX[mode], report)
		if city is None:
			raise Fail('empty', 'No {} lines found in {}{}'.format(
				'metro' if mode == 'metro' else 'rail', title, ': try + Light Rail or + Tram' if mode == 'metro' else ''))
		key = slug(title) + ('' if mode == 'metro' else '_' + mode)
		out = {'attribution': ATTR, 'query': query, 'found': full, 'mode': mode, 'key': key,
			   'saved': time.strftime('%Y-%m-%d %H:%M'), 'city': city}
		path = os.path.join(folder, key + '.json')
		with open(path + '.tmp', 'w', encoding='utf-8') as f:
			json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
		os.replace(path + '.tmp', path)
		status('done', '{}: {} lines, {} stations'.format(city['title'], len(city['lines']), len(city['stations'])),
			   key=key, title=city['title'], progress=1.0)
	except Fail as ex:
		status('error', ex.msg, code=ex.code)
	except urllib.error.HTTPError as ex:
		status('error', 'Server error {}: try again later'.format(ex.code), code='http')
	except (urllib.error.URLError, TimeoutError, OSError) as ex:
		status('error', 'No connection to OpenStreetMap: the built-in cities still work', code='offline',
			   detail=str(ex)[:200])
	except Exception as ex:
		status('error', 'Search failed: {}'.format(str(ex)[:120]), code='fail')
		raise

if __name__ == '__main__':
	main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
'''
cf = make(textDAT, 'city_fetch', -350, 150)
cf.par.language = 'python'
if cf.text != FETCH:
	cf.text = FETCH

# ---------------------------------------------------------------------------
# 3. util: ciudades propias en el menú y la búsqueda (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build9: buscar ciudades ----\n'
UTIL9 = MARK + r'''
import os as _os
import subprocess as _sp
import time as _time
_city_data_b8 = city_data
_UDATA = {}           # archivo -> (mtime, datos)
_UMERGED = {}         # comp -> (clave, mtime, id de la base, datos juntos)
_JOB = {}             # comp -> búsqueda en curso

def city_folder(comp):
	p = getattr(comp.par, 'Cityfolder', None)
	f = str(p.eval()).strip() if p is not None else ''
	if not f:
		f = _os.path.join(_os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'metroGEN')
	return f

def _ufile(comp, key):
	return _os.path.join(city_folder(comp), key[2:] + '.json')

def _uload(path):
	try:
		mt = _os.path.getmtime(path)
	except OSError:
		return None, 0.0
	c = _UDATA.get(path)
	if c is None or c[0] != mt:
		try:
			with open(path, encoding='utf-8') as f:
				d = _json.load(f)
			ok = isinstance(d.get('city'), dict) and d['city'].get('nodes')
		except Exception:
			d, ok = None, False
		c = (mt, d if ok else None)
		_UDATA[path] = c
	return c[1], c[0]

def user_cities(comp):
	"""[(clave del menú, título)] de las ciudades guardadas en City Folder."""
	f = city_folder(comp)
	try:
		names = sorted(n for n in _os.listdir(f) if n.endswith('.json'))
	except OSError:
		names = []
	out = []
	for n in names:
		d, mt = _uload(_os.path.join(f, n))
		if d is not None:
			out.append(('u_' + n[:-5], d['city'].get('title') or n[:-5]))
	return out

def city_data(comp):
	"""Las de fábrica (DAT cities) y, si City es una buscada (u_…), también esa, leída de su archivo."""
	base = _city_data_b8(comp)
	key = str(pv(comp, 'City', 'barcelona'))
	if not key.startswith('u_'):
		return base
	d, mt = _uload(_ufile(comp, key))
	if d is None:
		return base
	m = _UMERGED.get(comp.path)
	if m is None or m[0] != key or m[1] != mt or m[2] != id(base):
		cities = dict(base.get('cities', {}))
		cities[key] = d['city']
		m = (key, mt, id(base), dict(base, cities=cities))
		_UMERGED[comp.path] = m
	return m[3]

def refresh_cities(comp, user=True):
	"""Menú City = las de fábrica + las de la carpeta (★). La elegida no se pierde aunque falte su archivo."""
	base = _city_data_b8(comp).get('cities', {})
	names = list(base.keys())
	labels = [base[k].get('title', k) for k in names]
	if user:
		for k, t in user_cities(comp):
			names.append(k)
			labels.append(chr(9733) + ' ' + t)
	p = comp.par.City
	cur = str(p.eval())
	if cur not in names and cur.startswith('u_') and user:
		names.append(cur)
		labels.append(chr(9733) + ' ' + cur[2:] + ' (missing)')
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		p.menuNames, p.menuLabels = names, labels
		if cur in names and str(p.eval()) != cur:
			p.val = cur
	return names

def set_search_status(comp, msg):
	p = getattr(comp.par, 'Searchstatus', None)
	if p is not None and p.eval() != msg:
		p.readOnly = False
		p.val = msg
		p.readOnly = True

def _tick_on(comp, on):
	t = comp.op('search_tick')
	if t is not None and bool(t.par.framestart.eval()) != on:
		t.par.framestart = on

def find_city(comp):
	"""Lanza la búsqueda en un proceso aparte (python.exe de TouchDesigner); search_tick la sigue."""
	q = str(comp.par.Searchcity.eval()).strip()
	if not q:
		set_search_status(comp, 'Type a city in Search City, then Find')
		return
	j = _JOB.get(comp.path)
	if j is not None and j['proc'].poll() is None:
		set_search_status(comp, 'Still searching "{}"...'.format(j['q']))
		return
	exe = _os.path.join(app.binFolder, 'python.exe')
	if not _os.path.isfile(exe):
		set_search_status(comp, "Search needs TouchDesigner's python.exe (not found)")
		return
	folder = city_folder(comp)
	work = _os.path.join(folder, '_search')
	try:
		_os.makedirs(work, exist_ok=True)
		script = _os.path.join(work, 'city_fetch.py')
		src = comp.op('city_fetch').text
		old = None
		if _os.path.isfile(script):
			with open(script, encoding='utf-8') as f:
				old = f.read()
		if old != src:
			with open(script, 'w', encoding='utf-8') as f:
				f.write(src)
		stp = _os.path.join(work, 'status.json')
		if _os.path.isfile(stp):
			_os.remove(stp)
		log = open(_os.path.join(work, 'log.txt'), 'w', encoding='utf-8')
		proc = _sp.Popen([exe, '-I', script, q, str(pv(comp, 'Transport', 'metro')), folder, stp],
						 stdout=log, stderr=_sp.STDOUT, stdin=_sp.DEVNULL, cwd=work,
						 creationflags=getattr(_sp, 'CREATE_NO_WINDOW', 0))
	except Exception as ex:
		set_search_status(comp, 'Cannot start the search: {}'.format(str(ex)[:100]))
		return
	_JOB[comp.path] = {'proc': proc, 'st': stp, 'log': log, 'q': q, 't0': _time.time(), 'n': 0,
					   'logpath': _os.path.join(work, 'log.txt')}
	set_search_status(comp, 'Searching "{}"...'.format(q))
	_tick_on(comp, True)

def search_tick(comp):
	"""Cada 10 frames durante una búsqueda: copia su estado a Status y, al terminar, elige la ciudad nueva."""
	j = _JOB.get(comp.path)
	if j is None:
		_tick_on(comp, False)
		return
	j['n'] += 1
	if j['n'] % 10:
		return
	s = {}
	try:
		with open(j['st'], encoding='utf-8') as f:
			s = _json.load(f)
	except Exception:
		pass
	done = j['proc'].poll() is not None
	if not done and _time.time() - j['t0'] > 420:
		j['proc'].kill()
		done, s = True, {'state': 'error', 'msg': 'The search took too long: try again later'}
	if not done:
		if s.get('msg'):
			set_search_status(comp, s['msg'])
		return
	try:
		j['log'].close()
	except Exception:
		pass
	_JOB.pop(comp.path, None)
	_tick_on(comp, False)
	if s.get('state') == 'done' and s.get('key'):
		key = 'u_' + s['key']
		_UDATA.pop(_ufile(comp, key), None)
		refresh_cities(comp)
		comp.par.Source = 'city'
		comp.par.City = key
		comp.op('data').cook(force=True)
		set_search_status(comp, s.get('msg', 'Done'))
	elif s.get('state') == 'error':
		set_search_status(comp, s.get('msg', 'Search failed'))
	else:
		set_search_status(comp, 'Search failed (see {})'.format(j['logpath']))
'''

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt.rstrip('\n') + '\n' + UTIL9

# ---------------------------------------------------------------------------
# 4. search_exec (Find, Enter, Refresh) y search_tick (arranque y seguimiento)
# ---------------------------------------------------------------------------
SE = """# search_exec: Find / Enter en Search City → buscar; Refresh List / City Folder → releer la carpeta.
def onValueChange(par, prev):
	u = par.owner.op('util').module
	if par.name == 'Searchcity' and str(par.eval()).strip():
		u.find_city(par.owner)
	elif par.name == 'Cityfolder':
		u.refresh_cities(par.owner)
	return

def onPulse(par):
	u = par.owner.op('util').module
	if par.name == 'Findcity':
		u.find_city(par.owner)
	elif par.name == 'Refreshcities':
		u.refresh_cities(par.owner)
		u.set_search_status(par.owner, '{} cities in the folder'.format(len(u.user_cities(par.owner))))
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
"""
se = make(parameterexecuteDAT, 'search_exec', -175, 150)
se.text = SE
se.par.op = '..'
se.par.pars = 'Findcity Searchcity Refreshcities Cityfolder'
se.par.valuechange = True
se.par.onpulse = True
se.par.active = True

ST = """# search_tick: al arrancar o crear, el menú City con las ciudades de la carpeta; durante una búsqueda
# (framestart lo enciende find_city y lo apaga al terminar), su seguimiento cada 10 frames.
def onStart():
	me.parent().op('util').module.refresh_cities(me.parent())
	return

def onCreate():
	me.parent().op('util').module.refresh_cities(me.parent())
	return

def onFrameStart(frame):
	me.parent().op('util').module.search_tick(me.parent())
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
"""
tk = make(executeDAT, 'search_tick', -175, 0)
tk.text = ST
tk.par.start = True
tk.par.create = True
tk.par.framestart = False
tk.par.active = True

# ---------------------------------------------------------------------------
# 5. Comprobación
# ---------------------------------------------------------------------------
um = comp.op('util').module
names = um.refresh_cities(comp)
comp.op('data').cook(force=True)
print('{}: carpeta {} · ciudades propias {}'.format(TAG, um.city_folder(comp), len(um.user_cities(comp))))
print('{}: hecho'.format(TAG))

# Montaje de build9.py (en el repo): build9_src.py con __FETCH__ sustituido por el texto de city_fetch.py.

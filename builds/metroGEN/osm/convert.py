# OSM (Overpass JSON) -> datos compactos de metroGEN: estaciones, líneas, caminos, posición geográfica y esquemática.
# Uso: python -I convert.py <carpeta_osm> <salida.json>
import json, math, sys, collections
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')

CITIES = [
	('barcelona', 'Barcelona', {}),
	('paris', 'Paris', {'drop': ['Orlyval']}),
	('london', 'London', {}),
	('newyork', 'New York', {'networks': ['NYC Subway'], 'bycolour': True}),
	('berlin', 'Berlin', {}),
	('madrid', 'Madrid', {'drop': ['R']}),
]

def norm(s):
	return ''.join(ch for ch in s.lower() if ch.isalnum())

def load(folder, key, cfg):
	d = json.load(open(folder + '/' + key + '.json', encoding='utf-8'))
	nodes = {e['id']: e for e in d['elements'] if e['type'] == 'node'}
	rels = [e for e in d['elements'] if e['type'] == 'relation']
	lat0 = np.mean([n['lat'] for n in nodes.values()])
	lon0 = np.mean([n['lon'] for n in nodes.values()])
	kx = 111320.0 * math.cos(math.radians(lat0))
	def xy(n):
		return ((n['lon'] - lon0) * kx, (n['lat'] - lat0) * 110540.0)
	variants = []          # (groupkey, ref, colour, [node ids])
	for r in rels:
		t = r.get('tags', {})
		if cfg.get('networks') and t.get('network') not in cfg['networks']:
			continue
		ref = t.get('ref', '?')
		if ref in cfg.get('drop', []):
			continue
		st = [m['ref'] for m in r['members'] if m['type'] == 'node' and m['role'].startswith('stop') and m['ref'] in nodes]
		if len(st) < 2:
			continue
		col = t.get('colour', '#888888').lower()
		if cfg.get('bycolour'):
			g = 'S' if ref == 'S' else col
		else:
			g = ref
		variants.append((g, ref.strip('<>'), col, st))
	# estaciones: mismo nombre a < 400 m, o sin nombre a < 80 m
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
				lim = 400.0 if nm else 80.0
				if math.dist(P[i], P[j]) < lim:
					parent[find(i)] = find(j)
	clusters = collections.defaultdict(list)
	for i in ids:
		clusters[find(i)].append(i)
	sid = {}
	stations = []
	for root, mem in clusters.items():
		k = len(stations)
		for i in mem:
			sid[i] = k
		nm = collections.Counter(name[i] for i in mem if name[i]).most_common(1)
		stations.append({'name': nm[0][0] if nm else '', 'p': np.mean([P[i] for i in mem], axis=0)})
	# grafo por línea (grupo)
	groups = collections.OrderedDict()
	for g, ref, col, st in variants:
		G = groups.setdefault(g, {'refs': [], 'colour': col, 'edges': set()})
		if ref not in G['refs']:
			G['refs'].append(ref)
		seq = [sid[i] for i in st]
		seq = [s for k, s in enumerate(seq) if k == 0 or s != seq[k - 1]]
		for a, b in zip(seq[:-1], seq[1:]):
			G['edges'].add((min(a, b), max(a, b)))
	return stations, groups

def _dist(stations, a, b):
	return float(np.hypot(*(stations[a]['p'] - stations[b]['p'])))

def prune_shortcuts(stations, edges):
	"""Quita los tramos exprés: si hay otro camino casi igual de corto entre sus extremos."""
	import heapq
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
	"""Aristas de una línea -> caminos (el más largo primero, luego ramales). Ciclo puro = cerrado."""
	E = set(edges)
	paths = []
	while E:
		adj = collections.defaultdict(set)
		for u, v in E:
			adj[u].add(v); adj[v].add(u)
		# componente más grande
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
			# ciclo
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
		# árbol de expansión (Dijkstra) y camino más largo (doble barrido)
		def far(src):
			import heapq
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
			t = max(D, key=D.get)
			return t, par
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

UNIT = 2.0     # el esquema se ajusta a una rejilla de 1/UNIT

def schematic(stations, alle, seed_len=2.6 * UNIT, iters=1200, unit=UNIT):
	n = len(stations)
	G = np.array([s['p'] for s in stations], dtype=np.float64)
	# centro: mediana; expandir el centro (r^0.62)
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
	for it in range(iters):
		a, b = E[:, 0], E[:, 1]
		dv = pos[b] - pos[a]
		ang = np.arctan2(dv[:, 1], dv[:, 0])
		k = np.round(ang / (math.pi / 4)).astype(int) % 8
		w = min(1.0, it / (iters * 0.4))      # primero se ordena, luego se endereza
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
		# separación mínima entre estaciones
		dd = pos[:, None, :] - pos[None, :, :]
		dist = np.hypot(dd[..., 0], dd[..., 1]) + np.eye(n) * 1e9
		push = np.clip(1.8 * unit - dist, 0, None)
		pos += (dd / dist[..., None] * push[..., None]).sum(axis=1) * 0.25
	# rejilla entera sin choques
	Q = np.round(pos).astype(int)
	used = {}
	order = np.argsort(-np.array([len([1 for e in alle if i in e]) for i in range(n)]))
	out = np.zeros_like(Q)
	for i in order:
		x, y = Q[i]
		best = None
		for rr in range(0, 6):
			cand = [(x + dx, y + dy) for dx in range(-rr, rr + 1) for dy in range(-rr, rr + 1)
					if max(abs(dx), abs(dy)) == rr and (x + dx, y + dy) not in used]
			if cand:
				best = min(cand, key=lambda q: (q[0] - pos[i][0]) ** 2 + (q[1] - pos[i][1]) ** 2)
				break
		used[best] = i
		out[i] = best
	return out, sc, c, f

def elbow(qa, qb, used):
	dx, dy = qb[0] - qa[0], qb[1] - qa[1]
	if dx == 0 or dy == 0 or abs(dx) == abs(dy):
		return None
	m = min(abs(dx), abs(dy))
	sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
	e1 = (qa[0] + sx * m, qa[1] + sy * m)              # diagonal primero
	e2 = (qb[0] - sx * m, qb[1] - sy * m)              # recto primero
	c1 = e1 in used
	c2 = e2 in used
	if c1 != c2:
		return e2 if c1 else e1
	# el que deja la diagonal en el lado más largo del tramo
	return e1 if (abs(dx) + abs(dy)) % 2 == 0 else e2

def build_city(folder, key, title, cfg):
	stations, groups = load(folder, key, cfg)
	lines, paths, alle = [], [], set()
	for g, G in groups.items():
		E = prune_shortcuts(stations, G['edges'])
		refs = G['refs']
		if cfg.get('bycolour'):
			refs = sorted(set(refs), key=lambda r: (not r.isdigit(), int(r) if r.isdigit() else 0, r))
		li = len(lines)
		lines.append({'ref': ' '.join(refs), 'colour': G['colour']})
		for p, closed in decompose(stations, E):
			paths.append({'line': li, 'closed': closed, 'st': [int(s) for s in p]})
		alle |= E
	# solo estaciones usadas
	usedst = sorted(set(s for p in paths for s in p['st']))
	remap = {s: k for k, s in enumerate(usedst)}
	stations = [stations[s] for s in usedst]
	for p in paths:
		p['st'] = [remap[s] for s in p['st']]
	alle = set((min(remap[a], remap[b]), max(remap[a], remap[b])) for a, b in alle if a in remap and b in remap)
	Q, sc, c, f = schematic(stations, alle)
	# geografía en las mismas unidades: misma caja que el esquema
	G = np.array([s['p'] for s in stations]) - c
	qmin, qmax = Q.min(axis=0), Q.max(axis=0)
	gmin, gmax = G.min(axis=0), G.max(axis=0)
	k = min((qmax - qmin) / np.maximum(gmax - gmin, 1e-6))
	Gs = (G - (gmin + gmax) / 2) * k + (qmin + qmax) / 2
	# nodos: estaciones + codos compartidos por tramo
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
	# finales de verdad: estación de grado 1 en el grafo de su línea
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
	return {'title': title, 'lines': lines, 'paths': out_paths,
			'stations': [s['name'] for s in stations],
			'nodes': [[n['s'], round(n['g'][0] / UNIT, 3), round(n['g'][1] / UNIT, 3), n['q'][0] / UNIT, n['q'][1] / UNIT]
					  for n in nodes]}

if __name__ == '__main__':
	folder, outp = sys.argv[1], sys.argv[2]
	only = sys.argv[3:]
	data = {'attribution': '© OpenStreetMap contributors, ODbL 1.0 (openstreetmap.org/copyright)', 'cities': {}}
	for key, title, cfg in CITIES:
		if only and key not in only:
			continue
		d = build_city(folder, key, title, cfg)
		data['cities'][key] = d
		print(key, 'lines', len(d['lines']), 'paths', len(d['paths']), 'stations', len(d['stations']), 'nodes', len(d['nodes']))
	json.dump(data, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

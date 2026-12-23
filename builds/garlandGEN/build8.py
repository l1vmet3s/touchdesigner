# garlandGEN — build8: variedad en las animaciones (orígenes, grupos, final de Draw On, Comet). Ejecutar DENTRO del COMP
# tras build7. Idempotente; respeta los valores. Con los valores de fábrica se ve igual que antes.

comp = me.parent()
VERSION = '1.2.0'

ENGINE = r'''# garlandGEN — motor de trazado (numpy + cv2, sin TouchDesigner): imagen → contornos → circuito → bombillas y cable.
# Se prueba fuera de TD con el Python de TD; build1.py lo inserta tal cual en el Text DAT `engine`.
#
#   trace(img, P)  img = float32 (H, W, 4) con la fila 0 ARRIBA; P = dict de ajustes (ver DEFAULTS)
#   → dict(bulbs, cables, paths, info)  con coordenadas normalizadas 0..1 (x a la derecha, y hacia ABAJO)
#   bulbs:  (N, 8) float32  x, y, nx, ny (normal hacia fuera), u (0..1 a lo largo del circuito), strand, k, hash
#   cables: lista de (pts (M, 2) float32, kind) con kind 0 = tramo con bombillas, 1 = cable de enlace
#   paths:  lista de (pts, closed) con el trazo limpio (para dibujarlo de guía)
import math
import time
import numpy as np
import cv2

DEFAULTS = dict(
	mode='silhouette', source='auto', threshold=0.5, invert=False, blur=1.0,
	edgelow=0.15, edgehigh=0.4, minlen=20.0, simplify=1.5, smooth=2, cornerangle=50.0, res=1024,
	join='chained', start='topleft', direction='cw', seed=1,
	levels=4, rings=4, ringstep=20.0,
	spacing=40.0, jitter=0.0, snapcorners=True, maxbulbs=3000,
	sag=0.2, sagvar=0.3, gravity=0.0, follow=0.0, linksag=0.35, segments=8,
)

START = {'topleft': (0, 0), 'top': (.5, 0), 'topright': (1, 0), 'left': (0, .5), 'center': (.5, .5),
		 'right': (1, .5), 'bottomleft': (0, 1), 'bottom': (.5, 1), 'bottomright': (1, 1)}


# ---------------------------------------------------------------------------------------------------------------
# 1. Canal y trazado
# ---------------------------------------------------------------------------------------------------------------
def get_channel(arr, source, invert):
	a = arr[..., 3]
	l = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
	if source == 'auto':
		source = 'alpha' if float(a.min()) < 0.98 else 'luma'
	ch = a if source == 'alpha' else (l if source == 'luma' else l * a)
	return (1.0 - ch) if invert else ch


def thin(binary):
	"""Zhang-Suen vectorizado. binary: bool (H, W). Devuelve bool con el esqueleto (con un borde de 1 px)."""
	ys, xs = np.nonzero(binary)
	if len(ys) == 0:
		return np.zeros((binary.shape[0] + 2, binary.shape[1] + 2), bool)
	y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
	I = np.pad(binary[y0:y1, x0:x1].astype(np.uint8), 2)
	while True:
		changed = False
		for step in (0, 1):
			C = I[1:-1, 1:-1]
			p2, p3, p4, p5 = I[:-2, 1:-1], I[:-2, 2:], I[1:-1, 2:], I[2:, 2:]
			p6, p7, p8, p9 = I[2:, 1:-1], I[2:, :-2], I[1:-1, :-2], I[:-2, :-2]
			B = p2.astype(np.int16) + p3 + p4 + p5 + p6 + p7 + p8 + p9
			seq = (p2, p3, p4, p5, p6, p7, p8, p9, p2)
			A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.int16) for i in range(8))
			if step == 0:
				c3 = (p2 * p4 * p6) == 0
				c4 = (p4 * p6 * p8) == 0
			else:
				c3 = (p2 * p4 * p8) == 0
				c4 = (p2 * p6 * p8) == 0
			rm = (C == 1) & (B >= 2) & (B <= 6) & (A == 1) & c3 & c4
			if rm.any():
				C[rm] = 0
				changed = True
		if not changed:
			break
	out = np.zeros((binary.shape[0] + 2, binary.shape[1] + 2), bool)
	# I tiene 2 px de borde extra; volcar al lienzo con 1 px de borde
	out[1 + y0:1 + y1, 1 + x0:1 + x1] = I[2:-2, 2:-2].astype(bool)
	return out


def skeleton_paths(sk):
	"""Esqueleto bool (con borde de 1 px a 0) → lista de (puntos (n, 2) x, y; cerrado)."""
	H, W = sk.shape
	flat = np.flatnonzero(sk.ravel())
	S = set(flat.tolist())
	offs = (-W - 1, -W, -W + 1, -1, 1, W - 1, W, W + 1)
	nb = {p: {p + o for o in offs if (p + o) in S} for p in S}
	# quitar las diagonales redundantes (triángulo p-q-r con p-q ortogonal): si no, cada escalón es un cruce falso
	orth = {1, -1, W, -W}
	for p in S:
		for r in list(nb[p]):
			if (r - p) in orth or r not in nb[p]:
				continue
			for q in nb[p]:
				if (q - p) in orth and r in nb[q]:
					nb[p].discard(r)
					nb[r].discard(p)
					break
	nb = {p: sorted(v) for p, v in nb.items()}
	node = {p for p, n in nb.items() if len(n) != 2}
	used = set()
	paths = []

	def walk(a, b):
		path = [a, b]
		used.add((a, b)); used.add((b, a))
		prev, cur = a, b
		while cur not in node:
			nxt = [q for q in nb[cur] if q != prev]
			if not nxt:
				break
			q = nxt[0]
			if (cur, q) in used:
				break
			used.add((cur, q)); used.add((q, cur))
			path.append(q)
			prev, cur = cur, q
		return path

	for n in node:
		for m in nb[n]:
			if (n, m) not in used:
				paths.append((walk(n, m), False))
	done = {p for path, _ in paths for p in path}
	for p in list(S):
		if p in done or p in node:
			continue
		path = [p]
		prev, cur = p, nb[p][0]
		used.add((p, cur)); used.add((cur, p))
		while cur != p:
			path.append(cur)
			nxt = [q for q in nb[cur] if q != prev]
			if not nxt:
				break
			q = nxt[0]
			prev, cur = cur, q
			done.add(prev)
			if (prev, cur) in used and cur != p:
				break
			used.add((prev, cur)); used.add((cur, prev))
		done.update(path)
		paths.append((path, cur == p))
	out = []
	for path, closed in paths:
		a = np.asarray(path, np.int64)
		pts = np.stack([a % W, a // W], 1).astype(np.float32)
		if len(pts) >= 2:
			out.append((pts, closed))
	return out


def trace_paths(arr, P):
	"""Devuelve (paths, mask, (Wt, Ht), s): paths en px del lienzo de trazado."""
	H0, W0 = arr.shape[:2]
	s = float(P['res']) / max(H0, W0)
	Wt, Ht = max(8, int(round(W0 * s))), max(8, int(round(H0 * s)))
	ch = get_channel(arr, P['source'], P['invert']).astype(np.float32)
	if (Wt, Ht) != (W0, H0):
		ch = cv2.resize(ch, (Wt, Ht), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
	if P['blur'] * s > 0.3:
		ch = cv2.GaussianBlur(ch, (0, 0), P['blur'] * s)
	mask = None
	paths = []
	mode = P['mode']
	if mode == 'edges':
		g = np.clip(ch * 255, 0, 255).astype(np.uint8)
		e = cv2.Canny(g, P['edgelow'] * 255, P['edgehigh'] * 255)
		e = cv2.dilate(e, np.ones((3, 3), np.uint8))
		sk = thin(e > 0)
		paths = skeleton_paths(sk)
		paths = [(p - 1.0, c) for p, c in paths]       # el esqueleto lleva 1 px de borde
	elif mode == 'centerline':
		# línea central de lo que pasa el umbral: un trazo fino (letra, dibujo) queda en UNA línea, no en dos bordes
		mask = (ch > P['threshold']).astype(np.uint8)
		sk = thin(mask > 0)
		paths = [(p - 1.0, c) for p, c in skeleton_paths(sk)]
	else:
		mask = (ch > P['threshold']).astype(np.uint8)
		if mode == 'levels':
			# curvas de nivel del brillo: N umbrales repartidos entre el negro y el blanco (retrato = mapa topográfico)
			n = int(max(P['levels'], 1))
			ths = [(k + 1.0) / (n + 1.0) for k in range(n)]
			masks = [(ch > t).astype(np.uint8) for t in ths]
		elif mode == 'concentric':
			# anillos hacia dentro: contornos de la silueta a 0, d, 2d… px del borde (distancia al borde)
			dt = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
			d = max(float(P['ringstep']) * s, 1.0)
			masks = [(dt > k * d).astype(np.uint8) for k in range(int(max(P['rings'], 1)))]
		else:
			masks = [mask]
		# un contorno que cae a menos de ~medio paso de otro ya aceptado se salta (en un degradado suave, los niveles se
		# juntan y las bombillas saldrían amontonadas); los niveles se recorren de fuera a dentro
		gap = 0.45 * max(2.0, P['spacing'] * s) if len(masks) > 1 else 0.0
		taken = np.zeros((Ht, Wt), np.uint8)
		for m in masks:
			if not m.any():
				continue
			pad = cv2.copyMakeBorder(m * 255, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
			cs, _ = cv2.findContours(pad, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
			dist = cv2.distanceTransform(1 - taken, cv2.DIST_L2, 3) if gap and taken.any() else None
			keep = []
			for c in cs:
				if len(c) < 4:
					continue
				pts = c.reshape(-1, 2).astype(np.float32) - 1.0
				if dist is not None:
					q = np.clip(np.round(pts).astype(int), 0, [Wt - 1, Ht - 1])
					if float(np.median(dist[q[:, 1], q[:, 0]])) < gap:
						continue
				keep.append(pts)
			for pts in keep:
				paths.append((pts, True))
				if gap:
					cv2.polylines(taken, [np.round(pts).astype(np.int32).reshape(-1, 1, 2)], True, 1, 1)
	return paths, mask, (Wt, Ht), s


# ---------------------------------------------------------------------------------------------------------------
# 2. Limpieza de contornos
# ---------------------------------------------------------------------------------------------------------------
def plen(p, closed):
	d = np.diff(p, axis=0, append=p[:1]) if closed else np.diff(p, axis=0)
	return float(np.hypot(d[:, 0], d[:, 1]).sum())


def corners_of(p, closed, deg):
	n = len(p)
	flag = np.zeros(n, bool)
	if n < 3:
		flag[:] = True
		return flag
	a = p - np.roll(p, 1, axis=0)
	b = np.roll(p, -1, axis=0) - p
	na = np.hypot(a[:, 0], a[:, 1]) + 1e-9
	nb_ = np.hypot(b[:, 0], b[:, 1]) + 1e-9
	cosv = np.clip((a * b).sum(1) / (na * nb_), -1, 1)
	flag = np.degrees(np.arccos(cosv)) > deg
	if not closed:
		flag[0] = flag[-1] = True
	return flag


def chaikin(p, corner, closed, it):
	for _ in range(it):
		if len(p) < 3:
			break
		if closed:
			a, b, ca, cb = p, np.roll(p, -1, axis=0), corner, np.roll(corner, -1)
		else:
			a, b, ca, cb = p[:-1], p[1:], corner[:-1], corner[1:]
		q = np.where(ca[:, None], a, 0.75 * a + 0.25 * b)
		r = np.where(cb[:, None], b, 0.25 * a + 0.75 * b)
		out = np.empty((len(a) * 2, 2), np.float32)
		out[0::2], out[1::2] = q, r
		fl = np.zeros(len(a) * 2, bool)
		fl[0::2], fl[1::2] = ca, cb
		keep = np.ones(len(out), bool)
		same = np.all(out[1:] == out[:-1], axis=1)
		keep[1:][same] = False
		fl[:-1][same] = fl[:-1][same] | fl[1:][same]
		if closed and np.all(out[0] == out[-1]) and len(out) > 3:
			keep[-1] = False
			fl[0] = fl[0] or fl[-1]
		p, corner = out[keep], fl[keep]
	return p, corner


def clean(paths, s, P, want_cw):
	"""Filtra, simplifica, detecta esquinas y suaviza. Lengths de P en px de la entrada → × s."""
	res = []
	for pts, closed in paths:
		if plen(pts, closed) < P['minlen'] * s:
			continue
		a = cv2.approxPolyDP(pts.reshape(-1, 1, 2).astype(np.float32), max(P['simplify'] * s, 0.0), closed).reshape(-1, 2)
		if len(a) < (3 if closed else 2):
			continue
		corner = corners_of(a, closed, P['cornerangle'])
		a, corner = chaikin(a.astype(np.float32), corner, closed, int(P['smooth']))
		if closed:
			area = 0.5 * float(np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1]))
			if (area > 0) != want_cw:                    # y hacia abajo: área > 0 = sentido horario en pantalla
				a, corner = a[::-1].copy(), corner[::-1].copy()
		res.append(dict(p=a.astype(np.float32), corner=corner, closed=closed))
	return res


# ---------------------------------------------------------------------------------------------------------------
# 3. Circuito (orden y enlaces)
# ---------------------------------------------------------------------------------------------------------------
def order_strands(strs, start_xy, join):
	"""Vecino más próximo desde start_xy. Cierra: gira la curva cerrada para empezar en el punto más cercano y da la
	vuelta a las abiertas si el otro extremo está más cerca. Devuelve la lista ordenada."""
	rem = list(range(len(strs)))
	cur = np.asarray(start_xy, np.float32)
	out = []
	while rem:
		best, bd, bi = None, 1e18, 0
		for i in rem:
			s_ = strs[i]
			if s_['closed']:
				d = np.hypot(*(s_['p'] - cur).T)
				j = int(d.argmin()); dd = float(d[j])
				cand = (dd, j, False)
			else:
				d0 = float(np.hypot(*(s_['p'][0] - cur)))
				d1 = float(np.hypot(*(s_['p'][-1] - cur)))
				cand = (d0, 0, False) if d0 <= d1 else (d1, 0, True)
			if cand[0] < bd:
				bd, best, bi = cand[0], cand, i
		rem.remove(bi)
		s_ = strs[bi]
		dd, j, rev = best
		if s_['closed']:
			s_['p'] = np.roll(s_['p'], -j, axis=0)
			s_['corner'] = np.roll(s_['corner'], -j)
			cur = s_['p'][0]
		else:
			if rev:
				s_['p'], s_['corner'] = s_['p'][::-1].copy(), s_['corner'][::-1].copy()
			cur = s_['p'][-1]
		out.append(s_)
	return out


# ---------------------------------------------------------------------------------------------------------------
# 4. Bombillas y cable
# ---------------------------------------------------------------------------------------------------------------
def arc_positions(cum, corner, closed, L, spacing, snap, jitter, rng):
	"""Posiciones (longitud de arco) de las bombillas de una cadena. cum[i] = arco hasta el vértice i."""
	pos, fixed = [], []

	def span(a, b, include_end):
		m = max(1, int(round((b - a) / spacing)))
		t = a + (b - a) * np.arange(m) / m
		pos.extend(t.tolist()); fixed.extend([True] + [False] * (m - 1))
		if include_end:
			pos.append(b); fixed.append(True)

	if closed:
		anchors = cum[corner] if snap else np.array([], np.float64)
		if len(anchors) == 0:
			n = max(3, int(round(L / spacing)))
			pos = (np.arange(n) * L / n).tolist(); fixed = [True] + [False] * (n - 1)
		else:
			anchors = np.unique(anchors)
			for k in range(len(anchors)):
				a = anchors[k]
				b = anchors[k + 1] if k + 1 < len(anchors) else anchors[0] + L
				span(a, b, False)
	else:
		an = {0.0, float(L)}
		if snap:
			an.update(cum[corner].tolist())
		an = sorted(an)
		for k in range(len(an) - 1):
			span(an[k], an[k + 1], k == len(an) - 2)
	pos = np.asarray(pos, np.float64); fixed = np.asarray(fixed, bool)
	if jitter > 0 and len(pos) > 2:
		step = L / max(len(pos), 1)
		d = (rng.random(len(pos)) - 0.5) * jitter * step
		d[fixed] = 0
		pos = pos + d
	order = np.argsort(pos)
	pos = pos[order]
	if closed:
		pos = pos % L
		pos.sort()
	else:
		pos = np.clip(pos, 0, L)
	return pos


class Curve:
	def __init__(self, p, closed):
		self.closed = closed
		pp = np.vstack([p, p[:1]]) if closed else p
		d = np.hypot(*np.diff(pp, axis=0).T)
		self.cum = np.concatenate([[0.0], np.cumsum(d)])
		self.pp = pp.astype(np.float64)
		self.L = float(self.cum[-1])

	def at(self, s):
		s = np.asarray(s, np.float64)
		if self.closed:
			s = s % self.L
		else:
			s = np.clip(s, 0, self.L)
		i = np.clip(np.searchsorted(self.cum, s, side='right') - 1, 0, len(self.pp) - 2)
		seg = np.maximum(self.cum[i + 1] - self.cum[i], 1e-9)
		t = ((s - self.cum[i]) / seg)[:, None]
		pt = self.pp[i] * (1 - t) + self.pp[i + 1] * t
		tg = self.pp[i + 1] - self.pp[i]
		tg /= (np.hypot(tg[:, 0], tg[:, 1])[:, None] + 1e-9)
		return pt, tg


def sag_curve(a, b, g, amount, segs, var_r):
	"""Cable colgando entre a y b (n, 2): devuelve (n, segs + 1, 2) de t = 0..1. amount = fracción de la cuerda."""
	t = np.linspace(0, 1, segs + 1)[None, :, None]
	chord = a[:, None, :] * (1 - t) + b[:, None, :] * t
	L = np.hypot(*(b - a).T)[:, None, None]
	k = amount * (1.0 + var_r[:, None, None])
	return chord + g[None, None, :] * (k * L * 4 * t * (1 - t)), chord


def build(strs, spacing, P, rng, mask, s, W, H, link_mode):
	"""Coloca bombillas en cada cadena y calcula sus cables. Devuelve (bulbs list, cables list, nb)."""
	g = np.array([math.sin(math.radians(P['gravity'])), math.cos(math.radians(P['gravity']))], np.float64)
	segs = max(2, int(P['segments']))
	bulbs, cables = [], []
	last_exit = None
	k_global = 0
	for si, st in enumerate(strs):
		c = Curve(st['p'], st['closed'])
		if c.L < 1e-6:
			continue
		cum_v = c.cum[:len(st['p'])]
		pos = arc_positions(cum_v, st['corner'], st['closed'], c.L, spacing, P['snapcorners'], P['jitter'], rng)
		n = len(pos)
		if n < 1:
			continue
		pts, tg = c.at(pos)
		nrm = np.stack([-tg[:, 1], tg[:, 0]], 1)
		if mask is not None:
			probe = pts + nrm * 3.0
			xi = np.clip(probe[:, 0].round().astype(int), 0, mask.shape[1] - 1)
			yi = np.clip(probe[:, 1].round().astype(int), 0, mask.shape[0] - 1)
			inside = mask[yi, xi] > 0
			nrm[inside] *= -1
		# enlace desde la salida anterior
		if link_mode and last_exit is not None:
			a = last_exit[None, :]
			b = pts[:1]
			cv_, _ = sag_curve(a, b, g, P['linksag'], segs * 2, np.zeros(1))
			cables.append((cv_[0].astype(np.float32), 1))
		# tramos entre bombillas consecutivas
		nxt = pos[1:] if not st['closed'] else np.concatenate([pos[1:], [pos[0] + c.L]])
		cur = pos[:-1] if not st['closed'] else pos
		if len(cur):
			t = np.linspace(0, 1, segs + 1)
			arcs = cur[:, None] + (nxt - cur)[:, None] * t[None, :]
			path_pts, _ = c.at(arcs.reshape(-1))
			path_pts = path_pts.reshape(len(cur), segs + 1, 2)
			a = path_pts[:, 0]
			b = path_pts[:, -1]
			var = (rng.random(len(cur)) - 0.5) * 2 * P['sagvar']
			sagged, chord = sag_curve(a, b, g, P['sag'], segs, var)
			base = chord + P['follow'] * (path_pts - chord)
			curve = base + (sagged - chord)
			line = np.concatenate([curve[:, :-1].reshape(-1, 2), curve[-1:, -1]], 0)
			if len(line) >= 2:
				cables.append((line.astype(np.float32), 0))
		h = rng.random(n)
		for q in range(n):
			bulbs.append((pts[q, 0], pts[q, 1], nrm[q, 0], nrm[q, 1], 0.0, si, q, h[q]))
		last_exit = pts[0] if st['closed'] else pts[-1]
		k_global += n
	return bulbs, cables, k_global


def trace(arr, P=None):
	t0 = time.perf_counter()
	P = dict(DEFAULTS, **(P or {}))
	H0, W0 = arr.shape[:2]
	paths, mask, (Wt, Ht), s = trace_paths(arr, P)
	strs = clean(paths, s, P, P['direction'] == 'cw')
	info = dict(strands=len(strs), bulbs=0, links=0, capped=False, ms=0.0, size=(Wt, Ht))
	if not strs:
		info['ms'] = (time.perf_counter() - t0) * 1000
		return dict(bulbs=np.zeros((0, 8), np.float32), cables=[], paths=[], info=info)
	fx, fy = START.get(P['start'], (0, 0))
	sx, sy = (fx * Wt, fy * Ht)
	if P['start'] == 'random':
		r = np.random.default_rng(int(P['seed']))
		sx, sy = r.random() * Wt, r.random() * Ht
	strs = order_strands(strs, (sx, sy), P['join'])
	spacing = max(2.0, P['spacing'] * s)
	rng = np.random.default_rng(int(P['seed']))
	link_mode = P['join'] in ('chained', 'loop')
	for _ in range(4):
		rng = np.random.default_rng(int(P['seed']))
		bl, cb, n = build(strs, spacing, P, rng, mask, s, Wt, Ht, link_mode)
		if n <= P['maxbulbs']:
			break
		spacing *= n / P['maxbulbs'] * 1.02
		info['capped'] = True
	if P['join'] == 'loop' and len(bl) > 1:
		g = np.array([math.sin(math.radians(P['gravity'])), math.cos(math.radians(P['gravity']))])
		a = np.array([[bl[-1][0], bl[-1][1]]], np.float64)
		b = np.array([[bl[0][0], bl[0][1]]], np.float64)
		cv_, _ = sag_curve(a, b, g, P['linksag'], max(2, int(P['segments'])) * 2, np.zeros(1))
		cb.append((cv_[0].astype(np.float32), 1))
	B = np.asarray(bl, np.float64).reshape(-1, 8)
	n = len(B)
	B[:, 4] = np.arange(n) / max(n - 1, 1)
	sc = np.array([1.0 / Wt, 1.0 / Ht])
	out = B.astype(np.float32)
	out[:, 0:2] = (B[:, 0:2] * sc).astype(np.float32)
	nn = B[:, 2:4]
	nn = nn / (np.hypot(nn[:, 0], nn[:, 1])[:, None] + 1e-9)
	out[:, 2:4] = nn.astype(np.float32)
	cables = [((c * sc).astype(np.float32), k) for c, k in cb]
	pths = [((st['p'] * sc).astype(np.float32), st['closed']) for st in strs]
	info.update(bulbs=n, links=sum(1 for _, k in cables if k == 1), spacing_px=float(spacing / s))
	info['ms'] = (time.perf_counter() - t0) * 1000
	return dict(bulbs=out, cables=cables, paths=pths, info=info)


# ---------------------------------------------------------------------------------------------------------------
# 5. Vista previa 2D (depuración de la fase 1)
# ---------------------------------------------------------------------------------------------------------------
def preview(res, W, H, show_trace=True, show_cable=True, show_bulbs=True, bulb_px=6.0, SS=2):
	"""Devuelve float32 (H, W, 4) RGBA con la fila 0 ARRIBA (premultiplicado)."""
	w, h = W * SS, H * SS
	img = np.zeros((h, w, 4), np.uint8)          # BGRA

	def px(a):
		return np.round(np.asarray(a, np.float64) * np.array([w, h]) * 16).astype(np.int32)

	sh = 4
	if show_trace:
		for p, closed in res['paths']:
			cv2.polylines(img, [px(p).reshape(-1, 1, 2)], closed, (90, 90, 90, 255), SS, cv2.LINE_AA, sh)
	if show_cable:
		for c, kind in res['cables']:
			col = (60, 180, 255, 255) if kind == 1 else (50, 160, 60, 255)
			cv2.polylines(img, [px(c).reshape(-1, 1, 2)], False, col, SS * 2, cv2.LINE_AA, sh)
	if show_bulbs:
		B = res['bulbs']
		for i in range(len(B)):
			x, y = B[i, 0] * w, B[i, 1] * h
			hue = int((B[i, 7] * 179)) % 180
			bgr = cv2.cvtColor(np.uint8([[[hue, 200, 255]]]), cv2.COLOR_HSV2BGR)[0, 0]
			cv2.circle(img, (int(round(x * 16)), int(round(y * 16))), int(bulb_px * SS * 16 / 2), (int(bgr[0]), int(bgr[1]), int(bgr[2]), 255), -1, cv2.LINE_AA, 4)
	if SS > 1:
		img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
	f = img.astype(np.float32) / 255.0
	rgb = f[..., 2::-1] if False else f[..., [2, 1, 0]]
	return np.concatenate([rgb * f[..., 3:4], f[..., 3:4]], axis=2)


# ---------------------------------------------------------------------------------------------------------------
# 6. Texturas de datos para el render (fase 2)
# ---------------------------------------------------------------------------------------------------------------
BULB_ROWS = 6          # 6 × 1024 = 6144 bombillas
CABLE_ROWS = 128       # 128 × 1024 = 131 072 puntos de cable


def pack(res):
	"""res de trace() → dict(bulbs (12, 1024, 4), cable (128, 1024, 4), nbulbs, ncable, truncated).
	bulbs: filas 0-5 = x, y, nx, ny; filas 6-11 = u, tira, nº en la tira, azar. cable: x, y, longitud recorrida, empieza (1 = 1.er punto)."""
	bulbs = np.zeros((BULB_ROWS * 3, 1024, 4), np.float32)
	cable = np.zeros((CABLE_ROWS, 1024, 4), np.float32)
	if res is None:
		return dict(bulbs=bulbs, cable=cable, nbulbs=0, ncable=0, truncated=False, box=(0.0, 0.0, 1.0, 1.0))
	B = res['bulbs']
	n = min(len(B), BULB_ROWS * 1024)
	if n:
		idx = np.arange(n)
		r, c = idx // 1024, idx % 1024
		bulbs[r, c] = B[:n, 0:4]
		bulbs[BULB_ROWS + r, c] = B[:n, 4:8]
		# tercer bloque: posición 0..1 dentro de su tramo y un azar por tramo
		us = np.zeros((n, 4), np.float32)
		for s in np.unique(B[:n, 5]):
			m = B[:n, 5] == s
			u = B[:n, 4][m]
			us[m, 0] = (u - u.min()) / max(float(u.max() - u.min()), 1e-6) * 0.999
			us[m, 1] = (s * 0.61803398875 + 0.13) % 1.0
		bulbs[BULB_ROWS * 2 + r, c] = us
	pts = []
	for line, kind in res['cables']:
		m = len(line)
		blk = np.zeros((m, 4), np.float32)
		blk[:, 0:2] = line
		blk[1:, 2] = np.cumsum(np.hypot(*np.diff(blk[:, 0:2], axis=0).T))      # longitud recorrida (trenzado del cable)
		blk[0, 3] = 1.0
		pts.append(blk)
	m_all = 0
	trunc = len(B) > n
	if pts:
		P = np.concatenate(pts, 0)
		m_all = min(len(P), CABLE_ROWS * 1024)
		trunc = trunc or len(P) > m_all
		idx = np.arange(m_all)
		cable[idx // 1024, idx % 1024] = P[:m_all]
	return dict(bulbs=bulbs, cable=cable, nbulbs=n, ncable=m_all, truncated=trunc,
				box=(*B[:n, 0:2].min(0).tolist(), *B[:n, 0:2].max(0).tolist()) if n else (0.0, 0.0, 1.0, 1.0))
'''
CTL = r'''# ctl de garlandGEN: lee los pares, lanza el trazado (engine) y guarda el resultado. Solo se ejecuta al cambiar algo
# (Retrace, un par de las páginas Trace / Circuit / Lights / Cable, o la imagen de in1 si Auto está On): nada por frame.
import time
import zlib
import numpy as np

STATE = {'res': None, 'tex': None, 'tried': False, 'seen': None, 'seen_t': 0.0, 'pending': False, 'dirty_t': 0.0, 'n': 0}

TRACE_PARS = ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Edgelow', 'Edgehigh', 'Minlen', 'Simplify', 'Smooth',
			  'Cornerangle', 'Levels', 'Rings', 'Ringstep', 'Traceres', 'Join', 'Start', 'Direction', 'Seed', 'Spacing', 'Jitter', 'Snapcorners',
			  'Maxbulbs', 'Sag', 'Sagvar', 'Gravity', 'Follow', 'Linksag', 'Segments')


def eng(comp):
	return comp.op('engine').module


def params(comp):
	P = {}
	for n in TRACE_PARS:
		p = comp.par[n]
		if p is None:                      # par de una fase posterior (build1 sin build4): usa el del motor
			continue
		v = p.eval()
		P[n.lower().replace('traceres', 'res')] = (bool(v) if p.style == 'Toggle' else v)
	P['res'] = int(P['res'])
	P['smooth'] = int(P['smooth'])
	P['segments'] = int(P['segments'])
	P['maxbulbs'] = int(P['maxbulbs'])
	P['seed'] = int(P['seed'])
	return P


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def source_array(comp, delayed=False):
	if not has_input(comp):
		return None
	a = comp.op('in1').numpyArray(delayed=delayed)
	if a is None or a.ndim != 3 or a.shape[0] < 8:
		return None
	return np.ascontiguousarray(np.flipud(a).astype(np.float32))      # TD: fila 0 abajo → el motor quiere la fila 0 arriba


def set_status(comp, text):
	p = comp.par.Status
	p.readOnly = False
	p.val = text
	p.readOnly = True


def retrace(comp):
	"""Traza ahora (aunque Freeze esté On: Retrace es explícito)."""
	STATE['tried'] = True
	STATE['pending'] = False
	arr = source_array(comp)
	if arr is None:
		STATE['res'] = None
		set_status(comp, 'No input')
	else:
		try:
			res = eng(comp).trace(arr, params(comp))
		except Exception as e:
			STATE['res'] = None
			set_status(comp, 'Error: {}'.format(e))
			print('garlandGEN:', repr(e))
			raise
		STATE['res'] = res
		i = res['info']
		set_status(comp, '{} strands · {} bulbs · {} links · {:.0f} ms{}'.format(
			i['strands'], i['bulbs'], i['links'], i['ms'], ' · CAPPED' if i['capped'] else ''))
		sample = comp.op('in1').numpyArray(delayed=False)
		STATE['seen'] = sig(sample)
	publish(comp)


def publish(comp):
	"""Resultado → texturas de datos del render y nº de instancias (solo al cambiar el trazado)."""
	c = comp.op('n_data')
	if c is None:                    # fase 1 (build1) sin render: solo la vista previa
		comp.op('preview').cook(force=True)
		return
	tex = eng(comp).pack(STATE['res'])
	STATE['tex'] = tex
	c.par.const0value = tex['nbulbs']
	c.par.const1value = tex['ncable']
	if c.seq.const.numBlocks >= 6:           # caja de las bombillas (orígenes por posición)
		for k, v in enumerate(tex['box']):
			c.par['const%dvalue' % (k + 2)] = v
	comp.op('bulb_data').cook(force=True)
	comp.op('cable_data').cook(force=True)
	comp.op('preview').cook(force=True)
	if tex['truncated']:
		set_status(comp, comp.par.Status.eval() + ' · TRUNCATED')


def sig(a):
	if a is None:
		return None
	h, w = a.shape[:2]
	return zlib.crc32(np.ascontiguousarray(a[::max(h // 48, 1), ::max(w // 48, 1)]).tobytes())


def get(comp):
	"""Resultado actual; el primer cook sin resultado traza una vez (carga en frío)."""
	if STATE['res'] is None and not STATE['tried'] and has_input(comp):
		retrace(comp)
	return STATE['res']


def mark_dirty(comp):
	"""Un par cambió: traza cuando deje de moverse (≈ 0,2 s)."""
	if comp.par.Freeze.eval():
		return
	STATE['dirty_t'] = time.time()
	run("op({!r}).module.flush({!r})".format(comp.op('ctl').path, comp.path), delayMilliSeconds=220)


def flush(path):
	comp = op(path)
	if comp is None or time.time() - STATE['dirty_t'] < 0.2:
		return
	if STATE['dirty_t'] > 0:
		STATE['dirty_t'] = 0.0
		retrace(comp)


def watch(comp):
	"""Cada ~15 frames mira si la imagen de in1 cambió; si lleva 0,5 s quieta, traza otra vez."""
	STATE['n'] += 1
	if STATE['n'] % 15 or comp.par.Freeze.eval() or not comp.par.Auto.eval():
		return
	a = comp.op('in1').numpyArray(delayed=True) if has_input(comp) else None
	s = sig(a)
	now = time.time()
	if s != STATE['seen']:
		if s != STATE.get('last_s'):
			STATE['last_s'] = s
			STATE['seen_t'] = now
		elif now - STATE['seen_t'] > 0.5:
			retrace(comp)
	else:
		STATE['last_s'] = s
'''
ANIM = r'''# anim de garlandGEN (fase 3): reloj y golpes de las luces. Sin Python por frame: el nivel de cada bombilla se calcula en el
# vertex shader a partir de los ciclos (null_clk), los segundos (null_sec) y el último golpe (hit_data).
MODES = ['steady', 'twinkle', 'blink', 'alternate', 'chase', 'wave', 'sparkle', 'drawon', 'breathe', 'comet']
HITS = ['off', 'flash', 'step', 'pop', 'burst']


def mode(comp):
	return MODES.index(comp.par.Anim.eval())


def running(comp):
	return comp.par.Anim.eval() != 'steady'


def need_sec(comp):
	return comp.par.Anim.eval() != 'steady' or comp.par.Hitaction.eval() != 'off'


def sign(comp):
	return -1.0 if comp.par.Reverse.eval() else 1.0


def fire(comp):
	"""Un golpe (el pulso Hit, y desde la fase 5 el golpe del audio): cuenta y hora para el shader."""
	h = comp.op('hit_data')
	h.par.const0value = h.par.const0value.eval() + 1
	h.par.const1value = float(comp.op('null_sec')['s'].eval())
	comp.op('null_sec').cook(force=True)


# ---- Hit Trigger: Manual (solo el pulso), Beat (cada Hit Every beats del reloj común), Audio Hit o Both ----
STATE = {}


def audio_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def beat_on(comp):
	"""¿Hay que vigilar el reloj? Beat / Both, o Audio Hit sin audio que leer (vuelve a beats, como en el resto de la librería)."""
	t = comp.par.Hittrigger.eval()
	return t in ('beat', 'both') or (t == 'audio' and not audio_live(comp))


def audio_hit(comp):
	"""Desde util.on_hit_extra (golpe de audiomod)."""
	if comp.par.Hittrigger.eval() in ('audio', 'both'):
		fire(comp)


def tick(comp):
	"""Frame Start (solo activo con beat_on): un golpe cada vez que cambia el nº de intervalo del reloj común."""
	k = int(comp.op('libclock').module.beats() // float(comp.par.Hitevery.eval()))
	s = STATE.setdefault(comp.path, {})
	prev = s.get('k')
	s['k'] = k
	if prev is not None and k != prev:
		fire(comp)
'''
DATA_CB = r'''# data_cb de garlandGEN: texturas de datos del render (las escribe ctl.publish solo al cambiar el trazado).
#   bulb_data  1024 × 18 (32f): filas 0-5 = x, y, nx, ny; 6-11 = u, tira, nº en la tira, azar; 12-17 = u en el tramo, azar del tramo
#   cable_data 1024 × 128 (32f): x, y, tipo, empieza
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	t = scriptOp.parent().op('ctl').module.STATE.get('tex')
	if scriptOp.name == 'bulb_data':
		a = t['bulbs'] if t else np.zeros((18, 1024, 4), np.float32)
	else:
		a = t['cable'] if t else np.zeros((128, 1024, 4), np.float32)
	scriptOp.copyNumpyArray(np.ascontiguousarray(a))
	return
'''
BULB_V = r'''// bulb_mat (vertex): una instancia = una bombilla. Lee su posición, normal, posición en el circuito y azar de dos
// texturas; elige color, forma y orientación; el quad (cuadrado de lado 2H px, centrado en el punto del cable) deja
// sitio a la bombilla y a su glow. Todo lo que cambia con el tiempo (fase 3) se calcula aquí, por bombilla.
uniform sampler2D sA;       // x, y, nx, ny (0..1, y hacia abajo)
uniform sampler2D sB;       // u (0..1 en el circuito), tira, nº en la tira, azar
uniform vec4 uRes;          // xy = resolución de salida, z = nº de bombillas
uniform vec4 uL1;           // x = Size (px), y = Size Variation, z = Glow Size (en tamaños de bombilla), w = Orient
uniform vec4 uL2;           // x = gravedad (rad, 0 = hacia abajo), y = forma (8 = mezcla), z = paleta, w = patrón
uniform vec4 uL3;           // x = nº de colores (Custom), y = Brightness, z = Seed, w = Saturation
uniform vec4 uAn1;          // x = modo (0 Steady … 8 Breathe), y = ciclos (reloj), z = Spread, w = On Time
uniform vec4 uAn2;          // x = Softness, y = Min Level, z = Flicker, w = segundos
uniform vec4 uAn3;          // x = acción del golpe (0 off, 1 flash, 2 step, 3 pop, 4 burst), y = nº de golpe, z = t0, w = Decay (s)
uniform vec4 uAn4;          // x = Pop Amount, y = Group (chase)
uniform vec4 uC0; uniform vec4 uC1; uniform vec4 uC2; uniform vec4 uC3; uniform vec4 uC4; uniform vec4 uC5;
uniform vec4 uReal;       // x = inclinación al azar (rad), y = acabado (0 clear, 1 frosted, 2 led)
uniform vec4 uOr;         // x = origen, y = sentido (0 adelante, 1 atrás, 2 ambos), z = nº de puntos, w = posición 0..1
uniform vec4 uOr2;        // x = origen nuevo en cada ciclo, y = final de Draw On (0 reset, 1 erase, 2 rewind), z = tamaño de grupo,
                          // w = agrupar por (0 cable, 1 zona, 2 tramo)
uniform vec4 uBox;        // caja que ocupan las bombillas (0..1): x0, y0, x1, y1
uniform vec4 uSp;         // x = separación entre bombillas (px)
out vec2 vD;                // px desde el punto del cable (y hacia abajo)
flat out vec2 vAxis;        // hacia dónde apunta la bombilla (desde el cable)
flat out vec4 vInfo;        // x = tamaño px, y = forma, z = nivel × brillo, w = nivel 0..1
flat out vec3 vCol;
uint hashu(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
float rk(uint h, uint k) { return float(hashu(h + k * 0x9e3779b9u) & 0xFFFFFFu) / 16777216.0; }
vec3 hsv(float h, float s, float v) {
	vec3 k = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
	return v * mix(vec3(1.0), k, s);
}
int nCols(int mode) {
	if (mode == 4) return 5;
	if (mode == 5) return 5;
	if (mode == 6) return max(int(uL3.x + 0.5), 1);
	return 1;
}
vec3 pal(int mode, int i) {
	if (mode == 0) return vec3(1.0, 0.72, 0.38);
	if (mode == 1) return vec3(0.78, 0.88, 1.0);
	if (mode == 2) return vec3(1.0);
	if (mode == 3) return vec3(0.80, 0.84, 0.92);
	if (mode == 4) {
		if (i == 0) return vec3(1.0, 0.10, 0.08);
		if (i == 1) return vec3(0.10, 0.90, 0.20);
		if (i == 2) return vec3(0.15, 0.30, 1.0);
		if (i == 3) return vec3(1.0, 0.80, 0.10);
		return vec3(1.0, 0.42, 0.05);
	}
	if (mode == 5) {
		if (i == 0) return vec3(1.0, 0.70, 0.80);
		if (i == 1) return vec3(0.70, 0.95, 0.80);
		if (i == 2) return vec3(0.70, 0.80, 1.0);
		if (i == 3) return vec3(1.0, 0.95, 0.70);
		return vec3(0.85, 0.75, 1.0);
	}
	if (i == 0) return uC0.rgb;
	if (i == 1) return uC1.rgb;
	if (i == 2) return uC2.rgb;
	if (i == 3) return uC3.rgb;
	if (i == 4) return uC4.rgb;
	return uC5.rgb;
}
float pulse(float x, float duty, float s) {
	s = max(s, 1e-3);
	duty = min(duty, 1.0 - s);
	return smoothstep(0.0, s, x) - smoothstep(duty, duty + s, x);
}
vec2 bulbPos(int j) { return texelFetch(sA, ivec2(j & 1023, j >> 10), 0).xy * uRes.xy; }
// orden de llegada 0..1 de una bombilla según el origen elegido (Draw On, Wave, Breathe, Comet y el golpe Burst)
float field(int i, float u, float us, float srnd, vec2 pos, int cid, uint cyc) {
	int o = int(uOr.x + 0.5), way = int(uOr.y + 0.5);
	float n = max(uOr.z, 1.0);
	bool shuf = cyc > 0u;
	vec2 b0 = uBox.xy * uRes.xy, b1 = uBox.zw * uRes.xy;
	vec2 sz = max(b1 - b0, vec2(1.0));
	vec2 q = clamp((pos - b0) / sz, 0.0, 1.0);
	float f;
	if (o <= 1) {                                            // a lo largo del cable / de cada tramo
		float s = o == 0 ? u : us;
		float off = uOr.w;
		if (shuf) off += rk(hashu(cyc + (o == 1 ? uint(srnd * 65535.0) * 7u : 0u)), 1u);
		if (off != 0.0 || n > 1.0) s = fract((s - off) * n);
		f = way == 1 ? 1.0 - s : (way == 2 ? 1.0 - abs(2.0 * s - 1.0) : s);
		return f;
	}
	if (o == 2) f = q.x;
	else if (o == 3) f = 1.0 - q.x;
	else if (o == 4) f = q.y;
	else if (o == 5) f = 1.0 - q.y;
	else if (o == 6 || o == 7) {                             // desde el centro / hacia el centro
		vec2 c = (b0 + b1) * 0.5;
		if (shuf) c = bulbPos(int(hashu(cyc * 31u + 5u) % uint(max(uRes.z, 1.0))));
		vec2 far = max(c - b0, b1 - c);
		f = length(pos - c) / max(length(far), 1.0);
		if (o == 7) f = 1.0 - f;
	}
	else if (o == 8) {                                       // manchas: crecen desde bombillas al azar
		float d = 1e9;
		for (int k = 0; k < int(n); k++) {
			int j = int(hashu(cyc * 131u + uint(k) * 7919u + uint(uL3.z) + 3u) % uint(max(uRes.z, 1.0)));
			d = min(d, length(pos - bulbPos(j)));
		}
		f = d / (length(sz) * 0.6 / sqrt(n));
	}
	else f = rk(hashu(uint(cid) * 2246822519u + cyc * 3266489917u + 17u), 2u);      // una a una, al azar
	f = clamp(f, 0.0, 1.0) * 0.999;
	return way == 1 ? 0.999 - f : f;
}
float front(float p, float f, float w) { p = p * (1.0 + w); return 1.0 - smoothstep(p - w, p, f); }
// nivel 0..1 de la bombilla i (u = posición en el circuito, h = azar propio)
float level(int i, float u, float h, float us, float srnd, vec2 pos, int cid) {
	int mode = int(uAn1.x + 0.5);
	float t = uAn1.y;
	float spread = uAn1.z, duty = uAn1.w;
	float soft = uAn2.x * 0.5;
	float G = max(uAn4.y, 1.0);
	int ha = int(uAn3.x + 0.5);
	float cnt = uAn3.y;
	if (ha == 2) t += cnt * (mode == 4 ? 1.0 / G : 0.125);
	// las bombillas de un mismo grupo comparten azar
	if (uOr2.z > 1.5 || uOr2.w > 1.5) h = rk(hashu(uint(cid) * 374761393u + 29u), 5u);
	uint cyc = (mode == 7 && uOr2.x > 0.5) ? uint(int(floor(t)) + 100000) : 0u;
	float f = field(i, u, us, srnd, pos, cid, cyc);
	float raw = 1.0;
	if (mode == 1) raw = pulse(fract(t + h), duty, soft);
	else if (mode == 2) raw = pulse(fract(t), duty, soft);
	else if (mode == 3) raw = pulse(fract(t + 0.5 * float(cid & 1)), duty, soft);
	else if (mode == 4) raw = pulse(fract(float(cid) / G - t), duty, soft);
	else if (mode == 5) raw = pulse(fract(f * spread - t), duty, soft);
	else if (mode == 6) {
		float c = floor(t + h), x = fract(t + h);
		uint hh = hashu(uint(cid) * 1000003u + uint(max(c, 0.0)) * 7919u + 11u);
		raw = rk(hh, 0u) < duty ? smoothstep(0.0, 0.03, x) * exp(-x * 6.0 / (0.15 + soft * 2.0)) : 0.0;
	}
	else if (mode == 7) {                                    // Draw On
		float w = soft * 0.6 + 0.002;
		int end = int(uOr2.y + 0.5);
		float x = fract(t), d = max(duty, 0.02);
		if (end == 0) raw = front(min(x / d, 1.0), f, w);
		else {
			d = min(d, 0.5);                                 // encender y apagar caben en un ciclo
			float on = min(x / d, 1.0), off = clamp((x - (1.0 - d)) / d, 0.0, 1.0);
			raw = end == 1 ? front(on, f, w) * (1.0 - front(off, f, w)) : front(on * (1.0 - off), f, w);
		}
	}
	else if (mode == 8) raw = 0.5 + 0.5 * cos(6.2831853 * (t + f * spread));
	else if (mode == 9) {                                    // Comet: cabeza brillante y cola de largo On Time
		float d = fract(t - f);
		raw = pow(max(1.0 - d / max(duty, 0.02), 0.0), 2.0);
	}
	float L = mix(uAn2.y, 1.0, raw);
	if (uAn2.z > 0.0)
		L *= 1.0 - uAn2.z * 0.5 * (1.0 + sin(uAn2.w * 23.0 + h * 44.0)) * (0.6 + 0.4 * sin(uAn2.w * 7.3 + h * 91.0));
	if (ha > 0 && cnt > 0.5) {
		float since = uAn2.w - uAn3.z;
		if (since >= 0.0) {
			float env = exp(-since / max(uAn3.w, 0.02));
			if (ha == 1) L = mix(L, 1.0, env);
			else if (ha == 3) { if (rk(hashu(uint(cid) * 2654435761u + uint(cnt) * 40503u), 0u) < uAn4.x) L = max(L, env); }
			else if (ha == 4) {
				float head = since * 1.5;
				L = max(L, exp(-abs(f - head) * 18.0) * (1.0 - clamp(since * 0.7, 0.0, 1.0)));
			}
		}
	}
	return clamp(L, 0.0, 1.0);
}
void main() {
	int i = TDInstanceID();
	vD = vec2(0.0); vAxis = vec2(0.0, 1.0); vInfo = vec4(1.0, 0.0, 0.0, 1.0); vCol = vec3(0.0);
	if (float(i) >= uRes.z) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	ivec2 ci = ivec2(i & 1023, i >> 10);
	vec4 A = texelFetch(sA, ci, 0);
	vec4 B = texelFetch(sB, ivec2(ci.x, ci.y + 6), 0);
	uint hb = hashu(uint(B.w * 16777216.0) + uint(uL3.z) * 977u + 13u);
	float S = uL1.x * (1.0 + uL1.y * (rk(hb, 1u) * 2.0 - 1.0));
	// orientación
	int orient = int(uL1.w + 0.5);
	vec2 g = vec2(sin(uL2.x), cos(uL2.x));
	vec2 nn = A.zw;
	vec2 axis = g;
	if (orient == 1) axis = nn;
	else if (orient == 2) axis = vec2(-nn.y, nn.x);
	else if (orient == 3) { float an = rk(hb, 2u) * 6.2831853; axis = vec2(sin(an), cos(an)); }
	float tl = (rk(hb, 6u) * 2.0 - 1.0) * uReal.x;      // cada bombilla queda un poco torcida
	axis = mat2(cos(tl), sin(tl), -sin(tl), cos(tl)) * axis;
	// color: patrón → índice o posición en la paleta
	int mode = int(uL2.z + 0.5), pat = int(uL2.w + 0.5);
	int n = nCols(mode);
	vec3 col;
	if (pat == 3 && n > 1) {
		float f = B.x * float(n);
		int i0 = int(floor(f)) % n, i1 = (i0 + 1) % n;
		col = mix(pal(mode, i0), pal(mode, i1), fract(f));
	} else {
		int idx = pat == 1 ? int(B.z + 0.5) % n : (pat == 2 ? int(B.y + 0.5) % n : int(rk(hb, 3u) * float(n)) % n);
		col = pal(mode, idx);
	}
	float l = dot(col, vec3(0.299, 0.587, 0.114));
	col = mix(vec3(l), col, uL3.w);
	// forma
	float sh = uL2.y;
	if (sh > 7.5) {
		int m = int(rk(hb, 4u) * 5.0);
		sh = m == 0 ? 0.0 : (m == 1 ? 2.0 : (m == 2 ? 3.0 : (m == 3 ? 4.0 : 5.0)));
	}
	float H = S * 2.0 + 2.0;
	vec3 P = TDPos();
	vec2 d = vec2(P.x, P.y) * 2.0 * H;
	vec2 pos = A.xy * uRes.xy + d;
	vD = d; vAxis = axis;
	vec4 C = texelFetch(sB, ivec2(ci.x, ci.y + 12), 0);   // u dentro del tramo, azar del tramo
	vec2 home = A.xy * uRes.xy;
	int K = max(int(uOr2.z + 0.5), 1), by = int(uOr2.w + 0.5);
	int cid = i / K;
	if (by == 1) {                                        // zona: las que están cerca, aunque el cable pase dos veces
		ivec2 cell = ivec2(floor(home / max(uSp.x * sqrt(float(K)), 1.0)));
		cid = K > 1 ? int(hashu(uint(cell.x) * 92821u + uint(cell.y) * 68917u) >> 1) : i;
	} else if (by == 2) cid = int(B.y + 0.5);             // tramo entero
	float lv = level(i, B.x, rk(hb, 5u), C.x, C.y, home, cid);
	vInfo = vec4(S, sh, lv * uL3.y * (0.88 + 0.24 * rk(hb, 7u)), lv);   // ninguna luce exactamente igual
	vCol = col;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''

ORIGINS = [('cable', 'Along Cable'), ('strand', 'Each Strand'), ('left', 'From Left'), ('right', 'From Right'),
		   ('top', 'From Top'), ('bottom', 'From Bottom'), ('centerout', 'Center Out'), ('edgesin', 'Edges In'),
		   ('spots', 'Random Spots'), ('random', 'One by One (random)')]
WAYS = [('forward', 'Forward'), ('backward', 'Backward'), ('both', 'Both Ways')]
ENDS = [('reset', 'Hold, then Off'), ('erase', 'Erase (same way)'), ('rewind', 'Rewind')]
BYS = [('cable', 'Along Cable'), ('area', 'Area'), ('strand', 'Whole Strand')]
P = 'parent().par.'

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

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default

def num(pg, kind, name, label, default, lo, hi, clamp=(True, True)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default

pg = page('Animate')
a = comp.par.Anim
cur = a.eval()
if 'comet' not in a.menuNames:
	a.menuNames = list(a.menuNames) + ['comet']
	a.menuLabels = list(a.menuLabels) + ['Comet']
	a.val = cur
menu(pg, 'Origin', 'Origin', ORIGINS, 'cable')
menu(pg, 'Way', 'Direction', WAYS, 'forward')
num(pg, 'i', 'Points', 'Start Points', 1, 1, 16)
num(pg, 'f', 'Originpos', 'Start Position', 0.0, 0.0, 1.0, (False, False))
p, new = _get('Shuffle', lambda: pg.appendToggle('Shuffle', label='New Start Each Cycle'))
p.default = False
menu(pg, 'Drawend', 'Draw On End', ENDS, 'reset')
num(pg, 'i', 'Cluster', 'Group Size (bulbs)', 1, 1, 60, (True, False))
menu(pg, 'Clusterby', 'Group By', BYS, 'cable')
comp.par.Group.label = 'Chase Length (groups)'

USES = "(me.par.Anim in ('wave', 'drawon', 'breathe', 'comet') or me.par.Hitaction == 'burst')"
comp.par.Origin.enableExpr = USES
comp.par.Way.enableExpr = USES
comp.par.Points.enableExpr = USES + " and me.par.Origin in ('cable', 'strand', 'spots')"
comp.par.Originpos.enableExpr = USES + " and me.par.Origin in ('cable', 'strand')"
comp.par.Shuffle.enableExpr = "me.par.Anim == 'drawon' and me.par.Origin in ('cable', 'strand', 'centerout', 'edgesin', 'spots', 'random')"
comp.par.Drawend.enableExpr = "me.par.Anim == 'drawon'"
GRP = "(me.par.Anim in ('twinkle', 'alternate', 'chase', 'sparkle') or me.par.Hitaction == 'pop' or me.par.Origin == 'random')"
comp.par.Cluster.enableExpr = GRP + " and me.par.Clusterby != 'strand'"
comp.par.Clusterby.enableExpr = GRP
pg.sort('Anim', 'Sync', 'Speed', 'Every', 'Reverse', 'Origin', 'Way', 'Points', 'Originpos', 'Shuffle', 'Drawend',
		'Cluster', 'Clusterby', 'Spread', 'Ontime', 'Softness', 'Minlevel', 'Flicker', 'Group', 'Resync')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

comp.op('engine').text = ENGINE
comp.op('anim').text = ANIM
comp.op('data_cb').text = DATA_CB
comp.op('bulb_vertex').text = BULB_V
comp.op('bulb_data').par.resolutionh = 18
nd = comp.op('n_data')
nd.seq.const.numBlocks = 6
for k, (name, v) in enumerate((('bx0', 0), ('by0', 0), ('bx1', 1), ('by1', 1))):
	nd.par['const%dname' % (k + 2)] = name
	nd.par['const%dvalue' % (k + 2)] = v
comp.op('ctl').text = CTL

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

m = comp.op('bulb_mat')
def add_vec(name, exprs):
	names = [m.par['vec%dname' % i].eval() for i in range(m.seq.vec.numBlocks)]
	if name in names:
		i = names.index(name)
	else:
		i = len(names)
		m.seq.vec.numBlocks = i + 1
		m.par['vec%dname' % i] = name
	for cn, e in zip('xyzw', exprs):
		p = m.par['vec%dvalue%s' % (i, cn)]
		p.expr = e
		p.mode = ParMode.EXPRESSION

add_vec('uOr', (idx('Origin', ORIGINS), idx('Way', WAYS), P + 'Points', P + 'Originpos'))
add_vec('uOr2', ('int(' + P + 'Shuffle)', idx('Drawend', ENDS), P + 'Cluster', idx('Clusterby', BYS)))
add_vec('uBox', ["op('n_data')['%s']" % n for n in ('bx0', 'by0', 'bx1', 'by1')])
add_vec('uSp', (P + 'Spacing',))

comp.op('audiomod').module.route(comp)
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
mod.retrace(comp)
print('build8: hecho')

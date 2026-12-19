# garlandGEN — build2: render en GPU (fase 2). Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) tras build1. Idempotente.
#
#   ctl.publish() → bulb_data (1024 × 12) y cable_data (1024 × 128), Script TOP 32f, solo al cambiar el trazado
#   cable_geo (Rectangle instanciado: una instancia = un tramo) + cable_mat (cápsula en px, sin cámara)
#   bulb_geo  (Rectangle instanciado: una instancia = una bombilla) + bulb_mat (SDF: casquillo, cristal, núcleo, glow)
#   render1 (Render TOP, premultiplicado, fondo alpha 0) → over2 (sobre trace + fuente atenuada) → null_out → out1
#   Las bombillas dibujan encima del cable (drawpriority). Todos los ajustes visuales son uniforms: no recalculan nada.

comp = me.parent()
VERSION = '0.2.0'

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
	bulbs: filas 0-5 = x, y, nx, ny; filas 6-11 = u, tira, nº en la tira, azar. cable: x, y, tipo, empieza (1 = 1.er punto)."""
	bulbs = np.zeros((BULB_ROWS * 2, 1024, 4), np.float32)
	cable = np.zeros((CABLE_ROWS, 1024, 4), np.float32)
	if res is None:
		return dict(bulbs=bulbs, cable=cable, nbulbs=0, ncable=0, truncated=False)
	B = res['bulbs']
	n = min(len(B), BULB_ROWS * 1024)
	if n:
		idx = np.arange(n)
		r, c = idx // 1024, idx % 1024
		bulbs[r, c] = B[:n, 0:4]
		bulbs[BULB_ROWS + r, c] = B[:n, 4:8]
	pts = []
	for line, kind in res['cables']:
		m = len(line)
		blk = np.zeros((m, 4), np.float32)
		blk[:, 0:2] = line
		blk[:, 2] = kind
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
	return dict(bulbs=bulbs, cable=cable, nbulbs=n, ncable=m_all, truncated=trunc)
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
PREVIEW = r'''# preview de garlandGEN: dibuja con cv2 el trazo (guía, Show Trace). Fase 1: también cable y bombillas; desde la fase 2
# eso lo hace el render en GPU. Solo cocina al cambiar el resultado o un par de la página Preview.
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	W = max(int(scriptOp.par.resolutionw.eval()), 16)
	H = max(int(scriptOp.par.resolutionh.eval()), 16)
	p = comp.par
	res = comp.op('ctl').module.get(comp)
	show = (bool(p.Showtrace.eval()), False, False, 6.0)
	if res is None:
		arr = np.zeros((H, W, 4), np.float32)
	else:
		arr = comp.op('engine').module.preview(res, W, H, *show)
	scriptOp.copyNumpyArray(np.ascontiguousarray(np.flipud(arr)))
	return
'''
DATA_CB = r'''# data_cb de garlandGEN: texturas de datos del render (las escribe ctl.publish solo al cambiar el trazado).
#   bulb_data  1024 × 12 (32f): filas 0-5 = x, y, nx, ny; filas 6-11 = u, tira, nº en la tira, azar
#   cable_data 1024 × 128 (32f): x, y, tipo, empieza
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	t = scriptOp.parent().op('ctl').module.STATE.get('tex')
	if scriptOp.name == 'bulb_data':
		a = t['bulbs'] if t else np.zeros((12, 1024, 4), np.float32)
	else:
		a = t['cable'] if t else np.zeros((128, 1024, 4), np.float32)
	scriptOp.copyNumpyArray(np.ascontiguousarray(a))
	return
'''
CABLE_V = r'''// cable_mat (vertex): una instancia = un tramo del cable (punto i → i + 1). El quad cubre el tramo ensanchado
// (ancho de cable + 1 px de borde); el pixel shader dibuja una cápsula, así las uniones son redondas.
uniform sampler2D sCable;   // texel = (x, y, tipo, empieza) en 0..1 de la imagen, y hacia abajo; 1024 por fila
uniform vec4 uRes;          // xy = resolución de salida
uniform vec4 uCab;          // x = ancho (px), y = nº de tramos
out vec2 vLoc;              // x = px a lo largo del tramo, y = px de través
out float vLen;
out float vHw;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0;
	if (float(i) >= uCab.y) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec4 a4 = texelFetch(sCable, ivec2(i & 1023, i >> 10), 0);
	vec4 b4 = texelFetch(sCable, ivec2((i + 1) & 1023, (i + 1) >> 10), 0);
	if (b4.w > 0.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }      // b empieza otra polilínea
	vec2 a = a4.xy * uRes.xy;
	vec2 b = b4.xy * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float hw = uCab.x * 0.5;
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
CABLE_P = r'''// cable_mat (pixel): cápsula con borde suave de 1 px y un poco de volumen (más claro en el centro); premultiplicado
uniform vec4 uCabCol;       // rgb = color del cable, a = opacidad
in vec2 vLoc;
in float vLen;
in float vHw;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float d = length(vec2(vLoc.x - x, vLoc.y)) - vHw;
	float a = clamp(0.5 - d, 0.0, 1.0) * uCabCol.a;
	if (a < 0.002) discard;
	float t = 1.0 - clamp(abs(vLoc.y) / max(vHw, 0.5), 0.0, 1.0);
	vec3 c = uCabCol.rgb * (0.7 + 0.4 * t);
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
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
out vec2 vD;                // px desde el punto del cable (y hacia abajo)
flat out vec2 vAxis;        // hacia dónde apunta la bombilla (desde el cable)
flat out vec4 vInfo;        // x = tamaño px, y = forma, z = nivel, w = radio del glow px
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
// nivel 0..1 de la bombilla i (u = posición en el circuito, h = azar propio)
float level(int i, float u, float h) {
	int mode = int(uAn1.x + 0.5);
	float t = uAn1.y;
	float spread = uAn1.z, duty = uAn1.w;
	float soft = uAn2.x * 0.5;
	float G = max(uAn4.y, 1.0);
	int ha = int(uAn3.x + 0.5);
	float cnt = uAn3.y;
	if (ha == 2) t += cnt * (mode == 4 ? 1.0 / G : 0.125);
	float raw = 1.0;
	if (mode == 1) raw = pulse(fract(t + h), duty, soft);
	else if (mode == 2) raw = pulse(fract(t), duty, soft);
	else if (mode == 3) raw = pulse(fract(t + 0.5 * float(i & 1)), duty, soft);
	else if (mode == 4) raw = pulse(fract(float(i) / G - t), duty, soft);
	else if (mode == 5) raw = pulse(fract(u * spread - t), duty, soft);
	else if (mode == 6) {
		float c = floor(t + h), x = fract(t + h);
		uint hh = hashu(uint(i) * 1000003u + uint(max(c, 0.0)) * 7919u + 11u);
		raw = rk(hh, 0u) < duty ? smoothstep(0.0, 0.03, x) * exp(-x * 6.0 / (0.15 + soft * 2.0)) : 0.0;
	}
	else if (mode == 7) {
		float w = soft * 0.6 + 0.002;
		float p = min(fract(t) / max(duty, 0.02), 1.0) * (1.0 + w);
		raw = 1.0 - smoothstep(p - w, p, u);
	}
	else if (mode == 8) raw = 0.5 + 0.5 * cos(6.2831853 * (t + u * spread));
	float L = mix(uAn2.y, 1.0, raw);
	if (uAn2.z > 0.0)
		L *= 1.0 - uAn2.z * 0.5 * (1.0 + sin(uAn2.w * 23.0 + h * 44.0)) * (0.6 + 0.4 * sin(uAn2.w * 7.3 + h * 91.0));
	if (ha > 0 && cnt > 0.5) {
		float since = uAn2.w - uAn3.z;
		if (since >= 0.0) {
			float env = exp(-since / max(uAn3.w, 0.02));
			if (ha == 1) L = mix(L, 1.0, env);
			else if (ha == 3) { if (rk(hashu(uint(i) * 2654435761u + uint(cnt) * 40503u), 0u) < uAn4.x) L = max(L, env); }
			else if (ha == 4) {
				float front = since * 1.5;
				L = max(L, exp(-abs(u - front) * 18.0) * (1.0 - clamp(since * 0.7, 0.0, 1.0)));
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
	float Rg = S * uL1.z;
	float H = S * 1.9 + Rg;
	vec3 P = TDPos();
	vec2 d = vec2(P.x, P.y) * 2.0 * H;
	vec2 pos = A.xy * uRes.xy + d;
	vD = d; vAxis = axis;
	vInfo = vec4(S, sh, level(i, B.x, rk(hb, 5u)) * uL3.y, Rg);
	vCol = col;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
BULB_P = r'''// bulb_mat (pixel): casquillo + cuerpo de cristal por SDF (en unidades de bombilla, el cable en el origen y +y hacia
// fuera), núcleo caliente, brillo de cristal y glow redondo; premultiplicado.
uniform vec4 uGlow;         // x = Glow Amount, y = Core White, z = Glass, w = Off Level
uniform vec4 uSock;         // rgb = color del casquillo, a = casquillo (0 / 1)
in vec2 vD;
flat in vec2 vAxis;
flat in vec4 vInfo;
flat in vec3 vCol;
out vec4 oFragColor;
float sdRoundedCone(vec2 p, float r1, float r2, float h) {
	p.x = abs(p.x);
	float b = (r1 - r2) / h;
	float a = sqrt(1.0 - b * b);
	float k = dot(p, vec2(-b, a));
	if (k < 0.0) return length(p) - r1;
	if (k > a * h) return length(p - vec2(0.0, h)) - r2;
	return dot(p, vec2(a, b)) - r1;
}
float sdStar(vec2 p) {
	const vec2 k1 = vec2(0.809016994, -0.587785252);
	const vec2 k2 = vec2(-k1.x, k1.y);
	float r = 1.0, rf = 0.45;
	p.x = abs(p.x);
	p -= 2.0 * max(dot(k1, p), 0.0) * k1;
	p -= 2.0 * max(dot(k2, p), 0.0) * k2;
	p.x = abs(p.x);
	p.y -= r;
	vec2 ba = rf * vec2(-k1.y, k1.x) - vec2(0, 1);
	float h = clamp(dot(p, ba) / dot(ba, ba), 0.0, r);
	return length(p - ba * h) * sign(p.y * ba.x - p.x * ba.y);
}
float sdBox(vec2 p, vec2 b) { vec2 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }
float body(vec2 p, int sh) {
	if (sh == 0) return length(p - vec2(0.0, 0.80)) - 0.5;
	if (sh == 1) return length(p - vec2(0.0, 0.62)) - 0.32;
	if (sh == 2) return sdRoundedCone(p - vec2(0.0, 0.55), 0.30, 0.05, 0.95);
	if (sh == 3) return sdRoundedCone(p - vec2(0.0, 0.45), 0.10, 0.42, 0.65);
	if (sh == 4) return sdRoundedCone(p - vec2(0.0, 0.60), 0.38, 0.14, 0.80);
	if (sh == 5) return sdStar((p - vec2(0.0, 0.85)) / 0.7) * 0.7;
	if (sh == 6) return sdBox(p - vec2(0.0, 0.70), vec2(0.36)) - 0.06;
	return (abs(p.x) + abs(p.y - 0.80) - 0.55) * 0.7071;
}
void main() {
	TDCheckDiscard();
	float S = vInfo.x;
	vec2 pl = vec2(dot(vD, vec2(-vAxis.y, vAxis.x)), dot(vD, vAxis)) / S;
	int sh = int(vInfo.y + 0.5);
	float lvl = vInfo.z;
	float on = clamp(lvl, 0.0, 1.0);
	// cuerpo
	float d = body(pl, sh);
	float cov = clamp(0.5 - d * S, 0.0, 1.0);
	float depth = clamp(-d / 0.30, 0.0, 1.0);
	vec3 glass = vCol * mix(uGlow.w, 1.0, on);
	vec3 bc = glass * (0.55 + 0.45 * depth);
	bc += vec3(1.0) * uGlow.y * lvl * pow(depth, 2.5);
	vec2 hl = (pl - vec2(-0.14, 1.0)) / vec2(0.10, 0.17);
	bc += vec3(1.0) * uGlow.z * 0.55 * smoothstep(1.0, 0.2, length(hl)) * (0.4 + 0.6 * on);
	vec4 bodyP = vec4(bc * cov, cov);
	// casquillo
	float ds = sdBox(pl - vec2(0.0, 0.15), vec2(0.20, 0.15));
	float covS = clamp(0.5 - ds * S, 0.0, 1.0) * uSock.a;
	vec4 sockP = vec4(uSock.rgb * covS, covS);
	vec4 col = bodyP + sockP * (1.0 - bodyP.a);
	// glow
	float Rg = max(vInfo.w, 1.0);
	float r = length(pl - vec2(0.0, 0.80)) * S;
	float gl = exp(-3.5 * (r / Rg) * (r / Rg)) * (1.0 - smoothstep(0.7, 1.0, r / Rg)) * uGlow.x * lvl;
	vec3 gc = mix(vCol, vec3(1.0), 0.25) * gl;
	vec4 glowP = vec4(gc, max(max(gc.r, gc.g), gc.b) * 0.7);
	vec4 outc = col + glowP * (1.0 - col.a);
	if (outc.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(outc);
}
'''

SHAPES = [('globe', 'Globe'), ('mini', 'Mini'), ('candle', 'Candle'), ('drop', 'Drop'), ('cone', 'Cone (C9)'),
		  ('star', 'Star'), ('square', 'Square LED'), ('diamond', 'Diamond'), ('mixed', 'Mixed')]
PALETTES = [('warm', 'Warm White'), ('cool', 'Cool White'), ('white', 'White'), ('silver', 'Silver'),
			('classic', 'Classic Multicolor'), ('pastel', 'Pastel'), ('custom', 'Custom')]
PATTERNS = [('random', 'Random'), ('sequence', 'Sequence'), ('strand', 'Per Strand'), ('gradient', 'Gradient')]
ORIENTS = [('hang', 'Hang (gravity)'), ('normal', 'Outward'), ('along', 'Along Path'), ('random', 'Random')]
CUSTOM = [(1.0, 0.10, 0.08), (0.10, 0.90, 0.20), (0.15, 0.30, 1.0), (1.0, 0.80, 0.10), (1.0, 0.20, 0.85), (0.10, 0.90, 1.0)]


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = par.create(optype, name)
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		p.min = p.normMin = 0.0
		p.max = p.normMax = 1.0
		if new:
			p.val = v
	return ps[0]

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------
for old in ('Showcable', 'Showbulbs', 'Bulbsize'):          # la vista previa 2D de la fase 1 ya no dibuja luces
	p = getattr(comp.par, old, None)
	if p is not None:
		try:
			p.destroy()
		except Exception as e:
			print('build2: AVISO, no pude quitar', old, e)

pg = page('Lights')
num(pg, 'f', 'Size', 'Size (px)', 14.0, 2.0, 80.0, (True, False))
num(pg, 'f', 'Sizevar', 'Size Variation', 0.15, 0.0, 1.0, (True, True))
menu(pg, 'Shape', 'Shape', [s[0] for s in SHAPES], [s[1] for s in SHAPES], 'globe')
menu(pg, 'Orient', 'Orientation', [s[0] for s in ORIENTS], [s[1] for s in ORIENTS], 'hang')
toggle(pg, 'Socket', 'Socket', True)
rgb(pg, 'Socketcolor', 'Socket Color', (0.05, 0.22, 0.10))
enable(comp.par.Socketcolorr, 'me.par.Socket')

pg = page('Color')
menu(pg, 'Palette', 'Palette', [s[0] for s in PALETTES], [s[1] for s in PALETTES], 'classic')
menu(pg, 'Pattern', 'Pattern', [s[0] for s in PATTERNS], [s[1] for s in PATTERNS], 'random')
num(pg, 'i', 'Colorcount', 'Custom Colors', 3, 1, 6, (True, True))
for k in range(6):
	rgb(pg, 'Color%d' % (k + 1), 'Color %d' % (k + 1), CUSTOM[k])
num(pg, 'f', 'Saturation', 'Saturation', 1.0, 0.0, 1.0, (True, False))
num(pg, 'f', 'Brightness', 'Brightness', 1.0, 0.0, 2.0, (True, False))
for nm in ['Colorcount'] + ['Color%d' % (k + 1) + 'r' for k in range(6)]:
	getattr(comp.par, nm).enableExpr = "me.par.Palette == 'custom'"

pg = page('Glow')
num(pg, 'f', 'Glowsize', 'Glow Size', 2.5, 0.0, 8.0, (True, False))
num(pg, 'f', 'Glowamount', 'Glow Amount', 0.8, 0.0, 2.0, (True, False))
num(pg, 'f', 'Corewhite', 'Core White', 0.6, 0.0, 1.0, (True, True))
num(pg, 'f', 'Glass', 'Glass Highlight', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Offlevel', 'Unlit Glass', 0.12, 0.0, 1.0, (True, True))

pg = page('Cable')
num(pg, 'f', 'Cablewidth', 'Cable Width (px)', 3.0, 0.5, 30.0, (True, False))
rgb(pg, 'Cablecolor', 'Cable Color', (0.04, 0.28, 0.10))
num(pg, 'f', 'Cableopacity', 'Cable Opacity', 1.0, 0.0, 1.0, (True, True))
for nm, d in (('Sag', 0.2), ('Sagvar', 0.3), ('Gravity', 0.0), ('Follow', 0.0), ('Linksag', 0.35), ('Segments', 8)):
	pass

pg = page('Preview')
num(pg, 'f', 'Sourceopacity', 'Source Opacity', 0.15, 0.0, 1.0, (True, True))
comp.par.Sourceopacity.default = 0.15
comp.par.Showtrace.default = False
comp.par.Showtrace.val = False

try:
	order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Código, datos y render
# ---------------------------------------------------------------------------------------------------------------
code('engine', ENGINE, 0, 400)
code('ctl', CTL, 0, 250)
code('preview_cb', PREVIEW, 175, 150)
code('data_cb', DATA_CB, 175, 500)
for n_, t_, x_ in (('cable_vertex', CABLE_V, 350), ('cable_pixel', CABLE_P, 525), ('bulb_vertex', BULB_V, 700), ('bulb_pixel', BULB_P, 875)):
	code(n_, t_, x_, 650, 'glsl')

nd = make(constantCHOP, 'n_data', 350, 500)
setpar(nd, 'const0name', 'nbulbs')
setpar(nd, 'const1name', 'ncable')

for name, x in (('bulb_data', 350), ('cable_data', 525)):
	st = make(scriptTOP, name, x, 350)
	setpar(st, 'callbacks', 'data_cb')
	setpar(st, 'outputresolution', 'custom')
	setpar(st, 'resolutionw', 1024)
	setpar(st, 'resolutionh', 12 if name == 'bulb_data' else 128)
	setpar(st, 'format', 'rgba32float')
	setpar(st, 'inputfiltertype', 'nearest')
	st.viewer = False

P = 'parent().par.'
RES = ("op('in1').width", "op('in1').height")

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)
		setpar(m, 'sampler%dfilter' % i, 'nearest')

def undock(o, keep):
	for d in list(o.docked):
		if d not in keep:
			d.destroy()

def idx(par, names):
	return '{!r}.index({}{}.eval())'.format(names, P, par)

def mat(name, vdat, pdat, x):
	m = make(glslMAT, name, x, 200)
	setpar(m, 'vdat', vdat)
	setpar(m, 'pdat', pdat)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'depthtest', False)
	setpar(m, 'depthwriting', False)
	setpar(m, 'cullface', 'neither')
	return m

def geo(name, matname, count_expr, prio, x):
	g = make(geometryCOMP, name, x, 50)
	for o in list(g.children):
		if o.name != 'quad':
			o.destroy()
	q = make(rectangleSOP, 'quad', 0, 0, parent=g)
	setpar(q, 'sizex', 1.0)
	setpar(q, 'sizey', 1.0)
	q.render = q.display = True
	setpar(g, 'material', matname)
	setpar(g, 'instancing', True)
	setpar(g, 'instancecountmode', 'manual')
	setexpr(g, 'numinstances', count_expr)
	setpar(g, 'drawpriority', prio)
	return g

cm = mat('cable_mat', 'cable_vertex', 'cable_pixel', 350)
samplers(cm, [('sCable', 'cable_data')])
uniforms(cm, [
	('uRes', RES),
	('uCab', (P + 'Cablewidth', "max(float(op('n_data')['ncable']) - 1, 0)")),
	('uCabCol', (P + 'Cablecolorr', P + 'Cablecolorg', P + 'Cablecolorb', P + 'Cableopacity')),
])
undock(cm, [])
bm = mat('bulb_mat', 'bulb_vertex', 'bulb_pixel', 700)
samplers(bm, [('sA', 'bulb_data'), ('sB', 'bulb_data')])
uniforms(bm, [
	('uRes', RES + ("op('n_data')['nbulbs']",)),
	('uL1', (P + 'Size', P + 'Sizevar', P + 'Glowsize', idx('Orient', [s[0] for s in ORIENTS]))),
	('uL2', ('math.radians(' + P + 'Gravity)', idx('Shape', [s[0] for s in SHAPES]), idx('Palette', [s[0] for s in PALETTES]),
			 idx('Pattern', [s[0] for s in PATTERNS]))),
	('uL3', (P + 'Colorcount', P + 'Brightness', P + 'Seed', P + 'Saturation')),
] + [('uC%d' % k, (P + 'Color%dr' % (k + 1), P + 'Color%dg' % (k + 1), P + 'Color%db' % (k + 1), '1')) for k in range(6)] + [
	('uGlow', (P + 'Glowamount', P + 'Corewhite', P + 'Glass', P + 'Offlevel')),
	('uSock', (P + 'Socketcolorr', P + 'Socketcolorg', P + 'Socketcolorb', 'int(' + P + 'Socket)')),
])
cg = geo('cable_geo', 'cable_mat', "max(int(op('n_data')['ncable']) - 1, 1)", 1, 350)
bg = geo('bulb_geo', 'bulb_mat', "max(int(op('n_data')['nbulbs']), 1)", 0, 700)

cam = make(cameraCOMP, 'cam1', 875, 0)
rd = make(renderTOP, 'render1', 1050, 0)
setpar(rd, 'geometry', 'cable_geo bulb_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'antialias', 'aa1')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])

ov2 = make(compositeTOP, 'over2', 1225, 0)
setpar(ov2, 'operand', 'over')
connect(ov2, 0, rd)
connect(ov2, 1, comp.op('over1'))
connect(comp.op('null_out'), 0, ov2)
comp.op('null_out').nodeX = 1400
comp.op('out1').nodeX = 1575
comp.op('over1').nodeX = 1050
comp.op('over1').nodeY = -250

print('build2: hecho')
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
try:
	mod.retrace(comp)
except Exception as e:
	print('build2: AVISO, primer trazado:', e)

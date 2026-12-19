# garlandGEN — build1: motor de trazado (fase 1). Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente.
#
#   in1 (imagen: typeGEN, shapeGEN, una foto…) → ctl.retrace(): cv2 saca contornos (Silhouette) o bordes (Edges), los
#   limpia, los ordena en un circuito y reparte las bombillas y el cable (engine). Se traza solo al cambiar la entrada
#   (Auto), un par o Retrace: no hay trabajo por frame.
#   preview (Script TOP, cv2) dibuja trazo + cable + bombillas de colores → over1 (sobre in1 atenuada) → null_out → out1.
#   Fase 1 = el motor y su vista previa; la fase 2 pone el render en GPU (cable, formas de bombilla, glow).

comp = me.parent()
VERSION = '0.1.0'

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
WATCH = r'''# watch de garlandGEN: Auto = vuelve a trazar cuando la imagen de in1 cambia y se queda quieta. Activo solo con Auto On.
def onFrameStart(frame):
	me.parent().op('ctl').module.watch(me.parent())
	return

def onStart():
	return

def onCreate():
	return

def onExit():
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
'''
PEXEC = r'''# pexec de garlandGEN: un par de Trace / Circuit / Lights / Cable cambia → traza cuando deje de moverse; Retrace = ya.
def onValueChange(par, prev):
	comp = me.parent()
	ctl = comp.op('ctl').module
	if par.name in ctl.TRACE_PARS:
		ctl.mark_dirty(comp)
	return

def onPulse(par):
	comp = me.parent()
	if par.name == 'Hit':
		comp.op('anim').module.fire(comp)
	if par.name == 'Resync':
		if comp.par.Sync.eval() == 'beat':
			comp.op('libclock').module.resync()
		else:
			comp.op('clk_speed').par.resetpulse.pulse()
	if par.name == 'Retrace':
		comp = me.parent()
		comp.op('ctl').module.retrace(comp)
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


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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
pg = page('Trace')
menu(pg, 'Mode', 'Mode', ['silhouette', 'edges'], ['Silhouette', 'Edges'], 'silhouette')
menu(pg, 'Source', 'Source Channel', ['auto', 'alpha', 'luma'], ['Auto', 'Alpha', 'Luma'], 'auto')
num(pg, 'f', 'Threshold', 'Threshold', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Invert', 'Invert', False)
num(pg, 'f', 'Blur', 'Blur (px)', 1.0, 0.0, 12.0, (True, False))
num(pg, 'f', 'Edgelow', 'Edge Low', 0.15, 0.0, 1.0, (True, True))
num(pg, 'f', 'Edgehigh', 'Edge High', 0.4, 0.0, 1.0, (True, True))
num(pg, 'f', 'Minlen', 'Min Length (px)', 20.0, 0.0, 400.0, (True, False))
num(pg, 'f', 'Simplify', 'Simplify (px)', 1.5, 0.0, 20.0, (True, False))
num(pg, 'i', 'Smooth', 'Smooth', 2, 0, 5, (True, True))
num(pg, 'f', 'Cornerangle', 'Corner Angle', 50.0, 10.0, 170.0, (True, True))
num(pg, 'i', 'Traceres', 'Trace Resolution', 1024, 256, 2048, (True, True))
toggle(pg, 'Auto', 'Auto Retrace', True)
toggle(pg, 'Freeze', 'Freeze', False)
pulse(pg, 'Retrace', 'Retrace')
p = text(pg, 'Status', 'Status', '')
p.readOnly = True
enable(comp.par.Threshold, "me.par.Mode == 'silhouette'")
enable(comp.par.Edgelow, "me.par.Mode == 'edges'")
enable(comp.par.Edgehigh, "me.par.Mode == 'edges'")

pg = page('Circuit')
menu(pg, 'Join', 'Join', ['separate', 'chained', 'loop'], ['Separate', 'Chained', 'Single Loop'], 'chained')
menu(pg, 'Start', 'Start Point',
	 ['topleft', 'top', 'topright', 'left', 'center', 'right', 'bottomleft', 'bottom', 'bottomright', 'random'],
	 ['Top Left', 'Top', 'Top Right', 'Left', 'Center', 'Right', 'Bottom Left', 'Bottom', 'Bottom Right', 'Random'], 'topleft')
menu(pg, 'Direction', 'Direction', ['cw', 'ccw'], ['Clockwise', 'Counter-clockwise'], 'cw')
num(pg, 'i', 'Seed', 'Seed', 1, 0, 9999, (True, False))

pg = page('Lights')
num(pg, 'f', 'Spacing', 'Spacing (px)', 40.0, 6.0, 200.0, (True, False))
num(pg, 'f', 'Jitter', 'Spacing Jitter', 0.0, 0.0, 1.0, (True, True))
toggle(pg, 'Snapcorners', 'Snap to Corners', True)
num(pg, 'i', 'Maxbulbs', 'Max Bulbs', 3000, 50, 6000, (True, True))

pg = page('Cable')
num(pg, 'f', 'Sag', 'Sag', 0.2, 0.0, 1.0, (True, False))
num(pg, 'f', 'Sagvar', 'Sag Variation', 0.3, 0.0, 1.0, (True, True))
num(pg, 'f', 'Gravity', 'Gravity Angle (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Follow', 'Follow Contour', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Linksag', 'Link Sag', 0.35, 0.0, 1.0, (True, False))
num(pg, 'i', 'Segments', 'Curve Segments', 8, 2, 24, (True, True))

pg = page('Preview')
toggle(pg, 'Showsource', 'Show Source', True)
num(pg, 'f', 'Sourceopacity', 'Source Opacity', 0.25, 0.0, 1.0, (True, True))
toggle(pg, 'Showtrace', 'Show Trace', True)
toggle(pg, 'Showcable', 'Show Cable', True)
toggle(pg, 'Showbulbs', 'Show Bulbs', True)
num(pg, 'f', 'Bulbsize', 'Bulb Size (px)', 6.0, 2.0, 40.0, (True, False))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'garlandGEN · Módulo 70 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/garlandGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Trace', 'Circuit', 'Lights', 'Cable', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Código y red
# ---------------------------------------------------------------------------------------------------------------
code('engine', ENGINE, 0, 400)
code('ctl', CTL, 0, 250)

fe = make(constantTOP, 'fill_empty', -350, -125)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1280), ('resolutionh', 720), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', -175, -125)
inp.par.label = 'Image'
connect(inp, 0, fe)          # sin cable desde fuera, la entrada es el vacío transparente

pv = make(scriptTOP, 'preview', 175, 0)
cb = code('preview_cb', PREVIEW, 175, 150)
cb.dock = pv
for o in list(pv.docked):
	if o is not cb:
		o.destroy()
setpar(pv, 'callbacks', 'preview_cb')
setpar(pv, 'outputresolution', 'custom')
setexpr(pv, 'resolutionw', "op('in1').width")
setexpr(pv, 'resolutionh', "op('in1').height")
setpar(pv, 'format', 'rgba8fixed')

sd = make(levelTOP, 'src_dim', 175, -125)
connect(sd, 0, inp)
setexpr(sd, 'opacity', 'parent().par.Showsource * parent().par.Sourceopacity')

ov = make(compositeTOP, 'over1', 350, 0)
setpar(ov, 'operand', 'over')
connect(ov, 0, pv)
connect(ov, 1, sd)

no = make(nullTOP, 'null_out', 525, 0)
connect(no, 0, ov)
o = make(outTOP, 'out1', 700, 0)
connect(o, 0, no)
o.par.label = 'Garland'

wt = make(executeDAT, 'watch', -175, 250)
wt.par.language = 'python'
wt.text = WATCH
setpar(wt, 'framestart', True)
setexpr(wt, 'active', 'parent().par.Auto')

pe = make(parameterexecuteDAT, 'pexec', -175, 400)
pe.par.language = 'python'
pe.text = PEXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)

comp.par.opviewer = './out1'
comp.viewer = True
print('build1: hecho')
if comp.par.Retrace is not None:
	comp.op('ctl').module.STATE.update(res=None, tried=False)
	try:
		comp.op('ctl').module.retrace(comp)
	except Exception as e:
		print('build1: AVISO, primer trazado:', e)

# neonGEN — motor (numpy + cv2, sin TouchDesigner): imagen → trazos → circuito → puntos de tubo.
# Se prueba fuera de TD con el Python de TD; build1.py lo inserta tal cual en el Text DAT `engine`.
# Trazado y orden vienen de garlandGEN (builds/garlandGEN/engine.py); lo propio está en la sección de tubos.
#
#   trace(img, P)  img = float32 (H, W, 4) con la fila 0 ARRIBA
#   → dict(tubes, info)  tubes: lista de (N, 2) float32 en 0..1 (x a la derecha, y hacia ABAJO); las cerradas repiten el 1.er punto
import math
import time
import numpy as np
import cv2

DEFAULTS = dict(
	mode='centerline', source='auto', threshold=0.5, invert=False, blur=1.0,
	edgelow=0.15, edgehigh=0.4, minlen=14.0, simplify=2.0, smooth=3, cornerangle=60.0, res=1024,
	start='topleft', direction='cw', seed=1, levels=4, rings=2, ringstep=28.0, width=11.0,
	# fase 3 (longitudes en px a 720 de alto, como el grosor)
	tubelength=0.0, gap=16.0, openloops=False, cutstyle='paint', double=False, doublegap=18.0,
	caps=False, jumps=False, maxjump=70.0, supports=False, supportspacing=140.0, cables='off', cablesag=0.25,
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
# 4. Tubos
# ---------------------------------------------------------------------------------------------------------------
def groups(tubes, mask, Wt, Ht):
	"""Nº de letra / forma de cada tubo: componente conexa de la máscara (o de los propios trazos si no hay máscara),
	numeradas en orden de lectura (por filas y, dentro de la fila, de izquierda a derecha)."""
	pts = [np.clip(np.round(t * [Wt, Ht]).astype(np.int32), 0, [Wt - 1, Ht - 1]) for t in tubes]
	if mask is None:
		m = np.zeros((Ht, Wt), np.uint8)
		cv2.polylines(m, [p.reshape(-1, 1, 2) for p in pts], False, 1, 5)
	else:
		m = cv2.dilate(mask, np.ones((5, 5), np.uint8))
	lab = cv2.connectedComponents(m)[1]
	ids = []
	for i, p in enumerate(pts):
		v = lab[p[:, 1], p[:, 0]]
		v = v[v > 0]
		ids.append(int(np.bincount(v).argmax()) if len(v) else -1 - i)
	box = {}
	for g, p in zip(ids, pts):
		lo, hi = p.min(0), p.max(0)
		if g in box:
			lo, hi = np.minimum(lo, box[g][0]), np.maximum(hi, box[g][1])
		box[g] = (lo, hi)
	rows = []                                                  # [y0, y1, [grupos]]
	for g in sorted(box, key=lambda g: box[g][0][1] + box[g][1][1]):
		cy = (box[g][0][1] + box[g][1][1]) * 0.5
		if rows and rows[-1][0] <= cy <= rows[-1][1]:
			rows[-1][2].append(g)
		else:
			rows.append([box[g][0][1], box[g][1][1], [g]])
	order = [g for r in rows for g in sorted(r[2], key=lambda g: box[g][0][0])]
	return [order.index(g) for g in ids]


# tipos de herraje (hw): el shader los pinta distinto
CABLE, SUPPORT, PAINT, CAP = 0, 1, 2, 3


def arclen(p):
	return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])


def cut(p, cum, a, b):
	"""Trozo de la polilínea p entre las longitudes de arco a y b."""
	inner = p[(cum > a) & (cum < b)]
	ends = np.stack([np.interp([a, b], cum, p[:, 0]), np.interp([a, b], cum, p[:, 1])], 1).astype(np.float32)
	return np.concatenate([ends[:1], inner, ends[1:]]).astype(np.float32)


def offset(p, closed, d):
	"""Polilínea desplazada d px por su normal (inglete limitado en las esquinas)."""
	q = np.vstack([p[-2:-1], p, p[1:2]]) if closed else np.vstack([p[:1] * 2 - p[1:2], p, p[-1:] * 2 - p[-2:-1]])
	e = np.diff(q, axis=0)
	e /= np.hypot(e[:, 0], e[:, 1])[:, None] + 1e-9
	n = np.stack([-e[:, 1], e[:, 0]], 1)
	m = n[:-1] + n[1:]
	m /= np.hypot(m[:, 0], m[:, 1])[:, None] + 1e-9
	c = np.clip((m * n[1:]).sum(1), 0.5, 1.0)
	return (p + m * (d / c)[:, None]).astype(np.float32)


def split(p, closed, P, k):
	"""Un trazo → (piezas encendidas, tramos cortados). Una curva cerrada sin cortes se queda como está."""
	cum = arclen(p)
	L = float(cum[-1])
	length, gap = P['tubelength'] * k, P['gap'] * k
	n = int(math.ceil(L / length - 0.15)) if length > 0 else 1
	n = max(n, 1)
	opened = closed and (P['openloops'] or n > 1)
	if (n == 1 and not opened) or L < gap * 3 * n:
		if not (opened and L > gap * 3):
			return [p], []
		n = 1
	step = L / n
	pieces, cuts = [], []
	for i in range(n):
		a = i * step + (gap * 0.5 if i > 0 or closed else 0.0)
		b = (i + 1) * step - (gap * 0.5 if i < n - 1 or closed else 0.0)
		pieces.append(cut(p, cum, a, b))
		if i < n - 1:
			cuts.append(cut(p, cum, b, b + gap))
	if closed:                                                  # el corte de cierre, a caballo del inicio
		cuts.append(np.concatenate([cut(p, cum, L - gap * 0.5, L), cut(p, cum, 0.0, gap * 0.5)[1:]]))
	return pieces, cuts


def segs(line, kind, wfac, out):
	for a, b in zip(line[:-1], line[1:]):
		out.append((a[0], a[1], b[0], b[1], kind, wfac))


def hang(a, b, sag, n=20):
	t = np.linspace(0.0, 1.0, n + 1)[:, None]
	p = a[None] * (1 - t) + b[None] * t
	p[:, 1] += (sag * np.hypot(*(b - a)) * 4 * t * (1 - t))[:, 0]
	return p


def trace(arr, P=None):
	t0 = time.perf_counter()
	P = dict(DEFAULTS, **(P or {}))
	# separación mínima entre contornos (Levels): ningún tubo pegado a otro (gap = 0,45 × spacing)
	P['spacing'] = P['width'] * 4.0
	paths, mask, (Wt, Ht), s = trace_paths(arr, P)
	strs = clean(paths, s, P, P['direction'] == 'cw')
	info = dict(groups=0, tubes=0, points=0, hw=0, ms=0.0, size=(Wt, Ht))
	tubes, grp, line, hw = [], [], [], []
	if strs:
		k = Ht / 720.0
		w = P['width'] * k
		fx, fy = START.get(P['start'], (0, 0))
		if P['start'] == 'random':
			fx, fy = np.random.default_rng(int(P['seed'])).random(2)
		ordered = order_strands(strs, (fx * Wt, fy * Ht), 'separate')
		strokes = [np.vstack([st['p'], st['p'][:1]]) if st['closed'] else st['p'] for st in ordered]
		sc = np.array([1.0 / Wt, 1.0 / Ht], np.float32)
		if mask is None:                                          # Edges: la forma sale del canal, no de los bordes
			ch = get_channel(arr, P['source'], P['invert']).astype(np.float32)
			mask = (cv2.resize(ch, (Wt, Ht)) > 0.5).astype(np.uint8)
		sgrp = groups([p * sc for p in strokes], mask, Wt, Ht)

		cables, supports, paint, caps = [], [], [], []
		ends = []                                                 # por trazo: (principio, final) ya cortados
		for p, st, g in zip(strokes, ordered, sgrp):
			lines = [p]
			if P['double']:
				d = P['doublegap'] * k * 0.5
				lines = [offset(p, st['closed'], d), offset(p, st['closed'], -d)]
			first = None
			for li, q in enumerate(lines):
				pieces, cuts = split(q, st['closed'], P, k)
				for pc in pieces:
					tubes.append(pc)
					grp.append(g)
					line.append(li)
					shut = len(pc) > 2 and float(np.hypot(*(pc[0] - pc[-1]))) < 0.5
					cum = arclen(pc)
					if not shut:
						for tip, back in ((pc[0], cut(pc, cum, 0.0, min(w, cum[-1]))[-1]),
										  (pc[-1], cut(pc, cum, max(cum[-1] - w, 0.0), cum[-1])[0])):
							d = tip - back
							d /= np.hypot(*d) + 1e-9
							if P['caps']:
								segs([tip - d * w * 0.2, tip + d * w * 0.9], CAP, 1.35, caps)
					if P['supports']:
						sp = max(P['supportspacing'] * k, w * 3)
						m = int(cum[-1] / sp)
						for j in range(m):
							at = (j + 0.5) * cum[-1] / m
							seg = cut(pc, cum, max(at - 2.0, 0.0), min(at + 2.0, cum[-1]))
							c, d = (seg[0] + seg[-1]) * 0.5, seg[-1] - seg[0]
							d /= np.hypot(*d) + 1e-9
							nrm = np.array([-d[1], d[0]], np.float32)
							segs([c - nrm * w * 1.15, c + nrm * w * 1.15], SUPPORT, 0.55, supports)
				if P['cutstyle'] == 'paint':
					for c in cuts:
						segs(c, PAINT, 1.0, paint)
				if first is None and pieces:
					first = (pieces[0][0], pieces[-1][-1])
			ends.append(first)

		# saltos pintados (entre trazos seguidos de la misma letra) y cables entre letras
		for i in range(len(ends) - 1):
			a, b = ends[i][1], ends[i + 1][0]
			dist = float(np.hypot(*(b - a)))
			if sgrp[i] == sgrp[i + 1]:
				if P['jumps'] and 0.5 < dist <= P['maxjump'] * k:
					segs([a, b], PAINT, 0.8, paint)
		if P['cables'] in ('links', 'both'):                      # de cada letra a la siguiente, por los extremos más cercanos
			tips = {}
			for e, g in zip(ends, sgrp):
				tips.setdefault(g, []).extend(e)
			order = sorted(tips)
			for g0, g1 in zip(order, order[1:]):
				a, b = min(((a, b) for a in tips[g0] for b in tips[g1]), key=lambda ab: float(np.hypot(*(ab[1] - ab[0]))))
				dist = max(float(np.hypot(*(b - a))), 1.0)
				segs(hang(a, b, P['cablesag'] * min(1.0, 160.0 * k / dist)), CABLE, 1.0, cables)       # tramos largos, más tensos
		if P['cables'] in ('drop', 'both'):                       # un cable por letra hasta el borde de abajo
			seen = set()
			for e, g in zip(ends, sgrp):
				if g in seen:
					continue
				seen.add(g)
				a = max(e, key=lambda q: q[1])
				b = np.array([a[0] + (Wt * 0.5 - a[0]) * 0.12, Ht + 4], np.float32)
				t = np.linspace(0.0, 1.0, 25)[:, None]
				mid = np.array([a[0], b[1]], np.float32)
				segs((1 - t) ** 2 * a + 2 * t * (1 - t) * mid + t ** 2 * b, CABLE, 1.0, cables)
		hw = cables + supports + paint + caps                     # orden de pintado
		tubes = [(p * sc).astype(np.float32) for p in tubes]
	H = np.asarray(hw, np.float32).reshape(-1, 6)
	if len(H):
		H[:, 0:4] /= np.array([Wt, Ht, Wt, Ht], np.float32)
	info.update(groups=len(set(grp)), tubes=len(tubes), points=int(sum(len(t) for t in tubes)), hw=len(H),
				ms=(time.perf_counter() - t0) * 1000)
	return dict(tubes=tubes, groups=grp, lines=line, hw=H, info=info)


# ---------------------------------------------------------------------------------------------------------------
# 5. Textura de datos para el render
# ---------------------------------------------------------------------------------------------------------------
ROWS = 64              # 64 × 1024 = 65 536 puntos


def pack(res, W=16.0, H=9.0):
	"""res de trace() → dict(data (2·ROWS, 1024, 4), npts, truncated).
	filas 0..ROWS-1 = x, y, nº de tubo, empieza (1 = 1.er punto); filas ROWS.. = u del circuito, u del tubo, nº de letra / forma, línea + azar.
	u se mide en píxeles de la proporción W × H (para dibujar el circuito a velocidad constante en fases siguientes)."""
	data = np.zeros((ROWS * 2, 1024, 4), np.float32)
	if res is None or not res['tubes']:
		return dict(data=data, npts=0, truncated=False)
	a, b, done = [], [], 0.0
	asp = np.array([W / float(H), 1.0])
	lens = [np.concatenate([[0.0], np.cumsum(np.hypot(*(np.diff(t, axis=0) * asp).T))]) for t in res['tubes']]
	total = max(sum(c[-1] for c in lens), 1e-9)
	for i, (t, c) in enumerate(zip(res['tubes'], lens)):
		blk = np.zeros((len(t), 4), np.float32)
		blk[:, 0:2] = t
		blk[:, 2] = i
		blk[0, 3] = 1.0
		a.append(blk)
		u = np.zeros((len(t), 4), np.float32)
		u[:, 0] = (done + c) / total
		u[:, 1] = c / max(c[-1], 1e-9)
		u[:, 2] = res['groups'][i]
		u[:, 3] = res['lines'][i] + (i * 0.6180339887 + 0.37) % 1.0      # línea (doble) + azar
		b.append(u)
		done += c[-1]
	a, b = np.concatenate(a), np.concatenate(b)
	n = min(len(a), ROWS * 1024)
	idx = np.arange(n)
	data[idx // 1024, idx % 1024] = a[:n]
	data[ROWS + idx // 1024, idx % 1024] = b[:n]
	return dict(data=data, npts=n, truncated=len(a) > n)


HW_ROWS = 16           # 16 × 1024 = 16 384 tramos de herraje


def pack_hw(res):
	"""Herrajes → dict(data (2·HW_ROWS, 1024, 4), n). filas 0.. = x0, y0, x1, y1; filas HW_ROWS.. = tipo, ancho, 0, 0."""
	data = np.zeros((HW_ROWS * 2, 1024, 4), np.float32)
	H = res.get('hw') if res else None
	if H is None or not len(H):
		return dict(data=data, n=0)
	n = min(len(H), HW_ROWS * 1024)
	i = np.arange(n)
	data[i // 1024, i % 1024] = H[:n, 0:4]
	data[HW_ROWS + i // 1024, i % 1024, 0:2] = H[:n, 4:6]
	return dict(data=data, n=n)

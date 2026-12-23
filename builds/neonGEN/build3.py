# neonGEN — build3: cortes, herrajes y doble línea (fase 3). Ejecutar DENTRO del COMP tras build2. Idempotente.
#
#   engine: parte los trazos en tubos (Tube Length / Gap), añade saltos pintados, electrodos, soportes y cables
#   → hw_data (Script TOP 1024 × 32) → hw_geo + hw_mat → render_hw → comp (bajo los tubos, fuera del halo)

comp = me.parent()
VERSION = '0.3.0'

ENGINE = r'''# neonGEN — motor (numpy + cv2, sin TouchDesigner): imagen → trazos → circuito → puntos de tubo.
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
'''
CTL = r'''# ctl de neonGEN: lee los pares, lanza el trazado (engine) y guarda el resultado. Solo trabaja al cambiar algo
# (Retrace, un par de Trace / Circuit, o la imagen de in1 con Auto On).
import time
import zlib
import numpy as np

STATE = {'res': None, 'tex': None, 'tried': False, 'seen': None, 'last_s': None, 'seen_t': 0.0, 'dirty_t': 0.0, 'n': 0}

TRACE_PARS = ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Levels', 'Rings', 'Ringstep', 'Edgelow', 'Edgehigh',
			  'Minlen', 'Simplify', 'Smooth', 'Cornerangle', 'Traceres', 'Start', 'Direction', 'Seed', 'Width',
			  'Tubelength', 'Gap', 'Openloops', 'Cutstyle', 'Double', 'Doublegap', 'Caps', 'Jumps', 'Maxjump', 'Supports',
			  'Supportspacing', 'Cables', 'Cablesag')


def params(comp):
	P = {}
	for n in TRACE_PARS:
		p = comp.par[n]
		if p is None:                      # par de una fase posterior: usa el del motor
			continue
		v = p.eval()
		P['res' if n == 'Traceres' else n.lower()] = bool(v) if p.style == 'Toggle' else v
	for k in ('res', 'smooth', 'seed', 'levels', 'rings'):
		P[k] = int(P[k])
	return P


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def set_status(comp, text):
	p = comp.par.Status
	p.readOnly = False
	p.val = text
	p.readOnly = True


def sig(a):
	if a is None:
		return None
	h, w = a.shape[:2]
	return zlib.crc32(np.ascontiguousarray(a[::max(h // 48, 1), ::max(w // 48, 1)]).tobytes())


def retrace(comp):
	"""Traza ahora (aunque Freeze esté On: Retrace es explícito)."""
	STATE['tried'] = True
	STATE['dirty_t'] = 0.0
	a = comp.op('in1').numpyArray(delayed=False) if has_input(comp) else None
	if a is None or a.ndim != 3 or a.shape[0] < 8:
		STATE['res'] = None
		set_status(comp, 'No input')
	else:
		STATE['seen'] = STATE['last_s'] = sig(a)
		arr = np.ascontiguousarray(np.flipud(a).astype(np.float32))      # TD: fila 0 abajo → el motor la quiere arriba
		try:
			STATE['res'] = comp.op('engine').module.trace(arr, params(comp))
		except Exception as e:
			STATE['res'] = None
			set_status(comp, 'Error: {}'.format(e))
			raise
		i = STATE['res']['info']
		set_status(comp, '{} tubes · {} shapes · {} points · {:.0f} ms'.format(i['tubes'], i['groups'], i['points'], i['ms']))
	publish(comp)


def publish(comp):
	"""Resultado → textura de datos y nº de tramos (solo al cambiar el trazado)."""
	inp = comp.op('in1')
	tex = comp.op('engine').module.pack(STATE['res'], inp.width, inp.height)
	STATE['tex'] = tex
	comp.op('n_data').par.const0value = tex['npts']
	comp.op('tube_data').cook(force=True)
	res = STATE['res']
	nd = comp.op('n_data')
	setattr(nd.par, 'const2name', 'ngroups')
	setattr(nd.par, 'const3name', 'ntubes')
	nd.par.const2value = res['info']['groups'] if res else 0
	nd.par.const3value = res['info']['tubes'] if res else 0
	if comp.op('hw_data') is not None:
		hw = comp.op('engine').module.pack_hw(STATE['res'])
		STATE['hw'] = hw
		comp.op('n_data').par.const1value = hw['n']
		comp.op('hw_data').cook(force=True)
	if tex['truncated']:
		set_status(comp, comp.par.Status.eval() + ' · TRUNCATED')


def mark_dirty(comp):
	"""Un par cambió: traza cuando deje de moverse (≈ 0,2 s)."""
	if comp.par.Freeze.eval():
		return
	STATE['dirty_t'] = time.time()
	run("op({!r}).module.flush({!r})".format(comp.op('ctl').path, comp.path), delayMilliSeconds=220)


def flush(path):
	comp = op(path)
	if comp is None or STATE['dirty_t'] == 0 or time.time() - STATE['dirty_t'] < 0.2:
		return
	retrace(comp)


def watch(comp):
	"""Carga en frío: traza una vez. Después, con Auto, cada 15 frames mira si in1 cambió y lleva 0,5 s quieta."""
	STATE['n'] += 1
	if not STATE['tried']:
		if STATE['n'] > 2:
			retrace(comp)
		return
	if STATE['n'] % 15 or comp.par.Freeze.eval() or not comp.par.Auto.eval():
		return
	s = sig(comp.op('in1').numpyArray(delayed=True) if has_input(comp) else None)
	now = time.time()
	if s == STATE['seen']:
		STATE['last_s'] = s
	elif s != STATE['last_s']:
		STATE['last_s'] = s
		STATE['seen_t'] = now
	elif now - STATE['seen_t'] > 0.5:
		retrace(comp)
'''
DATA_CB = r'''# data_cb de neonGEN: textura de datos del render (la escribe ctl.publish solo al cambiar el trazado).
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	hw = scriptOp.name == 'hw_data'
	t = scriptOp.parent().op('ctl').module.STATE.get('hw' if hw else 'tex')
	a = t['data'] if t else np.zeros((32 if hw else 128, 1024, 4), np.float32)
	scriptOp.copyNumpyArray(np.ascontiguousarray(a))
	return
'''
TUBE_V = r'''// tube_mat (vertex): una instancia = un tramo de tubo (punto i → i + 1). El quad cubre el tramo ensanchado.
uniform sampler2D sTube;    // filas 0-63: x, y, tubo, empieza (x, y en 0..1, y hacia abajo); 1024 por fila
uniform vec4 uRes;          // xy = resolución de salida, z = nº de puntos
uniform vec4 uTube;         // x = grosor (px a 720 de alto)
uniform vec4 uPal;          // x = paleta, y = reparto, z = nº de colores propios
uniform vec4 uC0;           // colores propios (rgb)
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uC3;
uniform vec4 uDouble;       // x = la segunda línea usa el color siguiente
flat out vec3 vCol;
flat out float vLev;        // nivel del tubo (0 apagado, >1 con golpe)
out float vU;               // posición a lo largo del circuito (Draw On)
flat out float vDraw;       // hasta dónde está dibujado (2 = sin Draw On)
uniform vec4 uAn1;          // x = modo, y = reloj (ciclos), z = unidad (0 letra, 1 tubo), w = On Time
uniform vec4 uAn2;          // x = softness, y = posiciones (Alternate), z = segundos, w = semilla
uniform vec4 uLife;         // x = zumbido, y = fracción averiada, z = parpadeo, w = nº de letras
uniform vec4 uHit;          // x = acción, y = nº de golpe, z = hora, w = caída (s)
uniform vec4 uN;            // x = nº de tubos

float h11(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }

// ventana [0, on) de un ciclo, con bordes suaves
float gate(float d, float on, float soft) {
	float e = max(soft * 0.25, 0.001);
	if (on >= 0.999) return 1.0;
	return smoothstep(0.0, e, d) * (1.0 - smoothstep(on - e, on, d));
}

// encendido con titubeos: t = fracción de ciclo desde que le toca
float strike(float t, float key) {
	if (t < 0.0) return 0.0;
	if (t > 0.1) return 1.0;
	return step(0.35 + 0.45 * (1.0 - t / 0.1), h11(floor(t * 160.0) + key * 17.0));
}

float level(float tube, float group, out float draw) {
	int mode = int(uAn1.x + 0.5);
	bool byTube = uAn1.z > 0.5;
	float U = byTube ? tube : group;
	float N = max(byTube ? uN.x : uLife.w, 1.0);
	float key = U + uAn2.w * 0.13;
	float ph = uAn1.y, sec = uAn2.z;
	int act = int(uHit.x + 0.5);
	if (act == 3) ph += uHit.y / (mode == 3 ? max(uAn2.y, 2.0) : N);      // Step
	float c = fract(ph);
	float on = uAn1.w, soft = uAn2.x;
	float lv = 1.0;
	draw = 2.0;
	if (mode == 1) {                                             // Ignite
		lv = strike(c - (U + 0.3 * h11(key)) / N * 0.6, key) * (1.0 - smoothstep(0.96 - soft * 0.1, 0.962, c));
	} else if (mode == 2) {                                      // Chase
		lv = gate(fract(ph - U / N), max(on, 1.0 / N), soft);
	} else if (mode == 3) {                                      // Alternate
		float steps = max(uAn2.y, 2.0);
		float k = floor(c * steps);
		float f = fract(c * steps);
		lv = mod(U, steps) == k ? mix(1.0, smoothstep(0.0, 0.5, f) * smoothstep(1.0, 0.5, f) * 1.0, soft) : 0.0;
	} else if (mode == 4) {                                      // Blink
		lv = gate(c, on, soft);
	} else if (mode == 5) {                                      // Draw On
		draw = c / 0.75;
		lv = 1.0 - smoothstep(0.94 - soft * 0.1, 0.96, c);
	} else if (mode == 6) {                                      // Breathe
		lv = 0.5 - 0.5 * cos(c * 6.2831853);
	}
	// vida propia: zumbido, parpadeo y tubos averiados
	if (uLife.x > 0.0) lv *= 1.0 - uLife.x * 0.3 * h11(floor(sec * 47.0) + key * 3.1);
	if (uLife.z > 0.0) lv *= 1.0 - uLife.z * step(0.9, h11(floor(sec * 14.0) + key * 7.7));
	if (h11(key * 5.3 + 1.7) < uLife.y) {
		float burst = step(0.45, h11(floor(sec * 1.3) + key));             // a ratos falla, a ratos aguanta
		float spark = step(0.55, h11(floor(sec * 19.0) + key * 11.0));
		lv *= mix(1.0, spark * 0.85, burst);
	}
	// golpes
	if (act > 0 && uHit.y > 0.5) {
		float age = sec - uHit.z;
		float env = age >= 0.0 ? exp(-age / max(uHit.w, 0.02) * 3.0) : 0.0;
		if (act == 1) lv = max(lv, env) + env * 0.6;                                        // Flash
		else if (act == 2) lv *= 1.0 - step(0.15, env);                                     // Blackout
		else if (act == 4) {                                                                // Random Off
			if (U == floor(h11(uHit.y * 7.31) * N)) lv *= 1.0 - step(0.08, env) * step(0.3, h11(floor(age * 30.0) + key));
		} else if (act == 5) {                                                              // Reignite
			lv *= strike(age / max(uHit.w, 0.02) * 0.6 - (U + 0.3 * h11(key)) / N * 0.45, key);
		}
	}
	return lv;
}

// 1-9 = gases: rojo neón, azul argón, rosa, verde, amarillo, turquesa, violeta, blanco cálido, blanco frío
vec3 gas(int k) {
	const vec3 G[9] = vec3[9](vec3(1.0, 0.16, 0.06), vec3(0.10, 0.36, 1.0), vec3(1.0, 0.12, 0.55), vec3(0.12, 1.0, 0.36),
		vec3(1.0, 0.74, 0.08), vec3(0.05, 0.92, 0.90), vec3(0.58, 0.20, 1.0), vec3(1.0, 0.72, 0.42), vec3(0.72, 0.86, 1.0));
	return G[k];
}

vec3 pick(float k, int n, bool custom) {
	int i = int(mod(k, float(n)));
	if (custom) return i == 0 ? uC0.rgb : (i == 1 ? uC1.rgb : (i == 2 ? uC2.rgb : uC3.rgb));
	const int MIX[6] = int[6](0, 1, 3, 4, 2, 5);                 // Classic Mix
	return gas(MIX[i]);
}

vec3 tubeColor(float tube, vec4 info) {      // info = u del circuito, u del tubo, letra, azar
	int pal = int(uPal.x + 0.5);
	int second = uDouble.x > 0.5 ? int(info.w) : 0;              // 1 en la segunda línea de Double
	if (pal == 0) return second > 0 ? uC1.rgb : uC0.rgb;         // Single Color
	if (pal < 10) return gas(second > 0 ? (pal + 1) % 9 : pal - 1);
	bool custom = pal == 11;
	int n = custom ? clamp(int(uPal.z + 0.5), 1, 4) : 6;
	int pat = int(uPal.y + 0.5);                                 // letra, tubo, degradado, azar
	float k = info.z;
	if (pat == 1) k = tube;
	else if (pat == 2) k = floor(min(info.x, 0.999) * float(n));
	else if (pat == 3) k = floor(fract(info.w) * 997.0);
	return pick(k + float(second), n, custom);
}
out vec2 vLoc;              // x = px a lo largo del tramo, y = px de través
out float vLen;
out float vHw;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0; vCol = vec3(0.0);
	vLev = 0.0; vU = 0.0; vDraw = 2.0;
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	if (float(i + 1) >= uRes.z) return;
	vec4 a4 = texelFetch(sTube, ivec2(i & 1023, i >> 10), 0);
	vec4 b4 = texelFetch(sTube, ivec2((i + 1) & 1023, (i + 1) >> 10), 0);
	if (b4.w > 0.5) return;                                     // b empieza otro tubo
	vec2 a = a4.xy * uRes.xy;
	vec2 b = b4.xy * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float hw = max(uTube.x * uRes.y / 720.0, 0.5) * 0.5;
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw;
	vec4 ia = texelFetch(sTube, ivec2(i & 1023, 64 + (i >> 10)), 0);
	vec4 ib = texelFetch(sTube, ivec2((i + 1) & 1023, 64 + ((i + 1) >> 10)), 0);
	vCol = tubeColor(a4.z, ia);
	float draw;
	vLev = level(a4.z, ia.z, draw);
	vDraw = draw;
	vU = P.x > 0.0 ? ib.x : ia.x;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
COMP_P = r'''// comp (GLSL Multi TOP): pared + halo + tubos. Entradas: 0 tubos (premultiplicado), 1 halo cercano, 2 halo amplio,
// 3 luz sobre la pared (muy desenfocada), 4 herrajes. Con Wall Off la salida es premultiplicada sobre transparente.
uniform vec4 uGlow;         // x = halo cercano, y = halo amplio, z = luz sobre la pared, w = luz ambiente
uniform vec4 uWall;         // x = tipo (0 off, 1 lisa, 2 ladrillo, 3 hormigón), y = tamaño del ladrillo (px a 720), z = relieve
uniform vec4 uWallCol;
uniform vec4 uRes;          // xy = resolución
out vec4 oFragColor;

float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { return 0.5 * noise(p) + 0.3 * noise(p * 2.7) + 0.2 * noise(p * 7.1); }

// p en px a 720 de alto, y hacia arriba
vec3 wall(vec2 p) {
	int t = int(uWall.x + 0.5);
	vec3 c = uWallCol.rgb;
	float rel = uWall.z;
	if (t == 2) {
		vec2 b = vec2(uWall.y, uWall.y * 0.42);
		float row = floor(p.y / b.y);
		vec2 q = vec2(p.x / b.x + 0.5 * mod(row, 2.0), p.y / b.y);
		vec2 f = fract(q), id = floor(q);
		vec2 d = min(f, 1.0 - f) * b + (noise(p * 0.12) - 0.5) * 2.5 * rel;
		float brick = smoothstep(1.2, 2.8, min(d.x, d.y));
		float tone = 1.0 + (hash(id) - 0.5) * 0.7 * rel + (fbm(p * 0.08) - 0.5) * 0.9 * rel;
		float bevel = 1.0 + (smoothstep(5.0, 1.5, b.y * (1.0 - f.y)) - smoothstep(5.0, 1.5, b.y * f.y)) * 0.35 * rel;
		c *= mix(0.45 + (noise(p * 0.5) - 0.5) * 0.3 * rel, tone * bevel, brick);
	} else if (t == 3) {
		c *= 1.0 + ((fbm(p * 0.015) - 0.5) * 0.9 + (noise(p * 0.45) - 0.5) * 0.35) * rel;
	}
	return max(c, 0.0);
}

void main() {
	vec2 uv = vUV.st;
	vec4 tube = texture(sTD2DInputs[0], uv);
	vec3 near = texture(sTD2DInputs[1], uv).rgb * uGlow.x;
	vec3 wide = texture(sTD2DInputs[2], uv).rgb * uGlow.y;
	vec3 halo = 1.0 - exp(-(near + wide));
	vec4 hw = texture(sTD2DInputs[4], uv);                      // herrajes: bajo los tubos, iluminados por ellos
	vec3 lit = hw.rgb + hw.a * halo * 0.4;
	halo *= 1.0 - 0.65 * hw.a * (1.0 - tube.a);
	float dither = (hash(gl_FragCoord.xy) - 0.5) / 255.0;
	vec4 o;
	if (uWall.x < 0.5) {
		vec3 c = tube.rgb + lit * (1.0 - tube.a);
		c += halo * (1.0 - clamp(c, 0.0, 1.0));
		c = clamp(c + dither * step(0.002, c), 0.0, 1.0);
		o = vec4(c, clamp(max(max(tube.a, hw.a), max(c.r, max(c.g, c.b))), 0.0, 1.0));
	} else {
		vec2 p = uv * uRes.xy * 720.0 / uRes.y;
		vec3 spill = texture(sTD2DInputs[3], uv).rgb * uGlow.z;
		vec3 bg = wall(p) * (uGlow.w + 1.0 - exp(-spill));
		vec3 c = tube.rgb + (lit + bg * (1.0 - hw.a)) * (1.0 - tube.a);
		c += halo * (1.0 - clamp(c, 0.0, 1.0));          // el halo se suma también sobre el tubo, como con Wall Off
		o = vec4(clamp(c + dither, 0.0, 1.0), 1.0);
	}
	oFragColor = TDOutputSwizzle(o);
}
'''
HW_V = r'''// hw_mat (vertex): una instancia = un tramo de herraje (cable, soporte, salto pintado o electrodo).
uniform sampler2D sHw;      // filas 0-15: x0, y0, x1, y1 (0..1, y hacia abajo); filas 16-31: tipo, factor de ancho
uniform vec4 uRes;          // xy = resolución, z = nº de tramos
uniform vec4 uHw;           // x = grosor del tubo (px a 720), y = grosor del cable (px a 720)
out vec2 vLoc;
out float vLen;
out float vHw;
flat out int vKind;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0; vKind = 0;
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	if (float(i) >= uRes.z) return;
	vec4 s = texelFetch(sHw, ivec2(i & 1023, i >> 10), 0);
	vec4 t = texelFetch(sHw, ivec2(i & 1023, 16 + (i >> 10)), 0);
	int kind = int(t.x + 0.5);
	vec2 a = s.xy * uRes.xy, b = s.zw * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float k = uRes.y / 720.0;
	float hw = (kind == 0 ? uHw.y : uHw.x * t.y) * k * 0.5;
	hw = max(hw, 0.5);
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw; vKind = kind;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
HW_P = r'''// hw_mat (pixel): cápsula premultiplicada, con un poco de volumen. No emite luz: la recibe en comp.
in vec2 vLoc;
in float vLen;
in float vHw;
flat in int vKind;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float dist = length(vec2(vLoc.x - x, vLoc.y));
	float a = clamp(0.5 + vHw - dist, 0.0, 1.0);
	if (a < 0.002) discard;
	float t = 1.0 - clamp(abs(vLoc.y) / max(vHw, 0.5), 0.0, 1.0);
	// 0 cable, 1 soporte, 2 vidrio pintado de negro, 3 electrodo
	vec3 c = vKind == 0 ? vec3(0.14, 0.13, 0.12) : (vKind == 1 ? vec3(0.38, 0.38, 0.40) : (vKind == 2 ? vec3(0.035) : vec3(0.11, 0.10, 0.095)));
	c *= 0.7 + 0.6 * t;
	if (vKind == 2) c += 0.10 * smoothstep(0.55, 0.9, t);        // reflejo del vidrio pintado
	if (vKind == 3) c += 0.07 * step(0.6, fract(vLoc.x / max(vHw, 1.0))) * t;      // anillos del casquillo
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
'''

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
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
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.default = default
	if new:
		p.val = default
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	ps = pg.appendRGB(name, label=label) if p0 is None else list(p0.tuplet)
	for p, v in zip(ps, vals):
		p.default = v
		if p0 is None:
			p.val = v

pg = page('Tubes')
num(pg, 'f', 'Tubelength', 'Tube Length (px, 0 = off)', 260.0, 0.0, 1200.0, (True, False))
num(pg, 'f', 'Gap', 'Cut Gap (px)', 18.0, 4.0, 80.0, (True, False))
menu(pg, 'Cutstyle', 'Cut Style', [('paint', 'Painted Black'), ('gap', 'Gap')], 'paint')
toggle(pg, 'Openloops', 'Open Closed Loops', True)
toggle(pg, 'Double', 'Double Line', False)
num(pg, 'f', 'Doublegap', 'Double Offset (px)', 20.0, 4.0, 80.0, (True, False))
toggle(pg, 'Doublecolor', 'Double Second Color', True)
for n_ in ('Doublegap', 'Doublecolor'):
	getattr(comp.par, n_).enableExpr = 'me.par.Double'

pg = page('Mount')
toggle(pg, 'Caps', 'Electrodes', True)
toggle(pg, 'Jumps', 'Painted Jumps', True)
num(pg, 'f', 'Maxjump', 'Max Jump (px)', 70.0, 0.0, 300.0, (True, False))
toggle(pg, 'Supports', 'Supports', True)
num(pg, 'f', 'Supportspacing', 'Support Spacing (px)', 140.0, 30.0, 600.0, (True, False))
menu(pg, 'Cables', 'Cables', [('off', 'Off'), ('links', 'Between Letters'), ('drop', 'To Floor'), ('both', 'Both')], 'links')
num(pg, 'f', 'Cablesag', 'Cable Sag', 0.25, 0.0, 1.0, (True, False))
num(pg, 'f', 'Cablewidth', 'Cable Width (px)', 3.0, 0.5, 20.0, (True, False))
comp.par.Maxjump.enableExpr = 'me.par.Jumps'
comp.par.Supportspacing.enableExpr = 'me.par.Supports'
comp.par.Cablesag.enableExpr = "me.par.Cables in ('links', 'both')"
comp.par.Cablewidth.enableExpr = "me.par.Cables != 'off'"
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Mount', 'Color', 'Glow', 'Wall', 'Preview', 'About')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

code('engine', ENGINE, 0, 400)
code('ctl', CTL, 175, 400)
code('data_cb', DATA_CB, 350, 500)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('comp_pixel', COMP_P, 875, 500, 'glsl')
code('hw_vertex', HW_V, 1050, 500, 'glsl')
code('hw_pixel', HW_P, 1225, 500, 'glsl')

P = 'parent().par.'
setpar(comp.op('n_data'), 'const1name', 'nhw')

st = make(scriptTOP, 'hw_data', 350, -450)
for d in list(st.docked):
	d.destroy()
setpar(st, 'callbacks', 'data_cb')
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1024), ('resolutionh', 32), ('format', 'rgba32float'),
			   ('inputfiltertype', 'nearest')):
	setpar(st, n_, v_)
st.viewer = False

m = make(glslMAT, 'hw_mat', 525, -450)
for d in list(m.docked):
	d.destroy()
for n_, v_ in (('vdat', 'hw_vertex'), ('pdat', 'hw_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
			   ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(m, n_, v_)
m.seq.sampler.numBlocks = 1
setpar(m, 'sampler0name', 'sHw')
setpar(m, 'sampler0top', 'hw_data')
setpar(m, 'sampler0filter', 'nearest')

def vecs(o, items):
	o.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(o, 'vec%dname' % i, uname)
		for cn, e in zip('xyzw', exprs):
			setexpr(o, 'vec%dvalue%s' % (i, cn), e)

vecs(m, (('uRes', ("op('in1').width", "op('in1').height", "float(op('n_data')['nhw'])")),
		 ('uHw', (P + 'Width', P + 'Cablewidth'))))

tm = comp.op('tube_mat')
names = [getattr(tm.par, 'vec%dname' % i).eval() for i in range(tm.seq.vec.numBlocks)]
i = names.index('uDouble') if 'uDouble' in names else tm.seq.vec.numBlocks
tm.seq.vec.numBlocks = max(i + 1, tm.seq.vec.numBlocks)
setpar(tm, 'vec%dname' % i, 'uDouble')
setexpr(tm, 'vec%dvaluex' % i, 'int(' + P + 'Doublecolor)')

g = make(geometryCOMP, 'hw_geo', 700, -450)
for o in list(g.children):
	if o.name != 'quad':
		o.destroy()
q = make(rectangleSOP, 'quad', 0, 0, parent=g)
setpar(q, 'sizex', 1.0)
setpar(q, 'sizey', 1.0)
q.render = q.display = True
setpar(g, 'material', 'hw_mat')
setpar(g, 'instancing', True)
setpar(g, 'instancecountmode', 'manual')
setexpr(g, 'numinstances', "max(int(op('n_data')['nhw']), 1)")

rd = make(renderTOP, 'render_hw', 875, -450)
for n_, v_ in (('geometry', 'hw_geo'), ('camera', 'cam1'), ('lights', ''), ('bgcolora', 0.0), ('antialias', 'aa1'),
			   ('outputresolution', 'custom')):
	setpar(rd, n_, v_)
setexpr(rd, 'resolutionw', "op('in1').width")
setexpr(rd, 'resolutionh', "op('in1').height")
c = comp.op('comp')
if len(c.inputConnectors[4].connections if len(c.inputConnectors) > 4 else []) == 0:
	rd.outputConnectors[0].connect(c)

mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, hw=None, tried=False)
mod.retrace(comp)
print('build3: hecho', [x.owner.name for cn in c.inputConnectors for x in cn.connections])

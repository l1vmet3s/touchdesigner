# metroGEN — build4: cámara automática (Focus, Tour, Follow Train) con deslizamiento suave
# Ejecutar DENTRO del COMP DESPUÉS de build3 (re-ejecutar build1–build3 obliga a re-ejecutar build4: rehacen el util).
# Idempotente; conserva los valores del panel. No toca el shader.
#
#   Página Camera:
#   - Camera Mode Manual (como antes) / Focus (se acerca a un sitio: Focus On Interchange (de más a menos líneas),
#     Station o Line (la línea entera encuadrada) + Focus Index) / Tour (de sitio en sitio cada Tour Every beats del
#     reloj común: Travel Time, Zoom Out on Travel, Random / Sequential) / Follow Train (Follow Line / Train o Switch
#     Train cada N beats, Follow Zoom, Look Ahead, Rotate with Train).
#   - Place Zoom: zoom de una correspondencia o estación (una línea se encuadra sola).
#   - Camera Smooth: segundos que tarda en deslizarse a un sitio nuevo o al cambiar de modo (0 = salto).
#   - Zoom / Pan / Rotate se suman encima del modo.
#
#   cam_calc (Script CHOP: px, py, zoom, giro) → null_cam → uCam de draw_glsl. Solo cocina cada frame en Tour,
#   Follow o mientras se desliza. Datos nuevos de pack: comp.storage['metro_places'].

comp = me.parent()
TAG = 'build4'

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

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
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

for need in ('util', 'data', 'draw_glsl', 'null_beats', 'trains_calc', 'parexec'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1, build2 y build3)'.format(TAG, need)

# ---------------------------------------------------------------------------
# 1. Parámetros (página Camera)
# ---------------------------------------------------------------------------
pg = page('Camera')
menu(pg, 'Cameramode', 'Camera Mode', ['manual', 'focus', 'tour', 'follow'], ['Manual', 'Focus', 'Tour', 'Follow Train'],
	 'manual')
num(pg, 'f', 'Camsmooth', 'Camera Smooth', 0.4, 0.0, 3.0)
PLACES = (['inter', 'station', 'line'], ['Interchange', 'Station', 'Line'])
menu(pg, 'Focustarget', 'Focus On', PLACES[0], PLACES[1], 'inter')
num(pg, 'i', 'Focusindex', 'Focus Index', 1, 1, 64)
num(pg, 'f', 'Placezoom', 'Place Zoom', 3.0, 1.0, 12.0)
menu(pg, 'Tourplaces', 'Tour Places', PLACES[0] + ['all'], PLACES[1] + ['Interchanges + Lines'], 'inter')
EV = ['1', '2', '4', '8', '16', '32']
menu(pg, 'Tourevery', 'Tour Every (beats)', EV, EV, '8')
num(pg, 'f', 'Tourtravel', 'Travel Time', 0.4, 0.05, 1.0, (True, True))
num(pg, 'f', 'Tourbreath', 'Zoom Out on Travel', 0.3, 0.0, 1.0, (True, True))
menu(pg, 'Tourorder', 'Tour Order', ['random', 'sequential'], ['Random', 'Sequential'], 'random')
num(pg, 'i', 'Followline', 'Follow Line', 1, 1, 12, (True, True))
num(pg, 'i', 'Followtrain', 'Follow Train', 1, 1, 8, (True, True))
menu(pg, 'Followswitch', 'Switch Train (beats)', ['off'] + EV, ['Off'] + EV, 'off')
num(pg, 'f', 'Followzoom', 'Follow Zoom', 4.0, 1.0, 12.0)
num(pg, 'f', 'Lookahead', 'Look Ahead', 1.0, 0.0, 6.0)
toggle(pg, 'Followrotate', 'Rotate with Train', False)
M = 'me.par.Cameramode'
comp.par.Focustarget.enableExpr = M + " == 'focus'"
comp.par.Focusindex.enableExpr = M + " == 'focus'"
comp.par.Placezoom.enableExpr = M + " in ('focus', 'tour')"
for n_ in ('Tourplaces', 'Tourevery', 'Tourtravel', 'Tourbreath', 'Tourorder'):
	getattr(comp.par, n_).enableExpr = M + " == 'tour'"
for n_ in ('Followswitch', 'Followzoom', 'Lookahead', 'Followrotate'):
	getattr(comp.par, n_).enableExpr = M + " == 'follow'"
comp.par.Followline.enableExpr = M + " == 'follow' and me.par.Followswitch == 'off'"
comp.par.Followtrain.enableExpr = M + " == 'follow' and me.par.Followswitch == 'off'"
try:
	pg.sort('Cameramode', 'Camsmooth', 'Focustarget', 'Focusindex', 'Placezoom', 'Tourplaces', 'Tourevery', 'Tourtravel',
			'Tourbreath', 'Tourorder', 'Followline', 'Followtrain', 'Followswitch', 'Followzoom', 'Lookahead',
			'Followrotate', 'Zoom', 'Panx', 'Pany', 'Rotate', 'Margin')
except Exception as e:
	print('{}: AVISO, no pude ordenar Camera: {}'.format(TAG, e))
print('{}: parámetros OK'.format(TAG))

# ---------------------------------------------------------------------------
# 2. util: sitios (pack los guarda) y cámara (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build4: cámara ----\n'
UTIL4 = MARK + r'''
_PERM = {}

def _prim_at(p, s):
	"""Punto y ángulo de la tangente (hacia s creciente) en la posición s de una primitiva."""
	s0, s1 = p[6], p[7]
	h = 0.0 if s1 - s0 < 1e-9 else min(max((s - s0) / (s1 - s0), 0.0), 1.0)
	if p[0] == 0:
		return (p[2] + (p[4] - p[2]) * h, p[3] + (p[5] - p[3]) * h, math.atan2(p[5] - p[3], p[4] - p[2]))
	a = p[5] + p[8] * h
	return (p[2] + p[4] * math.cos(a), p[3] + p[4] * math.sin(a), a + (math.pi * 0.5 if p[8] > 0 else -math.pi * 0.5))

def store_places(comp, prims, stations, bb):
	"""Sitios para la cámara: correspondencias (de más a menos líneas), estaciones, líneas (caja) y la geometría por línea."""
	inter = []
	for s in stations:
		if s['kind'] == 1:
			p2 = s.get('p2', s['p'])
			inter.append(((s['p'][0] + p2[0]) * 0.5, (s['p'][1] + p2[1]) * 0.5, 0.0, 0.0, len(s.get('ls', []))))
	inter.sort(key=lambda t: (-t[4], t[0], t[1]))
	sts = sorted([(s['p'][0], s['p'][1], 0.0, 0.0, 1) for s in stations if s['kind'] in (0, 2)],
				 key=lambda t: (t[0], t[1]))
	geo = {}
	for p in prims:
		geo.setdefault(int(p[1]), []).append(tuple(float(v) for v in p))
	lines = []
	for k in sorted(geo):
		g = sorted(geo[k], key=lambda p: p[6])
		geo[k] = g
		xs, ys = [], []
		for p in g:
			for t in (0.0, 0.5, 1.0):
				x, y, _ = _prim_at(p, p[6] + t * (p[7] - p[6]))
				xs.append(x)
				ys.append(y)
		lines.append(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5,
					  (max(xs) - min(xs)) * 0.5, (max(ys) - min(ys)) * 0.5, 0))
	comp.store('metro_places', {'key': geom_key(comp), 'bb': tuple(float(v) for v in bb),
								'inter': inter, 'station': sts, 'line': lines, 'geo': geo})

def _places(comp):
	key = geom_key(comp)
	st = comp.fetch('metro_places', None, search=False)
	if not isinstance(st, dict) or st.get('key') != key:
		comp.op('data').cook(force=True)
		st = comp.fetch('metro_places', None, search=False)
	return st if isinstance(st, dict) else None

def _place_list(pl, kind):
	if pl is None:
		return []
	if kind == 'all':
		return pl['inter'] + pl['line']
	return pl.get(kind, [])

def _pzoom(pc, s0, w, h, zp):
	"""Zoom de un sitio: el de Place Zoom; una línea, encuadrada entera."""
	if pc[2] <= 0.0 and pc[3] <= 0.0:
		return zp
	z = min(w * 0.5 * s0 / (pc[2] * 1.15 + 0.5), h * 0.5 * s0 / (pc[3] * 1.15 + 0.5))
	return min(max(z, 1.0), 12.0)

def _tour_idx(seed, n, k, order):
	if order == 'sequential':
		return k % n
	c, j = divmod(k, n)
	key = (seed, n, c)
	pm = _PERM.get(key)
	if pm is None:
		pm = list(range(n))
		random.Random(seed * 977 + c * 31 + 5).shuffle(pm)
		if len(_PERM) > 256:
			_PERM.clear()
		_PERM[key] = pm
	return pm[j]

def line_point(pl, k, s):
	g = pl['geo'].get(k) if pl else None
	if not g:
		return None
	for p in g:
		if s <= p[7]:
			return _prim_at(p, s)
	return _prim_at(g[-1], s)

def cam_cook(sop):
	"""Cámara: centro (en fracción de la red), zoom y giro según Camera Mode, suavizada con Camera Smooth.
	Solo depende del tiempo en Tour / Follow o mientras se desliza hacia un sitio nuevo."""
	comp = sop.parent()
	sop.clear()
	sop.isTimeSlice = False
	sop.numSamples = 1
	pl = _places(comp)
	bb = pl['bb'] if pl else (0.0, 0.0, 1.0, 1.0)
	bcx, bcy = (bb[0] + bb[2]) * 0.5, (bb[1] + bb[3]) * 0.5
	bhx, bhy = max((bb[2] - bb[0]) * 0.5, 1e-3), max((bb[3] - bb[1]) * 0.5, 1e-3)
	w, h = canvas(comp)
	m = min(max(float(pv(comp, 'Margin', 0.06)), 0.0), 0.45)
	s0 = max(bhx * 2.0 / (w * (1.0 - 2.0 * m)), bhy * 2.0 / (h * (1.0 - 2.0 * m)))
	mode = pv(comp, 'Cameramode', 'manual')
	seed = int(pv(comp, 'Seed', 0))
	zp = float(pv(comp, 'Placezoom', 3.0))
	cx, cy, z, rot = bcx, bcy, 1.0, 0.0
	if mode == 'focus':
		L = _place_list(pl, pv(comp, 'Focustarget', 'inter'))
		if L:
			pc = L[(int(pv(comp, 'Focusindex', 1)) - 1) % len(L)]
			cx, cy, z = pc[0], pc[1], _pzoom(pc, s0, w, h, zp)
	elif mode == 'tour':
		L = _place_list(pl, pv(comp, 'Tourplaces', 'inter'))
		if L:
			b = float(comp.op('null_beats')['beats'].eval()) / max(float(pv(comp, 'Tourevery', '8')), 1e-3)
			k = int(math.floor(b))
			f = b - k
			order = pv(comp, 'Tourorder', 'random')
			pa = L[_tour_idx(seed, len(L), k - 1, order)]
			pb = L[_tour_idx(seed, len(L), k, order)]
			e = _ease(f / max(float(pv(comp, 'Tourtravel', 0.4)), 1e-3), True)
			za, zb = _pzoom(pa, s0, w, h, zp), _pzoom(pb, s0, w, h, zp)
			cx = pa[0] + (pb[0] - pa[0]) * e
			cy = pa[1] + (pb[1] - pa[1]) * e
			lz = math.log(za) + (math.log(zb) - math.log(za)) * e
			lz *= 1.0 - float(pv(comp, 'Tourbreath', 0.3)) * math.sin(math.pi * e)
			z = math.exp(lz)
	elif mode == 'follow':
		tc = comp.op('trains_calc')
		n = tc.numSamples
		tpl = min(max(int(pv(comp, 'Trainsperline', 2)), 1), TPL)
		nl = max(n // TPL, 1)
		sw = pv(comp, 'Followswitch', 'off')
		if sw != 'off':
			kk = int(math.floor(float(comp.op('null_beats')['beats'].eval()) / max(float(sw), 1e-3)))
			vis = tc['vis']
			cand = [j for j in range(n) if (j % TPL) < tpl and vis is not None and vis[j] > 0]
			idx = cand[random.Random(seed * 131 + kk * 7 + 3).randrange(len(cand))] if cand else 0
		else:
			ln = min(max(int(pv(comp, 'Followline', 1)) - 1, 0), nl - 1)
			idx = ln * TPL + min(max(int(pv(comp, 'Followtrain', 1)) - 1, 0), tpl - 1)
		if tc['s'] is not None and idx < n:
			pt = line_point(pl, idx // TPL, float(tc['s'][idx]))
			if pt is not None:
				x, y, a = pt
				if float(tc['dir'][idx]) < 0:
					a += math.pi
				la = float(pv(comp, 'Lookahead', 1.0))
				cx, cy = x + math.cos(a) * la, y + math.sin(a) * la
				z = float(pv(comp, 'Followzoom', 4.0))
				if pv(comp, 'Followrotate', False):
					rot = a
	# Zoom / Pan / Rotate del panel, encima del modo
	z *= max(float(pv(comp, 'Zoom', 1.0)), 1e-3)
	cx += float(pv(comp, 'Panx', 0.0)) * bhx
	cy += float(pv(comp, 'Pany', 0.0)) * bhy
	rot += math.radians(float(pv(comp, 'Rotate', 0.0)))
	tgt = [cx, cy, math.log(max(z, 1e-3)), rot]
	T = float(pv(comp, 'Camsmooth', 0.4))
	st = comp.fetch('cam_state', None, search=False)
	frame = None
	if T <= 0.0 or not isinstance(st, dict):
		cur = tgt
	else:
		c0 = st['cur']
		tgt[3] = c0[3] + ((tgt[3] - c0[3] + math.pi) % (2.0 * math.pi) - math.pi)   # giro por el lado corto
		diff = max(abs(tgt[0] - c0[0]) / bhx, abs(tgt[1] - c0[1]) / bhy, abs(tgt[2] - c0[2]), abs(tgt[3] - c0[3]))
		if diff < 2e-4:
			cur = tgt
		else:
			f = absTime.frame                       # solo mientras se desliza: así deja de cocinar al llegar
			lf = st.get('frame')
			df = 1 if lf is None or f < lf or f - lf > 30 else f - lf
			k = 1.0 - math.exp(-df / max(float(project.cookRate), 1.0) / T)
			cur = [c0[i] + (tgt[i] - c0[i]) * k for i in range(4)]
			frame = f
	comp.store('cam_state', {'cur': cur, 'frame': frame})
	for name, v in (('px', (cur[0] - bcx) / bhx), ('py', (cur[1] - bcy) / bhy), ('zoom', math.exp(cur[2])),
					('rot', cur[3])):
		sop.appendChan(name).vals = [float(v)]
	return
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
MARK2 = '\n# ---- build2: draw, tempo, estilos ----\n'
A_OLD = "\tstore_lines(comp, net, stations, Llen)\n"
A_NEW = A_OLD + "\tstore_places(comp, prims, stations, bb)\n"
head, b2 = txt.split(MARK2, 1)
if A_NEW not in b2:
	assert b2.count(A_OLD) == 1, '{}: no encuentro store_lines en el pack (¿build3?)'.format(TAG)
	b2 = b2.replace(A_OLD, A_NEW)
txt = head + MARK2 + b2
ut.text = txt.rstrip('\n') + '\n' + UTIL4

# ---------------------------------------------------------------------------
# 3. cam_calc → null_cam → uCam
# ---------------------------------------------------------------------------
CB = '''# cam_calc: centro, zoom y giro de la cámara (util.cam_cook)
def onSetupParameters(scriptOp):
	return
def onPulse(par):
	return
def onCook(scriptOp):
	op('util').module.cam_cook(scriptOp)
	return
'''
d = make(textDAT, 'cam_callbacks', 0, -1075)
d.par.language = 'python'
d.text = CB
cc = make(scriptCHOP, 'cam_calc', 0, -950)
for dd in list(cc.docked):
	if dd is not d:
		dd.destroy()
setpar(cc, 'callbacks', 'cam_callbacks')
nc = make(nullCHOP, 'null_cam', 175, -950)
connect(nc, 0, cc)

dg = comp.op('draw_glsl')
seq = dg.seq.vec
found = False
for n in range(seq.numBlocks):
	if getattr(dg.par, 'vec%dname' % n).eval() == 'uCam':
		for cn, ch in zip('xyzw', ('px', 'py', 'zoom', 'rot')):
			setexpr(dg, 'vec%dvalue%s' % (n, cn), "op('null_cam')['%s']" % ch)
		found = True
assert found, '{}: draw_glsl no tiene uCam'.format(TAG)

comp.op('data').cook(force=True)
cc.cook(force=True)
print('{}: hecho'.format(TAG), {k: round(nc[k].eval(), 3) for k in ('px', 'py', 'zoom', 'rot')},
	  {k: len(v) for k, v in (comp.fetch('metro_places', {}) or {}).items() if isinstance(v, list)})

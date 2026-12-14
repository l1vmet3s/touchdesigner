# floraGEN — build8: cámara que sigue el crecimiento y enfoca flores (fase 8). Ejecutar DENTRO del COMP después de build7.
# build8.py se monta desde build8_src.py + geo_script.py (bloque GEO) con assemble.py. Idempotente.
#
#   Camera Mode (página Camera):
#   - Manual: como hasta ahora (la planta entera encuadrada, Azimuth / Elevation / Spin / Zoom / Pan).
#   - Follow Growth: encuadra lo que ya ha crecido (empieza cerca de la base y se abre al crecer); Follow Window < 1 sigue
#     solo lo último que crece (la cámara sube con la punta). Follow Min Size: lo más cerca que llega.
#   - Focus Flower: primer plano de una flor (Focus Index, de izquierda a derecha) cuando ya ha nacido.
#   - Flower Tour: de flor en flor cada Tour Every beats, con el golpe del audio o los dos (Random sin repetir / Sequential).
#   Camera Smooth: segundos que tarda en deslizarse (0 = salto). Face Flower: gira la cámara hacia donde mira la flor.
#   Azimuth, Elevation, Spin y Pan actúan en todos los modos; Zoom, en Manual y Follow (en las flores manda Flower Zoom).

comp = me.parent()
P = 'parent().par.'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build8: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build8: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	q = getattr(comp.par, name, None)
	new = q is None
	if new:
		q = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	q.label = label
	q.normMin, q.normMax = lo, hi
	q.min, q.max = lo, hi
	q.clampMin, q.clampMax = clamp
	q.default = default
	if new:
		q.val = default
	return q

def pmenu(pg, name, label, names, labels, default):
	q = getattr(comp.par, name, None)
	old = None
	if q is None:
		q = pg.appendMenu(name, label=label)[0]
	else:
		old = str(q.eval())
	q.menuNames, q.menuLabels = names, labels
	q.label = label
	q.default = default
	q.val = old if old in names else default
	return q

# ---------------------------------------------------------------------------
# 1. Parámetros (Camera)
# ---------------------------------------------------------------------------
pc = page('Camera')
pmenu(pc, 'Cameramode', 'Camera Mode', ['manual', 'follow', 'focus', 'tour'],
	  ['Manual', 'Follow Growth', 'Focus Flower', 'Flower Tour'], 'manual')
num(pc, 'Camsmooth', 'Camera Smooth (s)', 0.6, 0.0, 4.0, (True, False))
num(pc, 'Followwindow', 'Follow Window', 1.0, 0.05, 1.0, (True, True))
num(pc, 'Followmin', 'Follow Min Size', 0.25, 0.05, 1.0, (True, True))
num(pc, 'Focusindex', 'Focus Index', 1, 1, 32, (True, False), kind='Int')
num(pc, 'Flowerzoom', 'Flower Zoom', 1.0, 0.3, 4.0, (True, False))
num(pc, 'Faceflower', 'Face Flower', 0.0, 0.0, 1.0, (True, True))
EV = ['1', '2', '4', '8', '16', '32']
pmenu(pc, 'Tourevery', 'Tour Every (beats)', EV, EV, '4')
pmenu(pc, 'Tourtrigger', 'Tour On', ['beat', 'hit', 'both'], ['Beat', 'Audio Hit', 'Beat + Audio Hit'], 'beat')
pmenu(pc, 'Tourorder', 'Tour Order', ['random', 'sequential'], ['Random', 'Sequential'], 'random')
M = "me.par.Cameramode.eval()"
comp.par.Camsmooth.enableExpr = M + " != 'manual'"
comp.par.Followwindow.enableExpr = M + " == 'follow'"
comp.par.Followmin.enableExpr = M + " == 'follow'"
comp.par.Focusindex.enableExpr = M + " == 'focus'"
for n in ('Flowerzoom', 'Faceflower'):
	comp.par[n].enableExpr = M + " in ('focus', 'tour')"
for n in ('Tourevery', 'Tourtrigger', 'Tourorder'):
	comp.par[n].enableExpr = M + " == 'tour'"
order = ['Cameramode', 'Camsmooth', 'Followwindow', 'Followmin', 'Focusindex', 'Flowerzoom', 'Faceflower', 'Tourevery',
		 'Tourtrigger', 'Tourorder']
names = []
for q in pc.pars:
	if q.tupletName not in names:
		names.append(q.tupletName)
try:
	pc.sort(*(order + [n for n in names if n not in order]))
except Exception as e:
	print('build8: AVISO, no pude ordenar Camera:', e)

# ---------------------------------------------------------------------------
# 2. util: encuadre por marco (centro, radio, medio alto) y objetivo de la cámara automática
# ---------------------------------------------------------------------------
MARK = '# ---- fase 8: cámara ----'
UTIL8 = MARK + '''
_CAM = {}


def full_frame(comp):
	"""La planta entera (como hasta ahora): centro, radio horizontal y medio alto."""
	cx, cz, rad = info(comp, 'cx'), info(comp, 'cz'), max(0.05, info(comp, 'rad', 0.5))
	y0, y1 = info(comp, 'ymin'), info(comp, 'ymax', 1.0)
	return (cx, (y0 + y1) * 0.5, cz, rad, (y1 - y0) * 0.5)


def cam_frame(comp, az_deg, el_deg, fr, full, own=False):
	"""Cámara que encuadra el marco fr; near / far con la planta entera dentro (para los primeros planos).
	own: el marco ya trae su zoom (Flower Zoom): Zoom y Pan no actúan."""
	p = comp.par
	px, py = (0.0, 0.0) if own else (p.Panx.eval(), p.Pany.eval())
	a, e = math.radians(az_deg), math.radians(el_deg)
	d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
	r = (math.cos(a), 0.0, -math.sin(a))
	u = (d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0])
	c = (fr[0], fr[1], fr[2])
	rad, hh = max(fr[3], 1e-4), max(fr[4], 1e-4)
	hx = rad
	hy = hh * math.cos(e) + rad * abs(math.sin(e))
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = 1.0 if own else max(0.05, p.Zoom.eval())
	margin = 1.12
	R = math.sqrt(rad * rad + hh * hh) + 0.01
	Rf = math.sqrt(full[3] * full[3] + full[4] * full[4]) + 0.01
	off = math.sqrt(sum((c[i] - full[i]) ** 2 for i in range(3)))
	span = 2.5 * max(R, Rf) + off
	if p.Projection.eval() == 'ortho':
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		t = [c[i] + r[i] * px * ow * 0.5 + u[i] * py * oh * 0.5 for i in range(3)]
		dist = 4.0 * max(R, Rf) + off
		return [t[i] + d[i] * dist for i in range(3)], t, ow, max(0.01, dist - span), dist + span, True
	th = math.tan(math.radians(p.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(hx / th, hy / tv) * margin / zoom + rad * 0.5
	t = [c[i] + r[i] * px * dist * th + u[i] * py * dist * tv for i in range(3)]
	return ([t[i] + d[i] * dist for i in range(3)], t, 2.0 * dist * th, max(min(0.01, dist * 0.2), dist - span),
			dist + span, False)


_clock_on3 = clock_on


def clock_on(comp):
	"""El reloj a tempo también con Flower Tour a beats (si no, se queda quieto)."""
	p = comp.par
	return _clock_on3(comp) or (p.Cameramode.eval() == 'tour' and p.Tourtrigger.eval() != 'hit')


def cam_auto(comp):
	return comp.par.Cameramode.eval() != 'manual'


def cam(comp):
	"""(posición, objetivo, orthowidth, near, far, orto): Manual como siempre; los demás, el marco de cam_calc."""
	p = comp.par
	az, el = float(p.Azimuth.eval()), float(p.Elevation.eval())
	if float(p.Spin.eval()) != 0.0:
		az += chan(comp, 'null_spin')
	full = full_frame(comp)
	fr = full
	own = False
	if cam_auto(comp):
		cc = comp.op('cam_calc')
		try:
			v = [float(cc[k].eval()) for k in ('cx', 'cy', 'cz', 'rad', 'hh', 'daz', 'del')]
			if v[3] > 0.0:
				fr = tuple(v[:5])
				az += v[5]
				el = min(max(el + v[6], -60.0), 85.0)
		except Exception:
			fr = full
			own = False
	return cam_frame(comp, az, el, fr, full, own)


def _geo(comp):
	g = comp.op('geo_script')
	try:
		return g.module.current(comp)
	except Exception:
		return None


def _box(a):
	"""Marco de unos puntos (x, y, z, b): centro, radio horizontal, medio alto."""
	x0, x1 = float(a[:, 0].min()), float(a[:, 0].max())
	z0, z1 = float(a[:, 2].min()), float(a[:, 2].max())
	y0, y1 = float(a[:, 1].min()), float(a[:, 1].max())
	cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
	rad = float(np.max(np.hypot(a[:, 0] - cx, a[:, 2] - cz)))
	return [cx, (y0 + y1) * 0.5, cz, rad, (y1 - y0) * 0.5]


def _flowers(res, g):
	"""Flores ya abiertas (nacimiento por debajo del crecimiento), de izquierda a derecha."""
	poi = res.get('poi') or [] if res else []
	return [f for f in poi if f[7] < g - 0.02]


def tour_step(comp):
	"""Nº de paso del Tour: beats / Every, golpes o los dos (sin audio, a beats)."""
	p = comp.par
	m = p.Tourtrigger.eval()
	a = comp.op('audiomod')
	live = a is not None and a.module.hits_live(comp)
	if m in ('hit', 'both') and not live:
		m = 'beat'
	n = 0
	if m in ('beat', 'both'):
		n += int(math.floor(chan(comp, 'null_beats') / max(float(p.Tourevery.eval()), 1.0)))
	if m in ('hit', 'both'):
		try:
			n += int(a.module.hit_count(comp))
		except Exception:
			pass
	return n


def _tour_pick(comp, st, step, n):
	"""Flor del paso: Sequential = paso mod n; Random = otra distinta de la anterior."""
	if comp.par.Tourorder.eval() == 'sequential':
		return step % n
	if st.get('tour_step') == step and st.get('tour_n') == n:
		return st['tour_k']
	prev = st.get('tour_k', -1)
	h = ((step * 2654435761 + int(comp.par.Seed.eval()) * 97) % 1000003) / 1000003.0
	k = int(h * n) if prev < 0 or prev >= n or n < 2 else (prev + 1 + int(h * (n - 1))) % n
	st.update({'tour_step': step, 'tour_n': n, 'tour_k': k})
	return k


def cam_goal(comp, st):
	"""Marco objetivo (cx, cy, cz, rad, hh) y giro hacia la flor (daz, del) del modo actual."""
	p = comp.par
	mode = p.Cameramode.eval()
	full = list(full_frame(comp))
	res = _geo(comp)
	try:
		g = float(comp.op('anim')['grow'].eval())
	except Exception:
		g = 1.0
	H = max(full[4] * 2.0, 1e-3)
	if mode == 'follow' or (mode in ('focus', 'tour') and not _flowers(res, g)):
		fp = np.asarray(res.get('fpts') or [], dtype=np.float64).reshape(-1, 4) if res else np.zeros((0, 4))
		if len(fp) < 2:
			return full, 0.0, 0.0
		b = fp[:, 3]
		hi = int(np.searchsorted(b, g, side='right'))
		W = float(p.Followwindow.eval()) if mode == 'follow' else 1.0
		lo = int(np.searchsorted(b, g - W, side='left')) if W < 0.999 else 0
		if hi - lo < 2:                                         # aún no hay nada: la base de lo primero que nace
			lo, hi = 0, min(len(fp), max(2, hi))
		fr = _box(fp[lo:hi])
		mn = float(p.Followmin.eval()) * H * 0.5
		fr[3], fr[4] = max(fr[3], mn), max(fr[4], mn)
		return fr, 0.0, 0.0
	fl = _flowers(res, g)
	if mode == 'focus':
		k = (max(int(p.Focusindex.eval()), 1) - 1) % len(fl)
	else:
		k = _tour_pick(comp, st, tour_step(comp), len(fl))
	f = fl[k]
	# Flower Zoom manda en las flores: el Zoom general (el de la planta entera) se compensa
	s = 0.7 * f[6] * max(float(p.Zoom.eval()), 0.05) / max(float(p.Flowerzoom.eval()), 0.05)
	fr = [f[0], f[1], f[2], s, s]
	w = float(p.Faceflower.eval())
	daz = dele = 0.0
	if w > 0.0:
		ax = f[3:6]
		af = math.degrees(math.atan2(ax[0], ax[2]))
		ef = math.degrees(math.asin(min(max(ax[1], -1.0), 1.0)))
		az0, el0 = float(p.Azimuth.eval()), float(p.Elevation.eval())
		daz = ((af - az0 + 180.0) % 360.0 - 180.0) * w
		dele = (min(max(ef, -20.0), 75.0) - el0) * w
	return fr, daz, dele


def cam_calc(scriptOp):
	"""Script CHOP cam_calc: marco objetivo suavizado (Camera Smooth). Solo lee el tiempo fuera de Manual."""
	comp = scriptOp.parent()
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	keys = ('cx', 'cy', 'cz', 'rad', 'hh', 'daz', 'del')
	if not cam_auto(comp):
		for k in keys:
			scriptOp.appendChan(k)[0] = 0.0
		_CAM.pop(comp.path, None)
		return
	st = _CAM.setdefault(comp.path, {})
	fr, daz, dele = cam_goal(comp, st)
	goal = list(fr) + [daz, dele]
	fnow = absTime.frame
	T = float(comp.par.Camsmooth.eval())
	cur = st.get('cur')
	if cur is None or T <= 0.0:
		cur = goal
	else:
		dt = max(fnow - st.get('f', fnow), 0) / max(project.cookRate, 1.0)
		k = 1.0 - math.exp(-dt / max(T / 3.0, 1e-3))          # ~95 % en Camera Smooth segundos
		# radio y alto en escala logarítmica (acercarse y alejarse a la misma velocidad)
		nxt = [cur[i] + (goal[i] - cur[i]) * k for i in range(7)]
		for i in (3, 4):
			nxt[i] = math.exp(math.log(max(cur[i], 1e-5)) + (math.log(max(goal[i], 1e-5)) - math.log(max(cur[i], 1e-5))) * k)
		cur = nxt
	st['cur'], st['f'] = cur, fnow
	for k_, v in zip(keys, cur):
		scriptOp.appendChan(k_)[0] = v
	return
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL8.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL8
if 'import numpy as np' not in ut.text:
	ut.text = 'import numpy as np' + chr(10) + ut.text

CC = '''# cam_calc: marco de la cámara automática (util.cam_calc). Fuera de Manual cocina cada frame (lee el tiempo).
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cam_calc(scriptOp)
	return
'''
cam1 = comp.op('cam1')
ccd = make(textDAT, 'cam_calc_script', cam1.nodeX - 350, cam1.nodeY + 300)
ccd.par.language = 'python'
ccd.text = CC
cc = make(scriptCHOP, 'cam_calc', cam1.nodeX - 175, cam1.nodeY + 300)
setpar(cc, 'callbacks', 'cam_calc_script')
for d in list(cc.docked):
	if d is not ccd:
		d.destroy()

GEO = '''__GEO_SCRIPT__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Modulate: los números nuevos que solo lee la cámara, y las lecturas del util por val()
# ---------------------------------------------------------------------------
am = comp.op('audiomod')
if am is not None:
	q = comp.par.M1target
	tl = list(zip(q.menuNames, q.menuLabels))
	have = set(x[0] for x in tl)
	for key, lab in (('flowerzoom', 'Camera · Flower Zoom'), ('followwindow', 'Camera · Follow Window'),
					 ('faceflower', 'Camera · Face Flower')):
		if key not in have:
			tl.append((key, lab))
	for i in range(1, 7):
		mt = comp.par['M%dtarget' % i]
		v = mt.eval()
		mt.menuNames, mt.menuLabels = [x[0] for x in tl], [x[1] for x in tl]
		mt.val = v
	print('build8:', am.module.relink(comp))

# ---------------------------------------------------------------------------
# 4. Comprobación
# ---------------------------------------------------------------------------
comp.op('geo_data').cook(force=True)
cc.cook(force=True)
comp.op('null_out').cook(force=True)
bad = [(o.name, o.errors()) for o in comp.findChildren() if o.errors()]
print('build8: OK' if not bad else 'build8: ERRORES %s' % bad)

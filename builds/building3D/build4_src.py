# building3D — build4: crecimiento y cámara animada (fase 4). Ejecutar DENTRO del COMP después de build3. Idempotente.
#
#   Grow (página nueva): el edificio se construye con un fader Build o en bucle a tempo (crece, se queda, se deshace;
#        Reroll Each Cycle = otro edificio en cada vuelta). Modos: Rise (planta a planta, con tapa), Emerge (sale del
#        suelo), Drop (los volúmenes caen y rebotan), Assemble (llegan deslizándose) y Sketch (se dibujan las líneas y
#        después se rellena). Todo en los vertex shaders: mover el fader no recalcula la geometría.
#   Camera: Motion Static / Orbit / Crane / Fly-by / Tour (paradas en puntos del edificio con deslizamiento), Speed,
#        Period, Glide, Tour Zoom y Follow Growth (el encuadre sigue a lo construido).
#   anim (Script CHOP): cámara + valores del crecimiento, una vez por frame solo si algo se mueve.
#   Reloj común de la librería (libclock) con Sync = Timeline; Manual con su BPM.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, i, src):
	dst.inputConnectors[i].connect(src)

def snapshot(names):
	saved = {}
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None and not p.readOnly and p.style not in ('Pulse', 'Momentary'):
			saved[n] = (p.mode, p.expr, p.val)
	return saved

def snapshot_pages(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	p = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def pmenu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: Grow (nueva) y Camera (ampliada)
# ---------------------------------------------------------------------------
CAM_NEW = ('Motion', 'Speed', 'Period', 'Glide', 'Tourzoom', 'Followgrowth')
saved = snapshot_pages(('Grow',))
saved.update(snapshot(CAM_NEW))
for pg in list(comp.customPages):
	if pg.name == 'Grow':
		pg.destroy()
for n in CAM_NEW:
	p = getattr(comp.par, n, None)
	if p is not None:
		try:
			p.destroy()
		except Exception as e:
			print('build4: AVISO, no se pudo quitar', n, e)

GMODES = ['rise', 'emerge', 'drop', 'assemble', 'sketch']
pg = comp.appendCustomPage('Grow')
pmenu(pg, 'Growmode', 'Mode', GMODES, ['Rise (Floor by Floor)', 'Emerge (from the Ground)', 'Drop', 'Assemble', 'Sketch (Lines, then Fill)'], 'rise')
num(pg, 'Build', 'Build', 1.0, 0, 1, (True, True))
pmenu(pg, 'Growtrigger', 'Trigger', ['manual', 'loop'], ['Manual (Build)', 'Loop (Beats)'], 'manual')
pmenu(pg, 'Growtime', 'Grow Time (beats)', ['1', '2', '4', '8', '16', '32', '64'], ['1', '2', '4', '8', '16', '32', '64'], '16')
pmenu(pg, 'Growhold', 'Hold (beats)', ['0', '1', '2', '4', '8', '16', '32'], ['0', '1', '2', '4', '8', '16', '32'], '8')
pmenu(pg, 'Growout', 'Out', ['reverse', 'cut'], ['Reverse', 'Cut'], 'reverse')
toggle(pg, 'Reroll', 'Reroll Each Cycle', False)
toggle(pg, 'Wholefloors', 'Whole Floors', False)
num(pg, 'Stagger', 'Stagger', 0.7, 0, 1, (True, True))
num(pg, 'Overshoot', 'Overshoot', 0.4, 0, 1, (True, False))
pmenu(pg, 'Sync', 'Sync', ['timeline', 'manual'], ['Timeline', 'Manual'], 'timeline')
num(pg, 'Bpm', 'BPM (Manual)', 120, 40, 240, (True, False))
pg.appendPulse('Resync', label='Resync')

pc = page('Camera')
MOTIONS = ['static', 'orbit', 'crane', 'flyby', 'tour']
pmenu(pc, 'Motion', 'Motion', MOTIONS, ['Static', 'Orbit', 'Crane', 'Fly-by', 'Close-up Tour'], 'static')
num(pc, 'Speed', 'Speed (° per beat)', 1.0, -10, 10, (False, False))
pmenu(pc, 'Period', 'Period (beats)', ['4', '8', '16', '32', '64', '128'], ['4', '8', '16', '32', '64', '128'], '16')
num(pc, 'Glide', 'Glide (beats)', 2.0, 0, 16, (True, False))
num(pc, 'Tourzoom', 'Tour Zoom', 2.0, 1, 6, (True, False))
toggle(pc, 'Followgrowth', 'Follow Growth', True)
restore(saved)
rb = getattr(comp.par, 'Rebuildmode', None)                # en Building: cómo se rehace la geometría al cambiar un par
if rb is None:
	rb = pmenu(page('Building'), 'Rebuildmode', 'Rebuild', ['smooth', 'instant'], ['Smooth (background)', 'Instant'], 'smooth')

P_ = "me.par."
comp.par.Build.enableExpr = "me.par.Growtrigger.eval() == 'manual'"
for n in ('Growtime', 'Growhold', 'Growout', 'Reroll'):
	comp.par[n].enableExpr = "me.par.Growtrigger.eval() == 'loop'"
comp.par.Wholefloors.enableExpr = "me.par.Growmode.eval() in ('rise', 'sketch')"
comp.par.Stagger.enableExpr = "me.par.Growmode.eval() in ('drop', 'assemble')"
comp.par.Overshoot.enableExpr = "me.par.Growmode.eval() in ('drop', 'assemble')"
comp.par.Bpm.enableExpr = "me.par.Sync.eval() == 'manual'"
comp.par.Speed.enableExpr = "me.par.Motion.eval() in ('orbit', 'crane', 'tour')"
comp.par.Period.enableExpr = "me.par.Motion.eval() in ('crane', 'flyby', 'tour')"
comp.par.Glide.enableExpr = "me.par.Motion.eval() == 'tour'"
comp.par.Tourzoom.enableExpr = "me.par.Motion.eval() == 'tour'"

# ---------------------------------------------------------------------------
# 2. Reloj común, util (cámara animada y crecimiento) y anim (Script CHOP)
# ---------------------------------------------------------------------------
LIBCLOCK = '''__LIBCLOCK__'''
lcd = make(textDAT, 'libclock', -950, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

MARK = '# ---- fase 4: crecimiento y cámara ----'
UTIL4 = MARK + '''
GMODES = ['rise', 'emerge', 'drop', 'assemble', 'sketch']


def tempo_bps(comp):
	if comp.par.Sync.eval() == 'manual':
		return max(float(comp.par.Bpm.eval()), 1.0) / 60.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


def grow_loop(comp):
	return comp.par.Growtrigger.eval() == 'loop'


def clock_on(comp):
	"""¿Hace falta el reloj de beats? Si no, anim no lee el tiempo y no se recalcula cada frame."""
	return grow_loop(comp) or comp.par.Motion.eval() in ('crane', 'flyby', 'tour')


def orbit_rate(comp):
	"""Grados por segundo del giro integrado (Orbit, Crane y Tour); 0 = vuelve al Azimuth."""
	if comp.par.Motion.eval() not in ('orbit', 'crane', 'tour'):
		return 0.0
	return float(comp.par.Speed.eval()) * tempo_bps(comp)


def chan(comp, name, default=0.0):
	n = comp.op(name)
	try:
		return float(n[0].eval()) if n is not None and n.numChans else default
	except Exception:
		return default


def grow_value(comp, beats):
	"""(Build efectivo 0..1, nº de ciclo). Loop: crece en Grow Time, se queda Hold y sale (Reverse) o se corta."""
	p = comp.par
	if not grow_loop(comp):
		return min(max(float(p.Build.eval()), 0.0), 1.0), 0
	G = float(p.Growtime.eval())
	H = float(p.Growhold.eval())
	O = G if p.Growout.eval() == 'reverse' else 0.0
	L = max(G + H + O, 0.25)
	ph = beats - math.floor(beats / L) * L
	cyc = int(math.floor(beats / L))
	if ph < G:
		b = ph / G
	elif ph < G + H:
		b = 1.0
	else:
		b = 1.0 - (ph - G - H) / max(O, 1e-6)
	return min(max(b, 0.0), 1.0), cyc


def _hash(j, k):
	x = math.sin(j * 12.9898 + k * 78.233 + 0.5) * 43758.5453
	return x - math.floor(x)


def pois(comp):
	t = comp.op('geo_poi')
	out = []
	if t is None:
		return out
	for r in t.rows():
		try:
			out.append((float(r[0].val), float(r[1].val), float(r[2].val)))
		except Exception:
			pass
	return out


def tour_stop(comp, j, pts):
	n = len(pts)
	s = int(comp.par.Seed.eval())
	idx = (7919 * j + s * 31) % n
	z = float(comp.par.Tourzoom.eval()) * (0.8 + 0.4 * _hash(j, 1))
	return pts[idx], z, (_hash(j, 2) - 0.5) * 110.0, (_hash(j, 3) - 0.5) * 30.0


def tour(comp, beats):
	"""Paradas cada Period beats en puntos del edificio (alternos, sin repetir seguidos), deslizando en Glide."""
	pts = pois(comp)
	if not pts:
		return None
	every = max(float(comp.par.Period.eval()), 0.25)
	k = int(math.floor(beats / every))
	t = (beats - k * every) / max(float(comp.par.Glide.eval()), 1e-3)
	t = min(max(t, 0.0), 1.0)
	s = t * t * (3.0 - 2.0 * t)
	a, b = tour_stop(comp, k - 1, pts), tour_stop(comp, k, pts)
	F = [a[0][i] + (b[0][i] - a[0][i]) * s for i in range(3)]
	z = math.exp(math.log(a[1]) + (math.log(b[1]) - math.log(a[1])) * s)
	return F, z, a[2] + (b[2] - a[2]) * s, a[3] + (b[3] - a[3]) * s


def frame_cam(comp, az, el, ortho, zoom, panx, pany, focus=None, ytop=None):
	"""Como cam(): encuadre de la caja (o de lo construido hasta ytop) y, con focus, centrado en ese punto."""
	d, r, u = basis(az, el)
	lo = [info(comp, k, -1.0) for k in ('minx', 'miny', 'minz')]
	hi = [info(comp, k, 1.0) for k in ('maxx', 'maxy', 'maxz')]
	if ytop is not None:
		hi[1] = max(lo[1] + 0.3 * (hi[1] - lo[1]), min(hi[1], ytop + 2.0))
	c = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
	R = max(1.0, 0.5 * math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3))))
	corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
	q = [(dot([k[i] - c[i] for i in range(3)], r), dot([k[i] - c[i] for i in range(3)], u),
		  dot([k[i] - c[i] for i in range(3)], d)) for k in corners]
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = max(0.05, zoom)
	margin = 1.12
	xm = (min(k[0] for k in q) + max(k[0] for k in q)) * 0.5
	ym = (min(k[1] for k in q) + max(k[1] for k in q)) * 0.5
	if ortho:
		hx = max(abs(k[0] - xm) for k in q)
		hy = max(abs(k[1] - ym) for k in q)
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		if focus is not None:
			t = [focus[i] + r[i] * panx * ow * 0.5 + u[i] * pany * oh * 0.5 for i in range(3)]
		else:
			t = [c[i] + r[i] * (xm + panx * ow * 0.5) + u[i] * (ym + pany * oh * 0.5) for i in range(3)]
		dist = 4.0 * R
		pos = [t[i] + d[i] * dist for i in range(3)]
		return pos, t, ow, max(0.1, dist - 2.5 * R), dist + 2.5 * R, True, ow / max(1, w)
	th = math.tan(math.radians(comp.par.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(max(k[2] + abs(k[0] - xm) / th * margin, k[2] + abs(k[1] - ym) / tv * margin) for k in q) / zoom
	if focus is not None:
		t = [focus[i] + r[i] * panx * dist * th + u[i] * pany * dist * tv for i in range(3)]
	else:
		t = [c[i] + r[i] * (xm + panx * dist * th) + u[i] * (ym + pany * dist * tv) for i in range(3)]
	pos = [t[i] + d[i] * dist for i in range(3)]
	return pos, t, 2.0 * dist * th, max(0.1, dist - 2.5 * R), dist + 2.5 * R, False, 2.0 * th / max(1, w)


def anim(comp):
	"""Cámara y crecimiento de este frame (lo lee el Script CHOP anim)."""
	p = comp.par
	beats = chan(comp, 'null_beats') if clock_on(comp) else 0.0
	b, cyc = grow_value(comp, beats)
	mode = GMODES.index(p.Growmode.eval()) + 1 if p.Growmode.eval() in GMODES else 1
	top = max(info(comp, 'maxy', 1.0), 1.0)
	gm = p.Growmode.eval()
	ytop = None
	if p.Followgrowth.eval() and b < 0.9999:
		if gm == 'rise' or gm == 'emerge':
			ytop = b * top
		elif gm == 'sketch':
			ytop = min(1.0, b / 0.6) * top
	az, el, ortho = view_angles(comp)
	zoom, panx, pany = float(p.Zoom.eval()), float(p.Panx.eval()), float(p.Pany.eval())
	m = p.Motion.eval()
	per = max(float(p.Period.eval()), 0.25)
	focus = None
	if m in ('orbit', 'crane', 'tour'):
		az += chan(comp, 'null_orbit')
	if m == 'crane':
		s = 0.5 - 0.5 * math.cos(2.0 * math.pi * beats / per)
		el = 3.0 + s * (min(max(el, 40.0) + 20.0, 85.0) - 3.0)
		zoom *= 1.0 + 0.25 * math.sin(math.pi * s)
	elif m == 'flyby':
		s = (beats / per - math.floor(beats / per)) * 2.0 - 1.0
		az += 40.0 * s
		panx -= 1.5 * s
		zoom *= 1.2
	elif m == 'tour':
		tr = tour(comp, beats)
		if tr is not None:
			focus, zf, daz, dl = tr
			az += daz
			el = min(max(el + dl, 2.0), 85.0)
			zoom *= zf
			ytop = None
	pos, t, ow, near, far, orto, pxw = frame_cam(comp, az, el, ortho, zoom, panx, pany, focus, ytop)
	x0, x1 = info(comp, 'minx', -1.0), info(comp, 'maxx', 1.0)
	z0, z1 = info(comp, 'minz', -1.0), info(comp, 'maxz', 1.0)
	return {'cpx': pos[0], 'cpy': pos[1], 'cpz': pos[2], 'ctx': t[0], 'cty': t[1], 'ctz': t[2],
			'ow': ow, 'near': near, 'far': far, 'ortho': 1.0 if orto else 0.0, 'pxw': pxw,
			'gmode': 0.0 if b >= 0.9999 else float(mode), 'gb': b, 'gstag': float(p.Stagger.eval()),
			'gover': float(p.Overshoot.eval()), 'gtop': top, 'gfh': float(p.Floorheight.eval()),
			'gwhole': 1.0 if p.Wholefloors.eval() else 0.0, 'gn': info(comp, 'parts', 1.0),
			'gcx': 0.5 * (x0 + x1), 'gcz': 0.5 * (z0 + z1), 'gr': 0.5 * math.hypot(x1 - x0, z1 - z0),
			'grp': info(comp, 'rp', 0.0),
			'cycle': float(cyc) if (grow_loop(comp) and p.Reroll.eval()) else 0.0}
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección: las de fases siguientes se quedan detrás
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL4.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL4
U = "op('util').module."

# reloj: Speed CHOP (Manual) o el reloj común (Timeline) → null_beats; giro integrado → null_orbit
br = make(constantCHOP, 'beat_rate', -950, -300)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "%stempo_bps(parent()) if %sclock_on(parent()) else 0.0" % (U, U))
bs = make(speedCHOP, 'beat_speed', -775, -300)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', -775, -425)
setpar(bl, 'const0name', 'beats')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), %sclock_on(parent()))" % U)
bw = make(switchCHOP, 'beat_src', -600, -300)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', -425, -300)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

orr = make(constantCHOP, 'orbit_rate', -950, -550)
setpar(orr, 'const0name', 'deg')
setexpr(orr, 'const0value', U + 'orbit_rate(parent())')
osp = make(speedCHOP, 'orbit_speed', -775, -550)
connect(osp, 0, orr)
setpar(osp, 'limittype', 'loop')
setpar(osp, 'min', 0.0)
setpar(osp, 'max', 360.0)
setexpr(osp, 'reset', "op('orbit_rate')[0] == 0")
no_ = make(nullCHOP, 'null_orbit', -600, -550)
connect(no_, 0, osp)
setpar(no_, 'cooktype', 'always')

gs = make(tableDAT, 'grow_state', -600, 150)
if gs.numRows < 1:
	gs.appendRow(['0'])
gs[0, 0] = '0'
gp = make(tableDAT, 'geo_poi', -600, 0)

ANIM = '''# anim: cámara y crecimiento de este frame (util.anim). Solo se recalcula cada frame si lee el reloj.
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	vals = op('util').module.anim(scriptOp.parent())
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	for k, v in vals.items():
		scriptOp.appendChan(k)[0] = v
	return
'''
asd = make(textDAT, 'anim_script', -425, -425)
asd.par.language = 'python'
asd.text = ANIM
an = make(scriptCHOP, 'anim', -250, -300)
setpar(an, 'callbacks', 'anim_script')
for d in list(an.docked):
	if d is not asd:
		d.destroy()

CE = '''# cycle_exec: Reroll Each Cycle → nº de ciclo en grow_state (geo_data se recalcula una vez por ciclo)
def onValueChange(channel, sampleIndex, val, prev):
	t = op('grow_state')
	v = str(int(round(val)))
	if t[0, 0].val != v:
		t[0, 0] = v
	return


def onOffToOn(channel, sampleIndex, val, prev):
	return


def whileOn(channel, sampleIndex, val, prev):
	return


def onOnToOff(channel, sampleIndex, val, prev):
	return


def whileOff(channel, sampleIndex, val, prev):
	return
'''
ce = make(chopexecuteDAT, 'cycle_exec', -250, -425)
ce.text = CE
setpar(ce, 'chop', 'anim')
setpar(ce, 'channel', 'cycle')
setpar(ce, 'valuechange', True)
setpar(ce, 'offtoon', False)
setpar(ce, 'ontooff', False)
setpar(ce, 'active', True)

GE = '''# grow_exec: Resync del reloj (Timeline: común a la librería; Manual: el propio)
def onPulse(par):
	if par.name == 'Resync':
		if parent().par.Sync.eval() == 'timeline':
			op('libclock').module.resync()
		else:
			op('beat_speed').par.resetpulse.pulse()
	return


def onValueChange(par, prev):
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
ge = make(parameterexecuteDAT, 'grow_exec', -950, 750)
ge.text = GE
setpar(ge, 'op', '..')
setpar(ge, 'pars', 'Resync')
setpar(ge, 'onpulse', True)
setpar(ge, 'valuechange', False)
setpar(ge, 'active', True)

GP = '''# geo_poll: solo encendido mientras la geometría se calcula en segundo plano (geo_script lo enciende y lo apaga)
def onFrameStart(frame):
	op('geo_script').module.poll(me.parent())
	return
'''
gpl = make(executeDAT, 'geo_poll', -775, 150)
gpl.text = GP
setpar(gpl, 'framestart', True)
setpar(gpl, 'active', False)

# ---------------------------------------------------------------------------
# 3. Geometría v4 (volúmenes para el crecimiento, puntos de la Tour, Reroll por ciclo)
# ---------------------------------------------------------------------------
GEO = '''__GEO__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 4. Shaders: crecimiento en los dos vertex; Emerge recorta bajo el suelo en el pixel
# ---------------------------------------------------------------------------
GROW = '''// ---- crecimiento (común a relleno y aristas) ----
uniform vec4 uGrow;     // x = modo (0 entero, 1 Rise, 2 Emerge, 3 Drop, 4 Assemble, 5 Sketch), y = Build, z = Stagger, w = Overshoot
uniform vec4 uGrow2;    // x = alto total, y = alto de planta, z = Whole Floors, w = nº de volúmenes
uniform vec4 uGrow3;    // xy = centro (x, z), z = radio, w = fila de los volúmenes en sGeo
float GrowH(float b)
{
	if (b >= 0.9999) return 1e6;
	float H = b * uGrow2.x * 1.0002;
	if (uGrow2.z > 0.5) H = floor(H / max(uGrow2.y, 0.1) + 1e-3) * uGrow2.y;
	return H;
}
float PartT(vec4 pd)
{
	float n = max(uGrow2.w, 1.0), S = clamp(uGrow.z, 0.0, 1.0);
	float dur = 1.0 / (1.0 + S * (n - 1.0));
	return clamp((uGrow.y - pd.y * S * dur) / dur, 0.0, 1.0);
}
float EaseBack(float t, float o)
{
	float c1 = 1.70158 * o, u = t - 1.0;
	return 1.0 + (c1 + 1.0) * u * u * u + c1 * u * u;
}
// P: recortado a lo construido (Rise / Sketch: lo ven las ventanas); off: desplazamiento (no lo ven). false = no se ve
bool Grow(inout vec3 P, out vec3 off, int part, float minY, int elem, bool fillPass)
{
	off = vec3(0.0);
	int m = int(uGrow.x + 0.5);
	if (m == 0) return true;
	if (uGrow.y <= 0.0) return false;
	vec4 pd = texelFetch(sGeo, ivec2(part, int(uGrow3.w + 0.5)), 0);
	if (m == 1 || (m == 5 && fillPass))
	{
		float b = m == 5 ? clamp((uGrow.y - 0.55) / 0.45, 0.0, 1.0) : uGrow.y;
		if (b <= 0.0) return false;
		float H = GrowH(b);
		if (pd.x > H - 1e-3) return false;
		bool shell = elem == 0 || elem == 1 || elem == 4 || elem == 6;
		if (!shell && minY > H - 1e-3) return false;
		P.y = min(P.y, H);
		return true;
	}
	if (m == 2)
	{
		off.y = -(1.0 - uGrow.y) * uGrow2.x * 1.02;
		return true;
	}
	if (m == 3 || m == 4)
	{
		float t = PartT(pd);
		if (t <= 0.0) return false;
		if (m == 3)
		{
			float d = t < 0.75 ? 1.0 - (t / 0.75) * (t / 0.75) : uGrow.w * 0.12 * sin(3.14159 * (t - 0.75) / 0.25);
			off.y = d * (uGrow2.x * 1.3 + 10.0);
		}
		else
		{
			float e = EaseBack(t, uGrow.w);
			vec2 dv = pd.zw - uGrow3.xy;
			dv = dot(dv, dv) > 1e-4 ? normalize(dv) : vec2(1.0, 0.0);
			off.xz = dv * (1.0 - e) * uGrow3.z * 2.2;
			off.y = (1.0 - e) * uGrow3.z * 0.4;
		}
	}
	return true;
}
'''

FILL_V = '''// fill_mat (vertex): una instancia = un lote de 256 triángulos; el molde da (esquina, nº en el lote)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de vértices (Rv), y = nº de triángulos, z = triángulos por lote
''' + GROW + '''
out vec3 vNrm;          // normal en el mundo
out vec3 vPos;          // posición en el mundo (recortada por Rise, sin los desplazamientos)
out float vU;           // metros a lo largo del muro
out float vYw;          // altura final (Emerge recorta bajo el suelo)
flat out vec4 vF;       // elemento, código de ventana, bahía (m), color
void main()
{
	vec3 t = TDPos();
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.z + 0.5) + int(t.y + 0.5);
	int Rv = int(uGeo.x + 0.5);
	int vi = 3 * i + k;
	ivec2 c = ivec2(vi % 1024, vi / 1024);
	vec4 P = texelFetch(sGeo, c, 0);
	vec4 N = texelFetch(sGeo, c + ivec2(0, Rv), 0);
	vec4 A = texelFetch(sGeo, c + ivec2(0, 2 * Rv), 0);
	float minY = P.y;
	int gm = int(uGrow.x + 0.5);
	if (gm == 1 || gm == 5)
		for (int j = 0; j < 3; j++)
		{
			int vj = 3 * i + j;
			minY = min(minY, texelFetch(sGeo, ivec2(vj % 1024, vj / 1024), 0).y);
		}
	vec3 Q = P.xyz, off;
	bool vis = Grow(Q, off, int(N.w + 0.5), minY, int(P.w + 0.5), true);
	if (i >= int(uGeo.y + 0.5) || !vis)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vNrm = vPos = vec3(0.0);
		vU = vYw = 0.0;
		vF = vec4(0.0);
		return;
	}
	vNrm = N.xyz;
	vPos = Q;
	vU = A.x;
	vF = vec4(P.w, A.y, A.z, A.w);
	vec3 Wp = Q + off;
	vYw = Wp.y;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(Wp, 1.0));
}
'''

EDGE_V = '''// edges_mat (vertex): una instancia = una arista; tira ensanchada en px de pantalla.
// Tipo 0 = viva (siempre), 1 = de superficie curva (solo si es silueta: sus dos caras miran a lados distintos),
// 2 = línea de planta (Floor Lines). Crecimiento como el relleno; Sketch dibuja cada arista desde abajo.
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = Rv, y = Re, z = nº de aristas, w = Floor Lines
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (px), z = orto, w = px en el mundo
uniform vec4 uRes;
''' + GROW + '''
out vec2 vData;         // x = px de través (con signo), y = medio ancho
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int i = TDInstanceID();
	int Rv = int(uGeo.x + 0.5), Re = int(uGeo.y + 0.5);
	ivec2 ci = ivec2(i % 1024, 3 * Rv + i / 1024);
	vec4 A = texelFetch(sGeo, ci, 0);
	vec4 B = texelFetch(sGeo, ci + ivec2(0, Re), 0);
	vec4 N1 = texelFetch(sGeo, ci + ivec2(0, 2 * Re), 0);
	vec3 N2 = texelFetch(sGeo, ci + ivec2(0, 3 * Re), 0).xyz;
	int kind = int(A.w + 0.5);
	int gm = int(uGrow.x + 0.5);
	vec3 a = A.xyz, b = B.xyz, oa, ob;
	float minY = min(a.y, b.y);
	bool vis = Grow(a, oa, int(B.w + 0.5), minY, int(N1.w + 0.5), false);
	vis = vis && Grow(b, ob, int(B.w + 0.5), minY, int(N1.w + 0.5), false);
	a += oa;
	b += ob;
	if (gm == 2 && vis)
	{
		if (a.y < 0.0 && b.y < 0.0) vis = false;
		else if (a.y < 0.0) a = mix(a, b, -a.y / (b.y - a.y));
		else if (b.y < 0.0) b = mix(b, a, -b.y / (a.y - b.y));
	}
	if (gm == 5 && vis)
	{
		float s = clamp(uGrow.y / 0.6, 0.0, 1.0);
		float key = clamp(minY / max(uGrow2.x, 1.0), 0.0, 1.0) * 0.8 + 0.2 * fract(sin(float(i) * 12.9898) * 43758.5453);
		float e = clamp((s * 1.3 - key) / 0.3, 0.0, 1.0);
		if (e <= 0.0) vis = false;
		if (a.y > b.y) { vec3 sw = a; a = b; b = sw; }
		b = mix(a, b, e);
	}
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(a, 1.0);
	vec4 vb = C * vec4(b, 1.0);
	bool ortho = uEdge.z > 0.5;
	bool hide = !vis || i >= int(uGeo.z + 0.5) || uEdge.x <= 0.0 || (kind == 2 && uGeo.w < 0.5);
	if (kind == 1)
	{
		vec3 toCam = ortho ? vec3(0.0, 0.0, 1.0) : -0.5 * (va.xyz + vb.xyz);
		float f1 = dot(mat3(C) * N1.xyz, toCam), f2 = dot(mat3(C) * N2, toCam);
		if (f1 * f2 > 0.0)
			hide = true;
	}
	if (hide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	// sesgo hacia la cámara en el espacio de la cámara, en px a la distancia de cada extremo
	float pa = ortho ? uEdge.w : uEdge.w * max(-va.z, 0.01);
	float pb = ortho ? uEdge.w : uEdge.w * max(-vb.z, 0.01);
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * pa * uEdge.y;
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * pb * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uEdge.x * 0.5 + 1.0;
	vec4 c0 = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * side * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	gl_Position = c0;
	vData = vec2(side * hw, hw);
}
'''
comp.op('fill_mat_vertex').text = FILL_V
comp.op('edges_mat_vertex').text = EDGE_V

fp = comp.op('fill_mat_pixel')
ft = fp.text
n_ok = 0
if 'in float vYw;' not in ft:
	if 'in vec3 vPos;' in ft:
		ft = ft.replace('in vec3 vPos;', 'in vec3 vPos;' + chr(10) + 'in float vYw;' + chr(10) + 'uniform vec4 uGrow;      // x = modo (2 = Emerge: nada bajo el suelo)', 1)
		n_ok += 1
else:
	n_ok += 1
DISC = '	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0) discard;'
if DISC not in ft:
	if 'TDCheckDiscard();' in ft:
		ft = ft.replace('TDCheckDiscard();', 'TDCheckDiscard();' + chr(10) + DISC, 1)
		n_ok += 1
else:
	n_ok += 1
fp.text = ft
if n_ok != 2:
	print('build4: AVISO, fill_mat_pixel: %d/2 cambios' % n_ok)

def set_uniform(m, uname, exprs):
	"""Crea o actualiza un bloque de la página Vectors por nombre (sin tocar los demás)."""
	idx = None
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			idx = i
			break
	if idx is None:
		idx = m.seq.vec.numBlocks
		m.seq.vec.numBlocks = idx + 1
		setpar(m, 'vec%dname' % idx, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(m.par, 'vec%dvalue%s' % (idx, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			pv.expr = e
			pv.mode = ParMode.EXPRESSION

A_ = "op('anim')['%s']"
GROW_U = [('uGrow', tuple(A_ % c for c in ('gmode', 'gb', 'gstag', 'gover'))),
		  ('uGrow2', tuple(A_ % c for c in ('gtop', 'gfh', 'gwhole', 'gn'))),
		  ('uGrow3', tuple(A_ % c for c in ('gcx', 'gcz', 'gr', 'grp')))]
for mn in ('fill_mat', 'edges_mat'):
	for uname, ex in GROW_U:
		set_uniform(comp.op(mn), uname, ex)
em = comp.op('edges_mat')
for i in range(em.seq.vec.numBlocks):
	if getattr(em.par, 'vec%dname' % i).eval() == 'uEdge':
		setexpr(em, 'vec%dvaluez' % i, A_ % 'ortho')
		setexpr(em, 'vec%dvaluew' % i, A_ % 'pxw')

# ---------------------------------------------------------------------------
# 5. Cámara desde anim
# ---------------------------------------------------------------------------
tg = comp.op('cam_target')
cam = comp.op('cam1')
for i, a in enumerate('xyz'):
	setexpr(tg, 't' + a, A_ % ('ct' + a))
	setexpr(cam, 't' + a, A_ % ('cp' + a))
setexpr(cam, 'projection', "'ortho' if op('anim')['ortho'] > 0.5 else 'perspective'")
setexpr(cam, 'orthowidth', A_ % 'ow')
setexpr(cam, 'near', A_ % 'near')
setexpr(cam, 'far', A_ % 'far')

comp.op('geo_data').cook(force=True)
an.cook(force=True)
gi = comp.op('geo_info')
print('build4: OK  tris=%s edges=%s parts=%s pois=%d' % (gi['tris', 1], gi['edges', 1], gi['parts', 1], comp.op('geo_poi').numRows))

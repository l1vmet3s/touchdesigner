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
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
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
GEO = '''# geo_script: el edificio entero en numpy → textura geo_data (rgba32f, 1024 texels por fila).
# Solo cocina al cambiar un par de las páginas Building / Facade / Roof / Extras (los lee con .eval() durante el cook).
#
# Filas:  [0, Rv) vértices del relleno: xyz + elemento (0 muro con ventanas, 1 cubierta, 2 losa de balcón,
#                 3 barandilla, 4 lama, 5 banda de forjado, 6 muro liso)
#                 7 objeto de azotea / columna, 8 placa solar, 9 detalle: tuberías, depósitos, antena)
#         [Rv, 2Rv) normales: xyz + nº de volumen
#         [2Rv, 3Rv) fachada: u (m a lo largo del muro), código de ventana (+16 = planta baja comercial),
#                 ancho de bahía (m), color (1–8)
#         [3Rv + 0·Re, +Re) aristas, extremo A: xyz + tipo (0 = viva, 1 = solo silueta, 2 = línea de planta)
#         [3Rv + 1·Re, +Re) extremo B: xyz + nº de volumen
#         [3Rv + 2·Re, +Re) normal de la cara 1 · [3Rv + 3·Re, +Re) normal de la cara 2
# Triángulos sin índices (3 vértices seguidos). Las aristas de superficies curvas solo se dibujan en la silueta.
# Las ventanas no son geometría: el pixel shader las dibuja por SDF en metros desde (u, y) y la bahía.
import math
import random
import numpy as np

W = 1024
SHAPES = ['box', 'chamfer', 'rounded', 'round', 'oval', 'l', 'curved']
PRESETS = ['random', 'slab', 'tower', 'podium', 'twin', 'stepped', 'ziggurat', 'curved', 'cluster']
ROLE = {'main': 0, 'core': 1, 'podium': 2, 'crown': 3, 'bridge': 4, 'tower': 5, 'annex': 6}
WINDOWS = ['punched', 'ribbon', 'tall', 'square', 'round', 'arch', 'curtain']    # código = índice + 1 (0 = sin ventanas)
SLOT = {'main': 1, 'crown': 1, 'core': 2, 'annex': 2, 'tower': 3, 'bridge': 3, 'podium': 4}
E_WALL, E_ROOF, E_SLAB, E_RAIL, E_FIN, E_BAND, E_PLAIN = range(7)
UP, DN = (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return

def rows(n):
	return max(1, -(-n // W))


# ---------------------------------------------------------------------------
# Plantas (huellas): lista de puntos (x, z) con área positiva y si cada vértice es liso (curva) o vivo
# ---------------------------------------------------------------------------
def _area(pts):
	a = 0.0
	n = len(pts)
	for i in range(n):
		x0, z0 = pts[i]
		x1, z1 = pts[(i + 1) % n]
		a += x0 * z1 - x1 * z0
	return a * 0.5


def _arc(cx, cz, rx, rz, a0, a1, n):
	return [(cx + rx * math.cos(a), cz + rz * math.sin(a)) for a in np.linspace(a0, a1, n)]


def footprint(shape, w, d, sp):
	hw, hd = w * 0.5, d * 0.5
	if shape == 'chamfer':
		c = min(hw, hd) * sp['cf']
		pts = [(-hw + c, -hd), (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd), (-hw + c, hd), (-hw, hd - c), (-hw, -hd + c)]
		sm = [False] * 8
	elif shape == 'rounded':
		r = min(hw, hd) * sp['rr']
		pts = []
		for (sx, sz, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
			pts += _arc(sx * (hw - r), sz * (hd - r), r, r, math.radians(a0), math.radians(a0 + 90), 7)
		sm = [True] * len(pts)
	elif shape in ('round', 'oval'):
		rx, rz = (min(hw, hd), min(hw, hd)) if shape == 'round' else (hw, hd)
		n = 48
		pts = [(rx * math.cos(a), rz * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]
		sm = [True] * n
	elif shape == 'l':
		cw, cd = w * sp['la'], d * sp['lb']
		pts = [(-hw, -hd), (hw, -hd), (hw, hd - cd), (hw - cw, hd - cd), (hw - cw, hd), (-hw, hd)]
		sm = [False] * 6
	elif shape == 'curved':
		s = math.radians(sp['span'])
		ro = w / (2.0 * math.sin(s * 0.5))
		ri = max(ro - d, ro * 0.3)
		a0, a1 = -math.pi / 2 - s / 2, -math.pi / 2 + s / 2
		n = 24
		outer = _arc(0, 0, ro, ro, a0, a1, n)
		inner = _arc(0, 0, ri, ri, a1, a0, n)
		pts = outer + inner
		sm = [0 < k < n - 1 for k in range(n)] * 2
		xs = [p[0] for p in pts]
		zs = [p[1] for p in pts]
		ox, oz = (min(xs) + max(xs)) * 0.5, (min(zs) + max(zs)) * 0.5
		pts = [(x - ox, z - oz) for x, z in pts]
	else:
		pts = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
		sm = [False] * 4
	if _area(pts) < 0:
		pts = pts[::-1]
		sm = sm[::-1]
	return pts, sm


def triangulate(pts):
	"""Ear clipping para polígonos simples con área positiva (plantas en L, curvas…)."""
	idx = list(range(len(pts)))
	tris = []

	def cross(o, a, b):
		return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

	guard = 0
	while len(idx) > 3 and guard < 10000:
		guard += 1
		n = len(idx)
		cut = False
		for k in range(n):
			i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
			a, b, c = pts[i0], pts[i1], pts[i2]
			if cross(a, b, c) <= 1e-9:
				continue
			inside = False
			for j in idx:
				if j in (i0, i1, i2):
					continue
				p = pts[j]
				if cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0:
					inside = True
					break
			if inside:
				continue
			tris.append((i0, i1, i2))
			idx.pop(k)
			cut = True
			break
		if not cut:
			break                                              # degenerado: abanico con lo que queda
	for k in range(1, len(idx) - 1):
		tris.append((idx[0], idx[k], idx[k + 1]))
	return tris


# ---------------------------------------------------------------------------
# Malla
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Malla y primitivas
# ---------------------------------------------------------------------------
class Mesh:
	def __init__(self):
		self.vp, self.vn, self.va = [], [], []
		self.ea, self.eb, self.n1, self.n2 = [], [], [], []
		self.reps = []                                         # (plantilla, alturas): lo que se repite planta a planta

	def repeat(self, tmpl, ys):
		"""Copia una plantilla hecha a y = 0 en cada altura de ys (con numpy al empaquetar)."""
		if ys and tmpl.vp:
			self.reps.append((tmpl, list(ys)))

	def arrays(self):
		out = []
		for name in ('vp', 'vn', 'va', 'ea', 'eb', 'n1', 'n2'):
			parts = [np.asarray(getattr(self, name), dtype=np.float32).reshape(-1, 4)]
			for t, ys in self.reps:
				a = np.asarray(getattr(t, name), dtype=np.float32).reshape(-1, 4)
				r = np.tile(a, (len(ys), 1))
				if name in ('vp', 'ea', 'eb'):
					r[:, 1] += np.repeat(np.asarray(ys, dtype=np.float32), len(a))
				parts.append(r)
			out.append(np.concatenate(parts, axis=0))
		return out

	def tri(self, ps, ns, elem, part, attrs):
		for p, n, a in zip(ps, ns, attrs):
			self.vp.append((p[0], p[1], p[2], elem))
			self.vn.append((n[0], n[1], n[2], part))
			self.va.append(a)

	def quad(self, a, b, c, d, na, nb, nc, nd, elem, part, aa, ab, ac, ad):
		self.tri((a, b, c), (na, nb, nc), elem, part, (aa, ab, ac))
		self.tri((a, c, d), (na, nc, nd), elem, part, (aa, ac, ad))

	def edge(self, a, b, kind, part, na, nb, elem=0):
		self.ea.append((a[0], a[1], a[2], kind))
		self.eb.append((b[0], b[1], b[2], part))
		self.n1.append((na[0], na[1], na[2], elem))
		self.n2.append((nb[0], nb[1], nb[2], 0.0))


def _nrm(x, z):
	l = math.hypot(x, z) or 1.0
	return (x / l, 0.0, z / l)


def seg_normals(pts, closed):
	n = len(pts)
	m = n if closed else n - 1
	out = []
	for i in range(m):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		out.append(_nrm(zb - za, -(xb - xa)))                 # hacia fuera (polígono con área positiva)
	return out


def vert_normal(i, seg, sm, segn, closed, n):
	"""Normal del vértice i para la cara del segmento seg: media si el vértice es liso (curva)."""
	if sm[i] and (closed or 0 < i < n - 1):
		a, b = segn[(i - 1) % len(segn)], segn[i % len(segn)]
		return _nrm(a[0] + b[0], a[2] + b[2])
	return segn[seg]


def offset(pts, closed, d, segn):
	"""Desplaza la línea d metros hacia fuera (inglete limitado)."""
	if d == 0:
		return list(pts)
	n = len(pts)
	out = []
	for i in range(n):
		if closed or 0 < i < n - 1:
			a, b = segn[(i - 1) % len(segn)], segn[i % len(segn)]
			m = _nrm(a[0] + b[0], a[2] + b[2])
			c = max(0.35, m[0] * a[0] + m[2] * a[2])
			out.append((pts[i][0] + m[0] * d / c, pts[i][1] + m[2] * d / c))
		else:
			s = segn[0] if i == 0 else segn[-1]
			out.append((pts[i][0] + s[0] * d, pts[i][1] + s[2] * d))
	return out


def arclen(pts, closed):
	u = [0.0]
	n = len(pts)
	m = n if closed else n - 1
	for i in range(m):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		u.append(u[-1] + math.hypot(xb - xa, zb - za))
	return u                                                   # len = segmentos + 1


def runs(sm):
	"""Tramos de muro entre vértices vivos: [(índices, cerrado)]. Sin vértices vivos, un tramo cerrado."""
	n = len(sm)
	hard = [i for i in range(n) if not sm[i]]
	if not hard:
		return [(list(range(n)), True)]
	out = []
	for k, h in enumerate(hard):
		nxt = hard[(k + 1) % len(hard)]
		idx = [h]
		j = h
		while True:
			j = (j + 1) % n
			idx.append(j)
			if j == nxt:
				break
		out.append((idx, False))
	return out


def sub_polyline(pts, u, s0, s1):
	"""Trozo de una polilínea (con su longitud acumulada u) entre s0 y s1 metros."""
	def at(s):
		for k in range(len(u) - 1):
			if s <= u[k + 1] or k == len(u) - 2:
				t = (s - u[k]) / max(1e-6, u[k + 1] - u[k])
				a, b = pts[k], pts[k + 1]
				return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), k
		return pts[-1], len(u) - 2
	p0, k0 = at(s0)
	p1, k1 = at(s1)
	return [p0] + [pts[k] for k in range(k0 + 1, k1 + 1)] + [p1]


def prism(mesh, pts, sm, y0, y1, part, slot, elem=E_PLAIN, cap=E_ROOF, wcode=0, bay_t=0.0, floors=None,
		  under=False, bottom=False, bbox=None):
	"""Volumen extruido de una planta cerrada. Con wcode, los muros llevan (u, bahía) por tramo para las ventanas.
	floors = (lista de y) para las líneas de planta."""
	n = len(pts)
	segn = seg_normals(pts, True)
	uv = [None] * n                                            # (u inicio, u fin, bahía) por segmento
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx]
		u = arclen(poly, closed)
		L = u[-1]
		bay = L / max(1, round(L / bay_t)) if bay_t > 0 else 1.0
		nseg = len(idx) if closed else len(idx) - 1
		for k in range(nseg):
			uv[idx[k]] = (u[k], u[k + 1], bay)
	for i in range(n):
		j = (i + 1) % n
		(xa, za), (xb, zb) = pts[i], pts[j]
		na = vert_normal(i, i, sm, segn, True, n)
		nb = vert_normal(j, i, sm, segn, True, n)
		u0, u1, bay = uv[i]
		A0, B0, B1, A1 = (xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)
		a0, a1 = (u0, wcode, bay, slot), (u1, wcode, bay, slot)
		mesh.quad(A0, B0, B1, A1, na, nb, nb, na, elem, part, a0, a1, a1, a0)
		mesh.edge(A0, A1, 1 if sm[i] else 0, part, segn[i - 1], segn[i], elem)
		mesh.edge(A1, B1, 0, part, segn[i], UP, elem)
		mesh.edge(A0, B0, 0, part, segn[i], DN, elem)
		for y in floors or ():
			mesh.edge((xa, y, za), (xb, y, zb), 2, part, segn[i], segn[i], elem)
	ca = (0.0, 0, 1.0, slot)
	for (a, b, c) in triangulate(pts):
		mesh.tri([(pts[k][0], y1, pts[k][1]) for k in (a, b, c)], (UP, UP, UP), cap, part, (ca, ca, ca))
		if under or bottom:
			mesh.tri([(pts[k][0], y0, pts[k][1]) for k in (a, c, b)], (DN, DN, DN), cap, part, (ca, ca, ca))
	if bbox is not None:
		for x, z in pts:
			bbox[0] = min(bbox[0], x); bbox[3] = max(bbox[3], x)
			bbox[2] = min(bbox[2], z); bbox[5] = max(bbox[5], z)
		bbox[1] = min(bbox[1], y0); bbox[4] = max(bbox[4], y1)


def band(mesh, P, closed, sm, o1, o2, y0, y1, part, slot, elem):
	"""Franja pegada a una línea de fachada, de o1 a o2 metros hacia fuera (losa de balcón, barandilla, banda)."""
	n = len(P)
	segn = seg_normals(P, closed)
	A = offset(P, closed, o1, segn)
	B = offset(P, closed, o2, segn)
	ub = arclen(B, closed)
	m = len(segn)
	inv = lambda v: (-v[0], -v[1], -v[2])
	for i in range(m):
		j = (i + 1) % n
		ni, nj = vert_normal(i, i, sm, segn, closed, n), vert_normal(j, i, sm, segn, closed, n)
		ai, aj = (ub[i], 0, 1.0, slot), (ub[i + 1], 0, 1.0, slot)
		Bi0, Bj0, Bj1, Bi1 = (B[i][0], y0, B[i][1]), (B[j][0], y0, B[j][1]), (B[j][0], y1, B[j][1]), (B[i][0], y1, B[i][1])
		Ai0, Aj0, Aj1, Ai1 = (A[i][0], y0, A[i][1]), (A[j][0], y0, A[j][1]), (A[j][0], y1, A[j][1]), (A[i][0], y1, A[i][1])
		mesh.quad(Bi0, Bj0, Bj1, Bi1, ni, nj, nj, ni, elem, part, ai, aj, aj, ai)
		mesh.quad(Ai1, Bi1, Bj1, Aj1, UP, UP, UP, UP, elem, part, ai, ai, aj, aj)
		mesh.quad(Ai0, Aj0, Bj0, Bi0, DN, DN, DN, DN, elem, part, ai, aj, aj, ai)
		mesh.edge(Bi1, Bj1, 0, part, segn[i], UP, elem)
		rail = elem == E_RAIL                                  # barandilla: solo el borde de arriba por fuera (la losa ya dibuja el resto)
		if not rail:
			mesh.edge(Bi0, Bj0, 0, part, segn[i], DN, elem)
			mesh.edge(Ai1, Aj1, 0, part, inv(segn[i]) if o1 > 0 else segn[i], UP, elem)
		if o1 > 0:
			mesh.quad(Ai0, Aj0, Aj1, Ai1, inv(ni), inv(nj), inv(nj), inv(ni), elem, part, ai, aj, aj, ai)
			if not rail:
				mesh.edge(Ai0, Aj0, 0, part, inv(segn[i]), DN, elem)
		else:
			mesh.edge(Ai0, Aj0, 0, part, segn[i], DN, elem)
	for i in range(n):
		inner = closed or 0 < i < n - 1
		s0, s1 = segn[(i - 1) % m], segn[min(i, m - 1)]
		kind = 1 if (inner and sm[i]) else 0
		mesh.edge((B[i][0], y0, B[i][1]), (B[i][0], y1, B[i][1]), kind, part, s0, s1, elem)
		if o1 > 0 and elem != E_RAIL:
			mesh.edge((A[i][0], y0, A[i][1]), (A[i][0], y1, A[i][1]), kind, part, inv(s0), inv(s1), elem)
	if not closed:                                              # tapas de los extremos
		for i, sgn in ((0, -1.0), (n - 1, 1.0)):
			s = segn[0] if i == 0 else segn[-1]
			t = (-s[2] * sgn, 0.0, s[0] * sgn)                  # normal de la tapa: ± tangente
			a = (ub[i], 0, 1.0, slot)
			c0, c1 = (A[i][0], y0, A[i][1]), (B[i][0], y0, B[i][1])
			c2, c3 = (B[i][0], y1, B[i][1]), (A[i][0], y1, A[i][1])
			mesh.quad(c0, c1, c2, c3, t, t, t, t, elem, part, a, a, a, a)
			mesh.edge(c3, c2, 0, part, t, UP, elem)
			mesh.edge(c0, c1, 0, part, t, DN, elem)
			if o1 > 0:
				mesh.edge(c0, c3, 0, part, t, s, elem)


def box_at(mesh, p, t, nrm, along, out0, out1, y0, y1, part, slot, elem):
	"""Caja pequeña orientada: centro p en la fachada, tangente t, normal nrm; 'along' de ancho, de out0 a out1 fuera."""
	h = along * 0.5
	pts = [(p[0] - t[0] * h + nrm[0] * out0, p[1] - t[2] * h + nrm[2] * out0),
		   (p[0] + t[0] * h + nrm[0] * out0, p[1] + t[2] * h + nrm[2] * out0),
		   (p[0] + t[0] * h + nrm[0] * out1, p[1] + t[2] * h + nrm[2] * out1),
		   (p[0] - t[0] * h + nrm[0] * out1, p[1] - t[2] * h + nrm[2] * out1)]
	if _area(pts) < 0:
		pts = pts[::-1]
	prism(mesh, pts, [False] * 4, y0, y1, part, slot, elem=elem, cap=elem)


def point_on(poly, u, s):
	"""Punto, tangente y normal (hacia fuera) a s metros de una polilínea."""
	for k in range(len(u) - 1):
		if s <= u[k + 1] or k == len(u) - 2:
			t = (s - u[k]) / max(1e-6, u[k + 1] - u[k])
			a, b = poly[k], poly[k + 1]
			tx, tz = b[0] - a[0], b[1] - a[1]
			l = math.hypot(tx, tz) or 1.0
			return (a[0] + tx * t, a[1] + tz * t), (tx / l, 0.0, tz / l), (tz / l, 0.0, -tx / l)
	return poly[-1], (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)

def compose(p):
	rng = random.Random(p['seed'] * 7919 + 17)
	F, Wd, Dp = p['floors'], p['w'], p['d']
	cx, sb = p['complexity'], p['setbacks']
	ch = p['chances']
	ms = []

	def sp():
		return {'cf': rng.uniform(0.18, 0.4), 'rr': rng.uniform(0.25, 0.7), 'la': rng.uniform(0.35, 0.6),
				'lb': rng.uniform(0.35, 0.6), 'span': rng.uniform(45, 110)}

	def pick(allowed=None):
		opts = [(s, ch[s]) for s in SHAPES if (allowed is None or s in allowed) and ch[s] > 0]
		tot = sum(w for _, w in opts)
		if tot <= 0:
			return 'box'
		r = rng.random() * tot
		for s, w in opts:
			r -= w
			if r <= 0:
				return s
		return opts[-1][0]

	def M(shape, x, z, w, d, f0, f1, role='main', rot=0.0, under=False):
		if f1 <= f0 or w <= 0.5 or d <= 0.5:
			return None
		m = {'shape': shape, 'x': x, 'z': z, 'w': w, 'd': d, 'f0': f0, 'f1': f1, 'role': role, 'rot': rot, 'under': under, 'sp': sp()}
		ms.append(m)
		return m

	def tower(x, z, w, d, f0, f1, shape=None, crowns=True):
		"""Torre con remates que se retranquean (según Setbacks)."""
		shape = shape or pick()
		nc = 0
		if crowns and rng.random() < sb:
			nc = 1 + int(rng.random() * sb * 2.99)
		cf = [max(1, int(round((f1 - f0) * rng.uniform(0.06, 0.14)))) for _ in range(nc)]
		top = f1 - sum(cf)
		if top - f0 < 2:
			cf, top = [], f1
		M(shape, x, z, w, d, f0, top, 'main' if f0 == 0 else 'tower')
		f, k = top, rng.uniform(0.72, 0.86)
		for c in cf:
			w, d = w * k, d * k
			M(shape if shape != 'l' else 'box', x, z, w, d, f, f + c, 'crown')
			f += c

	def core(x, z, w, d, f1):
		M(pick(['box', 'round', 'rounded', 'chamfer']), x, z, w, d, 0, f1, 'core')

	preset = p['preset']
	if preset == 'random':
		preset = rng.choice(PRESETS[1:])

	if preset == 'slab':
		s = pick(['box', 'chamfer', 'rounded', 'l', 'curved'])
		top = F
		if rng.random() < sb:
			k = max(1, int(F * rng.uniform(0.08, 0.2)))
			top = F - k
			M('box' if s in ('l', 'curved') else s, 0, -Dp * 0.12, Wd * rng.uniform(0.6, 0.9), Dp * 0.72, top, F, 'crown')
		M(s, 0, 0, Wd, Dp, 0, top)
		if s != 'curved' and rng.random() < 0.55 + 0.45 * cx:
			cw = max(4.0, Wd * 0.12)
			side = rng.choice((-1, 1))
			core(side * (Wd * 0.5 + cw * 0.3), 0, cw, Dp * 0.75, F + rng.randint(1, 2))
			if cx > 0.6 and rng.random() < 0.5:
				core(-side * (Wd * 0.5 + cw * 0.3), 0, cw, Dp * 0.75, F + 1)
		if cx > 0.3:
			M('box', rng.uniform(-0.25, 0.25) * Wd, -Dp * 0.1, Wd * 0.18, Dp * 0.45, F, F + 1, 'annex')
		if cx > 0.5:
			M('box', rng.uniform(-0.3, 0.3) * Wd, Dp * 0.5 + 2.5, Wd * 0.16, 5.0, 0, 1, 'annex')

	elif preset == 'tower':
		tw = max(Dp, Wd * 0.45)
		s = pick()
		td = tw if s in ('round', 'chamfer') or rng.random() < 0.5 else Dp
		tower(0, 0, tw, td, 0, F, s)
		if cx > 0.35 and rng.random() < 0.7:
			cw = max(3.5, tw * 0.22)
			core(tw * 0.5 + cw * 0.25, 0, cw, cw * 1.4, F + rng.randint(1, 3))
		if cx > 0.6:
			M('box', 0, td * 0.5 + 2.5, tw * 0.5, 5.0, 0, 1, 'annex')

	elif preset == 'podium':
		pf = rng.randint(2, 4)
		M(pick(['box', 'chamfer', 'rounded', 'l']), 0, 0, Wd, Dp * 2.0, 0, pf, 'podium')
		tw, td = Wd * rng.uniform(0.3, 0.45), Dp * rng.uniform(0.8, 1.1)
		ox = rng.uniform(-0.25, 0.25) * Wd
		tower(ox, -Dp * 0.3, tw, td, pf, F)
		if cx > 0.5:
			tower(-ox * 1.6 or Wd * 0.3, Dp * 0.35, tw * 0.6, td * 0.6, pf, max(pf + 3, int(F * rng.uniform(0.35, 0.6))), crowns=False)

	elif preset == 'twin':
		tw = Wd * rng.uniform(0.28, 0.36)
		gap = Wd - 2 * tw
		s = pick(['box', 'chamfer', 'rounded', 'round', 'oval'])
		f2 = max(4, int(F * rng.uniform(0.7, 1.0)))
		base = 0
		if cx > 0.4:
			base = rng.randint(1, 3)
			M('box', 0, 0, Wd * 1.08, Dp * 1.5, 0, base, 'podium')
		tower(-(gap + tw) * 0.5, 0, tw, Dp, base, F, s)
		tower((gap + tw) * 0.5, 0, tw, Dp, base, f2, s)
		b = int(min(F, f2) * rng.uniform(0.45, 0.75))
		M('box', 0, 0, gap + tw * 0.6, Dp * 0.38, b, b + rng.randint(1, 2), 'bridge', under=True)

	elif preset == 'stepped':
		n = 2 + int(sb * 2.99) + (1 if cx > 0.6 else 0)
		s = pick(['box', 'chamfer', 'rounded', 'l'])
		w, d, f = Wd, Dp * 1.4, 0
		cuts = sorted(rng.sample(range(2, F), min(n - 1, F - 2)))
		edges = [0] + cuts + [F]
		for k in range(len(edges) - 1):
			M(s, (Wd - w) * 0.5, -(Dp * 1.4 - d) * 0.5, w, d, edges[k], edges[k + 1], 'main' if k == 0 else 'crown')
			w *= rng.uniform(0.6, 0.8)
			d *= rng.uniform(0.75, 0.95)

	elif preset == 'ziggurat':
		n = 3 + int(sb * 3.99)
		s = pick(['box', 'chamfer', 'rounded', 'round', 'oval'])
		f, w, d = 0, Wd, Wd if s == 'round' else max(Dp, Wd * 0.6)
		per = max(1, F // n)
		for k in range(n):
			f1 = F if k == n - 1 else f + per
			M(s, 0, 0, w, d, f, f1, 'main' if k == 0 else 'crown')
			f = f1
			w, d = w * 0.8, d * 0.8
			if f >= F:
				break

	elif preset == 'curved':
		M('curved', 0, 0, Wd * 1.2, Dp, 0, F)
		if rng.random() < 0.5 + 0.5 * cx:
			r = max(5.0, Dp * 0.55)
			core(0, Dp * 0.9, r, r, F + rng.randint(1, 3))
		if cx > 0.5:
			M('box', 0, -Dp * 0.6, Wd * 0.5, 6.0, 0, 2, 'podium')

	else:   # cluster: lámina + torre suelta + núcleo + podio + pabellón (como la referencia)
		s = pick(['box', 'chamfer', 'rounded'])
		M(s, 0, 0, Wd, Dp, 0, F)
		cw = max(4.0, Wd * 0.1)
		core(Wd * 0.5 + cw * 0.35, -Dp * 0.1, cw, Dp * 0.8, F + 1)
		tw = max(6.0, Dp * 0.75)
		tower(-Wd * 0.5 - tw * 0.55 - 1.5, Dp * 0.15, tw, tw * rng.uniform(1.0, 1.4), 0, F + rng.randint(2, 5), pick(['box', 'rounded', 'chamfer', 'round']))
		pf = rng.randint(1, 3)
		M('box', Wd * 0.08, Dp * 0.5 + 4.0, Wd * 0.95, 8.0, 0, pf, 'podium')
		if cx > 0.3:
			M('box', -Wd * 0.5 - tw * 0.55 - 1.5, Dp * 0.15 + tw * 0.9 + 2.5, tw * 0.7, 5.0, 0, 2, 'annex')
		if cx > 0.6:
			M('box', rng.uniform(-0.3, 0.2) * Wd, -Dp * 0.15, Wd * 0.25, Dp * 0.5, F, F + 1, 'annex')

	# separar un poco los volúmenes para que no compartan caras (z-fighting)
	for k, m in enumerate(ms):
		e = 0.03 * (k % 7)
		m['w'] += e
		m['d'] += e
	return ms, preset


# ---------------------------------------------------------------------------
# Primitivas de la fase 3: poliedro (caras planas), torno (cúpulas, cilindros, agujas), perfil extruido (bóveda)
# ---------------------------------------------------------------------------
E_OBJ, E_SOLAR, E_DETAIL = 7, 8, 9


def _sub(a, b):
	return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
	return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
	l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
	return (v[0] / l, v[1] / l, v[2] / l)


def polyhedron(mesh, faces, elem, part, slot, center=None):
	"""Sólido de caras planas convexas (listas de puntos 3D). Normales hacia fuera respecto al centro; aristas
	entre caras no coplanarias, vivas."""
	if center is None:
		allp = [q for f in faces for q in f]
		center = tuple(sum(q[i] for q in allp) / len(allp) for i in range(3))
	att = (0.0, 0, 1.0, slot)
	ed = {}
	for f in faces:
		nx = ny = nz = 0.0
		for i in range(len(f)):                                # Newell
			a, b = f[i], f[(i + 1) % len(f)]
			nx += (a[1] - b[1]) * (a[2] + b[2])
			ny += (a[2] - b[2]) * (a[0] + b[0])
			nz += (a[0] - b[0]) * (a[1] + b[1])
		n = _unit((nx, ny, nz))
		fc = tuple(sum(q[i] for q in f) / len(f) for i in range(3))
		if sum(n[i] * (fc[i] - center[i]) for i in range(3)) < 0:
			n = (-n[0], -n[1], -n[2])
		for k in range(1, len(f) - 1):
			mesh.tri((f[0], f[k], f[k + 1]), (n, n, n), elem, part, (att, att, att))
		for i in range(len(f)):
			a, b = f[i], f[(i + 1) % len(f)]
			key = tuple(sorted((tuple(round(v, 4) for v in a), tuple(round(v, 4) for v in b))))
			ed.setdefault(key, [a, b, []])[2].append(n)
	for a, b, ns in ed.values():
		if len(ns) >= 2 and ns[0][0] * ns[1][0] + ns[0][1] * ns[1][1] + ns[0][2] * ns[1][2] > 0.9995:
			continue                                           # coplanarias: sin línea
		mesh.edge(a, b, 0, part, ns[0], ns[1] if len(ns) > 1 else ns[0], elem)


def frame(m):
	"""Local (a, b) del volumen → mundo (x, z)."""
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	return lambda a, b: (m['x'] + a * cr - b * sr, m['z'] + a * sr + b * cr)


def obox(mesh, to_w, a, b, w, d, y0, y1, elem, part, slot, ang=0.0):
	"""Caja de w × d centrada en (a, b) del marco local, girada ang."""
	c, s = math.cos(ang), math.sin(ang)
	cs = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
	q = [to_w(a + x * c - z * s, b + x * s + z * c) for x, z in cs]
	bot = [(x, y0, z) for x, z in q]
	top = [(x, y1, z) for x, z in q]
	faces = [bot, top] + [[bot[i], bot[(i + 1) % 4], top[(i + 1) % 4], top[i]] for i in range(4)]
	polyhedron(mesh, faces, elem, part, slot)


def lathe(mesh, cx, cz, y0, prof, n, elem, part, slot, sx=1.0, sz=1.0, rot=0.0, phase=0.0, hard=(), top_cap=True,
		  bottom_cap=False):
	"""Sólido de revolución: prof = [(r, y)] de abajo arriba (y desde y0); sx, sz estiran (óvalo).
	Con n < 8, caras planas (pirámide de n lados) y aristas vivas; si no, liso con aristas de silueta."""
	smooth = n >= 8
	cr, sr = math.cos(rot), math.sin(rot)
	angs = [phase + 2 * math.pi * k / n for k in range(n)]
	att = (0.0, 0, 1.0, slot)

	def P(r, y, a):
		lx, lz = r * sx * math.cos(a), r * sz * math.sin(a)
		return (cx + lx * cr - lz * sr, y0 + y, cz + lx * sr + lz * cr)

	def N(nr, ny, a):
		lx, lz = nr * math.cos(a) / sx, nr * math.sin(a) / sz
		return _unit((lx * cr - lz * sr, ny, lx * sr + lz * cr))

	segs = len(prof) - 1
	sn = []
	for j in range(segs):
		dr, dy = prof[j + 1][0] - prof[j][0], prof[j + 1][1] - prof[j][1]
		l = math.hypot(dr, dy) or 1.0
		sn.append((dy / l, -dr / l))                          # normal del perfil (r, y) hacia fuera
	vnorm = []
	for j in range(len(prof)):
		if 0 < j < segs and j not in hard:
			a, b = sn[j - 1], sn[j]
			l = math.hypot(a[0] + b[0], a[1] + b[1]) or 1.0
			vnorm.append(((a[0] + b[0]) / l, (a[1] + b[1]) / l))
		else:
			vnorm.append(None)
	for k in range(n):
		a0, a1 = angs[k], angs[(k + 1) % n] + (2 * math.pi if k == n - 1 else 0.0)
		am = (a0 + a1) * 0.5
		for j in range(segs):
			(r0, yy0), (r1, yy1) = prof[j], prof[j + 1]
			q = [P(r0, yy0, a0), P(r0, yy0, a1), P(r1, yy1, a1), P(r1, yy1, a0)]
			if smooth:
				n0 = vnorm[j] or sn[j]
				n1 = vnorm[j + 1] or sn[j]
				ns = [N(n0[0], n0[1], a0), N(n0[0], n0[1], a1), N(n1[0], n1[1], a1), N(n1[0], n1[1], a0)]
			else:
				f = N(sn[j][0], sn[j][1], am)
				ns = [f, f, f, f]
			if r0 > 1e-6:
				mesh.tri((q[0], q[1], q[2]), (ns[0], ns[1], ns[2]), elem, part, (att, att, att))
			if r1 > 1e-6:
				mesh.tri((q[0], q[2], q[3]), (ns[0], ns[2], ns[3]), elem, part, (att, att, att))
			# meridiano en a0
			nl = N(sn[j][0], sn[j][1], a0 - math.pi / n)
			nr_ = N(sn[j][0], sn[j][1], a0 + math.pi / n)
			mesh.edge(P(r0, yy0, a0), P(r1, yy1, a0), 1 if smooth else 0, part, nl, nr_, elem)
		for j in range(len(prof)):
			r, y = prof[j]
			if r <= 1e-6:
				continue
			pa, pb = P(r, y, a0), P(r, y, a1)
			if j == 0:
				mesh.edge(pa, pb, 0, part, N(sn[0][0], sn[0][1], am), DN, elem)
			elif j == segs:
				mesh.edge(pa, pb, 0, part, N(sn[-1][0], sn[-1][1], am), UP, elem)
			else:
				mesh.edge(pa, pb, 0 if (j in hard or not smooth) else 1, part,
						  N(sn[j - 1][0], sn[j - 1][1], am), N(sn[j][0], sn[j][1], am), elem)
		if top_cap and prof[-1][0] > 1e-6:
			r, y = prof[-1]
			mesh.tri((P(0, y, 0), P(r, y, a0), P(r, y, a1)), (UP, UP, UP), elem, part, (att, att, att))
		if bottom_cap and prof[0][0] > 1e-6:
			r, y = prof[0]
			mesh.tri((P(0, y, 0), P(r, y, a1), P(r, y, a0)), (DN, DN, DN), elem, part, (att, att, att))


def vault(mesh, to_w, L, S, y0, h, elem, part, slot, n=16):
	"""Bóveda de cañón: medio óvalo de ancho S y alto h, a lo largo de L (eje a del marco local)."""
	prof = [(-S / 2 + S * (1 - math.cos(math.pi * k / n)) / 2, h * math.sin(math.pi * k / n)) for k in range(n + 1)]
	att = (0.0, 0, 1.0, slot)
	sn = []
	for k in range(n):
		(s0, v0), (s1, v1) = prof[k], prof[k + 1]
		l = math.hypot(s1 - s0, v1 - v0) or 1.0
		sn.append((-(v1 - v0) / l, (s1 - s0) / l))            # hacia fuera (el perfil va de −S/2 a +S/2 por arriba)

	def W(a, s, v):
		x, z = to_w(a, s)
		return (x, y0 + v, z)
	ax = _unit((to_w(1, 0)[0] - to_w(0, 0)[0], 0.0, to_w(1, 0)[1] - to_w(0, 0)[1]))
	bx = _unit((to_w(0, 1)[0] - to_w(0, 0)[0], 0.0, to_w(0, 1)[1] - to_w(0, 0)[1]))

	def N3(ns, nv):
		return _unit((bx[0] * ns, nv, bx[2] * ns))
	vn = []
	for k in range(n + 1):
		if 0 < k < n:
			a, b = sn[k - 1], sn[k]
			vn.append(N3(a[0] + b[0], a[1] + b[1]))
		else:
			vn.append(N3(*sn[0 if k == 0 else n - 1]))
	for k in range(n):
		(s0, v0), (s1, v1) = prof[k], prof[k + 1]
		q = [W(-L / 2, s0, v0), W(L / 2, s0, v0), W(L / 2, s1, v1), W(-L / 2, s1, v1)]
		mesh.quad(q[0], q[1], q[2], q[3], vn[k], vn[k], vn[k + 1], vn[k + 1], elem, part, att, att, att, att)
		for e, sg in ((-L / 2, -1.0), (L / 2, 1.0)):
			cn = (ax[0] * sg, 0.0, ax[2] * sg)
			mesh.tri((W(e, 0.0, 0.0), W(e, s0, v0), W(e, s1, v1)), (cn, cn, cn), elem, part, (att, att, att))
			mesh.edge(W(e, s0, v0), W(e, s1, v1), 0, part, N3(*sn[k]), cn, elem)
		if 0 < k:
			mesh.edge(W(-L / 2, s0, v0), W(L / 2, s0, v0), 1, part, N3(*sn[k - 1]), N3(*sn[k]), elem)
	for e in (-L / 2, L / 2):
		mesh.edge(W(e, -S / 2, 0.0), W(e, S / 2, 0.0), 0, part, DN, DN, elem)

# ---------------------------------------------------------------------------
# Cubiertas y azoteas
# ---------------------------------------------------------------------------
ROOFS = ['flat', 'gable', 'hip', 'vault', 'dome', 'saw', 'spire']
RECT = ('box', 'chamfer', 'l')


def pip(pts, x, z):
	inside = False
	n = len(pts)
	for i in range(n):
		(xa, za), (xb, zb) = pts[i], pts[(i + 1) % n]
		if (za > z) != (zb > z) and x < (xb - xa) * (z - za) / (zb - za + 1e-12) + xa:
			inside = not inside
	return inside


def rpick(r, ch, allowed):
	opts = [(k, ch[k]) for k in allowed if ch[k] > 0]
	tot = sum(w for _, w in opts)
	if tot <= 0:
		return 'flat'
	x = r.random() * tot
	for k, w in opts:
		x -= w
		if x <= 0:
			return k
	return opts[-1][0]


def roof(mesh, m, k, kind, p, fc, part, bbox):
	"""Cubierta con forma sobre un volumen libre por arriba. Devuelve la altura de la cumbrera."""
	rf = p['roof']
	fh = p['fh']
	y1 = m['f1'] * fh
	to_w = frame(m)
	w, d = m['w'], m['d']
	slot = fc['slot']
	top = y1
	if kind in ('gable', 'hip', 'saw', 'vault'):
		L, S, along = (w, d, True) if w >= d else (d, w, False)
		tw = to_w if along else (lambda a, b: to_w(-b, a))     # eje a = el lado largo
		h = S * rf['pitch']

		def W(a, b, y):
			x, z = tw(a, b)
			return (x, y, z)
		if kind == 'gable':
			b0 = [W(-L / 2, -S / 2, y1), W(L / 2, -S / 2, y1), W(L / 2, S / 2, y1), W(-L / 2, S / 2, y1)]
			r0, r1 = W(-L / 2, 0, y1 + h), W(L / 2, 0, y1 + h)
			polyhedron(mesh, [b0, [b0[0], b0[1], r1, r0], [b0[2], b0[3], r0, r1], [b0[0], r0, b0[3]], [b0[1], b0[2], r1]],
					   E_ROOF, part, slot)
			top = y1 + h
		elif kind == 'hip':
			rl = max(0.0, (L - S) * 0.5)
			b0 = [W(-L / 2, -S / 2, y1), W(L / 2, -S / 2, y1), W(L / 2, S / 2, y1), W(-L / 2, S / 2, y1)]
			r0, r1 = W(-rl, 0, y1 + h), W(rl, 0, y1 + h)
			polyhedron(mesh, [b0, [b0[0], b0[1], r1, r0], [b0[2], b0[3], r0, r1], [b0[0], r0, b0[3]], [b0[1], b0[2], r1]],
					   E_ROOF, part, slot)
			top = y1 + h
		elif kind == 'vault':
			vault(mesh, tw, L, S, y1, S * 0.5 * rf['dome'], E_ROOF, part, slot)
			top = y1 + S * 0.5 * rf['dome']
		else:
			nt = max(2, int(round(L / max(3.0, S * 0.45))))
			t = L / nt
			hs = min(t * 0.8, 3.5)
			for i in range(nt):
				a0 = -L / 2 + i * t
				b0 = [W(a0, -S / 2, y1), W(a0 + t, -S / 2, y1), W(a0 + t, S / 2, y1), W(a0, S / 2, y1)]
				u0, u1 = W(a0, -S / 2, y1 + hs), W(a0, S / 2, y1 + hs)
				polyhedron(mesh, [b0, [b0[0], b0[3], u1, u0], [b0[1], b0[2], u1, u0], [b0[0], b0[1], u0], [b0[3], u1, b0[2]]],
						   E_ROOF, part, slot)
			top = y1 + hs
	elif kind in ('dome', 'spire'):
		shp = m['shape']
		if shp in ('round', 'oval'):
			sx, sz = (min(w, d) / 2, min(w, d) / 2) if shp == 'round' else (w / 2, d / 2)
			base = y1
		else:                                                  # tambor centrado sobre una planta rectangular
			sx = sz = min(w, d) * 0.36
			lathe(mesh, m['x'], m['z'], y1, [(1.0, 0.0), (1.0, fh * 0.9)], 32 if kind == 'dome' else 4, E_PLAIN, part,
				  slot, sx, sz, m['rot'], phase=math.pi / 4)
			base = y1 + fh * 0.9
		if kind == 'dome':
			hd = rf['dome']
			n = 10
			R0 = min(sx, sz)
			prof = [(math.cos(math.pi / 2 * i / n), hd * R0 * math.sin(math.pi / 2 * i / n)) for i in range(n + 1)]
			prof[-1] = (0.0, hd * R0)
			lathe(mesh, m['x'], m['z'], base, prof, 32, E_ROOF, part, slot, sx, sz, m['rot'])
			lathe(mesh, m['x'], m['z'], base + hd * R0, [(0.12, 0.0), (0.12, 0.2 * R0), (0.0, 0.32 * R0)], 8, E_DETAIL,
				  part, slot, R0, R0, m['rot'])                     # linterna
			top = base + hd * R0 + 0.32 * R0
		else:
			hs = max(sx, sz) * 1.4 * (1.0 + rf['pitch'] * 2.0)
			nn = 32 if shp in ('round', 'oval') else 4
			lathe(mesh, m['x'], m['z'], base, [(1.0, 0.0), (0.0, hs)], nn, E_ROOF, part, slot, sx, sz,
				  m['rot'], phase=math.pi / 4 if nn == 4 else 0.0)
			top = base + hs
	bbox[4] = max(bbox[4], top)
	return top


def rooftop(mesh, m, k, p, fc, part, covered, wp, r, parapet):
	"""Objetos sobre una azotea plana: aparatos de aire, depósitos, placas solares, chimeneas y casetón,
	solo donde nada la tapa y dentro de la planta (con margen)."""
	rf = p['roof']
	fh = p['fh']
	y = m['f1'] * fh
	to_w = frame(m)
	w, d = m['w'], m['d']
	slot = fc['slot']
	area = w * d
	nobj = int(round(rf['objects'] * area / 60.0 + r.random() * 0.5))
	placed = []
	inset = 1.2 + (0.4 if parapet else 0.0)

	def free(a, b, hw, hd):
		for (pa, pb, qw, qd) in placed:
			if abs(a - pa) < hw + qw + 0.5 and abs(b - pb) < hd + qd + 0.5:
				return False
		for ca, cb in ((a - hw - inset, b - hd - inset), (a + hw + inset, b - hd - inset),
					   (a + hw + inset, b + hd + inset), (a - hw - inset, b + hd + inset), (a, b)):
			x, z = to_w(ca, cb)
			if not pip(wp, x, z) or covered(x, z):
				return False
		return True
	kinds = ['ac', 'ac', 'tank', 'solar', 'pipes', 'hut']
	for _ in range(nobj * 4):
		if len(placed) >= nobj:
			break
		kind = r.choice(kinds)
		size = {'ac': (1.7, 1.2), 'tank': (1.3, 1.3), 'solar': (3.4, 2.0), 'pipes': (1.4, 1.4), 'hut': (2.2, 1.8)}[kind]
		a = r.uniform(-w / 2, w / 2)
		b = r.uniform(-d / 2, d / 2)
		if not free(a, b, size[0], size[1]):
			continue
		placed.append((a, b, size[0], size[1]))
		x, z = to_w(a, b)
		if kind == 'ac':
			for i in (-1, 1):
				obox(mesh, to_w, a + i * 0.8, b, 1.4, 1.1, y, y + 0.9, E_OBJ, part, slot)
				lathe(mesh, *to_w(a + i * 0.8, b), y + 0.9, [(0.42, 0.0), (0.42, 0.06)], 12, E_DETAIL, part, slot)
		elif kind == 'tank':
			obox(mesh, to_w, a, b, 2.0, 2.0, y, y + 0.5, E_OBJ, part, slot)
			lathe(mesh, x, z, y + 0.5, [(1.0, 0.0), (1.0, 2.0), (0.75, 2.35), (0.0, 2.45)], 16, E_DETAIL, part, slot, hard=(1,))
		elif kind == 'solar':
			for i in (-1, 0, 1):
				bb = b + i * 1.3
				lo, hi = y + 0.35, y + 0.35 + 0.9 * math.sin(math.radians(28))
				c = [(a - 3.2, lo, bb - 0.45), (a + 3.2, lo, bb - 0.45), (a + 3.2, hi, bb + 0.45), (a - 3.2, hi, bb + 0.45)]
				bot = [(to_w(q[0], q[2])[0], q[1], to_w(q[0], q[2])[1]) for q in c]
				top_ = [(q[0], q[1] + 0.07, q[2]) for q in bot]
				polyhedron(mesh, [bot, top_] + [[bot[j], bot[(j + 1) % 4], top_[(j + 1) % 4], top_[j]] for j in range(4)],
						   E_SOLAR, part, slot)
		elif kind == 'pipes':
			for i in range(r.randint(3, 5)):
				rr = r.uniform(0.25, 0.42)
				hh = r.uniform(1.8, 5.0)
				px, pz = to_w(a + r.uniform(-0.9, 0.9), b + r.uniform(-0.9, 0.9))
				lathe(mesh, px, pz, y, [(rr, 0.0), (rr, hh), (rr * 0.75, hh + 0.2), (0.0, hh + 0.25)], 12, E_DETAIL, part,
					  slot, hard=(1,))
		else:
			obox(mesh, to_w, a, b, 4.0, 3.2, y, y + 2.8, E_OBJ, part, slot)


def antenna(mesh, x, z, y, H, part, slot):
	lathe(mesh, x, z, y, [(0.9, 0.0), (0.9, 0.8), (0.5, 1.0)], 6, E_OBJ, part, slot, phase=0.5)
	lathe(mesh, x, z, y + 1.0, [(0.16, 0.0), (0.16, H), (0.0, H + 0.4)], 8, E_DETAIL, part, slot)
	for i in range(4):
		yy = y + 1.0 + H * (0.45 + 0.13 * i)
		lathe(mesh, x, z, yy, [(0.0, 0.0), (0.55, 0.55), (0.0, 1.1)], 4, E_DETAIL, part, slot, phase=math.pi / 4,
			  hard=(1,), top_cap=False)

# ---------------------------------------------------------------------------
# Exteriores: escalera de incendios, escalera de caracol, ascensor de cristal, porche con columnas
# ---------------------------------------------------------------------------
def fire_stairs(mesh, poly, u, s, f0, f1, fh, part, slot):
	"""Rellanos en cada planta y tramos en zigzag (plantillas par / impar repetidas)."""
	pp, t, nn = point_on(poly, u, s)
	tm = {0: Mesh(), 1: Mesh()}
	W = 3.2
	for par_, ms_ in tm.items():
		box_at(ms_, pp, t, nn, W, 0.05, 1.3, 0.0, 0.14, part, slot, E_SLAB)
		box_at(ms_, (pp[0] + nn[0] * 1.27, pp[1] + nn[2] * 1.27), t, nn, W, 0.0, 0.05, 0.14, 1.0, part, slot, E_RAIL)
		sg = 1.0 if par_ == 0 else -1.0
		a0, a1 = -W / 2 * sg, W / 2 * sg

		def Q(a, o, y):
			return (pp[0] + t[0] * a + nn[0] * o, y, pp[1] + t[2] * a + nn[2] * o)
		lo, hi = 0.14, fh
		c = [Q(a0 * 0.85, 0.15, lo), Q(a1 * 0.85, 0.15, hi), Q(a1 * 0.85, 0.75, hi), Q(a0 * 0.85, 0.75, lo)]
		top_ = [(q[0], q[1] + 0.12, q[2]) for q in c]
		polyhedron(ms_, [c, top_] + [[c[j], c[(j + 1) % 4], top_[(j + 1) % 4], top_[j]] for j in range(4)], E_SLAB, part, slot)
		r0, r1 = Q(a0 * 0.85, 0.75, lo + 0.9), Q(a1 * 0.85, 0.75, hi + 0.9)
		mesh_r = [Q(a0 * 0.85, 0.72, lo + 0.12), Q(a1 * 0.85, 0.72, hi + 0.12), r1, r0]
		polyhedron(ms_, [mesh_r, [(q[0] + nn[0] * 0.04, q[1], q[2] + nn[2] * 0.04) for q in mesh_r]] +
				   [[mesh_r[j], mesh_r[(j + 1) % 4], (mesh_r[(j + 1) % 4][0] + nn[0] * 0.04, mesh_r[(j + 1) % 4][1],
					 mesh_r[(j + 1) % 4][2] + nn[2] * 0.04), (mesh_r[j][0] + nn[0] * 0.04, mesh_r[j][1], mesh_r[j][2] + nn[2] * 0.04)]
					for j in range(4)], E_RAIL, part, slot)
	ks = list(range(max(f0, 1) - 1 if f0 == 0 else f0, f1 - 1))
	mesh.repeat(tm[0], [k * fh for k in ks if k % 2 == 0])
	mesh.repeat(tm[1], [k * fh for k in ks if k % 2 == 1])
	box_at(mesh, pp, t, nn, W, 0.05, 1.3, (f1 - 1) * fh, (f1 - 1) * fh + 0.14, part, slot, E_SLAB)


def spiral(mesh, x, z, y0, y1, fh, part, slot):
	"""Escalera de caracol exenta: columna + 14 peldaños por planta (plantilla repetida) + barandilla en anillos."""
	R = 1.35
	lathe(mesh, x, z, y0, [(0.16, 0.0), (0.16, y1 - y0 + 1.0)], 8, E_DETAIL, part, slot)
	t = Mesh()
	n = 14
	for i in range(n):
		a = 2 * math.pi * i / n
		to_w = lambda aa, bb: (x + aa, z + bb)
		ca, sa = math.cos(a), math.sin(a)
		obox(t, to_w, ca * (R * 0.55), sa * (R * 0.55), R * 0.9, 0.5, i * fh / n, i * fh / n + 0.08, E_SLAB, part, slot, ang=a)
	lathe(t, x, z, fh * 0.5, [(R, 0.0), (R, 0.06)], 16, E_RAIL, part, slot)
	nf = int(round((y1 - y0) / fh))
	mesh.repeat(t, [y0 + k * fh for k in range(nf)])


def lift(mesh, poly, u, s, f0, f1, fh, part):
	pp, t, nn = point_on(poly, u, s)
	h = 1.3
	pts = [(pp[0] - t[0] * h, pp[1] - t[2] * h), (pp[0] + t[0] * h, pp[1] + t[2] * h),
		   (pp[0] + t[0] * h + nn[0] * 2.4, pp[1] + t[2] * h + nn[2] * 2.4), (pp[0] - t[0] * h + nn[0] * 2.4, pp[1] - t[2] * h + nn[2] * 2.4)]
	if _area(pts) < 0:
		pts = pts[::-1]
	prism(mesh, pts, [False] * 4, f0 * fh, (f1 + 1) * fh, part, 2, elem=E_WALL, cap=E_ROOF, wcode=7, bay_t=2.6)


def porch(mesh, m, pts, sm, fc, part, p, columns):
	"""Planta baja retranqueada con columnas en el perímetro (soportales). La planta de arriba ya lleva su techo."""
	fh = p['fh']
	segn = seg_normals(pts, True)
	inner = offset(pts, True, -1.8, segn)
	if _area(inner) <= 0:
		return False
	prism(mesh, inner, sm, 0.0, fh, part, fc['slot'], elem=E_WALL, wcode=7, bay_t=fc['bay'])
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx] + ([pts[idx[0]]] if closed else [])
		u = arclen(poly, False)
		L = u[-1]
		nb = max(1, int(round(L / fc['bay'])))
		for b in range(0 if closed else 0, nb + (0 if closed else 1)):
			pp, t, nn = point_on(poly, u, min(L, b * L / nb))
			c = (pp[0] - nn[0] * 0.35, pp[1] - nn[2] * 0.35)
			if columns == 'round':
				lathe(mesh, c[0], c[1], 0.0, [(0.28, 0.0), (0.28, fh)], 12, E_OBJ, part, fc['slot'], top_cap=False)
			else:
				box_at(mesh, c, t, nn, 0.5, -0.25, 0.25, 0.0, fh, part, fc['slot'], E_OBJ)
	return True

def extras(ms, p):
	"""Qué lleva cada volumen por fuera (azar propio: no mueve la composición ni las fachadas)."""
	x = p['extras']
	out = []
	for k, m in enumerate(ms):
		r = random.Random(p['seed'] * 15485863 + k * 97 + 11)
		role = m['role']
		tall = m['f1'] - m['f0'] >= 4
		out.append({'fire': role in ('main', 'tower', 'core') and tall and r.random() < x['fire'],
					'spiral': role in ('main', 'tower', 'podium', 'annex') and r.random() < x['spiral'],
					'lift': role in ('main', 'tower') and tall and r.random() < x['lift'],
					'porch': role in ('main', 'podium', 'annex', 'tower') and m['f0'] == 0 and m['f1'] >= 2
							 and r.random() < x['porch'],
					'parapet': r.random() < p['roof']['parapet'],
					'r': r})
	return out


# ---------------------------------------------------------------------------
# Fachada de cada volumen: ventanas, balcones, lamas y bandas (azar propio por volumen: no mueve la composición)
# ---------------------------------------------------------------------------
def wpick(r, ch, allowed=None):
	opts = [(k + 1, ch[w]) for k, w in enumerate(WINDOWS) if (allowed is None or w in allowed) and ch[w] > 0]
	tot = sum(w for _, w in opts)
	if tot <= 0:
		return 1
	x = r.random() * tot
	for c, w in opts:
		x -= w
		if x <= 0:
			return c
	return opts[-1][0]


def facades(ms, p):
	fac, last = [], None
	f = p['facade']
	for k, m in enumerate(ms):
		r = random.Random(p['seed'] * 104729 + k * 31 + 5)
		role = m['role']
		if role == 'crown' and last is not None:
			d = dict(last)
			d['balc'] = d['balc'] if r.random() < 0.6 else None
			fac.append(d)
			continue
		if role == 'core':
			wc = wpick(r, f['wch'], ['tall', 'square', 'round']) if r.random() < 0.6 else 0
		elif role in ('annex', 'bridge'):
			wc = wpick(r, f['wch'], ['ribbon', 'curtain', 'punched'])
		elif role == 'podium':
			wc = wpick(r, f['wch'], ['ribbon', 'curtain', 'punched', 'arch'])
		else:
			wc = wpick(r, f['wch'])
		store = role in ('main', 'tower', 'podium') and m['f0'] == 0 and r.random() < f['store']
		balc = None
		if role in ('main', 'tower') and m['f1'] - m['f0'] >= 3 and r.random() < f['balc']:
			st = f['balc_style']
			balc = r.choice(['continuous', 'individual', 'staggered']) if st == 'mixed' else st
		fins = balc is None and role in ('main', 'tower', 'core') and r.random() < f['fins']
		bands = role != 'annex' and r.random() < f['bands']
		slot = SLOT.get(role, 1)
		if f['shuffle']:
			slot = r.choice((1, 2, 3, 4))
		d = {'wcode': wc + (16 if store else 0), 'bay': f['bay'] * r.uniform(0.85, 1.2), 'balc': balc,
			 'fins': fins, 'bands': bands, 'slot': slot, 'face_frac': r.uniform(0.45, 0.8)}
		fac.append(d)
		if role in ('main', 'tower'):
			last = d
	return fac


def dress(mesh, m, fc, part, p, bbox):
	"""Volumen + su fachada."""
	f = p['facade']
	fh = p['fh']
	pts, sm = footprint(m['shape'], m['w'], m['d'], m['sp'])
	cr, sr = math.cos(m['rot']), math.sin(m['rot'])
	pts = [(m['x'] + x * cr - z * sr, m['z'] + x * sr + z * cr) for x, z in pts]
	f0, f1 = int(m['f0']), int(m['f1'])
	y0, y1 = f0 * fh, f1 * fh
	floors = [k * fh for k in range(f0 + 1, f1)] if p['floor_lines'] and not fc['bands'] else None
	ex = p['_ex'][part]
	py0 = y0
	if ex['porch'] and f0 == 0 and porch(mesh, m, pts, sm, fc, part, p, p['extras']['columns']):
		py0 = fh                                                # soportales: el volumen empieza en la planta 1
	prism(mesh, pts, sm, py0, y1, part, fc['slot'], elem=E_WALL if fc['wcode'] else E_PLAIN, wcode=fc['wcode'],
		  bay_t=fc['bay'], floors=floors, under=m.get('under') or py0 > y0, bbox=bbox)
	slot = fc['slot']
	top_mesh = mesh
	if fc['bands']:
		t = Mesh()
		band(t, pts, True, sm, 0.0, f['band_depth'], -0.16, 0.16, part, slot, E_BAND)
		mesh.repeat(t, [k * fh for k in range(f0 + 1, f1 + 1)])
	# tramos de fachada (entre esquinas vivas); los balcones y lamas van en los más largos
	rs = []
	for idx, closed in runs(sm):
		poly = [pts[i] for i in idx] + ([pts[idx[0]]] if closed else [])
		smr = [sm[i] for i in idx] + ([sm[idx[0]]] if closed else [])
		if closed:
			smr[0] = smr[-1] = True
		else:
			smr[0] = smr[-1] = False
		rs.append((poly, smr, closed, arclen(poly, False)))
	longest = max(r_[3][-1] for r_ in rs)
	faces = [r_ for r_ in rs if r_[3][-1] >= max(5.0, longest * fc['face_frac'])]
	bay = fc['bay']
	if fc['balc']:
		dep = f['balc_depth']
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			tm = {0: Mesh(), 1: Mesh()}                        # una planta de balcones (par / impar), a y = 0
			for par_, mesh_ in tm.items():
				mesh, y = mesh_, 0.0
				if fc['balc'] == 'continuous' or closed:
					if closed:
						band(mesh, poly[:-1], True, smr[:-1], 0.0, dep, y, y + 0.2, part, slot, E_SLAB)
						band(mesh, poly[:-1], True, smr[:-1], dep - 0.06, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
						continue
					s0, s1 = min(0.4, L * 0.05), L - min(0.4, L * 0.05)
					spans = [(s0, s1)]
				else:
					spans = []
					for b in range(nb):
						if fc['balc'] == 'staggered' and (b + par_) % 2:
							continue
						spans.append((b * bw + bw * 0.12, (b + 1) * bw - bw * 0.12))
				for s0, s1 in spans:
					sub = sub_polyline(poly, u, s0, s1)
					ss = [True] * len(sub)
					ss[0] = ss[-1] = False
					band(mesh, sub, False, ss, 0.0, dep, y, y + 0.2, part, slot, E_SLAB)
					band(mesh, sub, False, ss, dep - 0.06, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
					for s in (s0, s1):                          # barandillas laterales
						pp, t, nn = point_on(poly, u, s)
						sg = 1.0 if s == s0 else -1.0
						q = (pp[0] + t[0] * 0.03 * sg, pp[1] + t[2] * 0.03 * sg)
						box_at(mesh, q, t, nn, 0.06, 0.0, dep, y + 0.2, y + 1.1, part, slot, E_RAIL)
			mesh = top_mesh
			ks = list(range(f0 + 1, f1))
			mesh.repeat(tm[0], [k * fh for k in ks if k % 2 == 0])
			mesh.repeat(tm[1], [k * fh for k in ks if k % 2 == 1])
	if fc['fins']:
		fd = f['fin_depth']
		fy0 = y0 + (fh if f0 == 0 else 0.0)
		for poly, smr, closed, u in faces:
			L = u[-1]
			nb = max(1, int(round(L / bay)))
			bw = L / nb
			for b in range(0 if closed else 1, nb):
				pp, t, nn = point_on(poly, u, b * bw)
				box_at(mesh, pp, t, nn, 0.22, 0.0, fd, fy0, y1, part, slot, E_FIN)
	# exteriores: primero en los lados cortos (los balcones van en las fachadas largas)
	r = ex['r']
	side = [r_ for r_ in rs if r_ not in faces and not r_[2] and r_[3][-1] >= 4.0]
	pool = side + [r_ for r_ in faces if r_ not in side]
	k_ = 0
	if ex['fire'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		k_ += 1
		fire_stairs(mesh, poly, u, u[-1] * r.uniform(0.35, 0.65), f0, f1, fh, part, slot)
	if ex['lift'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		k_ += 1
		lift(mesh, poly, u, u[-1] * 0.5, f0, f1, fh, part)
	if ex['spiral'] and pool:
		poly, smr, closed, u = pool[k_ % len(pool)]
		L = u[-1]
		pp, t, nn = point_on(poly, u, L * (0.12 if r.random() < 0.5 else 0.88))
		o = 1.7 + (f['balc_depth'] if fc['balc'] else 0.0)
		spiral(mesh, pp[0] + nn[0] * o, pp[1] + nn[2] * o, y0, y1, fh, part, slot)
		bbox[0] = min(bbox[0], pp[0] + nn[0] * o - 1.5); bbox[3] = max(bbox[3], pp[0] + nn[0] * o + 1.5)
		bbox[2] = min(bbox[2], pp[1] + nn[2] * o - 1.5); bbox[5] = max(bbox[5], pp[1] + nn[2] * o + 1.5)
	return pts, sm


def build(p):
	ms, preset = compose(p)
	fc = facades(ms, p)
	p['_ex'] = extras(ms, p)
	mesh = Mesh()
	bbox = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]
	WP = []
	for k, m in enumerate(ms):
		WP.append(dress(mesh, m, fc[k], k, p, bbox))
	if not ms:
		return mesh, [-1, 0, -1, 1, 1, 1], preset, 0
	fh = p['fh']
	rf = p['roof']
	hi = max(range(len(ms)), key=lambda k: (ms[k]['f1'], ms[k]['role'] in ('main', 'tower')))
	for k, m in enumerate(ms):
		pts, sm = WP[k]

		def covered(x, z, k=k, m=m):
			return any(j != k and ms[j]['f0'] <= m['f1'] < ms[j]['f1'] and pip(WP[j][0], x, z) for j in range(len(ms)))
		bx = (min(q[0] for q in pts) + 0.5, max(q[0] for q in pts) - 0.5, min(q[1] for q in pts) + 0.5, max(q[1] for q in pts) - 0.5)
		free = True                                             # libre si ninguna caja de encima la toca
		for j in range(len(ms)):
			if j == k or not (ms[j]['f0'] <= m['f1'] < ms[j]['f1']):
				continue
			pj = WP[j][0]
			if (min(q[0] for q in pj) < bx[1] and max(q[0] for q in pj) > bx[0] and
					min(q[1] for q in pj) < bx[3] and max(q[1] for q in pj) > bx[2]):
				free = False
				break
		ex = p['_ex'][k]
		r = ex['r']
		shp = m['shape']
		kind = 'flat'
		if free and m['role'] != 'bridge':
			allowed = (ROOFS if shp == 'box' else ['flat', 'dome', 'spire'] if shp in ('round', 'oval', 'rounded', 'chamfer')
					   else ['flat'])
			kind = rpick(r, rf['ch'], allowed)
		y1 = m['f1'] * fh
		top = y1
		if kind != 'flat':
			top = roof(mesh, m, k, kind, p, fc[k], k, bbox)
		else:
			if ex['parapet'] and m['role'] != 'bridge':
				band(mesh, pts, True, sm, -0.25, 0.0, y1, y1 + 1.0, k, fc[k]['slot'], E_PLAIN)
				bbox[4] = max(bbox[4], y1 + 1.0)
			rooftop(mesh, m, k, p, fc[k], k, covered, pts, r, ex['parapet'])
		if k == hi and free and kind in ('flat', 'gable', 'hip', 'dome') and r.random() < rf['antenna']:
			H = rf['antenna_h'] * y1
			to_w = frame(m)
			ax, az = to_w(0.0, 0.0) if kind != 'flat' else to_w(m['w'] * 0.22, -m['d'] * 0.18)
			antenna(mesh, ax, az, top if kind != 'flat' else y1, H, k, fc[k]['slot'])
			bbox[4] = max(bbox[4], top + H + 1.5)
	pad = p['facade']['balc_depth'] if any(c['balc'] for c in fc) else 0.0
	pad = max(pad, p['facade']['fin_depth'] if any(c['fins'] for c in fc) else 0.0, 1.4)
	bbox[1] = min(bbox[1], 0.0)
	bbox = [bbox[0] - pad, bbox[1], bbox[2] - pad, bbox[3] + pad, bbox[4], bbox[5] + pad]
	return mesh, bbox, preset, len(ms)


def params(comp):
	c = comp.par
	return {'preset': c.Preset.eval(), 'seed': int(c.Seed.eval()) + reroll(comp), 'floors': int(c.Floors.eval()),
			'fh': float(c.Floorheight.eval()), 'w': float(c.Width.eval()), 'd': float(c.Depth.eval()),
			'complexity': float(c.Complexity.eval()), 'setbacks': float(c.Setbacks.eval()),
			'floor_lines': bool(c.Floorlines.eval()),
			'chances': {'box': c.Chbox.eval(), 'chamfer': c.Chchamfer.eval(), 'rounded': c.Chrounded.eval(),
						'round': c.Chround.eval(), 'oval': c.Choval.eval(), 'l': c.Chl.eval(), 'curved': c.Chcurved.eval()},
			'facade': {'wch': {w: getattr(c, 'W' + w).eval() for w in WINDOWS}, 'bay': float(c.Baywidth.eval()),
					   'store': float(c.Storefront.eval()), 'balc': float(c.Balconies.eval()),
					   'balc_style': c.Balconystyle.eval(), 'balc_depth': float(c.Balconydepth.eval()),
					   'fins': float(c.Fins.eval()), 'fin_depth': float(c.Findepth.eval()),
					   'bands': float(c.Bands.eval()), 'band_depth': float(c.Banddepth.eval()),
					   'shuffle': bool(c.Shufflecolors.eval())},
			'roof': {'ch': {k: getattr(c, 'R' + k).eval() for k in ROOFS}, 'pitch': float(c.Roofpitch.eval()),
					 'dome': float(c.Domeheight.eval()), 'parapet': float(c.Parapets.eval()),
					 'objects': float(c.Rooftop.eval()), 'antenna': float(c.Antenna.eval()),
					 'antenna_h': float(c.Antennaheight.eval())},
			'extras': {'fire': float(c.Firestairs.eval()), 'spiral': float(c.Spiralstairs.eval()),
					   'lift': float(c.Lifts.eval()), 'porch': float(c.Porches.eval()), 'columns': c.Columns.eval()}}


def reroll(comp):
	"""Reroll Each Cycle (Grow): nº de ciclo escrito en grow_state solo cuando cambia (1 recálculo por ciclo)."""
	t = comp.op('grow_state')
	try:
		return int(t[0, 0].val) * 7919
	except Exception:
		return 0


def pack(mesh):
	vp, vn, va, ea, eb, n1, n2 = mesh.arrays()
	nv, ne = len(vp), len(ea)
	rv, re = rows(nv), rows(ne)
	img = np.zeros((3 * rv + 4 * re + 1, W, 4), dtype=np.float32)

	def put(row0, arr, nrows):
		flat = np.zeros((nrows * W, 4), dtype=np.float32)
		if len(arr):
			flat[:len(arr)] = arr
		img[row0:row0 + nrows] = flat.reshape(nrows, W, 4)
	put(0, vp, rv)
	put(rv, vn, rv)
	put(2 * rv, va, rv)
	for k, arr in enumerate((ea, eb, n1, n2)):
		put(3 * rv + k * re, arr, re)
	# volúmenes (Grow): texel k = (base, orden, centro x, centro z); orden por base y nº. Puntos de interés (Tour)
	part = vn[:, 3].astype(np.int32) if nv else np.zeros(0, np.int32)
	n = min(int(part.max()) + 1 if nv else 0, W)
	info, poi = [], []
	for k in range(n):
		sel = part == k
		if not sel.any():
			info.append((0.0, 0.0, 0.0, 0.0))
			continue
		q = vp[sel, :3]
		lo, hi = q.min(axis=0), q.max(axis=0)
		cx, cz = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[2] + hi[2])
		info.append((float(lo[1]), 0.0, float(cx), float(cz)))
		poi.append((float(cx), float(hi[1]), float(cz)))
		poi.append((float(cx), float(0.5 * (lo[1] + hi[1])), float(hi[2])))
	order = sorted(range(n), key=lambda k: (round(info[k][0], 2), k))
	for r, k in enumerate(order):
		info[k] = (info[k][0], float(r), info[k][2], info[k][3])
	if n:
		img[3 * rv + 4 * re, :n] = np.asarray(info, dtype=np.float32)
	return img, nv // 3, ne, rv, re, n, poi


# ---------------------------------------------------------------------------
# Recálculo sin tirones: un hilo calcula build + pack con los pars ya leídos (Rebuild Smooth) y geo_poll (Execute,
# encendido solo mientras hay trabajo) lo aplica al terminar. Mientras, se sigue viendo el edificio anterior. Con el
# hilo trabajando, el intervalo de cambio de Python baja a 0,5 ms para que TouchDesigner no espere (0 frames perdidos).
# Reroll Each Cycle: el edificio de la vuelta siguiente se precalcula y el cambio solo copia la textura.
# El estado vive en sys (no en el storage, que se guardaría en el .toe); la clave lleva _VER (nuevo al recargar el código).
# ---------------------------------------------------------------------------
import sys
import threading

CACHE_N = 3
SWITCH = 0.0005
_ST = sys.__dict__.setdefault('_building3d_geo', {})
_VER = '%08x:' % random.getrandbits(32)          # cambia al recargar este código: invalida la caché


def compute(p):
	mesh, bbox, preset, nm = build(p)
	img, nt, ne, rv, re, nparts, poi = pack(mesh)
	return {'img': img, 'nt': nt, 'ne': ne, 'rv': rv, 're': re, 'nparts': nparts, 'poi': poi, 'bbox': bbox,
			'preset': preset, 'nm': nm}


def _state(comp):
	return _ST.setdefault(comp.path, {'cache': [], 'job': None, 'queue': [], 'last': None, 'sw': None})


def _get(st, key):
	for k, r in st['cache']:
		if k == key:
			return r
	return None


def _put(st, key, res, keep=None):
	"""Caché de CACHE_N resultados; nunca se descarta el que está en pantalla (keep)."""
	c = [(k, r) for k, r in st['cache'] if k != key] + [(key, res)]
	while len(c) > CACHE_N:
		j = next((n for n, (k, _) in enumerate(c) if k != keep and k != key), 0)
		c.pop(j)
	st['cache'] = c


def _run(job):
	try:
		job['res'] = compute(job['p'])
	except Exception as e:
		job['err'] = repr(e)
	job['done'] = True


def _start(comp, st):
	while st['job'] is None and st['queue']:
		key, p = st['queue'].pop(0)
		if _get(st, key) is not None:
			continue
		if st['sw'] is None:
			st['sw'] = sys.getswitchinterval()
			sys.setswitchinterval(SWITCH)
		job = {'key': key, 'p': p, 'done': False}
		st['job'] = job
		threading.Thread(target=_run, args=(job,), daemon=True).start()
		pl = comp.op('geo_poll')
		if pl is not None and not pl.par.active.eval():
			pl.par.active = True


def _request(comp, st, key, p, front):
	if _get(st, key) is not None or (st['job'] is not None and st['job']['key'] == key):
		return
	st['queue'] = [(k, q) for k, q in st['queue'] if k != key]
	if front:
		st['queue'].insert(0, (key, p))
	else:
		st['queue'].append((key, p))
	_start(comp, st)


def poll(comp):
	"""geo_poll, al inicio de cada frame mientras hay trabajo: aplica lo terminado y se apaga al acabar."""
	st = _state(comp)
	job = st['job']
	if job is not None and job['done']:
		st['job'] = None
		if 'res' in job:
			_put(st, job['key'], job['res'], st['last'])
			comp.op('geo_data').cook(force=True)
		else:
			print('geo_data: AVISO', job.get('err'))
		_start(comp, st)
	if st['job'] is None and not st['queue']:
		if st['sw'] is not None:
			sys.setswitchinterval(st['sw'])
			st['sw'] = None
		pl = comp.op('geo_poll')
		if pl is not None:
			pl.par.active = False


def next_params(comp, p):
	"""Reroll Each Cycle (Loop o Audio Hit): los pars de la vuelta siguiente (reroll() suma 7919 por vuelta)."""
	c = comp.par
	g = getattr(c, 'Growtrigger', None)
	if g is not None and g.eval() in ('loop', 'hit') and c.Reroll.eval():
		q = dict(p)
		q['seed'] = p['seed'] + 7919
		return q
	return None


def apply(scriptOp, comp, res):
	scriptOp.copyNumpyArray(res['img'])
	rv, re = res['rv'], res['re']
	t = comp.op('geo_info')
	new = [['tris', str(res['nt'])], ['edges', str(res['ne'])], ['rv', str(rv)], ['re', str(re)], ['volumes', str(res['nm'])],
		   ['preset', res['preset']], ['parts', str(res['nparts'])], ['rp', str(3 * rv + 4 * re)]]
	new += [[k, '%.4f' % v] for k, v in zip(('minx', 'miny', 'minz', 'maxx', 'maxy', 'maxz'), res['bbox'])]
	st = _state(comp)
	if st.get('info_rows') != new:
		t.clear()                                              # sin leer sus celdas ni el storage: bucle de cocinado
		t.appendRows(new)
		st['info_rows'] = new
	tp = comp.op('geo_poi')
	if tp is not None:
		txt = ''.join(chr(9).join('%.3f' % v for v in q) + chr(10) for q in res['poi'])
		if st.get('poi_txt') != txt:
			tp.text = txt                                      # sin leer tp.text: crearía una dependencia (recálculo cada frame)
			st['poi_txt'] = txt


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = params(comp)
	ver = _VER
	key = ver + repr(p)
	st = _state(comp)
	rb = getattr(comp.par, 'Rebuildmode', None)
	smooth = rb is None or rb.eval() == 'smooth'
	res = _get(st, key)
	old = _get(st, st['last']) if st['last'] is not None else None
	if res is None and (not smooth or old is None):
		res = compute(p)                                       # Instant, o la primera vez (carga en frío)
		_put(st, key, res, st['last'])
	if res is not None:
		apply(scriptOp, comp, res)
		st['last'] = key
	else:
		scriptOp.copyNumpyArray(old['img'])                    # sigue el anterior hasta que termine el hilo
		_request(comp, st, key, p, True)
	nq = next_params(comp, p)
	if nq is not None:
		_request(comp, st, ver + repr(nq), nq, False)
	return
'''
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

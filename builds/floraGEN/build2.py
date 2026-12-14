# floraGEN — build2: crecimiento y movimiento (fase 2). Ejecutar DENTRO del COMP después de build1. Idempotente.
# build2.py se monta desde build2_src.py + builds/_shared/libclock_module.py con assemble.py.
#
#   Grow (página nueva): la planta crece con un fader o en bucle a tempo (crece, se queda y sale: Reverse, Wither
#        —hojas y pétalos se caen y el tallo se recoge—, Fade o Cut), a saltos por beat (Step), con los tallos
#        desfasados (Stagger) y otra planta en cada vuelta (Reroll Each Cycle). Los tallos se dibujan, las hojas se
#        despliegan y las flores nacen cerradas (capullo) y se abren. Todo en los vertex shaders.
#   Motion (página nueva): Sway (viento), Gust (racha en cada golpe), Bloom Pulse (los pétalos respiran con el beat),
#        reloj común de la librería (Sync Timeline / Manual, Resync). Camera: Spin (° por beat).
#   anim (Script CHOP): crecimiento, viento y pulsos de este frame; solo se recalcula cada frame si algo se mueve.

comp = me.parent()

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
# 1. Parámetros: Grow y Motion (nuevas), Spin en Camera
# ---------------------------------------------------------------------------
CAM_NEW = ('Spin',)
saved = snapshot_pages(('Grow', 'Motion'))
saved.update(snapshot(CAM_NEW))
for pg in list(comp.customPages):
	if pg.name in ('Grow', 'Motion'):
		pg.destroy()
for n in CAM_NEW:
	p = getattr(comp.par, n, None)
	if p is not None:
		p.destroy()

BEATS = ['0.25', '0.5', '1', '2', '4', '8', '16', '32', '64']
BLAB = ['1/4', '1/2', '1', '2', '4', '8', '16', '32', '64']
pg = comp.appendCustomPage('Grow')
pmenu(pg, 'Growtrigger', 'Trigger', ['manual', 'loop'], ['Manual (Grow)', 'Loop (Beats)'], 'loop')
num(pg, 'Grow', 'Grow', 1.0, 0, 1, (True, True))
pmenu(pg, 'Growtime', 'Grow Time (beats)', BEATS[2:], BLAB[2:], '8')
pmenu(pg, 'Growstep', 'Step (beats)', ['0'] + BEATS[:5], ['Smooth'] + BLAB[:5], '0')
pmenu(pg, 'Growhold', 'Hold (beats)', ['0'] + BEATS[2:8], ['0'] + BLAB[2:8], '4')
pmenu(pg, 'Growout', 'Out', ['reverse', 'wither', 'fade', 'cut'], ['Reverse', 'Wither', 'Fade', 'Cut'], 'wither')
pmenu(pg, 'Outtime', 'Out Time (beats)', BEATS[2:8], BLAB[2:8], '4')
toggle(pg, 'Reroll', 'Reroll Each Cycle', True)
num(pg, 'Stagger', 'Stagger', 0.5, 0, 1, (True, True))

pm = comp.appendCustomPage('Motion')
num(pm, 'Sway', 'Sway', 0.3, 0, 2, (True, False))
pmenu(pm, 'Swayperiod', 'Sway Period (beats)', BEATS[3:8], BLAB[3:8], '8')
num(pm, 'Gust', 'Gust', 0.0, 0, 2, (True, False))
pmenu(pm, 'Gustevery', 'Gust Every (beats)', BEATS[1:7], BLAB[1:7], '4')
num(pm, 'Bloompulse', 'Bloom Pulse', 0.0, 0, 1, (True, False))
pmenu(pm, 'Bloomevery', 'Bloom Every (beats)', BEATS[1:7], BLAB[1:7], '1')
pmenu(pm, 'Sync', 'Sync', ['timeline', 'manual'], ['Timeline', 'Manual'], 'timeline')
num(pm, 'Bpm', 'BPM (Manual)', 120, 40, 240, (True, False))
pm.appendPulse('Resync', label='Resync')

pc = page('Camera')
num(pc, 'Spin', 'Spin (° per beat)', 0.0, -20, 20, (False, False))
restore(saved)

comp.par.Grow.enableExpr = "me.par.Growtrigger.eval() == 'manual'"
for n in ('Growtime', 'Growstep', 'Growhold', 'Growout', 'Outtime', 'Reroll'):
	comp.par[n].enableExpr = "me.par.Growtrigger.eval() == 'loop'"
comp.par.Outtime.enableExpr = "me.par.Growtrigger.eval() == 'loop' and me.par.Growout.eval() != 'cut'"
comp.par.Swayperiod.enableExpr = "me.par.Sway.eval() > 0"
comp.par.Gustevery.enableExpr = "me.par.Gust.eval() > 0"
comp.par.Bloomevery.enableExpr = "me.par.Bloompulse.eval() > 0"
comp.par.Bpm.enableExpr = "me.par.Sync.eval() == 'manual'"

# ---------------------------------------------------------------------------
# 2. Reloj común, util (crecimiento, viento, giro) y anim (Script CHOP)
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

MARK = '# ---- fase 2: crecimiento y movimiento ----'
UTIL2 = MARK + '''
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
	p = comp.par
	return grow_loop(comp) or p.Sway.eval() > 0 or p.Gust.eval() > 0 or p.Bloompulse.eval() > 0


def spin_rate(comp):
	"""Grados por segundo del giro integrado de la cámara; 0 = vuelve al Azimuth."""
	return float(comp.par.Spin.eval()) * tempo_bps(comp)


def chan(comp, name, default=0.0):
	n = comp.op(name)
	try:
		return float(n[0].eval()) if n is not None and n.numChans else default
	except Exception:
		return default


def grow_value(comp, beats):
	"""(crecimiento 0..1, marchitado 0..1, opacidad 0..1, nº de ciclo)."""
	p = comp.par
	if not grow_loop(comp):
		return min(max(float(p.Grow.eval()), 0.0), 1.0), 0.0, 1.0, 0
	G = float(p.Growtime.eval())
	H = float(p.Growhold.eval())
	out = p.Growout.eval()
	O = 0.0 if out == 'cut' else float(p.Outtime.eval())
	L = max(G + H + O, 0.25)
	ph = beats - math.floor(beats / L) * L
	cyc = int(math.floor(beats / L))
	g, w, fade = 1.0, 0.0, 1.0
	if ph < G:
		S = float(p.Growstep.eval())
		if S > 0:
			k = math.floor(ph / S)
			f = ph / S - k
			e = min(f / 0.35, 1.0)
			e = 1.0 - (1.0 - e) ** 3
			g = (k + e) * S / G
		else:
			g = ph / G
	elif ph >= G + H:
		o = (ph - G - H) / max(O, 1e-6)
		if out == 'reverse':
			g = 1.0 - o
		elif out == 'wither':
			w = o
		elif out == 'fade':
			fade = 1.0 - o
	return min(max(g, 0.0), 1.0), min(max(w, 0.0), 1.0), min(max(fade, 0.0), 1.0), cyc


def pulse(beats, every, power):
	f = beats / max(every, 1e-3)
	return (1.0 - (f - math.floor(f))) ** power


def anim(comp):
	"""Crecimiento, viento y pulsos de este frame (lo lee el Script CHOP anim)."""
	p = comp.par
	on = clock_on(comp)
	beats = chan(comp, 'null_beats') if on else 0.0
	g, w, fade, cyc = grow_value(comp, beats)
	H = max(info(comp, 'ymax', 1.0), 0.05)
	sway = float(p.Sway.eval()) * 0.06 * H
	phase = 2.0 * math.pi * beats / max(float(p.Swayperiod.eval()), 0.25) if sway > 0 else 0.0
	gust = float(p.Gust.eval()) * pulse(beats, float(p.Gustevery.eval()), 2.0) if p.Gust.eval() > 0 else 0.0
	bloom = float(p.Bloompulse.eval()) * pulse(beats, float(p.Bloomevery.eval()), 3.0) if p.Bloompulse.eval() > 0 else 0.0
	return {'grow': g, 'wither': w, 'fade': fade, 'sway': sway, 'phase': phase % (2.0 * math.pi * 64.0),
			'gust': gust, 'bloom': bloom, 'height': H,
			'cycle': float(cyc) if (grow_loop(comp) and p.Reroll.eval()) else 0.0}


_cam1 = cam


def cam(comp):
	"""El de la fase 1 con el giro de Spin sumado al Azimuth (solo lee el giro con Spin: si no, cocinaría cada frame)."""
	if float(comp.par.Spin.eval()) == 0.0:
		return _cam1(comp)
	sp = comp.op('null_spin')
	extra = 0.0
	try:
		extra = float(sp[0].eval()) if sp is not None and sp.numChans else 0.0
	except Exception:
		extra = 0.0
	if extra == 0.0:
		return _cam1(comp)
	return cam_az(comp, float(comp.par.Azimuth.eval()) + extra)


def cam_az(comp, az_deg):
	p = comp.par
	a, e = math.radians(az_deg), math.radians(p.Elevation.eval())
	d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
	r = (math.cos(a), 0.0, -math.sin(a))
	u = (d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0])
	cx, cz, rad = info(comp, 'cx'), info(comp, 'cz'), max(0.05, info(comp, 'rad', 0.5))
	y0, y1 = info(comp, 'ymin'), info(comp, 'ymax', 1.0)
	c = (cx, (y0 + y1) * 0.5, cz)
	hx = rad
	hy = (y1 - y0) * 0.5 * math.cos(e) + rad * abs(math.sin(e))
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = max(0.05, p.Zoom.eval())
	margin = 1.12
	R = math.sqrt(rad * rad + ((y1 - y0) * 0.5) ** 2) + 0.01
	if p.Projection.eval() == 'ortho':
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		t = [c[i] + r[i] * p.Panx.eval() * ow * 0.5 + u[i] * p.Pany.eval() * oh * 0.5 for i in range(3)]
		dist = 4.0 * R
		return [t[i] + d[i] * dist for i in range(3)], t, ow, max(0.01, dist - 2.5 * R), dist + 2.5 * R, True
	th = math.tan(math.radians(p.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(hx / th, hy / tv) * margin / zoom + rad * 0.5
	t = [c[i] + r[i] * p.Panx.eval() * dist * th + u[i] * p.Pany.eval() * dist * tv for i in range(3)]
	return [t[i] + d[i] * dist for i in range(3)], t, 2.0 * dist * th, max(0.01, dist - 2.5 * R), dist + 2.5 * R, False
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección: las de fases siguientes se quedan detrás
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL2.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL2
U = "op('util').module."
P = 'parent().par.'

# reloj: Speed CHOP (Manual) o el reloj común (Timeline) → null_beats; giro integrado → null_spin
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

sr = make(constantCHOP, 'spin_rate', -950, -550)
setpar(sr, 'const0name', 'deg')
setexpr(sr, 'const0value', U + 'spin_rate(parent())')
ssp = make(speedCHOP, 'spin_speed', -775, -550)
connect(ssp, 0, sr)
setpar(ssp, 'limittype', 'loop')
setpar(ssp, 'min', 0.0)
setpar(ssp, 'max', 360.0)
setexpr(ssp, 'reset', "op('spin_rate')[0] == 0")
ns_ = make(nullCHOP, 'null_spin', -600, -550)
connect(ns_, 0, ssp)
setpar(ns_, 'cooktype', 'always')

gs = make(tableDAT, 'grow_state', -600, 150)
if gs.numRows < 1:
	gs.appendRow(['0'])
gs[0, 0] = '0'

ANIM = '''# anim: crecimiento, viento y pulsos de este frame (util.anim). Solo se recalcula cada frame si lee el reloj.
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
an.cook(force=True)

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

# ---------------------------------------------------------------------------
# 3. Shaders: crecimiento, apertura, marchitado y viento (reescriben los de la fase 1)
# ---------------------------------------------------------------------------
COMMON_V = '''uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = nº de cápsulas, y = Rc, z = nº de piezas, w = Rk
uniform vec4 uGrow;     // x = crecimiento 0..1, y = pasada (0 profundidad, 1 color), z = marchitado 0..1, w = opacidad
uniform vec4 uLine;     // x = ancho de línea (px), y = orto, z = px en el mundo, w = ancho del detalle (px)
uniform vec4 uRes;
uniform vec4 uMotion;   // x = viento (mundo), y = fase, z = racha, w = alto de la planta
uniform vec4 uBloom;    // x = pulso de los pétalos
vec4 FetchK(int i, int row0) { return texelFetch(sGeo, ivec2(i % 1024, row0 + i / 1024), 0); }
// viento: se dobla más arriba; ola a lo alto y racha en el golpe
vec3 Sway(vec3 p)
{
	float H = max(uMotion.w, 1e-4);
	float h = clamp(p.y / H, 0.0, 1.5);
	float s = sin(uMotion.y + p.y / H * 2.2 + p.x / H * 3.0) + uMotion.z * 1.6;
	return p + vec3(1.0, 0.0, 0.35) * uMotion.x * h * h * s;
}
'''
CAPS_V = '''// caps_mat (vertex): una instancia = un tramo de tallo (cápsula de radio variable) dibujado en px de pantalla.
// Lleva también los tramos vecinos de su cadena: el contorno no se dibuja dentro de ellos (curvas sin costuras).
// Crece cortando el tramo por su nacimiento; al marchitarse (segunda mitad) el tallo se recoge.
''' + COMMON_V + '''noperspective out vec2 vPx;
flat out vec4 vSeg;     // a.xy, b.xy (px)
flat out vec2 vRad;     // ra, rb (px)
flat out vec4 vPrev;
flat out vec4 vNext;
flat out vec4 vNR;      // radios del anterior y del siguiente (0 = no hay)
flat out vec4 vInfo;    // x = material, y = tipo
mat4 C;
mat4 Pm;
bool Cap(int j, out vec2 a, out vec2 b, out float ra, out float rb, out vec4 ca, out vec4 cb, out vec4 D)
{
	int Rc = int(uGeo.y + 0.5);
	vec4 A = FetchK(j, 0);
	vec4 B = FetchK(j, Rc);
	D = FetchK(j, 2 * Rc);
	int kind = int(mod(D.w, 4.0) + 0.5);
	float g = uGrow.x * (1.0 - clamp((uGrow.z - 0.55) / 0.45, 0.0, 1.0));
	if (kind == 2)
	{
		vec3 right = vec3(C[0][0], C[1][0], C[2][0]);
		vec3 c0 = A.xyz;
		A.xyz = c0 - right * B.x;
		B.xyz = c0 + right * B.x;
	}
	else
	{
		if (g <= D.x) return false;
		float f = clamp((g - D.x) / max(D.y - D.x, 1e-5), 0.0, 1.0);
		B = mix(A, B, f);
		A.xyz = Sway(A.xyz);
		B.xyz = Sway(B.xyz);
	}
	vec4 va = C * vec4(A.xyz, 1.0), vb = C * vec4(B.xyz, 1.0);
	ca = Pm * va;
	cb = Pm * vb;
	a = (ca.xy / ca.w * 0.5 + 0.5) * uRes.xy;
	b = (cb.xy / cb.w * 0.5 + 0.5) * uRes.xy;
	bool ortho = uLine.y > 0.5;
	float minr = uLine.x * 0.5 + 0.3;
	ra = max(A.w / (uLine.z * (ortho ? 1.0 : max(-va.z, 0.01))), minr);
	rb = max(B.w / (uLine.z * (ortho ? 1.0 : max(-vb.z, 0.01))), minr);
	return true;
}
void main()
{
	C = uTDMats[TDCameraIndex()].cam;
	Pm = uTDMats[TDCameraIndex()].proj;
	int i = TDInstanceID();
	vec2 a, b; float ra, rb; vec4 ca, cb, D;
	bool ok = i < int(uGeo.x + 0.5) && Cap(i, a, b, ra, rb, ca, cb, D);
	if (!ok)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	int links = int(D.w / 4.0 + 0.01);
	vPrev = vec4(0.0); vNext = vec4(0.0); vNR = vec4(0.0);
	vec2 a2, b2; float r1, r2; vec4 c1, c2, D2;
	if ((links & 1) != 0 && Cap(i - 1, a2, b2, r1, r2, c1, c2, D2)) { vPrev = vec4(a2, b2); vNR.xy = vec2(r1, r2); }
	if ((links & 2) != 0 && Cap(i + 1, a2, b2, r1, r2, c1, c2, D2)) { vNext = vec4(a2, b2); vNR.zw = vec2(r1, r2); }
	vSeg = vec4(a, b);
	vRad = vec2(ra, rb);
	vInfo = vec4(D.z, mod(D.w, 4.0), 0.0, 0.0);
	vec3 P0 = TDPos();
	float s = P0.x > 0.0 ? 1.0 : 0.0;
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = b - a;
	dir = dot(dir, dir) > 1e-6 ? normalize(dir) : vec2(1.0, 0.0);
	float R = max(ra, rb) + uLine.x + 2.0;
	vec2 base = s > 0.5 ? b : a;
	vec4 c0 = s > 0.5 ? cb : ca;
	vec2 off = dir * (s * 2.0 - 1.0) * R + vec2(-dir.y, dir.x) * side * R;
	vPx = base + off;
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	// pasada de color un poco hacia la cámara: pasa la prueba contra su propia profundidad y la de sus vecinos
	if (uGrow.y > 0.5) c0.z -= 0.0005 * c0.w;
	gl_Position = c0;
}
'''
CAPS_P = '''// caps_mat (pixel): relleno + contorno a tinta en px; pasada 0 = solo profundidad (donde el centro del píxel está dentro)
uniform vec4 uGrow;
uniform vec4 uLine;
uniform vec4 uInk;
uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)
noperspective in vec2 vPx;
flat in vec4 vSeg;
flat in vec2 vRad;
flat in vec4 vPrev;
flat in vec4 vNext;
flat in vec4 vNR;
flat in vec4 vInfo;
layout(location = 0) out vec4 oFragColor;
float CapD(vec2 p, vec2 a, vec2 b, float ra, float rb)
{
	vec2 ba = b - a;
	float h = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
	return length(p - a - ba * h) - mix(ra, rb, h);
}
void main()
{
	TDCheckDiscard();
	float d = CapD(vPx, vSeg.xy, vSeg.zw, vRad.x, vRad.y);
	if (uGrow.y < 0.5)
	{
		if (d > 0.0 || uGrow.w < 0.999) discard;
		oFragColor = vec4(0.0);
		return;
	}
	float cov = clamp(0.5 - d, 0.0, 1.0);
	if (cov < 0.002) discard;
	float lw = uLine.x;
	float ink = clamp(d + lw + 0.5, 0.0, 1.0);
	if (vNR.x > 0.0) ink *= clamp(CapD(vPx, vPrev.xy, vPrev.zw, vNR.x, vNR.y) + lw + 0.5, 0.0, 1.0);
	if (vNR.z > 0.0) ink *= clamp(CapD(vPx, vNext.xy, vNext.zw, vNR.z, vNR.w) + lw + 0.5, 0.0, 1.0);
	if (vInfo.y > 1.5) ink = 1.0;
	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);
	vec4 c = mix(uStemFill, ic, ink) * cov * uGrow.w;
	oFragColor = TDOutputSwizzle(c);
}
'''
CARDS_V = '''// cards_mat (vertex): una instancia = una pieza plana (hoja, pétalo, centro) colocada en 3D.
// Crece desde su base: las hojas se alargan y después se despliegan a lo ancho; los pétalos nacen cerrados hacia el
// eje de su flor (capullo) y se abren; al marchitarse se doblan hacia abajo, caen y se apagan (cada una a su tiempo).
''' + COMMON_V + '''out vec2 vST;           // s = a lo largo (0 base, 1 punta), t = de través (-1..1 = medio ancho)
flat out vec4 vShape;   // forma, clase, semilla, muesca
flat out float vAsp;    // largo / medio ancho
flat out float vFade;
void main()
{
	int i = TDInstanceID();
	int o = 3 * int(uGeo.y + 0.5), Rk = int(uGeo.w + 0.5);
	vec4 T0 = FetchK(i, o), T1 = FetchK(i, o + Rk), T2 = FetchK(i, o + 2 * Rk), T3 = FetchK(i, o + 3 * Rk);
	vec3 fn = FetchK(i, o + 4 * Rk).xyz;
	float lp = clamp((uGrow.x - T3.x) / max(T3.y - T3.x, 1e-5), 0.0, 1.0);
	int cls = int(T1.w + 0.5);
	float seed = T2.w;
	float wc = clamp((uGrow.z - 0.45 * seed) * 2.2, 0.0, 1.0);
	if (i >= int(uGeo.z + 0.5) || lp <= 0.0 || wc >= 1.0)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	float Ul = length(T1.xyz), Vl = length(T2.xyz);
	vec3 Un = T1.xyz / max(Ul, 1e-6), Vn = T2.xyz / max(Vl, 1e-6);
	float su, sv;
	if (cls == 0)
	{
		su = smoothstep(0.0, 0.65, lp);
		sv = smoothstep(0.2, 1.0, lp);
	}
	else if (cls == 1)
	{
		su = sv = clamp(lp * 2.0, 0.0, 1.0) * (1.0 + 0.18 * uBloom.x);
		float open = smoothstep(0.4, 1.0, lp) * (1.0 - 0.35 * uBloom.x);
		if (dot(fn, fn) > 0.5)
			Un = normalize(mix(fn * 0.92 + Un * 0.08, Un, open));
	}
	else
	{
		su = sv = lp * (1.0 + 0.12 * uBloom.x);
	}
	vec3 O = T0.xyz;
	if (wc > 0.0)
	{
		Un = normalize(mix(Un, vec3(0.0, -1.0, 0.0), wc * 0.75));
		O.y = max(O.y - wc * wc * uMotion.w * 0.35, min(O.y, Ul * su * 0.85));   // cae y se posa en el suelo
		O.x += wc * wc * uMotion.w * 0.08 * (seed - 0.5);
	}
	vec3 Uax = Un * Ul * su, Vax = Vn * Vl * sv;
	vec3 P0 = TDPos();
	float s = mix(-0.08, 1.08, P0.x + 0.5);
	float t = P0.y * 2.0 * 1.15;
	vec3 wp = Sway(O + Uax * s + Vax * t);
	vST = vec2(s, t);
	vShape = vec4(T0.w, T1.w, seed, T3.z);
	vAsp = Ul * max(su, 1e-3) / max(Vl * max(sv, 1e-3), 1e-6);
	vFade = 1.0 - wc;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(wp, 1.0));
	if (uGrow.y > 0.5) gl_Position.z -= 0.0005 * gl_Position.w;
}
'''
CARDS_P = '''// cards_mat (pixel): forma por función implícita (ancho según la posición a lo largo), contorno a tinta de ancho
// exacto en px (el gradiente da la escala; de canto la pieza se ve como una línea), nervios, rayado y punteado
uniform vec4 uGrow;
uniform vec4 uLine;     // x = ancho de línea, w = ancho del detalle
uniform vec4 uDetail;   // x = detalle de hojas (0 none, 1 midrib, 2 veins, 3 hatch), y = de pétalos (0 none, 1 hatch, 2 veins), z = estilo (0 Line, 1 Fill)
uniform vec4 uInk;
uniform vec4 uPaper;
uniform vec4 uLeaf;
uniform vec4 uPetal;
uniform vec4 uCenter;
in vec2 vST;
flat in vec4 vShape;
flat in float vAsp;
flat in float vFade;
layout(location = 0) out vec4 oFragColor;
float Hash(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }
float Width(int sh, float s)
{
	float x = clamp(s, 0.0, 1.0);
	if (sh == 0) return pow(sin(3.14159 * x), 0.75);
	if (sh == 1) return pow(sin(3.14159 * pow(x, 0.65)), 1.1);
	if (sh == 2 || sh == 3) return pow(sin(3.14159 * pow(x, 1.6)), 0.6);
	if (sh == 4) return pow(1.0 - x, 0.7) * clamp(x * 12.0, 0.0, 1.0) * 0.9 + 0.1 * (1.0 - x);
	return 1.0;
}
void main()
{
	TDCheckDiscard();
	float s = vST.x, t = vST.y;
	int sh = int(vShape.x + 0.5), cls = int(vShape.y + 0.5);
	float asp = vAsp;
	float w = Width(sh, s);
	float f;
	if (sh == 6)
		f = length(vec2((s - 0.5) * 2.0, t)) - 1.0;
	else
	{
		f = abs(t) - w;
		f = max(f, max(-s, s - 1.0) * asp);
		if (vShape.w > 0.0)
			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));
	}
	// derivadas fuera de ramas que dependen del píxel
	float gf = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);
	float gt = max(length(vec2(dFdx(t), dFdy(t))), 1e-6);
	float dpx = f / gf;
	if (uGrow.y < 0.5)
	{
		if (dpx > 0.0 || vFade < 0.999 || uGrow.w < 0.999) discard;
		oFragColor = vec4(0.0);
		return;
	}
	float cov = clamp(0.5 - dpx, 0.0, 1.0);
	if (cov < 0.002) discard;
	float lw = uLine.x, dw = uLine.w;
	float ink = clamp(dpx + lw + 0.5, 0.0, 1.0);
	float det = 0.0;
	float inside = clamp(-dpx - lw, 0.0, 1.0);
	int ld = int(uDetail.x + 0.5), pd = int(uDetail.y + 0.5);
	float seed = vShape.z;
	if (cls == 0 && ld >= 1)
	{
		det = max(det, clamp(dw * 0.5 + 0.5 - abs(t) / gt, 0.0, 1.0) * step(s, 0.93));
		if (ld >= 2)
		{
			float n = 5.0 + floor(seed * 4.0);
			float q = (s - abs(t) * 0.28) * n;
			float gq = max(length(vec2(dFdx(q), dFdy(q))), 1e-6);
			float lim = ld == 3 ? 0.55 : 0.85;
			float lv = clamp(dw * 0.5 + 0.5 - abs(fract(q + 0.5) - 0.5) / gq, 0.0, 1.0);
			lv *= step(abs(t), w * lim) * step(0.04, s) * step(s, 0.92);
			if (ld == 3)
			{
				float q2 = (s - abs(t) * 0.5) * n * 5.0;
				float gq2 = max(length(vec2(dFdx(q2), dFdy(q2))), 1e-6);
				float hv = clamp(dw * 0.4 + 0.5 - abs(fract(q2 + 0.5) - 0.5) / gq2, 0.0, 1.0);
				lv = max(lv, hv * step(abs(t), w * (0.25 + 0.2 * Hash(floor(q2) + seed * 97.0))));
			}
			det = max(det, lv);
		}
	}
	else if (cls == 1 && pd >= 1)
	{
		float m = t / (s + 0.06) * (pd == 1 ? 5.0 : 2.2) + seed * 7.0;
		float gm = max(length(vec2(dFdx(m), dFdy(m))), 1e-6);
		float lv = clamp(dw * 0.5 + 0.5 - abs(fract(m + 0.5) - 0.5) / gm, 0.0, 1.0);
		float len = pd == 1 ? 0.22 + 0.33 * Hash(floor(m) + seed * 31.0) : 0.8;
		det = lv * step(s, len) * step(pd == 1 ? 0.1 + 0.06 * Hash(floor(m) + seed * 53.0) : 0.04, s);
	}
	else if (cls == 2)
	{
		vec2 q = vec2((s - 0.5) * 2.0, t);
		float best = 1e3;
		for (int k = 0; k < 34; k++)
		{
			float rr = sqrt((float(k) + 0.5) / 34.0) * 0.8;
			float aa = float(k) * 2.39996;
			best = min(best, length(q - rr * vec2(cos(aa), sin(aa))));
		}
		det = clamp(0.5 - (best - 0.08) / gt, 0.0, 1.0);
	}
	det *= inside;
	float lines = max(ink, det);
	vec4 fill = uPaper;
	if (uDetail.z > 0.5)
	{
		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : uCenter.rgb);
		if (!gl_FrontFacing) base *= 0.85;
		fill = vec4(base, 1.0);
	}
	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);
	vec4 c = mix(fill, ic, lines) * cov * vFade * uGrow.w;
	oFragColor = TDOutputSwizzle(c);
}
'''
comp.op('caps_vertex').text = CAPS_V
comp.op('caps_pixel').text = CAPS_P
comp.op('cards_vertex').text = CARDS_V
comp.op('cards_pixel').text = CARDS_P

def set_uniform(m, uname, exprs):
	"""Crea o rehace el uniform uname en la página Vectors del MAT (los demás se quedan)."""
	idx = None
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			idx = i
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
			setexpr(m, 'vec%dvalue%s' % (idx, cn), e)

A = "op('anim')['%s']"
for name in ('caps_mat', 'caps_depth_mat', 'cards_mat', 'cards_depth_mat'):
	m = comp.op(name)
	depth = 'depth' in name
	set_uniform(m, 'uGrow', (A % 'grow', '0' if depth else '1', A % 'wither', A % 'fade'))
	set_uniform(m, 'uMotion', (A % 'sway', A % 'phase', A % 'gust', A % 'height'))
	set_uniform(m, 'uBloom', (A % 'bloom', None, None, None))
print('build2: OK  grow=%s caps=%s cards=%s' % (an['grow'].eval() if an.numChans else '?', comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]))

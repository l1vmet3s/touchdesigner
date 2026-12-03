# strobeFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → strobe (GLSL: Color Flash / Blackout / Image Gate / Invert) → null_fx → cross1 → switch1 → out1
#   st_exec (Execute, inicio de frame) → util.tick → st_state → null_state (envolvente, nº de destello…)
#   Reloj: libclock (Sync = Timeline) / beat_speed (Manual / Free) → null_beats; Rate Free: hz_rate → hz_speed → null_cycles
#
# Rate Tempo: cada destello cae en la rejilla del beat (ciclo = beats / división); Build recorre las divisiones
# entre From y To CUANTIZADAS (1 → 1/2 → 1/4…), así el build-up siempre va a tempo. Rate Free: Hz con curva
# exponencial, integrados (cambiar la velocidad no salta). Safety Max Rate: techo en Hz (en Tempo, la división
# más rápida que no lo pasa). Un destello que empieza entre dos frames se ve al menos un frame.
# Sin nada en in1, saca los destellos sobre transparente a la resolución del proyecto.

comp = me.parent()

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
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def snapshot(pages):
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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
MODES = ['flash', 'blackout', 'gate', 'invert']
BLENDS = ['over', 'add', 'screen']
COLORS = ['white', 'custom', 'randomhue', 'palette']
# divisiones de beat (de lenta a rápida): valor = beats por destello
DIVS = (['16', '8', '4', '2', '1', '0.5', '0.25', '0.125', '0.0625', '0.03125', '0.015625'],
		['16 beats (4 bars)', '8 beats (2 bars)', '4 beats (1 bar)', '2 beats', '1 beat', '1/2', '1/4', '1/8',
		 '1/16', '1/32', '1/64'])

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Strobe', 'Rate', 'Color', 'Trigger', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Strobe')
pmenu(pg, 'Mode', 'Mode', MODES, ['Color Flash', 'Blackout (image off on flash)', 'Image Gate (image only on flash)', 'Invert'], 'flash')
pmenu(pg, 'Blend', 'Flash Blend', BLENDS, ['Over', 'Add', 'Screen'], 'over')
num(pg, 'Opacity', 'Max Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Duty', 'Duty (on part of period)', 0.5, 0.01, 1.0, (True, True))
num(pg, 'Attack', 'Attack (ms)', 0.0, 0.0, 200.0)
num(pg, 'Decay', 'Decay (ms)', 0.0, 0.0, 500.0)                    # cola tras la parte encendida, tipo flash de foto
comp.par.Blend.enableExpr = "me.par.Mode == 'flash'"

pg = comp.appendCustomPage('Rate')
pmenu(pg, 'Ratemode', 'Rate Mode', ['tempo', 'free'], ['Tempo (beat divisions)', 'Free (Hz)'], 'tempo')
num(pg, 'Build', 'Build', 0.0, 0.0, 1.0, (True, True))              # el fader: 0 = apagado (al cargar no parpadea), 1 = la frecuencia To
num(pg, 'Buildcurve', 'Build Curve', 1.0, 0.25, 4.0)                # > 1: acelera al final del recorrido
num(pg, 'Buildopacity', 'Build → Opacity', 0.0, 0.0, 1.0, (True, True))   # 1: la opacidad sube con el fader
pmenu(pg, 'Fromdiv', 'From (beats)', DIVS[0], DIVS[1], '1')
pmenu(pg, 'Todiv', 'To (beats)', DIVS[0], DIVS[1], '0.0625')
toggle(pg, 'Triplets', 'Triplets (× 2/3)', False)
num(pg, 'Fromhz', 'From (Hz)', 1.0, 0.1, 30.0)
num(pg, 'Tohz', 'To (Hz)', 10.0, 0.1, 30.0)
num(pg, 'Maxrate', 'Safety Max Rate (Hz)', 12.0, 0.5, 30.0, (True, True))   # techo para fotosensibilidad
p = pg.appendStr('Rateinfo', label='Rate Now')[0]
p.readOnly = True
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
for n in ('Fromdiv', 'Todiv', 'Triplets', 'Sync'):
	comp.par[n].enableExpr = "me.par.Ratemode == 'tempo'"
comp.par.Bpm.enableExpr = "me.par.Ratemode == 'tempo' and me.par.Sync == 'manual'"
for n in ('Fromhz', 'Tohz'):
	comp.par[n].enableExpr = "me.par.Ratemode == 'free'"

pg = comp.appendCustomPage('Color')
pmenu(pg, 'Colormode', 'Color', COLORS, ['White', 'Custom', 'Random Hue (per flash)', 'Palette'], 'white')
pg.appendRGB('Color', label='Custom Color')
for c, v in zip('rgb', (1.0, 0.1, 0.3)):
	p = comp.par['Color' + c]
	p.default = p.val = v
num(pg, 'Huesat', 'Random Hue Saturation', 1.0, 0.0, 1.0, (True, True))
for c in 'rgb':
	comp.par['Color' + c].enableExpr = "me.par.Colormode == 'custom'"
comp.par.Huesat.enableExpr = "me.par.Colormode == 'randomhue'"

pg = comp.appendCustomPage('Trigger')
pg.appendPulse('Flash', label='Flash (one)')
pg.appendMomentary('Hold', label='Hold (strobe at To while pressed)')
num(pg, 'Flashlength', 'Flash Length (ms)', 60.0, 10.0, 500.0)

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: reloj, Build, envolvente; Execute por frame → st_state
# ---------------------------------------------------------------------------
UTIL = '''# util: el estado del strobo en cada frame (tick, desde st_exec) y valores para expresiones.
import math

DIVS = [16.0, 8.0, 4.0, 2.0, 1.0, 0.5, 0.25, 0.125, 0.0625, 0.03125, 0.015625]
CHANS = ['env', 'count', 'opacity', 'rate']
STATE = {}                     # por ruta del COMP


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def out_res(comp):
	"""Con entrada, su resolución; sin ella, la del proyecto (destellos sobre transparente)."""
	if has_input(comp):
		i = comp.op('in1')
		return i.width, i.height
	return project_size()


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	try:
		return float(op('/local/time').par.tempo.eval())
	except Exception:
		return 120.0


def bps(comp):
	return tempo(comp) / 60.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


# accesores que la fase 2 redefine al final del módulo (Python busca el nombre al llamarlo)
def val(comp, name):
	"""Valor de un par que puede llevar Modulate (build2: audiomod.val)."""
	return comp.par[name].eval()


def build(comp):
	return 1.0 if comp.par.Hold.eval() else comp.par.Build.eval()


def flash_gain(comp, s, k, div):
	"""Brillo de un destello nuevo (k = su nº de ciclo, div = beats por destello o None en Free): 1 en la fase 1."""
	return 1.0


def curve(comp, b):
	return max(0.0, min(1.0, b)) ** max(comp.par.Buildcurve.eval(), 1e-3)


def tempo_divs(comp):
	"""Divisiones de From a To, en el orden del recorrido del Build (× 2/3 con Triplets)."""
	a = DIVS.index(float(comp.par.Fromdiv.eval()))
	b = DIVS.index(float(comp.par.Todiv.eval()))
	ds = DIVS[a:b + 1] if a <= b else DIVS[b:a + 1][::-1]
	k = 2.0 / 3.0 if comp.par.Triplets.eval() else 1.0
	return [d * k for d in ds]


def current_div(comp, b):
	"""Beats por destello según el Build (cuantizado) y el techo de seguridad (sigue en la rejilla)."""
	ds = tempo_divs(comp)
	i = min(len(ds) - 1, int(curve(comp, b) * len(ds)))
	d = ds[i]
	mx = max(comp.par.Maxrate.eval(), 0.1)
	while bps(comp) / d > mx:
		d *= 2.0
	return d


def free_hz(comp):
	"""Hz en Rate Free (0 con el Build a 0): From → To en exponencial, con el techo de seguridad."""
	b = build(comp)
	if comp.par.Ratemode.eval() != 'free' or b <= 0.0 or comp.par.Bypass.eval():
		return 0.0
	f0, f1 = max(comp.par.Fromhz.eval(), 0.01), max(comp.par.Tohz.eval(), 0.01)
	return min(f0 * (f1 / f0) ** curve(comp, b), comp.par.Maxrate.eval())


def envelope(comp, t, period):
	"""Brillo en el instante t (s) del periodo: encendido Duty × periodo (con Attack) y cola de Decay."""
	p = comp.par
	on = val(comp, 'Duty') * period
	a, d = val(comp, 'Attack') / 1000.0, val(comp, 'Decay') / 1000.0
	if t < on:
		return min(1.0, t / a) if a > 0.0 else 1.0
	return max(0.0, 1.0 - (t - on) / d) if d > 0.0 else 0.0


def flash(comp):
	"""Pulso Flash: un destello suelto (lo pinta el siguiente tick)."""
	s = STATE.setdefault(comp.path, {})
	s['flash_t'] = absTime.seconds
	s['flash_new'] = True


def label_div(d):
	for v, n in ((1.0, '1'), (0.5, '1/2'), (0.25, '1/4'), (0.125, '1/8'), (0.0625, '1/16'), (0.03125, '1/32'), (0.015625, '1/64')):
		if abs(d - v) < 1e-6:
			return n
		if abs(d - v * 2.0 / 3.0) < 1e-6:
			return n + 'T'
	return '%g' % d


def tick(comp):
	p = comp.par
	s = STATE.setdefault(comp.path, {})
	if p.Bypass.eval():
		return
	b = build(comp)
	env, rate, info = 0.0, 0.0, 'off'
	if b > 0.0:
		d = None
		if p.Ratemode.eval() == 'tempo':
			d = current_div(comp, b)
			cyc = beats(comp) / d
			rate = bps(comp) / d
			info = '%s beat · %.1f Hz' % (label_div(d), rate)
		else:
			n = comp.op('null_cycles')
			cyc = float(n[0].eval()) if n.numChans else 0.0
			rate = free_hz(comp)
			info = '%.1f Hz' % rate
		if rate >= p.Maxrate.eval() - 1e-6:
			info += ' (safety max)'
		period = 1.0 / max(rate, 1e-3)
		k = math.floor(cyc)
		env = envelope(comp, (cyc - k) * period, period)
		if s.get('k') is not None and k != s['k']:
			s['count'] = s.get('count', 0) + 1
			s['gain'] = flash_gain(comp, s, k, d if p.Ratemode.eval() == 'tempo' else None)
			env = max(env, 1.0)                    # empezó entre dos frames: que se vea al menos uno
		s['k'] = k
		env *= s.get('gain', 1.0)
	else:
		s['k'] = None
	# Flash manual
	if s.pop('flash_new', False):
		s['count'] = s.get('count', 0) + 1
		env = 1.0
	else:
		dt = absTime.seconds - s.get('flash_t', -1e9)
		fl = max(p.Flashlength.eval() / 1000.0, 1e-3)
		if dt < fl:
			env = max(env, 1.0 - dt / fl)
	op_ = val(comp, 'Opacity') * (1.0 + (curve(comp, b) - 1.0) * val(comp, 'Buildopacity'))
	vals = [env, float(s.get('count', 0) % 65536), op_, rate]
	last = s.get('last')
	sc = comp.op('st_state')
	for i, v in enumerate(vals):
		if last is None or last[i] != v:
			sc.par['const%dvalue' % i] = v
	s['last'] = vals
	if s.get('info') != info:
		s['info'] = info
		p.Rateinfo.val = info
'''
ud = make(textDAT, 'util', -775, -450)
ud.par.language = 'python'
ud.text = UTIL

EXEC = '''# st_exec: el estado del strobo una vez por frame
def onFrameStart(frame):
	op('util').module.tick(me.parent())
	return
'''
ex = make(executeDAT, 'st_exec', -600, -450)
ex.text = EXEC
setpar(ex, 'framestart', True)
for n in ('start', 'create', 'exit', 'frameend', 'playstatechange', 'devicechange', 'projectpresave', 'projectpostsave'):
	setpar(ex, n, False)

CHANS = ['env', 'count', 'opacity', 'rate']
ts = make(constantCHOP, 'st_state', -425, -450)
ts.seq.const.numBlocks = len(CHANS)
for i, n in enumerate(CHANS):
	setpar(ts, 'const%dname' % i, n)
	pv = ts.par['const%dvalue' % i]
	if pv.mode != ParMode.CONSTANT:
		pv.mode = ParMode.CONSTANT
tn = make(nullCHOP, 'null_state', -250, -450)
tn.inputConnectors[0].connect(ts)

PE = '''# param_exec: Flash y Resync
def onPulse(par):
	if par.name == 'Flash':
		op('util').module.flash(me.parent())
	elif par.name == 'Resync':
		op('util').module.resync(me.parent())
	return
'''
pe = make(parameterexecuteDAT, 'param_exec', -75, -450)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Flash Resync')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)

# ---------------------------------------------------------------------------
# 3. Reloj: libclock / Speed CHOP (Tempo) y Hz integrados (Free)
# ---------------------------------------------------------------------------
P = 'parent().par.'
U = "op('util').module."
# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py (tools/splice_module.py)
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
lcd = make(textDAT, 'libclock', -425, -800)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -775, -650)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'bps(parent())')
bs = make(speedCHOP, 'beat_speed', -600, -650)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -775, -750)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -425, -650)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -250, -650)
nb.inputConnectors[0].connect(bw)
hr = make(constantCHOP, 'hz_rate', -775, -550)
setpar(hr, 'const0name', 'hz')
setexpr(hr, 'const0value', U + 'free_hz(parent())')
hs = make(speedCHOP, 'hz_speed', -600, -550)
hs.inputConnectors[0].connect(hr)
nc = make(nullCHOP, 'null_cycles', -425, -550)
nc.inputConnectors[0].connect(hs)

# ---------------------------------------------------------------------------
# 4. Shader
# ---------------------------------------------------------------------------
STROBE = '''// strobe: Color Flash (Over / Add / Screen) / Blackout / Image Gate / Invert, premultiplicado.
// El brillo del destello (envolvente) lo calcula util.tick por frame; aquí solo se aplica.
out vec4 fragColor;
uniform vec4 uSt;       // x = envolvente (0..1), y = opacidad máxima, z = nº de destello, w = hay entrada
uniform vec4 uMode;     // x = modo (0 flash, 1 blackout, 2 gate, 3 invert), y = blend (0 over, 1 add, 2 screen), z = color (0 blanco, 1 custom, 2 tono al azar), w = saturación del tono
uniform vec4 uCol;      // rgb = color custom

uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
vec3 Hue(float h, float s)
{
	vec3 c = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
	return mix(vec3(1.0), c, s);
}
// color de este destello
vec3 FlashColor()
{
	int m = int(uMode.z + 0.5);
	if (m == 1) return uCol.rgb;
	if (m == 2) return Hue(float(Hash(uint(uSt.z) * 2654435761u + 7u) & 0xFFFFu) / 65535.0, uMode.w);
	return vec3(1.0);
}

void main()
{
	vec4 img = uSt.w > 0.5 ? texture(sTD2DInputs[0], vUV.st) : vec4(0.0);
	float a = clamp(uSt.x * uSt.y, 0.0, 1.0);          // cuánto destello en este frame
	int mode = int(uMode.x + 0.5);
	vec4 o = img;
	if (mode == 0)
	{
		vec3 c = FlashColor();
		int b = int(uMode.y + 0.5);
		if (b == 0)      o = vec4(c, 1.0) * a + img * (1.0 - a);
		else if (b == 1) o = vec4(min(img.rgb + c * a, vec3(max(img.a, a))), max(img.a, a));
		else             o = vec4(1.0 - (1.0 - img.rgb) * (1.0 - c * a), max(img.a, a));
	}
	else if (mode == 1) o = img * (1.0 - a);                          // Blackout: la imagen se apaga en el destello
	else if (mode == 2) o = img * a;                                  // Image Gate: la imagen solo en el destello
	else                o = vec4(mix(img.rgb, img.a - img.rgb, a), img.a);   // Invert (premultiplicado)
	fragColor = TDOutputSwizzle(o);
}
'''
i1 = make(inTOP, 'in1', -775, 0)
sd = make(textDAT, 'strobe_shader', -600, 150)
sd.par.language = 'glsl'
sd.text = STROBE
st = make(glslTOP, 'strobe', -600, 0)
st.inputConnectors[0].connect(i1)
setpar(st, 'pixeldat', 'strobe_shader')
setpar(st, 'computedat', '')
setpar(st, 'outputresolution', 'custom')
setexpr(st, 'resolutionw', U + 'out_res(parent())[0]')
setexpr(st, 'resolutionh', U + 'out_res(parent())[1]')
setexpr(st, 'format', "'useinput' if %shas_input(parent()) else 'rgba8fixed'" % U)

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

S = "op('null_state')['%s']"
uniforms(st, [
	('uSt', (S % 'env', S % 'opacity', S % 'count', 'float(%shas_input(parent()))' % U)),
	('uMode', ("%r.index(%sMode.eval())" % (MODES, P), "%r.index(%sBlend.eval())" % (BLENDS, P),
			   "%r.index(%sColormode.eval())" % (COLORS, P), P + 'Huesat')),
	('uCol', (P + 'Colorr', P + 'Colorg', P + 'Colorb')),
])
for d in list(st.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'strobe_info', -425, 150)
setpar(info, 'op', 'strobe')

nf = make(nullTOP, 'null_fx', -425, 0)
nf.inputConnectors[0].connect(st)
cr = make(crossTOP, 'cross1', -250, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
setpar(cr, 'outputresolution', 'custom')          # sin entrada, in1 no manda la resolución
setexpr(cr, 'resolutionw', U + 'out_res(parent())[0]')
setexpr(cr, 'resolutionh', U + 'out_res(parent())[1]')
sw = make(switchTOP, 'switch1', -75, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 100, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'strobe'
comp.par.opviewer = './out1'
print('build1: hecho')

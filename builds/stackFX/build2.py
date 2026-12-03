# stackFX — build2: efectos con estado (fase 2): Trails, Time (Echo / Posterize Time), reloj de beats
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script), después de build1. Idempotente.
#
# Por hueco k (además de lo de build1):
#   glsl_slot_k con 2 color buffers: 0 = salida (con Dry/Wet), 1 = estado puro del efecto
#   state_k (Render Select, buffer 1) ← feedback_k (Target = state_k) → fbsel_k → glsl input 1
#       fbsel_k (Switch): con un efecto sin estado da `empty` y el feedback no cocina
#   cache_k (Cache TOP de la entrada del hueco) → echo_k_1..3 (Cache Select) → glsl inputs 2..4
#       solo activa con Time · Echo; si no, tamaño 1 y sin cocinar
#   beat_rate → beat_speed (Speed CHOP) → null_beats: Spin del Mirror y Posterize por beats
#
# El shader de build1 se amplía: build2 añade sus declaraciones y efectos tras la marca
# '// ---- fase 2 ----' y sustituye main (re-ejecutable: corta en la marca antes de añadir).

comp = me.parent()
N = 4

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def slider(p, default, lo, hi, clamp_lo=None, clamp_hi=None):
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = clamp_lo is not None
	p.clampMax = clamp_hi is not None
	if clamp_lo is not None:
		p.min = clamp_lo
	if clamp_hi is not None:
		p.max = clamp_hi
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
EFFECTS = ['none', 'color', 'gradmap', 'dither', 'chroma', 'mirror', 'trails', 'time']
EFFECT_LABELS = ['None', 'Color', 'Gradmap', 'Dither', 'Chroma', 'Mirror / Kaleido', 'Trails', 'Time (Echo / Posterize)']
for k in range(1, N + 1):                      # amplía los menús de build1 conservando el valor
	p = getattr(comp.par, 'Effect%d' % k)
	v = p.eval()
	p.menuNames, p.menuLabels = EFFECTS, EFFECT_LABELS
	if v in EFFECTS:
		p.val = v

OWN = ('Trails', 'Time')
saved = {}
for pg in list(comp.customPages):
	if pg.name in OWN:
		for p in pg.pars:
			if p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
		pg.destroy()
for name in ('Sync', 'Bpm', 'Mispin'):         # pars de build2 en páginas de build1
	p = getattr(comp.par, name, None)
	if p is not None:
		saved[name] = p.val
		p.destroy()

pg = [x for x in comp.customPages if x.name == 'Chain'][0]
p = menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
p.startSection = True
slider(pg.appendFloat('Bpm', label='Manual BPM')[0], 120.0, 40, 200, 1)

pg = [x for x in comp.customPages if x.name == 'Mirror'][0]
slider(pg.appendFloat('Mispin', label='Spin (deg/beat)')[0], 0.0, -90, 90)

pg = comp.appendCustomPage('Trails')
slider(pg.appendFloat('Trpersist', label='Persistence')[0], 0.9, 0, 1, 0, 1)
menu(pg, 'Trblend', 'Blend', ['over', 'add', 'screen', 'max'], ['Over', 'Add', 'Screen', 'Max'], 'screen')
slider(pg.appendFloat('Trzoom', label='Zoom (per frame)')[0], 1.0, 0.95, 1.05, 0.5)
slider(pg.appendFloat('Trrotate', label='Rotate (deg/frame)')[0], 0.0, -5, 5)
slider(pg.appendFloat('Troffsetx', label='Offset X (per frame)')[0], 0.0, -0.02, 0.02)
slider(pg.appendFloat('Troffsety', label='Offset Y (per frame)')[0], 0.0, -0.02, 0.02)
p = pg.appendPulse('Trreset', label='Reset Trails')[0]; p.startSection = True

pg = comp.appendCustomPage('Time')
menu(pg, 'Tmmode', 'Mode', ['echo', 'posterize'], ['Echo', 'Posterize Time'], 'echo')
p = slider(pg.appendInt('Tmdelay', label='Echo Delay (frames)')[0], 4, 1, 10, 1, 10); p.startSection = True
slider(pg.appendInt('Tmechoes', label='Echoes')[0], 3, 1, 3, 1, 3)
slider(pg.appendFloat('Tmdecay', label='Echo Decay')[0], 0.6, 0, 1, 0, 1)
menu(pg, 'Tmcacheres', 'Echo Cache Resolution', ['full', 'half'], ['Full', 'Half'], 'full')
p = menu(pg, 'Tmholdunit', 'Hold Unit', ['frames', 'beats'], ['Frames', 'Beats'], 'frames'); p.startSection = True
slider(pg.appendInt('Tmhold', label='Hold (frames)')[0], 4, 1, 30, 1)
slider(pg.appendFloat('Tmholdbeats', label='Hold (beats)')[0], 0.5, 0.125, 4, 0.03125)
p = pg.appendPulse('Tmreset', label='Reset Time')[0]; p.startSection = True

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			continue
		p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
try:
	order = ['Chain', 'Color', 'Gradmap', 'Dither', 'Chroma', 'Mirror', 'Trails', 'Time', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (se añade a util)
# ---------------------------------------------------------------------------
MARK = '\n# ---- fase 2 ----\n'
UTIL2 = MARK + '''STATEFUL = ('trails', 'time')

def effect(comp, k):
	return getattr(comp.par, 'Effect%d' % k).eval()

def stateful(comp, k):
	# 1 si el hueco k usa su feedback (Trails, Posterize Time) y está procesando.
	e = effect(comp, k)
	return int(on(comp, k) and (e == 'trails' or (e == 'time' and comp.par.Tmmode.eval() == 'posterize')))

def echo(comp, k):
	return int(on(comp, k) and effect(comp, k) == 'time' and comp.par.Tmmode.eval() == 'echo')

def cachesize(comp, k):
	p = comp.par
	return int(p.Tmdelay.eval()) * int(p.Tmechoes.eval()) + 1 if echo(comp, k) else 1

def echoindex(comp, k, i):
	# Cache Select: 0 = el frame más reciente, negativo = anteriores.
	return -i * int(comp.par.Tmdelay.eval()) if echo(comp, k) else 0

def rate(comp):
	# Beats por segundo; lo integra beat_speed (los beats no saltan si cambia el tempo).
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0 if t is not None else float(comp.time.tempo) / 60.0
	except Exception:
		return 2.0

def tick(comp, frame, hold_slope):
	# Posterize Time: 1 el frame en que se captura una imagen nueva, 0 mientras se mantiene.
	# Por beats: null_hold = pendiente de los beats cuantizados a Hold (≠ 0 solo el frame del salto).
	p = comp.par
	if p.Tmholdunit.eval() == 'beats':
		return int(abs(hold_slope) > 1e-6)
	return int(int(frame) % max(int(p.Tmhold.eval()), 1) == 0)

def reset_feedback(comp):
	for k in range(1, N + 1):
		f = comp.op('feedback%d' % k)
		if f is not None:
			f.par.resetpulse.pulse()
		c = comp.op('cache%d' % k)
		if c is not None:
			c.par.resetpulse.pulse()
'''
u = comp.op('util')
u.text = u.text.split(MARK)[0] + UTIL2

pe = comp.op('param_exec')
base_pars = [n for n in pe.par.pars.eval().split() if n not in ('Trreset', 'Tmreset')]
setpar(pe, 'pars', ' '.join(base_pars + ['Trreset', 'Tmreset']))
if "'Trreset'" not in pe.text:
	pe.text = pe.text.replace('''def onPulse(par):
	n = par.name
''', '''def onPulse(par):
	n = par.name
	if n in ('Trreset', 'Tmreset'):
		op('util').module.reset_feedback(par.owner)
		return
''')

# ---------------------------------------------------------------------------
# 3. Shader: declaraciones, efectos 6 y 7, main nuevo
# ---------------------------------------------------------------------------
SMARK = '// ---- fase 2 ----'
FX2 = SMARK + '''
// Estado (input 1 = feedback del buffer 1 de este hueco) y ecos (inputs 2..4 = Cache Select).
layout(location = 1) out vec4 fragState;
uniform vec4 uTr0;      // persistencia, blend (0 over, 1 add, 2 screen, 3 max), zoom, giro (rad/frame)
uniform vec4 uTr1;      // offset x, y (UV/frame)
uniform vec4 uTm0;      // modo (0 echo, 1 posterize), nº de ecos, decay, tick (1 = capturar)

vec4 Prev(vec2 uv) { return texture(sTD2DInputs[1], uv); }

// 6 · Trails: el frame anterior (transformado, ×persistencia) mezclado con el actual
vec4 FxTrails(vec4 c, vec2 uv, vec2 res) {
	float asp = res.x / res.y;
	vec2 q = (uv - 0.5) * vec2(asp, 1.0);
	float cs = cos(uTr0.w), sn = sin(uTr0.w);
	q = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / max(uTr0.z, 0.01);   // giro y zoom inversos
	vec2 puv = q / vec2(asp, 1.0) + 0.5 - uTr1.xy;
	vec4 prev = (puv.x < 0.0 || puv.y < 0.0 || puv.x > 1.0 || puv.y > 1.0) ? vec4(0.0) : Prev(puv);
	prev *= clamp(uTr0.x, 0.0, 1.0);
	int m = int(uTr0.y + 0.5);
	if (m == 0) return c + prev * (1.0 - c.a);
	if (m == 1) return min(c + prev, vec4(1.0));
	if (m == 2) return c + prev - c * prev;
	return max(c, prev);
}

// 7 · Time: Echo (frames de la caché con decay, en Screen) o Posterize Time (mantener el frame)
vec4 FxTime(vec4 c, vec2 uv) {
	if (uTm0.x > 0.5) return uTm0.w > 0.5 ? c : Prev(uv);
	vec4 o = c;
	float g = 1.0;
	int n = int(uTm0.y + 0.5);
	for (int i = 1; i <= 3; i++) {
		if (i > n) break;
		g *= clamp(uTm0.z, 0.0, 1.0);
		vec4 e = (i == 1 ? texture(sTD2DInputs[2], uv) : i == 2 ? texture(sTD2DInputs[3], uv) : texture(sTD2DInputs[4], uv)) * g;
		o = o + e - o * e;
	}
	return o;
}

void main() {
	vec2 uv = vUV.st;
	vec2 res = uTD2DInfos[0].res.zw;
	vec4 c = Src(uv);
	int fx = int(uSlot.x + 0.5);
	vec4 o = c;
	if (fx == 1)      o = FxColor(c);
	else if (fx == 2) o = FxGradmap(c);
	else if (fx == 3) o = FxDither(uv, res);
	else if (fx == 4) o = FxChroma(uv);
	else if (fx == 5) o = FxMirror(uv, res);
	else if (fx == 6) o = FxTrails(c, uv, res);
	else if (fx == 7) o = FxTime(c, uv);
	fragColor = TDOutputSwizzle(mix(c, o, clamp(uSlot.y, 0.0, 1.0)));
	fragState = TDOutputSwizzle(o);
}
'''
sh = comp.op('slot_pixel')
txt = sh.text.split(SMARK)[0]
if 'layout(location = 0) out vec4 fragColor;' not in txt:
	txt = txt.replace('out vec4 fragColor;', 'layout(location = 0) out vec4 fragColor;', 1)
i = txt.find('void main()')                     # el main de build1 se sustituye
if i >= 0:
	txt = txt[:i]
sh.text = txt.rstrip() + '\n\n' + FX2

# ---------------------------------------------------------------------------
# 4. Red
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -700)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "op('util').module.rate(parent())")
bs = make(speedCHOP, 'beat_speed', 175, -700)
connect(bs, 0, br)
nb = make(nullCHOP, 'null_beats', 350, -700)
# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py. Switch entre el
# contador propio (beat_speed) y el común (beat_lib); con la animación parada, el común se congela.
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
lcd = make(textDAT, 'libclock', nb.nodeX + 175, nb.nodeY - 120)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', bs.nodeX, bs.nodeY - 120)
setpar(bl, 'const0name', 'rate')                # mismo nombre de canal que beat_speed
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', nb.nodeX, nb.nodeY - 120)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
connect(nb, 0, bw)
# Posterize por beats: beats cuantizados a Hold (floor) → pendiente ≠ 0 solo el frame del salto
lh = make(limitCHOP, 'limit_hold', 525, -700)
connect(lh, 0, nb)
setpar(lh, 'type', 'off')
setpar(lh, 'quantvalue', 'floor')
setexpr(lh, 'vstep', 'max(parent().par.Tmholdbeats.eval(), 0.001)')
sl = make(slopeCHOP, 'slope_hold', 700, -700)
connect(sl, 0, lh)
nh = make(nullCHOP, 'null_hold', 875, -700)
connect(nh, 0, sl)

emp = make(constantTOP, 'empty', 0, -550)
setpar(emp, 'outputresolution', 'custom')
setpar(emp, 'resolutionw', 16)
setpar(emp, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(emp, ch, 0)

P = 'parent().par.'

def set_uniform(g, uname, exprs):
	"""Sustituye (o añade) el bloque de uniform `uname` en la página Vectors."""
	names = [getattr(g.par, 'vec%dname' % n).eval() for n in range(g.seq.vec.numBlocks)]
	if uname in names:
		n = names.index(uname)
	else:
		n = g.seq.vec.numBlocks
		g.seq.vec.numBlocks = n + 1
		setpar(g, 'vec%dname' % n, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def ix(names, par):
	return '%r.index(%s%s.eval())' % (names, P, par)

for k in range(1, N + 1):
	x = 175 + (k - 1) * 350
	g = comp.op('glsl_slot%d' % k)
	setpar(g, 'numcolorbufs', 2)
	setexpr(g, 'format', "'rgba16float' if mod('util').effect(parent(), %d) in mod('util').STATEFUL else 'useinput'" % k)

	st = make(renderselectTOP, 'state%d' % k, x, -400)
	setpar(st, 'top', 'glsl_slot%d' % k)
	setpar(st, 'colorbufindex', 1)
	fb = make(feedbackTOP, 'feedback%d' % k, x - 120, -400)
	connect(fb, 0, comp.op('in1') if k == 1 else comp.op('switch%d_slot' % (k - 1)))
	setpar(fb, 'top', 'state%d' % k)
	fs = make(switchTOP, 'fbsel%d' % k, x - 60, -275)
	connect(fs, 0, emp)
	connect(fs, 1, fb)
	setexpr(fs, 'index', "mod('util').stateful(parent(), %d)" % k)
	connect(g, 1, fs)

	src = comp.op('in1') if k == 1 else comp.op('switch%d_slot' % (k - 1))
	ca = make(cacheTOP, 'cache%d' % k, x - 120, -550)
	connect(ca, 0, src)
	setexpr(ca, 'cachesize', "mod('util').cachesize(parent(), %d)" % k)
	setexpr(ca, 'active', "bool(mod('util').echo(parent(), %d))" % k)
	setexpr(ca, 'alwayscook', "bool(mod('util').echo(parent(), %d))" % k)
	setexpr(ca, 'outputresolution', "'half' if parent().par.Tmcacheres.eval() == 'half' else 'useinput'")
	for i in range(1, 4):
		cs = make(cacheselectTOP, 'echo%d_%d' % (k, i), x + 20 + (i - 1) * 60, -550 - (i - 1) * 40)
		setpar(cs, 'cachetop', 'cache%d' % k)
		setexpr(cs, 'index', "mod('util').echoindex(parent(), %d, %d)" % (k, i))
		connect(g, 1 + i, cs)

	set_uniform(g, 'uTr0', (P + 'Trpersist', ix(['over', 'add', 'screen', 'max'], 'Trblend'),
							P + 'Trzoom', P + 'Trrotate * 0.01745329'))
	set_uniform(g, 'uTr1', (P + 'Troffsetx', P + 'Troffsety', None, None))
	set_uniform(g, 'uTm0', (ix(['echo', 'posterize'], 'Tmmode'), P + 'Tmechoes', P + 'Tmdecay',
							"mod('util').tick(parent(), absTime.frame, op('null_hold')[0].eval())"))
	set_uniform(g, 'uMi0', (ix(['mirrorx', 'mirrory', 'quad', 'kaleido'], 'Mimode'), P + 'Misegments',
							"(%sMirotate + %sMispin * op('null_beats')[0].eval()) * 0.01745329" % (P, P), P + 'Mizoom'))
	for d in list(g.docked):                     # por si TD acopló algo nuevo al cambiar buffers
		if d.name != 'glsl_slot1_info':
			d.destroy()
print('build2: hecho')

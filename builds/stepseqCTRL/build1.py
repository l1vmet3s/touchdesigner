# stepseqCTRL v2 — build1: 4 casillas de valor a tempo (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a stepseqCTRL v1 (16 pasos; en tox/Old/stepseqCTRL_v1.tox).
#
#   beat_rate (beats/s) → beat_speed (Speed CHOP: integra, sin saltos al cambiar el tempo) → null_beats
#   clock (slot por expresión) → null_clock (Cook Always) → exec_clock (cambia → pulso)
#   live (value, r, g, b, step por expresión: el valor sale de la casilla actual, nunca se salta)
#   state (pulse) + live → merge_all → null_all → out1 value · out2 pulse · out3 step · out4 all
#   tile: 4 casillas con su valor, la actual iluminada, barra de fase
#
# v1 calculaba beats = absTime.seconds × BPM / 60: con TD abierto 2,8 h, +0,1 BPM saltaba 16,8 beats.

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
	o.viewer = True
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# limpieza de la v1 (si se ejecuta sobre el COMP antiguo)
OLD = ('Sequencer', 'Steps', 'Colors')
for pg in list(comp.customPages):
	if pg.name in OLD and getattr(comp.par, 'Active1', None) is not None:
		pg.destroy()
for n in [o.name for o in comp.children if o.name in ('ui', 'beat1', 'seqout', 'uidata', 'uiexec', 'seqCore', 'seqexec', 'ui_glsl',
		 'ui_info', 'ui_pixel', 'rangeexec', 'vtype_top', 'uidata_top', 'vtype_chop', 'ui_glsl_info', 'ui_glsl_pixel',
		 'ui_glsl_compute', 'uidata_callbacks', 'seqCore_callbacks', 'uidata_callbacks1') or
		 (o.name.startswith('build') and o.name not in ('build1', 'build2'))]:
	o = comp.op(n)
	if o is not None:
		o.destroy()

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Steps', 'Clock', 'View')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

pg = comp.appendCustomPage('Steps')
menu(pg, 'Type', 'Type', ['float', 'int', 'toggle', 'color'], ['Float', 'Int', 'Toggle', 'Color'], 'float')
for k, v in enumerate((1.0, 0.25, 1.0, 0.25)):
	p = num(pg, 'f', 'Step%d' % (k + 1), 'Step %d' % (k + 1), v, 0.0, 1.0, (False, False))
	try:
		p.enableExpr = "me.par.Type != 'color'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
for k, rgb in enumerate(((1, 0.2, 0.2), (0.2, 0.4, 1), (1, 0.85, 0.2), (0.3, 1, 0.5))):
	for sub, v in zip(pg.appendRGB('Color%d' % (k + 1), label='Color %d' % (k + 1)), rgb):
		sub.default = sub.val = v
		try:
			sub.enableExpr = "me.par.Type == 'color'"
		except Exception as e:
			print('build1: AVISO, enableExpr:', e)
menu(pg, 'Steps', 'Steps Used', ['2', '3', '4'], ['2', '3', '4'], '4')
menu(pg, 'Steplength', 'Step Length (beats)', ['0.25', '0.5', '1', '2', '4'], ['1/4', '1/2', '1', '2', '4'], '1')
menu(pg, 'Offset', 'Offset (beat)', ['0', '0.25', '0.5', '0.75'], ['0', '1/4', '1/2 (off-beat)', '3/4'], '0')
num(pg, 'i', 'Startstep', 'Start Step', 1, 1, 4)
num(pg, 'f', 'Glide', 'Glide (fraction of step)', 0.0, 0.0, 1.0)     # 0 = corte; 1 = todo el paso
p = pg.appendInt('Current', label='Current Step')[0]; p.readOnly = True

pg = comp.appendCustomPage('Clock')
p = pg.appendToggle('Play', label='Play')[0]; p.default = p.val = True
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
pg.appendPulse('Resync', label='Resync (Step 1 = now)')
pg.appendPulse('Tap', label='Tap Tempo')
p = pg.appendFloat('Tempo', label='Tempo (BPM, in)')[0]; p.readOnly = True

pg = comp.appendCustomPage('View')
p = pg.appendToggle('Panel', label='Panel in Node Tile')[0]; p.default = p.val = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: reloj integrado, casilla actual y valores (Python solo en el cambio de casilla para el
# pulso; el valor se calcula por expresión desde la casilla actual, así nunca se salta).
# Estado en comp.storage: ss_origin (beats del Resync), ss_prev (casilla anterior), ss_taps.


def rate(comp):
	"""Beats por segundo (0 con Play off); lo integra beat_speed."""
	p = comp.par
	if not p.Play.eval():
		return 0.0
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


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return round(max(p.Bpm.eval(), 1.0), 2)
	if mode == 'free':
		return 60.0
	t = op('/local/time')
	try:
		return round(float(t.par.tempo.eval()), 2) if t is not None else round(float(comp.time.tempo), 2)
	except Exception:
		return 120.0


def beats(comp):
	"""Timeline: el reloj común de la librería (libclock), alineado con los demás módulos; congelado
	con Play off. Manual / Free: el contador propio (beat_speed)."""
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		if comp.par.Play.eval():
			b = lc.module.beats()
			comp.store('ss_frozen', b)
			return b
		return comp.fetch('ss_frozen', 0.0, search=False)
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def origin(comp):
	"""Origen: en Timeline el del reloj común (Resync global); si no, el propio."""
	return 0.0 if comp.par.Sync.eval() == 'timeline' else comp.fetch('ss_origin', 0.0, search=False)


def nsteps(comp):
	return int(comp.par.Steps.eval())


def length(comp):
	return float(comp.par.Steplength.eval())


def pos(comp):
	"""Posición en casillas desde el Resync, con Offset (fracción de beat)."""
	return (beats(comp) - origin(comp) - float(comp.par.Offset.eval())) / length(comp)


def index(comp):
	"""Índice absoluto de casilla (sube 1 en cada cambio)."""
	return int(pos(comp) // 1)


def slot(comp, i=None):
	"""Casilla 0..Steps-1 para el índice i (por defecto el actual), con Start Step."""
	if i is None:
		i = index(comp)
	n = nsteps(comp)
	return (i + int(comp.par.Startstep.eval()) - 1) % n


def phase(comp):
	x = pos(comp)
	return x - int(x // 1)


def raw(comp, k):
	"""Valor de la casilla k (0..3) según Type: escalar o (r, g, b)."""
	p = comp.par
	t = p.Type.eval()
	if t == 'color':
		return tuple(getattr(p, 'Color%d%s' % (k + 1, c)).eval() for c in 'rgb')
	v = getattr(p, 'Step%d' % (k + 1)).eval()
	if t == 'int':
		return float(round(v))
	if t == 'toggle':
		return 1.0 if v >= 0.5 else 0.0
	return v


def value(comp):
	"""Valor actual con Glide: de la casilla anterior a la actual en Glide × paso (lineal).
	Int y Toggle no se deslizan."""
	i = index(comp)
	cur = raw(comp, slot(comp, i))
	g = comp.par.Glide.eval()
	if g <= 0.0 or comp.par.Type.eval() in ('int', 'toggle'):
		return cur
	prev = raw(comp, slot(comp, i - 1))
	t = min(phase(comp) / g, 1.0)
	if isinstance(cur, tuple):
		return tuple(a + (b - a) * t for a, b in zip(prev, cur))
	return prev + (cur - prev) * t


def scalar(comp):
	v = value(comp)
	return sum(v) / 3.0 if isinstance(v, tuple) else v


def channel(comp, c):
	v = value(comp)
	if not isinstance(v, tuple):
		return v
	return v['rgb'.index(c)]


def on_step(comp):
	"""Desde exec_clock (cambió el índice de casilla): pulso de un frame."""
	st = comp.op('state')
	if st is None or not comp.par.Play.eval():
		return
	st.par.const0value = 1.0
	run("args[0].op('state').par.const0value = 0.0", comp, delayFrames=1)


def resync(comp):
	"""Step 1 (Start Step) empieza ahora. En Timeline es GLOBAL: mueve el reloj común y realinea
	todos los módulos de la librería a la vez."""
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.store('ss_origin', beats(comp))


def tap(comp):
	"""Tap Tempo: 2+ toques (< 2 s) → BPM medio de los últimos, Manual BPM y Resync en el último."""
	now = absTime.seconds
	taps = [t for t in comp.fetch('ss_taps', [], search=False) if now - t < 8.0]
	if taps and now - taps[-1] > 2.0:
		taps = []
	taps = (taps + [now])[-5:]
	comp.store('ss_taps', taps)
	if len(taps) >= 2:
		gaps = [b - a for a, b in zip(taps, taps[1:])]
		p = comp.par
		p.Bpm = round(min(max(60.0 / (sum(gaps) / len(gaps)), 40.0), 300.0), 2)
		p.Sync = 'manual'
		resync(comp)


def label(comp, k):
	"""Texto de la casilla k en el tile."""
	if k >= nsteps(comp):
		return ''
	t = comp.par.Type.eval()
	if t == 'color':
		return ''
	v = raw(comp, k)
	if t == 'toggle':
		return 'ON' if v > 0.5 else 'OFF'
	if t == 'int':
		return '%d' % v
	return '%.2f' % v


def info(comp):
	p = comp.par
	off = {'0': '', '0.25': '  ·  offset 1/4', '0.5': '  ·  off-beat', '0.75': '  ·  offset 3/4'}[p.Offset.eval()]
	ln = {'0.25': '1/4', '0.5': '1/2'}.get(p.Steplength.eval(), p.Steplength.eval())
	return '%.1f BPM  ·  step %s%s%s' % (tempo(comp), ln, off, '' if p.Play.eval() else '  ·  stopped')
'''
ut = make(textDAT, 'util', 0, 400)
ut.par.language = 'python'
ut.text = UTIL

# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py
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
lcd = make(textDAT, 'libclock', 200, 400)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
U = "op('util').module."

br = make(constantCHOP, 'beat_rate', 0, 200)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 200, 200)
bs.inputConnectors[0].connect(br)
nb = make(nullCHOP, 'null_beats', 400, 200)
nb.inputConnectors[0].connect(bs)

ck = make(constantCHOP, 'clock', 0, 0)
setpar(ck, 'const0name', 'index')
setexpr(ck, 'const0value', U + 'index(parent())')
nc = make(nullCHOP, 'null_clock', 200, 0)
nc.inputConnectors[0].connect(ck)
setpar(nc, 'cooktype', 'always')                # el CHOP Execute no tira de su CHOP
ec = make(chopexecuteDAT, 'exec_clock', 400, 0)
setpar(ec, 'chop', 'null_clock')
setpar(ec, 'valuechange', True)
setpar(ec, 'offtoon', False)
ec.text = '''def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	op('util').module.on_step(parent())
	return
'''

pe = make(parameterexecuteDAT, 'param_exec', 600, 0)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync Tap')
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Resync':
		u.resync(parent())
	elif par.name == 'Tap':
		u.tap(parent())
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

st = make(constantCHOP, 'state', 0, -200)
setpar(st, 'const0name', 'pulse')
lv = make(constantCHOP, 'live', 0, -350)
for k, (n, e) in enumerate((('value', 'scalar(parent())'), ('r', "channel(parent(), 'r')"), ('g', "channel(parent(), 'g')"),
							('b', "channel(parent(), 'b')"), ('step', 'slot(parent()) + 1'))):
	setpar(lv, 'const%dname' % k, n)
	setexpr(lv, 'const%dvalue' % k, U + e)
mg = make(mergeCHOP, 'merge_all', 200, -275)
mg.inputConnectors[0].connect(st)
mg.inputConnectors[1].connect(lv)
na = make(nullCHOP, 'null_all', 400, -275)
na.inputConnectors[0].connect(mg)
setpar(na, 'cooktype', 'always')

# salidas limpias: value (r g b en Color), pulse, step, all
OUTS = [('value', "'r g b' if parent().par.Type.eval() == 'color' else 'value'"), ('pulse', None), ('step', None)]
for k, (n, expr) in enumerate(OUTS):
	s = make(selectCHOP, 'sel_' + n, 600, -200 - k * 120)
	s.inputConnectors[0].connect(na)
	if expr:
		setexpr(s, 'channames', expr)
	else:
		setpar(s, 'channames', n)
	o = make(outCHOP, 'out%d' % (k + 1), 800, -200 - k * 120)
	o.inputConnectors[0].connect(s)
	o.par.label = n
oa = make(outCHOP, 'out4', 800, -200 - 3 * 120)
oa.inputConnectors[0].connect(na)
oa.par.label = 'all'

# ---------------------------------------------------------------------------
# 3. Tile: 4 casillas con su valor, la actual iluminada, barra de fase
# ---------------------------------------------------------------------------
W, H = 320, 120
PANEL = '''// panel: casillas (valor como barra o color), la actual con marco claro, barra de fase abajo
uniform vec4 uS;     // x = casillas usadas, y = casilla actual (0..3), z = fase en la casilla, w = tipo (3 = color)
uniform vec4 uV;     // valores de las 4 casillas normalizados 0..1 (barra)
uniform vec4 uC0, uC1, uC2, uC3;   // colores (tipo Color)
out vec4 fragColor;
void main() {
	vec2 uv = vUV.st;
	vec2 px = uv * uTDOutputInfo.res.zw;
	vec3 col = vec3(0.06);
	int n = int(uS.x + 0.5);
	int cur = int(uS.y + 0.5);
	const float TOP = 0.78, BOT = 0.16;                 // zona de casillas (arriba: texto de estado)
	if (uv.y > BOT && uv.y < TOP) {
		float w = 1.0 / float(n);
		int k = int(uv.x / w);
		float lx = uv.x - float(k) * w;
		float gap = 3.0 / uTDOutputInfo.res.z;
		if (k < n && lx > gap && lx < w - gap) {
			vec3 c = (k == 0) ? uC0.rgb : (k == 1) ? uC1.rgb : (k == 2) ? uC2.rgb : uC3.rgb;
			float v = (k == 0) ? uV.x : (k == 1) ? uV.y : (k == 2) ? uV.z : uV.w;
			bool on = (k == cur);
			if (uS.w > 2.5) col = c * (on ? 1.0 : 0.45);
			else {
				col = on ? vec3(0.22, 0.2, 0.12) : vec3(0.13);
				float ly = (uv.y - BOT) / (TOP - BOT);
				if (ly < v) col = on ? vec3(0.95, 0.6, 0.2) : vec3(0.35, 0.3, 0.25);
			}
			float ex = min(lx - gap, w - gap - lx) * uTDOutputInfo.res.z;
			float ey = min(uv.y - BOT, TOP - uv.y) * uTDOutputInfo.res.w;
			if (on && min(ex, ey) < 2.5) col = vec3(1.0);   // marco de la casilla actual
		}
	}
	if (uv.y < 0.06) {                                     // fase dentro de la casilla
		col = vec3(0.16);
		float w = 1.0 / float(n);
		if (uv.x < (float(cur) + uS.z) * w) col = vec3(0.3, 0.8, 0.45);
	}
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
pd = make(textDAT, 'panel_shader', 1000, 200)
pd.par.language = 'glsl'
pd.text = PANEL
pb = make(glslTOP, 'panel_bg', 1000, 0)
setpar(pb, 'pixeldat', 'panel_shader')
setpar(pb, 'outputresolution', 'custom')
setpar(pb, 'resolutionw', W)
setpar(pb, 'resolutionh', H)
P = 'parent().par.'
NORM = "(lambda v, lo, hi: 1.0 if hi - lo < 1e-6 else (v - lo) / (hi - lo))"
vals = "[%sStep1.eval(), %sStep2.eval(), %sStep3.eval(), %sStep4.eval()]" % (P, P, P, P)
unis = [('uS', ('float(%sSteps.eval())' % P, U + 'slot(parent())', U + 'phase(parent())',
				"['float', 'int', 'toggle', 'color'].index(%sType.eval())" % P))]
unis.append(('uV', tuple("%s(%s[%d], min(min(%s), 0.0), max(%s))" % (NORM, vals, k, vals, vals) for k in range(4))))
for k in range(4):
	unis.append(('uC%d' % k, (P + 'Color%dr' % (k + 1), P + 'Color%dg' % (k + 1), P + 'Color%db' % (k + 1), '1')))
pb.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(pb, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(pb, 'vec%dvalue%s' % (i, cn), e)
for d in list(pb.docked):
	if d is not pd:
		d.destroy()

texts = []
for k in range(4):                               # valor de cada casilla, centrado en ella
	t = make(textTOP, 'panel_val%d' % (k + 1), 1000 + k * 150, -300)
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'resolutionw', W)
	setpar(t, 'resolutionh', H)
	setpar(t, 'bgalpha', 0.0)
	setpar(t, 'alignx', 'center')
	setpar(t, 'aligny', 'center')
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'fontsizex', 15)
	setpar(t, 'positionunit', 'pixels')
	setexpr(t, 'positionx', "(%d + 0.5) * %d / float(%sSteps.eval()) - %d" % (k, W, P, W // 2))
	setpar(t, 'positiony', 4)
	setexpr(t, 'text', U + 'label(parent(), %d)' % k)
	texts.append(t)
ti = make(textTOP, 'panel_info', 1600, -300)
setpar(ti, 'outputresolution', 'custom')
setpar(ti, 'resolutionw', W)
setpar(ti, 'resolutionh', H)
setpar(ti, 'bgalpha', 0.0)
setpar(ti, 'alignx', 'left')
setpar(ti, 'aligny', 'top')
setpar(ti, 'borderspace1', 6)
setpar(ti, 'borderspace2', 5)
setpar(ti, 'fontsizexunit', 'pixels')
setpar(ti, 'fontsizex', 12)
setpar(ti, 'fontautosize', 'fitiffat')
setexpr(ti, 'text', U + 'info(parent())')
pc = make(compositeTOP, 'panel_comp', 1200, 0)
for k, t in enumerate(texts + [ti]):
	pc.inputConnectors[k].connect(t)
pc.inputConnectors[len(texts) + 1].connect(pb)    # último input = fondo
setpar(pc, 'operand', 'over')
npn = make(nullTOP, 'null_panel', 1400, 0)
npn.inputConnectors[0].connect(pc)
comp.par.opviewer.expr = "'./null_panel' if me.par.Panel.eval() else './out4'"
comp.par.opviewer.mode = ParMode.EXPRESSION

try:
	comp.par.Current.expr = "me.op('util').module.slot(me) + 1"      # me = el COMP
	comp.par.Current.mode = ParMode.EXPRESSION
	comp.par.Tempo.expr = "me.op('util').module.tempo(me)"
	comp.par.Tempo.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, Current / Tempo:', e)
print('build1: hecho')

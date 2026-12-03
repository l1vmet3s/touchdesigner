# beatCTRL — build1: reloj a tempo con salidas limpias (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a Beat, RandomNum y RandomNumFloat.
#
#   beat_rate (beats/s) → beat_speed (Speed CHOP: integra) → null_beats
#   clock (Constant CHOP por expresión: pos, step) → null_clock (Cook Always) → exec_clock (step cambia → disparo)
#   in1 → null_in → exec_in (flanco de subida → disparo, si Trigger lo permite)
#   util.fire(): count, rand (Python SOLO en cada disparo) → state (Constant CHOP)
#   live (Constant CHOP por expresión: gate, ramp, env, randsmooth)
#   state + live → merge_all → null_all → sel_<canal> → out1..out8 (un canal por salida + 'all')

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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Clock', 'Shape', 'Random', 'View')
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

pg = comp.appendCustomPage('Clock')
p = pg.appendToggle('Active', label='Active')[0]; p.default = p.val = True
menu(pg, 'Trigger', 'Trigger', ['beat', 'input', 'both'], ['Beat', 'Input (in1)', 'Beat + Input'], 'beat')
menu(pg, 'Every', 'Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16'],
     ['1/4', '1/2', '1', '2', '4', '8', '16'], '1')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
num(pg, 'f', 'Offset', 'Offset (beats)', 0.0, -4.0, 4.0, (False, False))     # 0.5 con Every 1 = contratiempo
pg.appendPulse('Resync', label='Resync (phase = 0 now)')
# Tap Tempo: pulsar al ritmo (2+ toques, < 2 s entre ellos) → BPM a Manual y fase en el último toque
pg.appendPulse('Tap', label='Tap Tempo')
pg.appendPulse('Resetcount', label='Reset Count')
p = pg.appendFloat('Tempo', label='Tempo (BPM, in)')[0]; p.readOnly = True
p = pg.appendFloat('Beats', label='Beats (in)')[0]; p.readOnly = True

pg = comp.appendCustomPage('Shape')
num(pg, 'f', 'Gatelength', 'Gate Length', 0.5, 0.0, 1.0)                  # fracción del intervalo
num(pg, 'f', 'Decay', 'Env Decay', 0.5, 0.01, 1.0)                        # fracción del intervalo
num(pg, 'f', 'Curve', 'Env Curve', 2.0, 0.25, 8.0, (True, False))         # 1 = lineal · alto = golpe seco
num(pg, 'i', 'Steps', 'Count Steps (0 = no wrap)', 0, 0, 64, (True, False))

pg = comp.appendCustomPage('Random')
menu(pg, 'Randmode', 'Mode', ['int', 'float'], ['Int', 'Float'], 'int')
num(pg, 'f', 'Min', 'Min', 0.0, -100.0, 100.0, (False, False))
num(pg, 'f', 'Max', 'Max', 100.0, -100.0, 100.0, (False, False))
p = pg.appendToggle('Norepeat', label='No Repeat (Int)')[0]; p.default = p.val = True
num(pg, 'i', 'Seed', 'Seed (0 = random)', 0, 0, 9999, (True, False))
# Random Channels: 1 = canal 'rand' · 2-4 = rand1..randN independientes (también randsmooth)
num(pg, 'i', 'Randchannels', 'Random Channels', 1, 1, 4)
# Chance: probabilidad de cada disparo (pulse, count y rand); con Seed, secuencia repetible
num(pg, 'f', 'Chance', 'Chance', 1.0, 0.0, 1.0)

pg = comp.appendCustomPage('View')
p = pg.appendToggle('Panel', label='Panel in Node Tile')[0]; p.default = p.val = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: tempo, disparos y valores. Python solo en cada disparo (fire); lo continuo por expresión.
# Estado en comp.storage: bc_origin (beats del último Resync), bc_last (beats del último disparo),
# bc_count, bc_rand, bc_prev, bc_rng (generador con Seed).
import random


def rate(comp):
	"""Beats por segundo (0 con Active off). Lo integra beat_speed: sin saltos al cambiar el tempo."""
	p = comp.par
	if not p.Active.eval():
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


def beats(comp):
	"""Timeline: el reloj común de la librería (libclock), alineado con los demás módulos; congelado
	con Active off. Manual / Free: el contador propio (beat_speed)."""
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		if comp.par.Active.eval():
			b = lc.module.beats()
			comp.store('bc_frozen', b)
			return b
		return comp.fetch('bc_frozen', 0.0, search=False)
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def origin(comp):
	"""Origen de la rejilla: en Timeline la del reloj común (Resync global); si no, el propio."""
	return 0.0 if comp.par.Sync.eval() == 'timeline' else comp.fetch('bc_origin', 0.0, search=False)


def every(comp):
	return float(comp.par.Every.eval())


def pos(comp):
	"""Posición en intervalos de Every desde el último Resync, con Offset."""
	return (beats(comp) - origin(comp) - comp.par.Offset.eval()) / every(comp)


def ramp(comp):
	"""0 → 1 en cada intervalo. Con Trigger = Beat, la fase exacta de la rejilla; con Input, el
	tiempo desde el último disparo (en intervalos de Every)."""
	if comp.par.Trigger.eval() == 'beat':
		x = pos(comp)
		return x - int(x // 1)
	since = (beats(comp) - comp.fetch('bc_last', -1e9, search=False)) / every(comp)
	return min(max(since, 0.0), 1.0)


def gate(comp):
	return 1.0 if ramp(comp) < comp.par.Gatelength.eval() else 0.0


def env(comp):
	"""Golpe que cae de 1 a 0 tras cada disparo en Decay × intervalo, con curva."""
	since = (beats(comp) - comp.fetch('bc_last', -1e9, search=False)) / every(comp)
	x = 1.0 - since / max(comp.par.Decay.eval(), 0.01)
	return max(x, 0.0) ** max(comp.par.Curve.eval(), 0.01)


def nrand(comp):
	return min(max(int(comp.par.Randchannels.eval()), 1), 4)


def randsmooth(comp, k=0):
	"""Del aleatorio anterior al nuevo a lo largo del intervalo (curva suave), canal k."""
	a = (comp.fetch('bc_prev', [0.0], search=False) + [0.0] * 4)[k]
	b = (comp.fetch('bc_rand', [0.0], search=False) + [0.0] * 4)[k]
	t = ramp(comp)
	t = t * t * (3.0 - 2.0 * t)
	return a + (b - a) * t


def names(comp):
	"""Nombres de los canales de aleatorio: 'rand' con 1 canal, rand1..randN con más."""
	n = nrand(comp)
	if n == 1:
		return ['rand'], ['randsmooth']
	return ['rand%d' % (k + 1) for k in range(n)], ['randsmooth%d' % (k + 1) for k in range(n)]


def configure(comp):
	"""Pone los nombres de canal según Random Channels (los vacíos no salen)."""
	r, s = names(comp)
	st, lv = comp.op('state'), comp.op('live')
	for k in range(4):
		if st is not None:
			setattr(st.par, 'const%dname' % (k + 2), r[k] if k < len(r) else '')
		if lv is not None:
			setattr(lv.par, 'const%dname' % (k + 3), s[k] if k < len(s) else '')
	push(comp, 0.0)


def rng(comp):
	g = comp.fetch('bc_rng', None, search=False)
	seed = int(comp.par.Seed.eval())
	if g is None or comp.fetch('bc_seed', None, search=False) != seed:
		g = random.Random(seed) if seed > 0 else random.Random()
		comp.store('bc_rng', g)
		comp.store('bc_seed', seed)
	return g


def draw(comp, prev):
	p = comp.par
	lo, hi = sorted((p.Min.eval(), p.Max.eval()))
	g = rng(comp)
	if p.Randmode.eval() == 'float':
		return g.uniform(lo, hi)
	lo, hi = int(round(lo)), int(round(hi))
	v = g.randint(lo, hi)
	if p.Norepeat.eval() and hi > lo:
		while v == prev:
			v = g.randint(lo, hi)
	return float(v)


def chance_rng(comp):
	"""Generador aparte para Chance (con Seed, la misma secuencia de disparos y huecos)."""
	g = comp.fetch('bc_crng', None, search=False)
	seed = int(comp.par.Seed.eval())
	if g is None or comp.fetch('bc_cseed', None, search=False) != seed:
		g = random.Random(seed * 7919 + 13) if seed > 0 else random.Random()
		comp.store('bc_crng', g)
		comp.store('bc_cseed', seed)
	return g


def fire(comp, source):
	"""Un disparo: source = 'beat' o 'input' (según Trigger). Chance decide si ocurre; si
	ocurre, cuenta, sortea los aleatorios y da el pulso de un frame."""
	p = comp.par
	trig = p.Trigger.eval()
	if not p.Active.eval() or (trig != 'both' and trig != source):
		return
	if chance_rng(comp).random() >= p.Chance.eval():
		return
	comp.store('bc_last', beats(comp))
	n = comp.fetch('bc_count', -1, search=False) + 1
	steps = int(p.Steps.eval())
	if steps > 0:
		n %= steps
	comp.store('bc_count', n)
	prev = list(comp.fetch('bc_rand', [0.0], search=False)) + [0.0] * 4
	prev = prev[:4]
	comp.store('bc_prev', prev)
	comp.store('bc_rand', [draw(comp, prev[k]) for k in range(4)])
	push(comp, 1.0)
	run("args[0].op('util').module.push(args[0], 0.0)", comp, delayFrames=1)   # pulso de un frame


def push(comp, pulse):
	"""Escribe los valores de evento en el Constant CHOP 'state'."""
	st = comp.op('state')
	if st is None:
		return
	st.par.const0value = pulse
	st.par.const1value = comp.fetch('bc_count', 0, search=False)
	vals = list(comp.fetch('bc_rand', [0.0], search=False)) + [0.0] * 4
	for k in range(4):
		setattr(st.par, 'const%dvalue' % (k + 2), vals[k])


def resync(comp):
	"""La rejilla empieza ahora (fase 0); Offset se sigue sumando encima. En Timeline es GLOBAL:
	mueve el reloj común y realinea todos los módulos de la librería a la vez."""
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.store('bc_origin', beats(comp))


def tap(comp):
	"""Tap Tempo: con 2+ toques seguidos (< 2 s entre ellos) el BPM es la media de los últimos
	intervalos; pasa a Manual BPM y la fase queda en el último toque."""
	now = absTime.seconds
	taps = [t for t in comp.fetch('bc_taps', [], search=False) if now - t < 2.0 * 4]
	if taps and now - taps[-1] > 2.0:
		taps = []
	taps = (taps + [now])[-5:]
	comp.store('bc_taps', taps)
	if len(taps) >= 2:
		gaps = [b - a for a, b in zip(taps, taps[1:])]
		bpm = 60.0 / (sum(gaps) / len(gaps))
		p = comp.par
		p.Bpm = round(min(max(bpm, 40.0), 300.0), 2)
		p.Sync = 'manual'
		resync(comp)


def tempo(comp):
	return round(rate(comp) * 60.0, 2)


def reset_count(comp):
	comp.store('bc_count', -1)
	push(comp, 0.0)


def label(comp):
	"""Texto del panel del tile."""
	p = comp.par
	n = comp.fetch('bc_count', 0, search=False)
	vals = list(comp.fetch('bc_rand', [0.0], search=False))[:nrand(comp)]
	fmt = '%d' if p.Randmode.eval() == 'int' else '%.2f'
	every = p.Every.eval()
	every = {'0.25': '1/4', '0.5': '1/2'}.get(every, every)
	# tres líneas: los aleatorios en la suya (4 Float no cabían junto a count)
	lines = ['%.1f BPM  ·  every %s' % (tempo(comp), every), 'count %d' % max(n, 0),
			 'rand  ' + '  '.join(fmt % v for v in vals)]
	return chr(10).join(lines)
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

# reloj: beats/s → Speed CHOP → null_beats
br = make(constantCHOP, 'beat_rate', 0, 200)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "op('util').module.rate(parent())")
bs = make(speedCHOP, 'beat_speed', 200, 200)
bs.inputConnectors[0].connect(br)
nb = make(nullCHOP, 'null_beats', 400, 200)
nb.inputConnectors[0].connect(bs)

# step = índice de intervalo; cuando cambia → disparo de Beat
ck = make(constantCHOP, 'clock', 0, 0)
setpar(ck, 'const0name', 'step')
setexpr(ck, 'const0value', "int(op('util').module.pos(parent()) // 1)")
nc = make(nullCHOP, 'null_clock', 200, 0)
nc.inputConnectors[0].connect(ck)
setpar(nc, 'cooktype', 'always')                # el CHOP Execute no tira de su CHOP

CALLBACKS = '''def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
'''
ec = make(chopexecuteDAT, 'exec_clock', 400, 0)
setpar(ec, 'chop', 'null_clock')
setpar(ec, 'valuechange', True)
setpar(ec, 'offtoon', False)
ec.text = CALLBACKS.replace("def onValueChange(channel, sampleIndex, val, prev):\n\treturn",
	"def onValueChange(channel, sampleIndex, val, prev):\n\top('util').module.fire(parent(), 'beat')\n\treturn")

# entrada: flanco de subida → disparo de Input
i1 = make(inCHOP, 'in1', 0, -200)
ni = make(nullCHOP, 'null_in', 200, -200)
ni.inputConnectors[0].connect(i1)
setpar(ni, 'cooktype', 'always')
ei = make(chopexecuteDAT, 'exec_in', 400, -200)
setpar(ei, 'chop', 'null_in')
setpar(ei, 'offtoon', True)
setpar(ei, 'valuechange', False)
ei.text = CALLBACKS.replace("def onOffToOn(channel, sampleIndex, val, prev):\n\treturn",
	"def onOffToOn(channel, sampleIndex, val, prev):\n\tif channel.index == 0:\n\t\top('util').module.fire(parent(), 'input')\n\treturn")

pe = make(parameterexecuteDAT, 'param_exec', 600, 400)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync Resetcount Tap Randchannels')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	if par.name == 'Randchannels':
		op('util').module.configure(parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Resync':
		u.resync(parent())
	elif par.name == 'Resetcount':
		u.reset_count(parent())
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

# valores de evento (los escribe util.push) y continuos (por expresión, cada frame)
st = make(constantCHOP, 'state', 0, -400)
for k, n in enumerate(('pulse', 'count')):           # const2..5 = aleatorios (los nombra util.configure)
	setpar(st, 'const%dname' % k, n)
lv = make(constantCHOP, 'live', 0, -550)
U = "op('util').module."
for k, (n, f) in enumerate((('gate', 'gate'), ('ramp', 'ramp'), ('env', 'env'))):
	setpar(lv, 'const%dname' % k, n)
	setexpr(lv, 'const%dvalue' % k, U + f + '(parent())')
for k in range(4):                                   # const3..6 = randsmooth por canal
	setexpr(lv, 'const%dvalue' % (k + 3), U + 'randsmooth(parent(), %d)' % k)
for key in ('bc_rand', 'bc_prev'):                   # en la fase 1 eran un número, ahora una lista
	if not isinstance(comp.fetch(key, [], search=False), list):
		comp.unstore(key)
ut.module.configure(comp)
mg = make(mergeCHOP, 'merge_all', 200, -450)
mg.inputConnectors[0].connect(st)
mg.inputConnectors[1].connect(lv)
na = make(nullCHOP, 'null_all', 400, -450)
na.inputConnectors[0].connect(mg)
setpar(na, 'cooktype', 'always')

# una salida por canal (cableado directo) + todas juntas
OUTS = ['pulse', 'gate', 'ramp', 'env', 'count', 'rand', 'randsmooth']
PATTERN = {'rand': 'rand rand[1-4]', 'randsmooth': 'randsmooth randsmooth[1-4]'}   # 'rand*' cogería randsmooth
for k, n in enumerate(OUTS):
	s = make(selectCHOP, 'sel_' + n, 600, -200 - k * 120)
	s.inputConnectors[0].connect(na)
	setpar(s, 'channames', PATTERN.get(n, n))
	o = make(outCHOP, 'out%d' % (k + 1), 800, -200 - k * 120)
	o.inputConnectors[0].connect(s)
	o.par.label = n
oa = make(outCHOP, 'out%d' % (len(OUTS) + 1), 800, -200 - len(OUTS) * 120)
oa.inputConnectors[0].connect(na)
oa.par.label = 'all'

# panel del tile: BPM, Every, fase (barra), golpe (destello), gate, count y aleatorios
PANEL = '''// panel_bg: fondo con destello del golpe (env), barra de fase (ramp) y marca de gate
uniform vec4 uP;   // x = ramp, y = env, z = gate, w = pulse
out vec4 fragColor;
void main()
{
	vec2 uv = vUV.st;
	vec3 col = vec3(0.07) + vec3(0.95, 0.55, 0.15) * 0.45 * clamp(uP.y, 0.0, 1.0);
	if (uv.y < 0.12)                                   // barra de fase
	{
		col = vec3(0.16);
		if (uv.x < uP.x) col = mix(vec3(0.25, 0.75, 0.4), vec3(1.0), clamp(uP.w, 0.0, 1.0));
	}
	if (uv.y > 0.12 && uv.y < 0.16 && uP.z > 0.5) col = vec3(0.25, 0.75, 0.4);   // gate
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
pd = make(textDAT, 'panel_shader', 1000, 160)
pd.par.language = 'glsl'
pd.text = PANEL
pb = make(glslTOP, 'panel_bg', 1000, 0)
setpar(pb, 'pixeldat', 'panel_shader')
setpar(pb, 'outputresolution', 'custom')
setpar(pb, 'resolutionw', 256)
setpar(pb, 'resolutionh', 96)
pb.seq.vec.numBlocks = 1
setpar(pb, 'vec0name', 'uP')
for cn, n in zip('xyzw', ('ramp', 'env', 'gate', 'pulse')):
	setexpr(pb, 'vec0value' + cn, "op('null_all')['%s'].eval()" % n)
pt = make(textTOP, 'panel_text', 1000, -160)
setpar(pt, 'outputresolution', 'custom')
setpar(pt, 'resolutionw', 256)
setpar(pt, 'resolutionh', 96)
setpar(pt, 'bgalpha', 0.0)
setpar(pt, 'alignx', 'left')
setpar(pt, 'aligny', 'top')
setpar(pt, 'borderspace1', 8)
setpar(pt, 'borderspace2', 8)
setpar(pt, 'fontsizexunit', 'pixels')
setpar(pt, 'fontsizex', 15)
setpar(pt, 'fontautosize', 'fitiffat')            # si la línea más larga no cabe, encoge el texto
# la referencia a state['pulse'] hace que el texto se actualice SOLO en cada disparo (state solo
# cambia entonces; con null_all, que cambia cada frame, el Text TOP cocinaba ~2,5 ms por frame)
setexpr(pt, 'text', "op('util').module.label(parent()) + ('' if op('state')['pulse'] is None else '')")
pc = make(compositeTOP, 'panel_comp', 1200, 0)
pc.inputConnectors[0].connect(pt)                 # input 0 = capa (delante)
pc.inputConnectors[1].connect(pb)
setpar(pc, 'operand', 'over')
npn = make(nullTOP, 'null_panel', 1400, 0)
npn.inputConnectors[0].connect(pc)
comp.par.opviewer.expr = "'./null_panel' if me.par.Panel.eval() else './out8'"
comp.par.opviewer.mode = ParMode.EXPRESSION

try:
	comp.par.Beats.expr = "round(me.op('util').module.beats(me), 2)"   # me = el COMP
	comp.par.Beats.mode = ParMode.EXPRESSION
	comp.par.Tempo.expr = "me.op('util').module.tempo(me)"
	comp.par.Tempo.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, Beats / Tempo (in):', e)
print('build1: hecho')

# switcherMIX — build1: conmutador de escenas (categoría MIX: varias entradas → una salida)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1…in6 (TOP) → sw_b (escena actual) ─────────────────────────────┐
#                  → sw_a (escena anterior) → cross (fade A → B) ─────┴→ sw_out → fit_out → null_out → out1
#   state (Constant: scene, prev, change) → null_state → out2 (CHOP: scene, change)
#   fade_rate → fade_speed (Speed CHOP, clamp 0..1, reset en cada cambio) → null_fade
#   beats (libclock / Manual / Free) → auto_step (paso de Auto Switch) → exec_beat
#   in7 (CHOP trigger) → trig_select → trig_sub → trig_logic → null_trig → exec_trig
#   1.1: Auto Switch On (Beat / Audio Hit / Beat + Audio Hit) y Every N Hits; el audio (in8) lo añade build4
#
# Python solo en cada cambio (Next / Prev / Random / Scene, paso del beat, flanco del trigger).
# Solo cocina la escena activa; durante un fade, también la anterior (sw_out pasa por cross).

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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Scenes', 'Transition', 'Tempo', 'Trigger', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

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

def inum(page, name, label, default, lo, hi, clamp=(True, True)):
	p = page.appendInt(name, label=label)[0]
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

pg = comp.appendCustomPage('Scenes')
inum(pg, 'Scene', 'Scene', 1, 1, 6)                              # elegir directamente (mapeable)
pg.appendPulse('Next', label='Next')
pg.appendPulse('Prev', label='Prev')
pg.appendPulse('Random', label='Random')
for k in range(1, 7):
	pg.appendPulse('Go%d' % k, label='Scene %d' % k)               # un pad MIDI por escena
inum(pg, 'Scenesused', 'Scenes Used', 6, 2, 6)
toggle(pg, 'Skipempty', 'Skip Empty Inputs', True)
pmenu(pg, 'Order', 'Order (Next / Auto)', ['sequential', 'pingpong', 'random'], ['Sequential', 'Ping-Pong', 'Random (no repeat)'], 'sequential')

pg = comp.appendCustomPage('Transition')
pmenu(pg, 'Transition', 'Transition', ['cut', 'fade'], ['Cut', 'Fade'], 'cut')
num(pg, 'Fadetime', 'Fade Time', 0.5, 0.01, 4.0)
pmenu(pg, 'Fadeunit', 'Fade Unit', ['beats', 'seconds'], ['Beats', 'Seconds'], 'beats')
for n in ('Fadetime', 'Fadeunit'):
	comp.par[n].enableExpr = "me.par.Transition == 'fade'"

EVERY = (['off', '0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['Off', '1/4', '1/2', '1', '2', '4', '8', '16', '32'])
pg = comp.appendCustomPage('Tempo')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu(pg, 'Autoevery', 'Auto Switch Every (beats)', EVERY[0], EVERY[1], 'off')
num(pg, 'Chance', 'Chance', 1.0, 0.0, 1.0, (True, True))         # prob. de cambiar en cada paso
# 1.1: fuente del Auto Switch (los golpes de audio los añade build4; las opciones van aquí, #336)
pmenu(pg, 'Autosource', 'Auto Switch On', ['beat', 'hit', 'beathit'], ['Beat', 'Audio Hit (in8)', 'Beat + Audio Hit'], 'beat')
inum(pg, 'Hitevery', 'Every N Hits', 4, 1, 32)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
comp.par.Chance.enableExpr = "me.par.Autoevery != 'off'"
comp.par.Autosource.enableExpr = "me.par.Autoevery != 'off'"
comp.par.Hitevery.enableExpr = "me.par.Autoevery != 'off' and me.par.Autosource != 'beat'"

pg = comp.appendCustomPage('Trigger')
toggle(pg, 'Trigger', 'Enable (in7)', False)
p = pg.appendStr('Triggerchan', label='Channel (empty = first)')[0]; p.default = p.val = ''
num(pg, 'Triggerlevel', 'Threshold', 0.5, 0.0, 1.0, (True, True))
pmenu(pg, 'Triggeraction', 'Action', ['next', 'prev', 'random'], ['Next', 'Prev', 'Random'], 'next')
for n in ('Triggerchan', 'Triggerlevel', 'Triggeraction'):
	comp.par[n].enableExpr = 'me.par.Trigger'

pg = comp.appendCustomPage('Output')
pmenu(pg, 'Outres', 'Resolution', ['scene', 'custom'], ['Scene (each its own)', 'Custom'], 'scene')
inum(pg, 'Outw', 'Width', 1920, 16, 4096, (True, False))
inum(pg, 'Outh', 'Height', 1080, 16, 4096, (True, False))
p = pg.appendInt('Current', label='Current Scene')[0]; p.readOnly = True
for n in ('Outw', 'Outh'):
	comp.par[n].enableExpr = "me.par.Outres == 'custom'"
restore(saved)
ORDER = ['Scenes', 'Transition', 'Tempo', 'Trigger', 'Audio', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util (Python solo en eventos)
# ---------------------------------------------------------------------------
P = 'parent().par.'
UTIL = '''# util: escenas. Python solo en eventos (pulsos, Scene, paso del beat, flanco del trigger).
import random


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def rate(comp):
	return tempo(comp) / 60.0


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


def current(comp):
	return int(comp.op('state').par.const0value.eval())


def available(comp):
	"""Escenas (1..6) en la rotación: las primeras Scenes Used, sin las vacías con Skip Empty."""
	n = int(comp.par.Scenesused.eval())
	out = []
	for k in range(1, n + 1):
		if comp.par.Skipempty.eval() and not comp.inputConnectors[k - 1].connections:
			continue
		out.append(k)
	return out


def go(comp, target):
	"""Cambia a la escena target (1..6); con Fade, la anterior se funde."""
	target = max(1, min(6, int(target)))
	cur = current(comp)
	if target == cur:
		return
	st = comp.op('state').par
	st.const1value = cur                          # anterior (lado A del fade)
	st.const0value = target
	st.const2value = 1                            # pulso de cambio (un frame)
	run("op(args[0]).par.const2value = 0", st.owner.path, delayFrames=1)
	comp.op('fade_speed').par.resetpulse.pulse()
	if comp.par.Scene.eval() != target:
		comp.par.Scene = target                   # param_exec lo ignora: ya es la actual
	try:
		comp.par.Current.val = target
	except Exception:
		pass


def step(comp, action):
	"""next / prev / random según Order (random siempre al azar, sin repetir la actual)."""
	av = available(comp)
	if not av:
		return
	cur = current(comp)
	order = comp.par.Order.eval()
	if action == 'random' or order == 'random':
		cand = [k for k in av if k != cur] or av
		go(comp, random.choice(cand))
		return
	if cur not in av:
		go(comp, av[0])
		return
	i = av.index(cur)
	d = -1 if action == 'prev' else 1
	if order == 'pingpong' and len(av) > 1:
		dirn = comp.fetch('sw_dir', 1, search=False) * d
		j = i + dirn
		if j < 0 or j >= len(av):
			dirn = -dirn
			j = i + dirn
		comp.store('sw_dir', dirn * d)
		go(comp, av[j])
		return
	go(comp, av[(i + d) % len(av)])


def go_scene(comp, k):
	"""Botones Scene 1…6: directo a esa escena (con Skip Empty, nada si no tiene cable)."""
	if comp.par.Skipempty.eval() and not comp.inputConnectors[k - 1].connections:
		return
	go(comp, k)


def on_beat(comp):
	"""Desde exec_beat: un paso de Auto Switch."""
	if comp.par.Autoevery.eval() == 'off':
		return
	if random.random() < comp.par.Chance.eval():
		step(comp, 'next')


def on_trigger(comp):
	if comp.par.Trigger.eval():
		step(comp, comp.par.Triggeraction.eval())


def fade_rate(comp):
	"""Lo que avanza el fade por segundo (0..1)."""
	t = max(comp.par.Fadetime.eval(), 0.01)
	if comp.par.Fadeunit.eval() == 'beats':
		return rate(comp) / t
	return 1.0 / t


def auto_step(comp):
	"""Paso de Auto Switch (cambia una vez cada Every beats); 0 apagado (no lee los beats)."""
	ev = comp.par.Autoevery.eval()
	if ev == 'off':
		return 0
	n = comp.op('null_beats')
	b = float(n[0].eval()) if n is not None and n.numChans else 0.0
	return int(b // float(ev))
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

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
lcd = make(textDAT, 'libclock', -600, 450)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# beats: Speed CHOP del tempo (Manual / Free) o el reloj común (Timeline)
br = make(constantCHOP, 'beat_rate', -775, 760)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -600, 760)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -775, 860)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -425, 760)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -250, 760)
nb.inputConnectors[0].connect(bw)

pe = make(parameterexecuteDAT, 'param_exec', -600, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Next Prev Random Resync Scene Go1 Go2 Go3 Go4 Go5 Go6')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	if par.name == 'Scene':
		m = op('util').module
		if int(par.eval()) != m.current(parent()):
			m.go(parent(), int(par.eval()))
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	m = op('util').module
	if par.name == 'Next':
		m.step(parent(), 'next')
	elif par.name == 'Prev':
		m.step(parent(), 'prev')
	elif par.name == 'Random':
		m.step(parent(), 'random')
	elif par.name == 'Resync':
		m.resync(parent())
	elif par.name.startswith('Go'):
		m.go_scene(parent(), int(par.name[2:]))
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

# ---------------------------------------------------------------------------
# 3. Imagen: escena actual (B) y anterior (A); el fade solo cocina mientras dura
# ---------------------------------------------------------------------------
ins = []
for k in range(1, 7):
	i = make(inTOP, 'in%d' % k, -775, 150 - k * 125)
	i.par.label = 'scene %d' % k
	ins.append(i)
sb = make(switchTOP, 'sw_b', -425, 0)
sa = make(switchTOP, 'sw_a', -425, -250)
for s in (sb, sa):
	for k, i in enumerate(ins):
		s.inputConnectors[k].connect(i)
setexpr(sb, 'index', "op('state')['scene'] - 1")
setexpr(sa, 'index', "op('state')['prev'] - 1")
cx = make(crossTOP, 'cross', -250, -250)
cx.inputConnectors[0].connect(sa)
cx.inputConnectors[1].connect(sb)
setpar(cx, 'size', 'input2')                  # la resolución de la escena que entra
setpar(cx, 'prefit', 'fitbest')
setexpr(cx, 'cross', "op('null_fade')['fade']")
so = make(switchTOP, 'sw_out', -75, 0)
so.inputConnectors[0].connect(sb)
so.inputConnectors[1].connect(cx)
# solo pasa por el cross (y cocina la anterior) mientras dura un fade
setexpr(so, 'index', "1 if %sTransition.eval() == 'fade' and op('null_fade')['fade'] < 1 else 0" % P)
fo = make(fitTOP, 'fit_out', 100, 0)
fo.inputConnectors[0].connect(so)
setpar(fo, 'fit', 'fitbest')
setexpr(fo, 'outputresolution', "'custom' if %sOutres.eval() == 'custom' else 'useinput'" % P)
setexpr(fo, 'resolutionw', P + 'Outw')
setexpr(fo, 'resolutionh', P + 'Outh')
no = make(nullTOP, 'null_out', 275, 0)
no.inputConnectors[0].connect(fo)
o1 = make(outTOP, 'out1', 450, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'image'

# ---------------------------------------------------------------------------
# 4. Estado, fade, Auto Switch y trigger
# ---------------------------------------------------------------------------
st = make(constantCHOP, 'state', -425, 300)
for i, n in enumerate(('scene', 'prev', 'change', 'hit')):        # hit: pulso de un frame por golpe (build4)
	setpar(st, 'const%dname' % i, n)
if st.par.const0value.eval() < 1:
	st.par.const0value = int(comp.par.Scene.eval())
	st.par.const1value = int(comp.par.Scene.eval())
ss = make(selectCHOP, 'state_sel', -250, 300)
ss.inputConnectors[0].connect(st)
setpar(ss, 'channames', 'scene change hit')
ns = make(nullCHOP, 'null_state', -75, 300)
ns.inputConnectors[0].connect(ss)
o2 = make(outCHOP, 'out2', 100, 300)
o2.inputConnectors[0].connect(ns)
o2.par.label = 'scene'
try:
	comp.par.Current.expr = "me.op('state')['scene']"            # me = el COMP
	comp.par.Current.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, Current:', e)

fr = make(constantCHOP, 'fade_rate', -425, 450)
setpar(fr, 'const0name', 'fade')
setexpr(fr, 'const0value', U + 'fade_rate(parent())')
fs = make(speedCHOP, 'fade_speed', -250, 450)
fs.inputConnectors[0].connect(fr)
setpar(fs, 'limittype', 'clamp')
setpar(fs, 'min', 0.0)
setpar(fs, 'max', 1.0)
setpar(fs, 'resetvalue', 0.0)
setpar(fs, 'resetonstart', False)
nf = make(nullCHOP, 'null_fade', -75, 450)
nf.inputConnectors[0].connect(fs)

# paso de Auto Switch: cambia una vez cada Every beats → exec_beat (Null Cook Always: el CHOP Execute no tira)
asx = make(constantCHOP, 'auto_step', -75, 760)
setpar(asx, 'const0name', 'step')
setexpr(asx, 'const0value', U + 'auto_step(parent())')
na = make(nullCHOP, 'null_step', 100, 760)
na.inputConnectors[0].connect(asx)
setpar(na, 'cooktype', 'always')
eb = make(chopexecuteDAT, 'exec_beat', 275, 760)
setpar(eb, 'chop', 'null_step')
setpar(eb, 'valuechange', True)
setpar(eb, 'offtoon', False)
eb.text = '''def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	op('util').module.on_beat(parent())
	return
'''

# trigger: in7 → canal (o el máximo de todos) → umbral → flanco → exec_trig
i7 = make(inCHOP, 'in7', -775, 1000)
i7.par.label = 'trigger'
tsel = make(selectCHOP, 'trig_select', -600, 1000)
tsel.inputConnectors[0].connect(i7)
setexpr(tsel, 'channames', "%sTriggerchan.eval().strip() or '*'" % P)
tmx = make(mathCHOP, 'trig_max', -425, 1000)
tmx.inputConnectors[0].connect(tsel)
setpar(tmx, 'chanop', 'max')
tsb = make(mathCHOP, 'trig_sub', -250, 1000)
tsb.inputConnectors[0].connect(tmx)
setexpr(tsb, 'postoff', '-' + P + 'Triggerlevel')
tlg = make(logicCHOP, 'trig_logic', -75, 1000)
tlg.inputConnectors[0].connect(tsb)
setpar(tlg, 'convert', 'pos')
ntr = make(nullCHOP, 'null_trig', 100, 1000)
ntr.inputConnectors[0].connect(tlg)
setpar(ntr, 'cooktype', 'always')
et = make(chopexecuteDAT, 'exec_trig', 275, 1000)
setpar(et, 'chop', 'null_trig')
setpar(et, 'offtoon', True)
setpar(et, 'valuechange', False)
et.text = '''def onOffToOn(channel, sampleIndex, val, prev):
	op('util').module.on_trigger(parent())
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
comp.par.opviewer = './out1'
print('build1: hecho')

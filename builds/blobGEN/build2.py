# blobGEN — build2: mutación a tempo (fase 2). Ejecutar DENTRO del COMP después de build1.
# Idempotente; re-ejecutarlo siempre después de build1 (build1 rehace el util entero).
#
#   Trigger Beat: una figura nueva cada Every beats del reloj (Chance decide si toca); Manual: solo el pulso Mutate.
#   Glide en beats o en segundos. Tempo: Timeline (reloj común libclock: los golpes coinciden con los demás
#   módulos), Manual BPM o Free (1 beat = 1 s).
#   tempo: beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats (Cook Always)
#   mut_step (nº de paso = ⌊beats / Every⌋, −1 en Manual) → null_step (Cook Always) → step_exec → util.on_step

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
	return p, new

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p, new

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
BEATS = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
BEATL = ['1/4 Beat', '1/2 Beat', '1 Beat', '2 Beats', '4 Beats (1 Bar)', '8 Beats', '16 Beats', '32 Beats']
GB = ['0.125', '0.25', '0.5', '1', '2', '4']
GBL = ['1/8 Beat', '1/4 Beat', '1/2 Beat', '1 Beat', '2 Beats', '4 Beats']

pg = page('Mutate')
menu(pg, 'Trigger', 'Trigger', ['manual', 'beat'], ['Manual (Mutate pulse)', 'Beat'], 'beat')
menu(pg, 'Every', 'Every', BEATS, BEATL, '4')
num(pg, 'f', 'Chance', 'Chance', 1.0, 0.0, 1.0, (True, True))
gu, new_gu = menu(pg, 'Glideunit', 'Glide Unit', ['beats', 'seconds'], ['Beats', 'Seconds'], 'beats')
if new_gu and abs(comp.par.Glide.eval() - comp.par.Glide.default) > 1e-6:
	gu.val = 'seconds'                           # instancia de la fase 1 con su Glide en segundos: se respeta
menu(pg, 'Glidebeats', 'Glide (beats)', GB, GBL, '1')
comp.par.Every.enableExpr = "me.par.Trigger != 'manual'"
comp.par.Chance.enableExpr = "me.par.Trigger != 'manual'"
comp.par.Glidebeats.enableExpr = "me.par.Glideunit == 'beats'"
comp.par.Glide.enableExpr = "me.par.Glideunit == 'seconds'"
try:
	pg.sort('Trigger', 'Every', 'Chance', 'Mutate', 'Mutateamount', 'Glideunit', 'Glidebeats', 'Glide', 'Overshoot')
except Exception as e:
	print('build2: AVISO, no pude ordenar Mutate:', e)

pg = page('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
pulse(pg, 'Resync', 'Resync (Timeline: all modules)')
try:
	order = ['Shape', 'Motion', 'Mutate', 'Tempo', 'Audio', 'Modulate', 'Look', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: tempo (se añade al de build1 tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build2: tempo ----\n'
UTIL2 = MARK + '''
import random
def bpm(comp):
	s = pv(comp, 'Sync', 'timeline')
	if s == 'manual':
		return max(pv(comp, 'Bpm', 120.0), 1.0)
	if s == 'free':
		return 60.0
	return comp.op('libclock').module.tempo()
def rate(comp):
	return bpm(comp) / 60.0
def glide_s(comp):
	if pv(comp, 'Glideunit', 'seconds') == 'beats':
		return float(pv(comp, 'Glidebeats', '1')) * 60.0 / bpm(comp)
	return pv(comp, 'Glide', 0.45)
def step(comp, beats):
	"""Nº de paso para Trigger Beat (−1 = no dispara por beats)."""
	if pv(comp, 'Trigger', 'manual') != 'beat':
		return -1
	return int(beats // float(pv(comp, 'Every', '4')))
def on_step(comp, val, prev):
	if val < 0 or prev < 0 or val == prev:
		return
	if random.random() <= pv(comp, 'Chance', 1.0):
		mutate(comp)
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt.rstrip('\n') + '\n' + UTIL2

U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Tempo (reloj común)
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -700)
setpar(br, 'const0name', 'beats')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, -700)
connect(bs, 0, br)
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
lcd = make(textDAT, 'libclock', 525, -550)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', 175, -550)
setpar(bl, 'const0name', 'beats')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', 350, -700)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, -700)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

ms = make(constantCHOP, 'mut_step', 700, -700)
setpar(ms, 'const0name', 'step')
setexpr(ms, 'const0value', U + "step(parent(), op('null_beats')['beats'].eval())")
ns = make(nullCHOP, 'null_step', 875, -700)
connect(ns, 0, ms)
setpar(ns, 'cooktype', 'always')
ce = make(chopexecuteDAT, 'step_exec', 1050, -700)
ce.text = '''# step_exec: cambio de paso (Trigger Beat) → util.on_step (Chance y mutate).
def onOffToOn(channel, sampleIndex, val, prev):
	return
def whileOn(channel, sampleIndex, val, prev):
	return
def onOnToOff(channel, sampleIndex, val, prev):
	return
def whileOff(channel, sampleIndex, val, prev):
	return
def onValueChange(channel, sampleIndex, val, prev):
	comp = me.parent()
	comp.op('util').module.on_step(comp, int(val), int(prev))
	return
'''
setpar(ce, 'chop', 'null_step')
setpar(ce, 'valuechange', True)
setpar(ce, 'offtoon', False)
setpar(ce, 'ontooff', False)
setpar(ce, 'whileon', False)
setpar(ce, 'whileoff', False)
setpar(ce, 'active', True)

# ---------------------------------------------------------------------------
# 4. parexec: Mutate y Resync
# ---------------------------------------------------------------------------
pe = comp.op('parexec')
pe.text = '''# parexec: Mutate → nueva figura (Glide desde lo que se ve); Resync → fase 0 del reloj.
def onValueChange(par, prev):
	return
def onValuesChanged(changes):
	return
def onPulse(par):
	comp = par.owner
	if par.name == 'Mutate':
		comp.op('util').module.mutate(comp)
	elif par.name == 'Resync':
		if comp.par.Sync.eval() == 'timeline':
			comp.op('libclock').module.resync()
		else:
			comp.op('beat_speed').par.resetpulse.pulse()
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
setpar(pe, 'pars', 'Mutate Resync')
print('build2: hecho')

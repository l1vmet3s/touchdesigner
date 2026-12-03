# pulsesyncCTRL — build2: Phase Lock (fase 2)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
# Con el mismo BPM, los beats de Pulse y los del reloj común (libclock) iban desfasados (~0,75 beats
# medido): los golpes de los visuales no caían en el beat de la música. Phase Lock mueve el reloj
# común poco a poco hacia la fase de Pulse (`measure`, + Latency), en cada mensaje:
#   error = fase de Pulse − fase del reloj común (por beat o por compás de 4)
#   corrección = error × (1 − e^(−dt / Lock Time)), limitada a [−½, +1] × avance de un frame
# Hacia atrás nunca más de medio frame de avance: el reloj nunca retrocede y ningún módulo repite
# un evento. Align Now salta directamente (puede repetir o saltarse un golpe).
# Lock = Bar: la parte entera del error (beats enteros de desfase en el compás) no se corrige
# acelerando (se vería todo a doble velocidad unos segundos) sino con un salto adelante de beats
# enteros, si dura más de BAR_WAIT (Pulse a veces recoloca su compás un momento).

comp = me.parent()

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

# ---------------------------------------------------------------------------
# 1. Página Phase (conserva los valores)
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Phase':
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
		pg.destroy()
pg = comp.appendCustomPage('Phase')
p = pg.appendMenu('Lock', label='Phase Lock')[0]
p.menuNames, p.menuLabels = ['off', 'beat', 'bar'], ['Off', 'Beat', 'Bar (4 beats)']
p.default = p.val = 'beat'
p = pg.appendFloat('Locktime', label='Lock Time (s)')[0]
p.default = p.val = 2.0
p.normMin, p.normMax, p.min, p.clampMin = 0.2, 10.0, 0.05, True
p = pg.appendFloat('Latency', label='Latency Comp (ms)')[0]
p.default = p.val = 0.0
p.normMin, p.normMax = -200.0, 200.0
pg.appendPulse('Align', label='Align Now')
p = pg.appendFloat('Phaseerr', label='Phase Error (beats)')[0]
p.readOnly = True
for name, val in saved.items():
	try:
		getattr(comp.par, name).val = val
	except Exception as e:
		print('build2: AVISO, restore', name, e)
try:
	comp.sortCustomPages(*[n for n in ('Pulse', 'Tempo', 'Phase', 'View', 'About') if n in [g.name for g in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
setexpr(comp, 'Phaseerr', "me.op('null_all')['phase_err']")
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Reloj común + Phase Lock en util
# ---------------------------------------------------------------------------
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

PHASE = '''# ---- fase 2 ----
# Phase Lock (build2): lleva la fase del reloj común (libclock) a la de Pulse, poco a poco.
LOCKED = (0.05, 0.1)   # |error| en beats: entra en fase por debajo de 0,05, sale por encima de 0,1
BAR_WAIT = 1.0         # s que tiene que durar un desfase de beats enteros (Lock = Bar) antes del salto


def lock_len(comp):
	return {'beat': 1.0, 'bar': 4.0}.get(comp.par.Lock.eval(), 0.0)


def phase_err(comp, meas, L):
	"""Fase de Pulse (+ Latency) − fase del reloj común, en beats, en (−L/2, L/2].
	Positivo: el reloj común va por detrás de la música."""
	lc = comp.op('libclock').module
	target = meas + comp.par.Latency.eval() / 1000.0 * lc.tempo() / 60.0
	return ((target - lc.beats() + L / 2.0) % L) - L / 2.0


def nudge(comp, d):
	lc = comp.op('libclock').module
	lc.beats()                                    # el avance de este frame, antes de corregir
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	st['beats'] += d
	root.store('lib_clock', st)


def lock(comp, meas, dt):
	"""Desde on_msg (cada mensaje de Pulse con confianza suficiente)."""
	L = lock_len(comp)
	e = phase_err(comp, meas, L or 1.0)           # con Lock off se sigue mostrando el error por beat
	put(comp, phase_err=round(e, 4))
	k = round(e) if L > 1.0 else 0                # Bar: beats enteros de desfase
	if k:
		t0 = comp.fetch('ps_bar_t', None, search=False)
		if t0 is None or t0 > absTime.seconds:       # o de otra sesión (el reloj vuelve a 0 al abrir)
			comp.store('ps_bar_t', absTime.seconds)
		elif absTime.seconds - t0 >= BAR_WAIT:
			nudge(comp, k % L)                    # salto adelante de beats enteros: nunca hacia atrás
			comp.unstore('ps_bar_t')
	elif 'ps_bar_t' in comp.storage:
		comp.unstore('ps_bar_t')
	e -= k                                        # lo que queda: dentro del beat
	d = comp.op('disp')
	was = d['lock'].eval()
	fine = abs(e) < LOCKED[0] or (was > 1.5 and abs(e) < LOCKED[1])
	now = 0.0 if L <= 0 else (2.0 if fine and not k else 1.0)
	if now != was:
		d.par.const2value = now
	if L <= 0:
		return
	lc = comp.op('libclock').module
	adv = lc.tempo() / 60.0 / max(project.cookRate, 1.0)        # avance del reloj en un frame
	gain = 1.0 - math.exp(-dt / max(comp.par.Locktime.eval(), 0.05))
	nudge(comp, min(max(e * gain, -0.5 * adv), adv))


def align(comp):
	"""Align Now: a la fase de Pulse de golpe (por compás si Lock = Bar; si no, por beat)."""
	L = lock_len(comp) or 1.0
	nudge(comp, phase_err(comp, get(comp, 'measure'), L))


def lock_text(comp):
	v = comp.op('disp')['lock'].eval()
	return '' if v < 0.5 else ('  ·  locked' if v > 1.5 else '  ·  locking')
'''
ut = comp.op('util')
txt = ut.text
mark = txt.find('# ---- fase 2 ----')
if mark >= 0:
	txt = txt[:mark].rstrip() + '\n'
ut.text = txt + '\n\n' + PHASE
print('build2: hecho')

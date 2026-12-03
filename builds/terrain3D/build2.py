# terrain3D — build2: movimiento (fase 4). Ejecutar DENTRO del COMP después de build1 (build1 → build2).
# Idempotente; conserva el panel.
#
#   - Motion: Fly (el terreno avanza hacia la cámara, unidades por beat) y Evolve (el ruido cambia), los dos
#     integrados por un Speed CHOP (cambiar la velocidad no hace saltar el terreno); Orbit Speed y Sway (la
#     cámara gira o se balancea a tempo).
#   - Tempo: reloj común (libclock) / Manual / Free; Pulse cada N beats o con el golpe de audio → Height,
#     Zoom (acerca la cámara), Line Width. Audio Hit Level para los golpes.
#   - 1.1: Audio y Modulate comunes (audiomod, en su Text DAT desde build1; install al final): 6 slots, los 3 bloques
#     de la 1.0 (Height, Fly, Line Width) pasan a slots; Hit Level va a la página Audio.
#   - Redefine en el util las funciones base de build1 (height, line_width, cam_azim, cam_dist, noise_off,
#     noise_time): Python las busca al llamarlas, así que gana la última definición.
#   - Las expresiones solo leen los beats o el audio si la opción que los usa está activa.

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
PAGES = ('Motion', 'Tempo')               # Modulate: audiomod (no se destruye)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FREE = (False, False)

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

EVERY = (['off', '0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['Off', '1/4', '1/2', '1', '2', '4', '8', '16', '32'])
pg = comp.appendCustomPage('Motion')
num(pg, 'Fly', 'Fly (units / beat)', 0.15, -2.0, 2.0, FREE)
num(pg, 'Evolve', 'Evolve (per beat)', 0.0, 0.0, 2.0)
num(pg, 'Orbitspeed', 'Orbit Speed (deg / beat)', 0.0, -45.0, 45.0, FREE)
num(pg, 'Sway', 'Sway (± deg)', 0.0, 0.0, 90.0)
pmenu(pg, 'Swayevery', 'Sway Cycle (beats)', EVERY[0][1:], EVERY[1][1:], '16')
comp.par.Swayevery.enableExpr = 'me.par.Sway > 0'

pg = comp.appendCustomPage('Tempo')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu(pg, 'Pulseevery', 'Pulse Every (beats)', EVERY[0], EVERY[1], 'off')
toggle(pg, 'Pulseonhit', 'Pulse on Audio Hit', False)
num(pg, 'Pulsedecay', 'Pulse Decay (of interval)', 0.4, 0.05, 1.0, (True, True))
num(pg, 'Pulseheight', 'Pulse → Height (+)', 0.0, -2.0, 2.0, FREE)
num(pg, 'Pulsezoom', 'Pulse → Zoom (+)', 0.0, 0.0, 0.8)
num(pg, 'Pulsewidth', 'Pulse → Line Width (+ px)', 0.0, -4.0, 8.0, FREE)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
for n in ('Pulsedecay', 'Pulseheight', 'Pulsezoom', 'Pulsewidth'):
	comp.par[n].enableExpr = "me.par.Pulseevery != 'off' or me.par.Pulseonhit"

TGT = [('height', 'Height', 'Height'), ('fly', 'Fly', 'Fly'), ('linewidth', 'Line Width', 'Linewidth'),
	   ('evolve', 'Evolve', 'Evolve'), ('orbitspeed', 'Orbit Speed', 'Orbitspeed'), ('sway', 'Sway', 'Sway'),
	   ('noisescale', 'Noise Scale', 'Noisescale'), ('pointsize', 'Point Size', 'Pointsize'), ('camheight', 'Camera Height', 'Camheight'),
	   ('camdist', 'Camera Distance', 'Camdist'), ('camtilt', 'Camera Tilt', 'Camtilt'), ('farfade', 'Far Fade', 'Farfade')]
MOD_DEF = ['height', 'fly', 'linewidth', 'evolve', 'orbitspeed', 'pointsize']
restore(saved)
# 1.0 → 1.1: los bloques de Modulate se leen aquí y se quitan; install los pasa a slots (al final)
legacy_slots = []
for k, key in (('Mht', 'height'), ('Mfl', 'fly'), ('Mlw', 'linewidth')):
	q = getattr(comp.par, k + 'src', None)
	if q is None:
		continue
	legacy_slots.append({'key': key, 'src': q.eval(), 'min': comp.par[k + 'min'].eval(), 'max': comp.par[k + 'max'].eval(),
						 'every': comp.par[k + 'every'].eval()})
	for suf in ('src', 'min', 'max', 'every'):
		comp.par[k + suf].destroy()
legacy_pars = {}
if legacy_slots:
	legacy_pars = {'Moddecay': comp.par.Pulsedecay.eval(), 'Modtrigger': 'hit' if comp.par.Pulseonhit.eval() else 'beat'}
if 'Hitlevel' in saved and saved['Hitlevel'][0] == ParMode.CONSTANT:       # estaba en Tempo: pasa a Audio con su valor
	legacy_pars['Hitlevel'] = saved['Hitlevel'][2]
comp.par.Height.enableExpr = ''
comp.par.Fly.enableExpr = ''
comp.par.Linewidth.enableExpr = "me.par.Lines != 'off'"
try:
	comp.sortCustomPages(*[n for n in ('Terrain', 'Noise', 'Audio', 'Modulate', 'Image', 'Lines', 'Points', 'Fill', 'Camera', 'Motion', 'Tempo', 'Output', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: tempo, golpes, Pulse, Modulate y movimiento (se añade al util de build1)
# ---------------------------------------------------------------------------
P = 'parent().par.'
MARK = '# ---- build2: tempo, Modulate y movimiento ----'
ANIM = MARK + '''
import math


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


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


def smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def env(ph, decay):
	if ph < 0.0:
		return 0.0
	d = max(0.0, 1.0 - ph / max(decay, 1e-3))
	return d * d


def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def hits(comp):
	return am(comp).hit_count(comp) if comp.par.Audio.eval() else 0


def since_hit(comp):
	return am(comp).hit_age(comp) * rate(comp)


def pulse(comp):
	p = comp.par
	e = 0.0
	ev = p.Pulseevery.eval()
	if ev != 'off':
		e = env((beats(comp) / float(ev)) % 1.0, p.Pulsedecay.eval())
	if p.Pulseonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		iv = float(ev) if ev != 'off' else 1.0
		e = max(e, env(since_hit(comp) / iv, p.Pulsedecay.eval()))
	return e


def boost(comp, pulse_par):
	"""Pulse → X × golpe (0 sin pulso)."""
	k = getattr(comp.par, pulse_par).eval()
	if k and (comp.par.Pulseevery.eval() != 'off' or comp.par.Pulseonhit.eval()):
		return k * pulse(comp)
	return 0.0


# ---- Modulate ----
def _rnd(k, salt, seed):
	x = (int(k) * 2654435761 + salt * 2246822519 + int(seed) * 3266489917 + 374761393) & 0xffffffff
	x ^= x >> 16
	x = (x * 0x7feb352d) & 0xffffffff
	x ^= x >> 15
	x = (x * 0x846ca68b) & 0xffffffff
	x ^= x >> 16
	return x / 4294967296.0


# ---- redefinen las funciones base de build1 ----
def height(comp):
	return val(comp, 'Height') + boost(comp, 'Pulseheight')


def line_width(comp):
	return max(0.1, val(comp, 'Linewidth') + boost(comp, 'Pulsewidth'))


def fly_speed(comp):
	"""Unidades del mundo por segundo (Fly por beat × beats por segundo)."""
	return val(comp, 'Fly') * rate(comp)


def evolve_speed(comp):
	return val(comp, 'Evolve') * rate(comp)


def motion(comp, chan):
	n = comp.op('null_motion')
	return float(n[chan].eval()) if n is not None and n.numChans else 0.0


def noise_off(comp, i):
	"""Fly: el ruido se desplaza hacia la cámara (−Z en coordenadas del ruido)."""
	if i == 0:
		return 0.0
	return -motion(comp, 'fly') * val(comp, 'Noisescale')


def noise_time(comp):
	return motion(comp, 'evolve')


def cam_azim(comp):
	p = comp.par
	a = p.Camazim.eval()
	sp = val(comp, 'Orbitspeed')
	if sp:
		a += beats(comp) * sp
	sw = val(comp, 'Sway')
	if sw:
		a += sw * math.sin(2.0 * math.pi * beats(comp) / float(p.Swayevery.eval()))
	return (a + 180.0) % 360.0 - 180.0


def cam_dist(comp):
	"""Pulse → Zoom acerca la cámara (multiplicador < 1)."""
	return val(comp, 'Camdist') * max(0.1, 1.0 - boost(comp, 'Pulsezoom'))
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)].rstrip() + '\n\n\n'
ut.text = t + ANIM
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Reloj (libclock / Speed CHOP), golpes de audio y movimiento integrado
# ---------------------------------------------------------------------------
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
lcd = make(textDAT, 'libclock', -1300, 450)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

br = make(constantCHOP, 'beat_rate', -1300, 250)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -1125, 250)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -1300, 150)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -950, 250)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -775, 250)
nb.inputConnectors[0].connect(bw)

pe = make(parameterexecuteDAT, 'param_exec', -1125, 450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync')
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Resync':
		op('util').module.resync(parent())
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

# Fly y Evolve integrados: cambiar la velocidad (o modularla) no hace saltar el terreno
mr = make(constantCHOP, 'motion_rate', -775, 450)
setpar(mr, 'const0name', 'fly')
setexpr(mr, 'const0value', U + 'fly_speed(parent())')
setpar(mr, 'const1name', 'evolve')
setexpr(mr, 'const1value', U + 'evolve_speed(parent())')
ms = make(speedCHOP, 'motion_speed', -600, 450)
ms.inputConnectors[0].connect(mr)
setpar(ms, 'limittype', 'loop')
setpar(ms, 'min', -5000.0)
setpar(ms, 'max', 5000.0)                           # envuelto: en float32 la precisión no se pierde con las horas
nm = make(nullCHOP, 'null_motion', -425, 450)
nm.inputConnectors[0].connect(ms)
setpar(nm, 'cooktype', 'always')                    # lo leen uniforms del height_map (#357)

# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 1.0 y route
OLD_AUDIO = ['audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio', 'audio_level', 'audio_lag', 'null_level',
			 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
comp.op('audiomod').module.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': TGT, 'defaults': MOD_DEF, 'pos': (-1300, -1700),
										  'legacy_ops': OLD_AUDIO, 'audio_extra': ['Audiohistory', 'Specfmin', 'Specfmax', 'Speclog', 'Specmirror', 'Specfloor', 'Specgain', 'Specsmooth'],
										  'legacy_slots': legacy_slots, 'legacy_pars': legacy_pars})
print('build2: hecho')

# beatsyncCTRL — build2: tempo del proyecto, Phase Lock, compás ("1"), frases y drops (fase 2)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   Sync: Set Project Tempo (escribe /local/time tempo) y Phase Lock del reloj común (libclock) a la fase de los
#   golpes detectados (Beat o Bar), con Latency Comp. El reloj nunca va hacia atrás: la corrección de cada golpe se
#   reparte en los frames siguientes, como mucho +1 / −½ avance de frame por frame.
#   Compás: contador de golpes `kb` continuo (sobrevive a cambios de ventana y a silencios cortos). Posición en el
#   compás = (kb − offset) mod Beats per Bar. El "1" (offset) sale de:
#     · saltos de energía en graves (aud_low, ½ beat después del golpe): un drop / entrada del bajo cae en un "1";
#     · un histograma de acentos (fuerza del onset y salto de energía) por posición, con memoria de ~8 compases;
#     · Tap One (a mano): el golpe más cercano al tap es el "1" y empieza una frase.
#   Medido con la música del autor (4×4): contraste por posición de solo 3–10 % → el acento solo no basta.
#   Frases: pulso `phrase` en el "1" de cada N compases contados desde el último drop / Tap One.
#
#   aud_src → aud_low (paso bajo 150 Hz) → aud_lowrms (RMS por frame) → aud_lowlag (0,1 s) → null_low
#   state2 (bar, beat_in_bar, bar_conf, phase_err, phrase, drop, bar_in_phrase, tempo) → merge_all → null_all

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
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def readonly(p):
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Sync')
toggle(pg, 'Apply', 'Set Project Tempo', True)
menu(pg, 'Phaselock', 'Phase Lock', ['off', 'beat', 'bar'], ['Off', 'Beat', 'Bar (needs the "1")'], 'beat')
num(pg, 'f', 'Locktime', 'Lock Time (s)', 2.0, 0.2, 10.0, (True, False))
num(pg, 'f', 'Latency', 'Latency Comp (ms)', 30.0, -200.0, 200.0, (False, False))   # 31 ms medido (Essentia)
pulse(pg, 'Align', 'Align Now')
readonly(num(pg, 'f', 'Phaseerr', 'Phase Error (beats)', 0.0, -2.0, 2.0, (False, False)))
readonly(num(pg, 'f', 'Tempoout', 'Project Tempo', 0.0, 0.0, 250.0))

pg = page('Bars')
num(pg, 'i', 'Beatsperbar', 'Beats per Bar', 4, 2, 8, (True, True))
menu(pg, 'Downbeat', 'Find the "1"', ['auto', 'manual'], ['Auto (drops + accents)', 'Manual (Tap One only)'], 'auto')
pulse(pg, 'Tapone', 'Tap One')
menu(pg, 'Phrase', 'Phrase (bars)', ['0', '4', '8', '16', '32'], ['Off', '4', '8', '16', '32'], '16')
toggle(pg, 'Drops', 'Detect Drops', True)
num(pg, 'f', 'Dropdb', 'Drop Threshold (dB)', 6.0, 2.0, 12.0, (True, False))
readonly(num(pg, 'i', 'Barpos', 'Beat in Bar', 0, 0, 8, (False, False)))
readonly(num(pg, 'f', 'Barconf', '"1" Confidence', 0.0, 0.0, 1.0))
readonly(num(pg, 'i', 'Phrasebar', 'Bar in Phrase', 0, 0, 32, (False, False)))

try:
	order = ['Detect', 'Tempo', 'Sync', 'Bars', 'Status', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. libclock (reloj común) — fuente: builds/_shared/libclock_module.py (tools/splice_module.py)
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
lcd = make(textDAT, 'libclock', 175, 400)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# ---------------------------------------------------------------------------
# 3. util: fase 2 (se añade al util de build1; redefine on_onset y add_beat envolviendo los de build1)
# ---------------------------------------------------------------------------
PHASE = '''# ---- fase 2 ----
# Compás, frases, drops, tempo del proyecto y Phase Lock (build2).
STATE2 = ('beat_in_bar', 'bar_conf', 'phase_err', 'phrase', 'drop', 'bar_in_phrase', 'tempo', 'known')
DECAY = 0.97           # memoria del histograma de acentos por golpe (~8 compases)
CONF_SET = 0.5         # confianza del "1" para moverlo en Auto (con 0,3 los acentos débiles de un 4×4 lo movían)
NEWTRACK = 0.03        # salto de tempo de más del 3 %: tema nuevo, el "1" se vuelve a buscar
DROP_W = 6.0           # peso de un drop en el histograma (equivale a varios compases de acentos)
DROP_GAP = 4           # compases mínimos entre dos drops
BAR_WAIT = 1.0         # s que tiene que durar un desfase de beats enteros (Phase Lock = Bar) antes del salto
LOCKED = (0.05, 0.1)   # |error| en beats: en fase por debajo de 0,05, sale por encima de 0,1
GAPMAX = 60.0          # s de silencio tras los que el contador de golpes ya no se fía de la fase


def put2(comp, **vals):
	st = comp.op('state2')
	for k, v in vals.items():
		setattr(st.par, 'const%dvalue' % STATE2.index(k), v)


def get2(comp, name):
	c = comp.op('state2').chan(name)
	return float(c.eval()) if c is not None else 0.0


def bars(comp):
	M = mem(comp)
	B = M.setdefault('bars', None)
	n = bpb(comp)
	if B is None or len(B['H']) != n:
		B = M['bars'] = {'kb': None, 'kb_t': None, 'P_keep': 0.0, 'H': [0.0] * n, 'offset': 0, 'known': False,
						 'anchor': 0, 'en': [], 'last_drop': None, 'smean': 0.0, 'onset_s': [], 'bar_t': None,
						 'lock_t': None, 'pend': 0}
	return B


def bpb(comp):
	return max(2, int(comp.par.Beatsperbar.eval()))


# ---- tempo del proyecto -------------------------------------------------
def apply(comp):
	bpm = get(comp, 'bpm')
	if not comp.par.Apply.eval() or bpm <= 0:
		return
	t = op('/local/time')
	if t is not None and abs(float(t.par.tempo.eval()) - bpm) > 1e-6:
		t.par.tempo = bpm
	put2(comp, tempo=bpm)


# ---- onsets con su fuerza ----------------------------------------------
_on_onset_b1 = on_onset


def on_onset(comp):
	_on_onset_b1(comp)
	B = bars(comp)
	B['onset_s'] = (B['onset_s'] + [(absTime.seconds, ess(comp, 'onset_strength'))])[-12:]


def strength(B, tb):
	s = [v for (x, v) in B['onset_s'] if abs(x - tb) < SNAP]
	return max(s) if s else 0.0


# ---- golpes: contador continuo kb ----------------------------------------
_add_beat_b1 = add_beat


def add_beat(comp, tb, raw):
	M = mem(comp)
	last = M['t'][-1] if M['t'] else None
	_add_beat_b1(comp, tb, raw)
	if not M['t'] or M['t'][-1] == last:
		return                                        # golpe descartado
	B = bars(comp)
	if M['P'] > 0 and get(comp, 'confidence') >= comp.par.Minconf.eval():
		pc = B.get('P_conf', 0.0)                     # solo ajustes fiables (en una transición hay rectas falsas)
		if pc > 0 and abs(M['P'] / pc - 1.0) > NEWTRACK:
			B['H'] = [0.0] * bpb(comp)                # tema nuevo: el "1" del anterior ya no vale
			B['known'] = False
			B['en'] = []
			put2(comp, bar_conf=0.0, known=0.0)
		B['P_conf'] = M['P']
	t = M['t'][-1]
	if M['P'] > 0:
		B['P_keep'] = M['P']
	P = B['P_keep'] or M['P'] or (60.0 / raw if raw > 0 else 0.5)
	if B['kb'] is None or B['kb_t'] is None or t - B['kb_t'] > GAPMAX:
		B['kb'] = 0 if B['kb'] is None else B['kb'] + bpb(comp) * 64   # sin referencia: el "1" se vuelve a buscar
		if t - (B['kb_t'] or t) > GAPMAX:
			B['known'] = False
	else:
		B['kb'] += max(1, int(round((t - B['kb_t']) / P)))
	B['kb_t'] = t
	accent(comp, B, t, P)
	ms = max(0.0, 0.45 * P - SNAPF / max(project.cookRate, 1.0)) * 1000.0
	run("args[0].op('util').module.energy(args[0], args[1])", comp, B['kb'], delayMilliSeconds=ms)
	if get(comp, 'confidence') >= comp.par.Minconf.eval() and M['tap_bpm'] <= 0:
		lock(comp)


def music_beats(comp, now=None):
	"""Golpes de la música (en kb) en este instante, según la recta, con Latency Comp. None si no hay ajuste."""
	M = mem(comp)
	B = bars(comp)
	if M['P'] <= 0 or not M['k'] or B['kb'] is None:
		return None
	now = absTime.seconds if now is None else now
	t_kb = M['a'] + M['P'] * M['k'][-1]               # hora del golpe kb según la recta
	if abs(t_kb - M['t'][-1]) > 0.2 * M['P']:         # recta de antes de un reinicio de la ventana: no vale
		return None
	return B['kb'] + (now - t_kb) / M['P'] + comp.par.Latency.eval() / 1000.0 / M['P']


# ---- acentos y "1" -------------------------------------------------------
def accent(comp, B, t, P):
	n = bpb(comp)
	s = strength(B, t)
	B['smean'] = s if B['smean'] <= 0 else B['smean'] * 0.9 + s * 0.1
	a = (s / B['smean'] - 1.0) if B['smean'] > 0 else 0.0
	B['H'] = [h * DECAY for h in B['H']]
	B['H'][B['kb'] % n] += a
	decide(comp, B)


def energy(comp, kb):
	"""½ beat después del golpe: energía de graves de ese golpe. Un salto grande = drop (cae en un "1")."""
	B = bars(comp)
	nl = comp.op('null_low')
	e = float(nl[0].eval()) if nl is not None and nl.numChans else 0.0
	n = bpb(comp)
	prev = [x for (k, x) in B['en'] if kb - 2 * n <= k < kb]
	B['en'] = (B['en'] + [(kb, e)])[-4 * n:]
	if not comp.par.Drops.eval() or len(prev) < n or e < 0.005:
		return
	if get(comp, 'confidence') < comp.par.Minconf.eval():
		return                                        # sin tempo fiable (arranque, cambio de tema): no hay drops
	ref = sum(prev) / len(prev)
	jump = 20.0 * math.log10(e / ref) if ref > 1e-6 else 0.0
	if jump >= comp.par.Dropdb.eval():
		if B['last_drop'] is not None and kb - B['last_drop'] < DROP_GAP * n:
			return
		B['last_drop'] = kb
		B['H'][kb % n] += DROP_W
		put2(comp, drop=1.0)
		run("args[0].op('util').module.put2(args[0], drop=0.0)", comp, delayFrames=1)
		if comp.par.Downbeat.eval() == 'auto':
			set_one(comp, kb, phrase=False)
		print('beatsyncCTRL %s: drop +%.1f dB en el golpe %d' % (comp.name, jump, kb))


def set_one(comp, kb, phrase=True):
	"""El golpe kb es un "1". Tap One empieza siempre una frase; un drop solo si no cae ya en el inicio de una
	frase de la cuenta actual (los drops suelen abrir frase: si cae fuera de la rejilla, la rejilla estaba mal)."""
	B = bars(comp)
	n = bpb(comp)
	N = int(comp.par.Phrase.eval())
	B['offset'] = kb % n
	if phrase or N <= 0 or (kb - B['anchor']) % (N * n) != 0:
		B['anchor'] = kb
	B['known'] = True
	decide(comp, B, force=True)


def decide(comp, B, force=False):
	n = bpb(comp)
	H = B['H']
	best = max(range(n), key=lambda i: H[i])
	others = sorted(H, reverse=True)
	spread = sum(abs(h) for h in H) / n + 1e-6
	conf = max(0.0, min(1.0, (others[0] - others[1]) / (spread * 2.0)))
	if not force and comp.par.Downbeat.eval() == 'auto' and conf >= CONF_SET and best != B['offset']:
		B['offset'] = best
		B['known'] = True
		B['anchor'] -= (B['anchor'] - best) % n       # la frase sigue empezando en un "1"
	if B['known'] and (best == B['offset'] or force):
		shown = max(conf, 0.5) if force else conf
	else:
		shown = conf if best == B['offset'] else 0.0
	put2(comp, bar_conf=round(shown, 3), known=1.0 if B['known'] else 0.0)


def tap_one(comp):
	"""Tap One: el golpe de la música más cercano al tap es el "1" (y empieza una frase)."""
	x = music_beats(comp)
	if x is None:
		return
	B = bars(comp)
	kb = int(round(x))
	B['H'] = [0.0] * bpb(comp)
	B['H'][kb % bpb(comp)] = DROP_W
	set_one(comp, kb)
	if comp.par.Phaselock.eval() == 'bar':
		align(comp)


# ---- pulsos de compás y frase (en el golpe de Essentia) ----------------
def on_beat_bar(comp):
	M = mem(comp)
	B = bars(comp)
	n = bpb(comp)
	P = B['P_keep'] or M['P']
	if B['kb'] is None or P <= 0:
		return
	kbp = B['kb'] + max(1, int(round((absTime.seconds - B['kb_t']) / P)))
	pos = (kbp - B['offset']) % n
	N = int(comp.par.Phrase.eval())
	bip = ((kbp - B['anchor']) // n) % N if N > 0 else 0
	one = pos == 0
	vals = {'beat_in_bar': pos + 1, 'bar_in_phrase': bip + 1 if N > 0 else 0}
	if one:
		vals['phrase'] = 1.0 if (N > 0 and bip == 0) else 0.0
		put(comp, bar=1.0)
		run("args[0].op('util').module.put(args[0], bar=0.0)", comp, delayFrames=1)
		if vals['phrase']:
			run("args[0].op('util').module.put2(args[0], phrase=0.0)", comp, delayFrames=1)
	put2(comp, **vals)


# ---- Phase Lock ---------------------------------------------------------
def lock_len(comp):
	mode = comp.par.Phaselock.eval()
	if mode == 'bar' and bars(comp)['known']:
		return float(bpb(comp))
	return 1.0 if mode in ('beat', 'bar') else 0.0


def phase_err(comp, L):
	"""Fase de la música − fase del reloj común, en beats, en (−L/2, L/2]. Positivo: el reloj va por detrás."""
	x = music_beats(comp)
	if x is None:
		return None
	lc = comp.op('libclock').module
	target = x - bars(comp)['offset'] if L > 1.0 else x
	return ((target - lc.beats() + L / 2.0) % L) - L / 2.0


def nudge(comp, d):
	lc = comp.op('libclock').module
	lc.beats()                                        # el avance de este frame, antes de corregir
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	st['beats'] += d
	root.store('lib_clock', st)


def nudge_step(comp, d, n, token):
	"""Un trozo de la corrección repartida; si llega otro golpe (token nuevo) se abandona el resto."""
	B = bars(comp)
	if token != B['pend']:
		return
	nudge(comp, d)
	if n > 1:
		run("args[0].op('util').module.nudge_step(args[0], args[1], args[2], args[3])", comp, d, n - 1, token,
			delayFrames=1)


def lock(comp):
	"""En cada golpe aceptado: mueve el reloj común hacia la fase de la música, repartido en frames."""
	B = bars(comp)
	L = lock_len(comp)
	e = phase_err(comp, L or 1.0)
	if e is None:
		return
	put2(comp, phase_err=round(e, 4))
	k = int(round(e)) if L > 1.0 else 0               # Bar: beats enteros de desfase en el compás
	if k:
		if B['bar_t'] is None:
			B['bar_t'] = absTime.seconds
		elif absTime.seconds - B['bar_t'] >= BAR_WAIT:
			nudge(comp, k % L)                        # salto adelante de beats enteros: nunca hacia atrás
			B['bar_t'] = None
			e -= k
			k = 0
	else:
		B['bar_t'] = None
	e -= k
	fine = abs(e) < LOCKED[0] or (comp.op('disp')['extra'].eval() > 1.5 and abs(e) < LOCKED[1])
	state = 0.0 if L <= 0 else (2.0 if fine and not k else 1.0)
	d = comp.op('disp')
	if d['extra'].eval() != state:
		d.par.const3value = state
	if L <= 0:
		return
	now = absTime.seconds
	dt = now - B['lock_t'] if B['lock_t'] is not None else mem(comp)['P']
	B['lock_t'] = now
	gain = 1.0 - math.exp(-max(dt, 0.05) / max(comp.par.Locktime.eval(), 0.05))
	c = e * gain
	lc = comp.op('libclock').module
	adv = lc.tempo() / 60.0 / max(project.cookRate, 1.0)        # avance del reloj en un frame
	lim = adv if c > 0 else 0.5 * adv                 # hacia atrás, como mucho medio avance: nunca retrocede
	n = max(1, int(math.ceil(abs(c) / lim)))
	n = min(n, max(1, int(mem(comp)['P'] * project.cookRate)))   # dentro del beat
	B['pend'] += 1
	nudge_step(comp, c / n, n, B['pend'])


def align(comp):
	"""Align Now: a la fase de la música de golpe (por compás si Phase Lock = Bar y el "1" se conoce)."""
	L = lock_len(comp) or 1.0
	e = phase_err(comp, L)
	if e is not None:
		bars(comp)['pend'] += 1
		nudge(comp, e)                                # salto directo (puede repetir o saltarse un golpe)
		put2(comp, phase_err=0.0)


# ---- panel ----------------------------------------------------------------
def on_pulse(comp, par):
	if par.name == 'Align':
		align(comp)
	elif par.name == 'Tapone':
		tap_one(comp)


def on_par(comp, par):
	if par.name == 'Apply':
		apply(comp)
	elif par.name == 'Beatsperbar':
		mem(comp)['bars'] = None
		bars(comp)


def info_extra(comp):
	v = comp.op('disp')['extra'].eval()
	return '' if v < 0.5 else ('  ·  in phase' if v > 1.5 else '  ·  locking')
'''
ut = comp.op('util')
txt = ut.text
mark = txt.find('# ---- fase 2 ----')
if mark >= 0:
	txt = txt[:mark].rstrip() + '\n'
ut.text = txt + '\n\n' + PHASE

# energía de graves
P = 'parent().par.'
mono = comp.op('aud_src')                      # silencio si in1 no tiene cable (build1)
lo = make(audiofilterCHOP, 'aud_low', 0, -50)
connect(lo, 0, mono)
setpar(lo, 'filter', 'lowpass')
setpar(lo, 'units', 'frequency')
setpar(lo, 'cutofffrequency', 150.0)
lr = make(analyzeCHOP, 'aud_lowrms', 175, -50)
connect(lr, 0, lo)
setpar(lr, 'function', 'rmspower')
ll = make(lagCHOP, 'aud_lowlag', 350, -50)
connect(ll, 0, lr)
setpar(ll, 'lag1', 0.1)
setpar(ll, 'lag2', 0.1)
nl = make(nullCHOP, 'null_low', 525, -50)
connect(nl, 0, ll)
setpar(nl, 'cooktype', 'always')

# state2 → merge con state → null_all
STATE2 = ('beat_in_bar', 'bar_conf', 'phase_err', 'phrase', 'drop', 'bar_in_phrase', 'tempo', 'known')
st = comp.op('state')
st.nodeY = -200
s2 = make(constantCHOP, 'state2', 0, -300)
for k, n in enumerate(STATE2):
	setpar(s2, 'const%dname' % k, n)
mg = make(mergeCHOP, 'merge_all', 175, -250)
connect(mg, 0, st)
connect(mg, 1, s2)
na = comp.op('null_all')
connect(na, 0, mg)
na.nodeX, na.nodeY = 175, -400
B1 = [ch.name for ch in comp.op('state').chans()]
setpar(comp.op('sel_all'), 'channames', ' '.join([n for n in B1 if n not in ('count', 'tap')] + [n for n in STATE2 if n != 'known']))

# Parameter Execute: también los pars de la fase 2
pe = comp.op('param_exec')
names = set(pe.par.pars.eval().split()) | {'Apply', 'Align', 'Tapone', 'Beatsperbar', 'Phaselock'}
pe.par.pars = ' '.join(sorted(names))

# tile: puntos = posición en el compás, el "1" en naranja cuando se conoce
pb = comp.op('panel_bg')
setexpr(pb, 'vec0valuex', "op('null_all')['beat_in_bar'] - 1")
setexpr(pb, 'vec1valuex', "op('null_all')['known']")
setexpr(pb, 'vec1valuey', "op('null_all')['bar']")
for n in ('dots_sel', 'dots_wrap', 'dots'):
	o = comp.op(n)
	if o is not None:
		o.destroy()

# pars de lectura
RO = {'Phaseerr': "me.op('null_all')['phase_err']", 'Tempoout': "op('/local/time').par.tempo",
	  'Barpos': "me.op('null_all')['beat_in_bar']", 'Barconf': "me.op('null_all')['bar_conf']",
	  'Phrasebar': "me.op('null_all')['bar_in_phrase']"}
for n, e in RO.items():
	p = getattr(comp.par, n)
	p.expr = e
	p.mode = ParMode.EXPRESSION

u = ut.module
u.mem(comp)['bars'] = None
u.bars(comp)
u.apply(comp)
print('build2: hecho')

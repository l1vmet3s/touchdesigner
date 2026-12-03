# beatsyncCTRL — build1: detector de BPM autónomo con Essentia (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Sustituto de pulsesyncCTRL sin depender de Pulse. Usa el Essentia Rhythm CHOP que trae TouchDesigner 2025.
#   El BPM de Essentia va a escalones (146,9 / 150,0 / 153,2): no sirve tal cual. Sus golpes sí son buenos:
#   el tempo sale de una recta ajustada a los últimos golpes (t = a + k · periodo), con precisión de centésimas.
#
#   in1 (audio) → aud_mono (media de canales) → aud_src (silencio sin cable) → ess (Essentia Rhythm) → null_ess → exec_beat (beat off→on)
#                                       └→ aud_level (pico) → aud_hold (caída 1 s) → null_level → exec_level (hay audio / no)
#   util.on_beat(): índice del golpe → ajuste por mínimos cuadrados (descarta los que no cuadran)
#       → confianza → Fold → ×2 / ÷2 → Smooth → Round (histéresis) → Hold / Lock / Tap
#   state (lo que escribe util) → null_all → out1 bpm · out2 beat · out3 bar · out4 confidence · out5 all
#   tile: BPM grande, 4 puntos de beat, barra de confianza, estado

comp = me.parent()
VERSION = '1.0.0'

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
	tname = optype if isinstance(optype, str) else optype.__name__
	if o is not None and o.OPType.lower() != tname.lower():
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

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def range2(pg, name, label, vals, lo, hi):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendFloat(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = lo
		sp.max = sp.normMax = hi
		sp.clampMin = sp.clampMax = True
		if new:
			sp.val = v
	return ps[0]

def readonly(p):
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Detect')
toggle(pg, 'Active', 'Active', True)
range2(pg, 'Detectrange', 'Detect Range (BPM)', (70.0, 180.0), 40.0, 250.0)
num(pg, 'f', 'Sensitivity', 'Onset Sensitivity', 0.5, 0.0, 1.0, (True, True))
menu(pg, 'Onsetmethod', 'Onset Method', ['hfc', 'complex', 'flux', 'melflux', 'rms', 'superflux'],
	 ['HFC (percussive)', 'Complex (default)', 'Flux', 'Mel Flux', 'RMS', 'Super Flux'], 'complex')
menu(pg, 'Rhythmmethod', 'Beat Tracker', ['degara', 'multifeature'], ['Degara (fast)', 'Multi Feature'], 'degara')
menu(pg, 'Stability', 'Tempo Stability', ['steady', 'follow'],
	 ['Steady (constant tempo per track)', 'Follow (live, tempo changes)'], 'steady')
num(pg, 'i', 'Window', 'Window (beats)', 32, 8, 64, (True, True))
num(pg, 'f', 'Timeout', 'Signal Timeout (s)', 2.0, 0.5, 10.0, (True, False))

pg = page('Tempo')
num(pg, 'f', 'Minconf', 'Min Confidence', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Fold', 'Fold Half / Double', True)
range2(pg, 'Range', 'Fold Range (BPM)', (85.0, 175.0), 40.0, 250.0)
num(pg, 'f', 'Smooth', 'Smooth (s)', 0.5, 0.0, 5.0, (True, False))
menu(pg, 'Round', 'Round (BPM)', ['0', '0.1', '0.5', '1'], ['Off', '0.1', '0.5', '1'], '0.1')
toggle(pg, 'Lock', 'Lock Tempo', False)
pulse(pg, 'Double', 'x2')
pulse(pg, 'Half', '/2')
pulse(pg, 'Tap', 'Tap Tempo')
pulse(pg, 'Reset', 'Reset (x1, forget taps)')

pg = page('Status')
readonly(text(pg, 'State', 'State', ''))
readonly(num(pg, 'f', 'Bpmout', 'BPM', 0.0, 0.0, 250.0))
readonly(num(pg, 'f', 'Bpmfit', 'BPM (fit, unrounded)', 0.0, 0.0, 250.0))
readonly(num(pg, 'f', 'Bpmess', 'BPM (Essentia raw)', 0.0, 0.0, 250.0))
readonly(num(pg, 'f', 'Confout', 'Confidence', 0.0, 0.0, 1.0))
readonly(text(pg, 'Multout', 'Multiplier', 'x1'))
toggle(pg, 'Panel', 'Panel in Node Tile', True)

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'beatsyncCTRL · Módulo 44 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/beatsyncCTRL_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Detect', 'Tempo', 'Sync', 'Bars', 'Status', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: golpes → tempo
# ---------------------------------------------------------------------------
UTIL = '''# util de beatsyncCTRL: golpes de Essentia → BPM por ajuste. Python solo en cada golpe (~2 por segundo),
# al cambiar la señal de audio y al tocar el panel.
import math
import numpy as np

STATE = ('bpm', 'beat', 'bar', 'confidence', 'fit', 'raw', 'ess_conf', 'beats', 'mult', 'locked', 'hold', 'tap',
		 'signal', 'count')
CODES = {'off': 0, 'noaudio': 1, 'listening': 2, 'tracking': 3, 'hold': 4, 'locked': 5, 'tap': 6}
NAMES = {0: 'OFF', 1: 'NO AUDIO', 2: 'LISTENING', 3: 'TRACKING', 4: 'HOLD', 5: 'LOCKED', 6: 'TAP'}
OUTLIER = 0.15     # residuo máximo (en periodos) para que un golpe cuente en el ajuste
NEWTEMPO = 4       # golpes seguidos fuera del ajuste: tempo nuevo, se empieza de cero con ellos
RECENT = 6         # golpes recientes que se comparan con el ajuste para detectar un cambio de tempo
CHANGE = 0.02      # si su tempo difiere más del 2 % (y son regulares), la ventana empieza con ellos
# Steady (por defecto): el tempo de un tema es constante. Con música real (confianza ~0,74) cada ajuste de la
# ventana baila (130,4–133,4 en un tema de ~132: 56 cambios en 90 s). Steady publica la mediana de los ajustes
# fiables de los últimos HORIZON s y salta solo si NEWN ajustes seguidos coinciden en otro tempo (> NEWCH).
# (Probado antes: una ventana de 128 golpes se quedaba atascada en un índice de golpes erróneo, 143,9 en HOLD.)
HORIZON = 30.0
DEADBAND = 0.25    # Steady: la salida no se mueve por menos de esto (el resto lo corrige Phase Lock)
NEWN = 8
NEWCH = 0.03
AGREE_ESS = 0.04   # el ajuste debe coincidir con el BPM (a escalones) de Essentia a menos del 4 %
MINFIT = 4         # golpes mínimos para ajustar
FILL = 8           # golpes para confianza completa
JUMP = 0.03        # cambio de más del 3 %: salto directo (una rampa pasaría por tempos falsos)
TAPS = 8           # taps que se promedian
TAPGAP = 2.0       # s sin tap: empieza una serie nueva
AGREE = 0.03       # el ajuste toma el relevo del tap cuando coincide a menos del 3 %
SNAP = 0.07        # s: onset que se toma como hora exacta del golpe
SNAPF = 3          # frames que espera el ajuste a que llegue ese onset
MEM = {}


def mem(comp):
	return MEM.setdefault(comp.path, {'t': [], 'k': [], 'out': [], 'P': 0.0, 'a': 0.0, 'last': None, 'sm': None,
									  'mult': 1.0, 'taps': [], 'tap_bpm': 0.0, 'token': 0, 'count': 0})


def put(comp, **vals):
	st = comp.op('state')
	for k, v in vals.items():
		setattr(st.par, 'const%dvalue' % STATE.index(k), v)


def get(comp, name):
	c = comp.op('state').chan(name)
	return float(c.eval()) if c is not None else 0.0


def ess(comp, name, default=0.0):
	n = comp.op('null_ess')
	c = n.chan(name) if n is not None else None
	return float(c.eval()) if c is not None else default


# ---------------------------------------------------------------------------
# ajuste
# ---------------------------------------------------------------------------
def fit(T, K):
	"""Recta t = a + P · k por mínimos cuadrados; descarta los residuos > OUTLIER · P y reajusta."""
	P, a = np.polyfit(K, T, 1)
	res = T - (a + P * K)
	m = np.abs(res) < OUTLIER * P
	if m.sum() >= MINFIT and m.sum() < len(T):
		P, a = np.polyfit(K[m], T[m], 1)
		res = T - (a + P * K)
		m = np.abs(res) < OUTLIER * P
	sd = float(np.std(res[m])) if m.sum() > 1 else P
	return float(P), float(a), m, sd


def on_beat(comp):
	"""Desde exec_beat: Essentia ha marcado un golpe."""
	p = comp.par
	if not p.Active.eval() or live_signal(comp) < 0.5:
		return                                        # con silencio Essentia marca golpes regulares (120 exactos)
	M = mem(comp)
	now = absTime.seconds
	raw = ess(comp, 'bpm')
	put(comp, raw=raw, ess_conf=ess(comp, 'beat_confidence'))
	if M['last'] is not None and now - M['last'] > p.Timeout.eval():
		forget(M)                                     # vuelve la señal tras un silencio: segmento nuevo
	M['last'] = now
	pulse_beat(comp)
	watchdog(comp)
	# el ajuste espera 3 frames: el onset del mismo golpe suele llegar en ese frame o en el siguiente
	run("args[0].op('util').module.add_beat(args[0], args[1], args[2])", comp, now, raw, delayFrames=SNAPF)


def on_onset(comp):
	"""Desde exec_beat: Essentia ha marcado un onset (ataque). Se guardan los últimos para afinar los golpes."""
	if not comp.par.Active.eval() or live_signal(comp) < 0.5:
		return
	M = mem(comp)
	M['onsets'] = (M.get('onsets', []) + [absTime.seconds])[-12:]


def snap(M, tb):
	"""Hora del golpe = el onset más cercano a menos de SNAP s (medido con clic: onsets ±5 ms, golpes ±20 ms)."""
	best = None
	for x in M.get('onsets', []):
		d = abs(x - tb)
		if d < SNAP and (best is None or d < abs(best - tb)):
			best = x
	return best if best is not None else tb


def add_beat(comp, tb, raw):
	p = comp.par
	M = mem(comp)
	if not p.Active.eval():
		return
	now = snap(M, tb)
	P = M['P'] if M['P'] > 0 else (60.0 / raw if raw > 0 else 0.5)
	if not M['t']:
		M['t'], M['k'], M['out'] = [now], [0], []
		refresh_state(comp)
		return
	dk = int(round((now - M['t'][-1]) / P))
	if dk < 1:                                        # golpe de más (a menos de medio periodo)
		M['out'].append(now)
		return
	M['t'].append(now)
	M['k'].append(M['k'][-1] + dk)
	W = int(p.Window.eval())
	nr, ch, nt = RECENT, CHANGE, NEWTEMPO
	M['t'], M['k'] = M['t'][-W:], M['k'][-W:]
	if len(M['t']) < MINFIT:
		refresh_state(comp)
		return
	if M['P'] > 0 and len(M['t']) > nr:
		# ¿los últimos golpes llevan otro tempo, y de forma estable? → la ventana empieza con ellos
		Tr = np.array(M['t'][-nr:]); Kr = np.array(M['k'][-nr:], dtype=float)
		Pr, ar = np.polyfit(Kr, Tr, 1)
		sdr = float(np.std(Tr - (ar + Pr * Kr)))
		if abs(Pr / M['P'] - 1.0) > ch and sdr < 0.03 * Pr:
			M['t'] = list(Tr); M['k'] = [int(k - Kr[0]) for k in Kr]; M['out'] = []
	T = np.array(M['t']); K = np.array(M['k'], dtype=float)
	P, a, m, sd = fit(T, K)
	if not m[-1]:
		M['out'].append(now)
		if len(M['out']) >= nt:                       # varios seguidos fuera: tempo nuevo
			tt = M['out'][-nt:]
			forget(M)
			M['t'] = [tt[0]]; M['k'] = [0]
			for x in tt[1:]:
				dd = max(1, int(round((x - M['t'][-1]) / (60.0 / raw if raw > 0 else P))))
				M['t'].append(x); M['k'].append(M['k'][-1] + dd)
			refresh_state(comp)
			return
	else:
		M['out'] = []
	M['P'], M['a'] = P, a
	frac = float(m.mean())
	q = math.exp(-((sd / P) / 0.05) ** 2)
	fill = min(1.0, m.sum() / float(FILL))
	conf = frac * q * fill
	bpm_fit = 60.0 / P
	if raw > 0:                                       # en un cambio de tempo, hasta que Essentia coincide (salvo
		r = bpm_fit / raw                             # octava) el ajuste puede ser un tempo intermedio falso
		r /= 2.0 ** round(math.log(r, 2))
		if abs(r - 1.0) > AGREE_ESS:
			conf *= 0.3
	put(comp, fit=bpm_fit, confidence=round(conf, 3), beats=float(m.sum()))
	publish(comp, bpm_fit, conf, now)


def steady(comp):
	return comp.par.Stability.eval() == 'steady'


def steady_target(M, f, now):
	"""Mediana de los ajustes fiables de los últimos HORIZON s. Tempo nuevo (otro tema) solo si los NEWN últimos
	coinciden entre sí y se alejan todos más de NEWCH de la referencia: entonces la historia empieza con ellos."""
	H = M.setdefault('hist', [])
	H.append((now, f))
	H[:] = [x for x in H if now - x[0] <= HORIZON]
	ref = M.get('st_ref')
	last = [x for (_, x) in H[-NEWN:]]
	if ref and len(last) == NEWN and all(abs(x / ref - 1.0) > NEWCH for x in last) 			and max(last) / min(last) - 1.0 < NEWCH:
		H[:] = H[-NEWN:]
	v = sorted(x for (_, x) in H)
	med = v[len(v) // 2] if len(v) % 2 else 0.5 * (v[len(v) // 2 - 1] + v[len(v) // 2])
	M['st_ref'] = med
	return med


def forget(M):
	M['t'], M['k'], M['out'] = [], [], []
	M['P'] = 0.0


def fold(comp, bpm):
	"""Lleva el BPM al Fold Range doblando o partiendo por 2 (solo si el rango cubre una octava)."""
	p = comp.par
	lo, hi = sorted((p.Range1.eval(), p.Range2.eval()))
	if not p.Fold.eval() or bpm <= 0 or hi < lo * 2.0 * 0.98:
		return bpm
	while bpm < lo:
		bpm *= 2.0
	while bpm > hi:
		bpm /= 2.0
	return bpm


def rounded(comp, v):
	"""Round con histéresis: solo cambia si se aleja 0,75 pasos del valor actual."""
	step = float(comp.par.Round.eval())
	cur = get(comp, 'bpm')
	band = max(step * 0.75, DEADBAND if steady(comp) else 0.0)
	if cur > 0 and abs(v - cur) < band:
		return cur
	if step <= 0:
		return round(v, 3)
	return round(round(v / step) * step, 3)


def publish(comp, bpm_fit, conf, now):
	p = comp.par
	M = mem(comp)
	target = fold(comp, bpm_fit) * M['mult']
	if M['tap_bpm'] > 0:                              # tap pendiente: el ajuste lo releva cuando coincide
		if conf >= p.Minconf.eval() and abs(target / M['tap_bpm'] - 1.0) < AGREE:
			M['tap_bpm'] = 0.0
			M['sm'] = target
		else:
			refresh_state(comp)
			return
	if conf < p.Minconf.eval():
		refresh_state(comp)                           # poca confianza: se mantiene el último tempo
		return
	if steady(comp):
		target = steady_target(M, fold(comp, bpm_fit), now) * M['mult']
	sm = M['sm']
	dt = now - M.get('t_sm', now)
	M['t_sm'] = now
	tau = p.Smooth.eval()
	if sm is None or tau <= 0 or abs(target - sm) > sm * JUMP:
		sm = target
	else:
		sm += (target - sm) * (1.0 - math.exp(-dt / tau))
	M['sm'] = sm
	set_bpm(comp, rounded(comp, sm))


def set_bpm(comp, bpm):
	if comp.par.Lock.eval():
		refresh_state(comp)
		return
	if bpm != get(comp, 'bpm'):
		put(comp, bpm=bpm)
	refresh_state(comp)
	if 'apply' in globals():                          # Set Project Tempo (build2)
		apply(comp)


def pulse_beat(comp):
	M = mem(comp)
	M['count'] += 1
	put(comp, beat=1.0, count=float(M['count']))
	run("args[0].op('util').module.put(args[0], beat=0.0)", comp, delayFrames=1)
	if 'on_beat_bar' in globals():                    # compases (build2)
		on_beat_bar(comp)


def watchdog(comp):
	"""Sin golpes durante Timeout: Hold (se mantiene el tempo). Un run() por golpe, sin Python por frame."""
	M = mem(comp)
	M['token'] += 1
	ms = int(comp.par.Timeout.eval() * 1000) + 50
	run("args[0].op('util').module.timeout(args[0], args[1])", comp, M['token'], delayMilliSeconds=ms)


def timeout(comp, token):
	M = mem(comp)
	if token == M['token']:
		refresh_state(comp)


# ---------------------------------------------------------------------------
# panel: x2, /2, Tap, Reset, Lock
# ---------------------------------------------------------------------------
def scale(comp, f):
	M = mem(comp)
	M['mult'] = min(4.0, max(0.25, M['mult'] * f))
	cur = get(comp, 'bpm')
	if cur > 0 and not comp.par.Lock.eval():
		put(comp, bpm=round(cur * f, 3))
	if M['sm'] is not None:
		M['sm'] *= f
	if M['tap_bpm'] > 0:
		M['tap_bpm'] *= f
	put(comp, mult=M['mult'])
	refresh_state(comp)
	if 'apply' in globals():
		apply(comp)


def tap(comp):
	M = mem(comp)
	now = absTime.seconds
	if M['taps'] and now - M['taps'][-1] > TAPGAP:
		M['taps'] = []
	M['taps'] = (M['taps'] + [now])[-TAPS:]
	if len(M['taps']) < 3:
		put(comp, tap=float(len(M['taps'])))
		return
	d = np.diff(np.array(M['taps']))
	tb = 60.0 / float(np.mean(d))
	M['tap_bpm'] = tb
	fit_bpm = get(comp, 'fit')
	if fit_bpm > 0:                                   # el tap corrige la octava del detector
		base = fold(comp, fit_bpm)
		M['mult'] = min(4.0, max(0.25, 2.0 ** round(math.log(tb / base, 2))))
		put(comp, mult=M['mult'])
	M['sm'] = tb
	put(comp, tap=float(len(M['taps'])))
	if not comp.par.Lock.eval():
		put(comp, bpm=rounded(comp, tb))
	refresh_state(comp)
	if 'apply' in globals():
		apply(comp)


def reset(comp):
	M = mem(comp)
	cur = get(comp, 'bpm')
	if M['tap_bpm'] > 0 and get(comp, 'fit') > 0:     # sin tap: vuelve al último tempo detectado
		cur = fold(comp, get(comp, 'fit')) * M['mult']
	if cur > 0 and not comp.par.Lock.eval():          # sin ×2 / ÷2: el BPM vuelve al momento
		put(comp, bpm=rounded(comp, cur / M['mult']))
	M['mult'] = 1.0
	M['taps'] = []
	M['tap_bpm'] = 0.0
	M['sm'] = None
	put(comp, mult=1.0, tap=0.0)
	refresh_state(comp)
	if 'apply' in globals():
		apply(comp)


# ---------------------------------------------------------------------------
# estado y tile
# ---------------------------------------------------------------------------
def state_code(comp):
	p = comp.par
	M = mem(comp)
	if not p.Active.eval():
		return CODES['off']
	if p.Lock.eval():
		return CODES['locked']
	if M['tap_bpm'] > 0:
		return CODES['tap']
	if live_signal(comp) < 0.5:
		return CODES['noaudio']
	lost = M['last'] is None or absTime.seconds - M['last'] > p.Timeout.eval()
	conf = get(comp, 'confidence')
	if get(comp, 'bpm') <= 0:
		return CODES['listening']
	if lost or conf < p.Minconf.eval():
		return CODES['hold']
	return CODES['tracking']


def refresh_state(comp):
	code = state_code(comp)
	M = mem(comp)
	put(comp, locked=1.0 if comp.par.Lock.eval() else 0.0, hold=1.0 if code in (1, 4) else 0.0,
		mult=M['mult'], signal=live_signal(comp))
	d = comp.op('disp')
	if d is None:
		return
	d.par.const0value = get(comp, 'bpm')
	d.par.const1value = code
	d.par.const2value = M['mult']


def live_signal(comp):
	"""Se lee el valor actual (no solo el cambio): si el audio ya estaba al crear el módulo no hay cambio."""
	n = comp.op('null_level')
	c = n.chan('signal') if n is not None else None
	return 1.0 if c is not None and c.eval() > 0.5 else 0.0


def on_level(comp):
	"""Desde exec_level: el audio aparece o desaparece."""
	refresh_state(comp)


def label(comp):
	b = comp.op('disp')['bpm'].eval()
	return ('%.2f' % b).rstrip('0').rstrip('.') if b > 0 else '---'


def state_text(comp):
	return NAMES.get(int(comp.op('disp')['code'].eval()), '')


def mult_text(m):
	if abs(m - 1.0) < 1e-6:
		return 'x1'
	return 'x%g' % m if m > 1 else '/%g' % (1.0 / m)


def info(comp):
	d = comp.op('disp')
	s = state_text(comp)
	m = d['mult'].eval()
	extra = '  ·  ' + mult_text(m) if abs(m - 1.0) > 1e-6 else ''
	if 'info_extra' in globals():                     # build2
		extra += info_extra(comp)
	return 'BEATSYNC  ·  ' + s + extra
'''
ut = make(textDAT, 'util', 0, 400)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

STUBS = '''def onOffToOn(channel, sampleIndex, val, prev):
	%s
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	%s
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
'''

# audio → Essentia
ai = make(inCHOP, 'in1', -525, 200)
ai.par.label = 'audio'
mono = make(mathCHOP, 'aud_mono', -350, 200)
connect(mono, 0, ai)
setpar(mono, 'chanop', 'avg')
# sin cable en in1, Essentia da el error "No audio input connected": silencio en su lugar (el Switch solo cocina
# la entrada elegida)
sil = make(audiooscillatorCHOP, 'aud_silence', -350, 50)
setpar(sil, 'amp', 0.0)
sw = make(switchCHOP, 'aud_src', -175, 125)
connect(sw, 0, sil)
connect(sw, 1, mono)
setexpr(sw, 'index', "1 if op('in1').numChans > 0 else 0")
mono = sw                                         # lo de abajo (Essentia, nivel; build2: graves) lee aud_src
es = make(getattr(td, 'EssentiarhythmCHOP'), 'ess', 0, 200)
connect(es, 0, mono)
setpar(es, 'Mode', 'realtime')                # los pars de Essentia van con mayúscula
setexpr(es, 'Bpmmin', P + 'Detectrange1')
setexpr(es, 'Bpmmax', P + 'Detectrange2')
setexpr(es, 'Onsetsensitivity', P + 'Sensitivity')
setexpr(es, 'Onsetmethod', P + 'Onsetmethod')
setexpr(es, 'Rhythmmethod', P + 'Rhythmmethod')
ne = make(nullCHOP, 'null_ess', 175, 200)
connect(ne, 0, es)
setpar(ne, 'cooktype', 'always')                  # el CHOP Execute no tira de su CHOP
eb = make(chopexecuteDAT, 'exec_beat', 350, 200)
setpar(eb, 'chop', 'null_ess')
setpar(eb, 'channel', 'beat onset')
setpar(eb, 'offtoon', True)
setpar(eb, 'ontooff', False)
setpar(eb, 'valuechange', False)
eb.text = STUBS % ("u = op('util').module\n\t(u.on_beat if channel.name == 'beat' else u.on_onset)(parent())", 'pass')

# hay audio: pico del frame con caída de 1 s por encima de -60 dB
lv = make(analyzeCHOP, 'aud_level', 0, 50)
connect(lv, 0, mono)
setpar(lv, 'function', 'maximum')               # pico del bloque del frame
lh = make(lagCHOP, 'aud_hold', 175, 50)           # caída lenta: entre dos golpes también hay audio
connect(lh, 0, lv)
setpar(lh, 'lag1', 0.0)
setpar(lh, 'lag2', 1.0)
lg = make(logicCHOP, 'aud_sig', 350, 50)
connect(lg, 0, lh)
setpar(lg, 'convert', 'bound')
setpar(lg, 'boundmin', 0.001)
setpar(lg, 'boundmax', 1000.0)
lr = make(renameCHOP, 'aud_name', 525, 50)
connect(lr, 0, lg)
setpar(lr, 'renamefrom', '*')
setpar(lr, 'renameto', 'signal')
nl = make(nullCHOP, 'null_level', 700, 50)
connect(nl, 0, lr)
setpar(nl, 'cooktype', 'always')
el = make(chopexecuteDAT, 'exec_level', 875, 50)
setpar(el, 'chop', 'null_level')
setpar(el, 'channel', 'signal')
setpar(el, 'offtoon', True)
setpar(el, 'ontooff', True)
setpar(el, 'valuechange', False)
el.text = STUBS % ("op('util').module.on_level(parent())", "op('util').module.on_level(parent())")

pe = make(parameterexecuteDAT, 'param_exec', 525, 200)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Active Lock Double Half Tap Reset Fold Range1 Range2 Round Panel Minconf')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	u = op('util').module
	if par.name == 'Lock' and not par.eval():
		m = u.mem(parent())
		if m['sm'] is not None:                       # al soltar Lock, el tempo vuelve al detectado
			u.set_bpm(parent(), u.rounded(parent(), m['sm']))
	if par.name == 'Active' and not par.eval():
		u.reset(parent())
		u.forget(u.mem(parent()))
	u.refresh_state(parent())
	if hasattr(u, 'on_par'):                          # build2
		u.on_par(parent(), par)
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	c = parent()
	if par.name == 'Double':
		u.scale(c, 2.0)
	elif par.name == 'Half':
		u.scale(c, 0.5)
	elif par.name == 'Tap':
		u.tap(c)
	elif par.name == 'Reset':
		u.reset(c)
	elif hasattr(u, 'on_pulse'):                      # build2
		u.on_pulse(c, par)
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

# estado → salidas
STATE = ('bpm', 'beat', 'bar', 'confidence', 'fit', 'raw', 'ess_conf', 'beats', 'mult', 'locked', 'hold', 'tap',
		 'signal', 'count')
st = make(constantCHOP, 'state', 0, -150)
for k, n in enumerate(STATE):
	setpar(st, 'const%dname' % k, n)
setpar(st, 'const8value', 1.0)
na = make(nullCHOP, 'null_all', 175, -150)
connect(na, 0, st)
setpar(na, 'cooktype', 'always')
outs = (('bpm', 'bpm'), ('beat', 'beat'), ('bar', 'bar'), ('confidence', 'confidence'))
for k, (n, lab) in enumerate(outs):
	s = make(selectCHOP, 'sel_' + n, 350, -150 - k * 120)
	connect(s, 0, na)
	setpar(s, 'channames', n)
	o = make(outCHOP, 'out%d' % (k + 1), 525, -150 - k * 120)
	connect(o, 0, s)
	o.par.label = lab
sa = make(selectCHOP, 'sel_all', 350, -150 - 4 * 120)
connect(sa, 0, na)
setpar(sa, 'channames', ' '.join(n for n in STATE if n not in ('count', 'tap')))   # '* ^a ^b' suma: duplica
oa = make(outCHOP, 'out5', 525, -150 - 4 * 120)
connect(oa, 0, sa)
oa.par.label = 'all'

# ---------------------------------------------------------------------------
# 3. Tile: BPM, 4 puntos de beat, confianza, estado
# ---------------------------------------------------------------------------
W, H = 320, 120
PANEL = '''// panel de beatsyncCTRL: 4 puntos de beat (avanza con cada golpe), LED de estado, barra de confianza
uniform vec4 uB;     // x = posición en el compás (0..3), y = confianza, z = código de estado, w = pulso de beat
uniform vec4 uC;     // x = beat del "1" conocido (build2: 1 = sí), y = pulso de compás
out vec4 fragColor;
void main() {
	vec2 uv = vUV.st;
	vec2 px = uv * uTDOutputInfo.res.zw;
	vec3 col = vec3(0.06);
	int code = int(uB.z + 0.5);
	bool live = code == 3 || code == 5 || code == 6;
	for (int k = 0; k < 4; k++) {
		vec2 c = vec2(uTDOutputInfo.res.z - 110.0 + float(k) * 26.0, uTDOutputInfo.res.w - 22.0);
		float d = length(px - c);
		if (d < 9.0) {
			bool cur = code >= 2 && k == int(uB.x + 0.5);
			vec3 lit = (k == 0 && uC.x > 0.5) ? vec3(1.0, 0.55, 0.15) : vec3(0.95);
			vec3 off = (k == 0 && uC.x > 0.5) ? vec3(0.4, 0.22, 0.06) : vec3(0.2);   // el "1", tenue si no toca
			col = cur ? mix(lit * 0.75, lit, uB.w) : off;
		}
	}
	// LED de estado: verde siguiendo / bloqueado, ámbar escuchando / hold / tap, rojo sin audio, gris apagado
	vec3 led = vec3(0.3);
	if (code == 1) led = vec3(0.85, 0.2, 0.2);
	if (code == 2 || code == 4 || code == 6) led = vec3(1.0, 0.7, 0.15);
	if (code == 3) led = vec3(0.3, 0.9, 0.45);
	if (code == 5) led = vec3(0.35, 0.65, 1.0);
	if (length(px - vec2(14.0, uTDOutputInfo.res.w - 22.0)) < 6.0) col = led;
	// barra de confianza abajo
	if (uv.y < 0.06) {
		col = vec3(0.16);
		if (uv.x < uB.y) col = uB.y >= 0.5 ? vec3(0.3, 0.8, 0.45) : vec3(1.0, 0.7, 0.15);
	}
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
pd = make(textDAT, 'panel_shader', 1050, 200)
pd.par.language = 'glsl'
pd.text = PANEL
pb = make(glslTOP, 'panel_bg', 1050, 0)
setpar(pb, 'pixeldat', 'panel_shader')
setpar(pb, 'outputresolution', 'custom')
setpar(pb, 'resolutionw', W)
setpar(pb, 'resolutionh', H)
pb.seq.vec.numBlocks = 2
setpar(pb, 'vec0name', 'uB')
setpar(pb, 'vec1name', 'uC')
for cn, e in zip('xyzw', ("op('dots')['pos']",
						  "op('null_all')['confidence']", "op('disp')['code']", "op('null_all')['beat']")):
	setexpr(pb, 'vec0value' + cn, e)
setpar(pb, 'vec1valuex', 0.0)                    # build2: 1 = el "1" del compás es conocido
setexpr(pb, 'vec1valuey', "op('null_all')['bar']")
for d in list(pb.docked):
	if d is not pd:
		d.destroy()

# posición del punto: golpes contados módulo 4 (build2 la cambia por la posición en el compás)
sc = make(selectCHOP, 'dots_sel', 700, -300)
connect(sc, 0, na)
setpar(sc, 'channames', 'count')
dx = make(limitCHOP, 'dots_wrap', 875, -300)
connect(dx, 0, sc)
setpar(dx, 'type', 'loop')
setpar(dx, 'min', 0.0)
setpar(dx, 'max', 4.0)
dn = make(renameCHOP, 'dots', 875, -450)
connect(dn, 0, dx)
setpar(dn, 'renamefrom', '*')
setpar(dn, 'renameto', 'pos')

dp = make(constantCHOP, 'disp', 1050, -600)
setpar(dp, 'const0name', 'bpm')
setpar(dp, 'const1name', 'code')
setpar(dp, 'const2name', 'mult')
setpar(dp, 'const3name', 'extra')                # build2

def textop(name, x, size, align, expr):
	t = make(textTOP, name, x, -300)
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'resolutionw', W)
	setpar(t, 'resolutionh', H)
	setpar(t, 'bgalpha', 0.0)
	setpar(t, 'alignx', align[0])
	setpar(t, 'aligny', align[1])
	setpar(t, 'borderspace1', 8)
	setpar(t, 'borderspace2', 8)
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'fontsizex', size)
	setpar(t, 'fontautosize', 'fitiffat')
	setexpr(t, 'text', expr)
	return t

tbpm = textop('panel_bpm', 1225, 44, ('left', 'center'), U + 'label(parent())')
ti = textop('panel_info', 1400, 12, ('left', 'bottom'), U + 'info(parent())')
setpar(ti, 'borderspace2', 14)
pc = make(compositeTOP, 'panel_comp', 1225, 0)
connect(pc, 0, tbpm)
connect(pc, 1, ti)
connect(pc, 2, pb)                                # último input = fondo
setpar(pc, 'operand', 'over')
npn = make(nullTOP, 'null_panel', 1400, 0)
connect(npn, 0, pc)
comp.par.opviewer.expr = "'./null_panel' if me.par.Panel.eval() else './out5'"
comp.par.opviewer.mode = ParMode.EXPRESSION
comp.viewer = True

# limpieza de restos de pruebas anteriores
for n in ('dots_src', 'dots_name', 'aud_gate'):
	o = comp.op(n)
	if o is not None:
		o.destroy()

# pars de lectura
RO = {'State': U.replace('op(', 'me.op(') + 'state_text(me)',
	  'Bpmout': "me.op('null_all')['bpm']", 'Bpmfit': "me.op('null_all')['fit']",
	  'Bpmess': "me.op('null_all')['raw']", 'Confout': "me.op('null_all')['confidence']",
	  'Multout': U.replace('op(', 'me.op(') + "mult_text(me.op('disp')['mult'].eval())"}
for n, e in RO.items():
	p = getattr(comp.par, n)
	p.expr = e
	p.mode = ParMode.EXPRESSION

ut.module.refresh_state(comp)
print('build1: hecho')

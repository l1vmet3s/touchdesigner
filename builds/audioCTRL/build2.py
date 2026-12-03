# audioCTRL — build2: audio filtrado por banda (2.1.0)
# Ejecutar DENTRO del COMP después de build1 (Text DAT build2 → Run Script). Idempotente; conserva el panel.
#
#   src ─→ bband{k} (Script, numpy: filtro + Gain + gate en rampa) → out{6+k}
#          Butterworth paso alto en Band k Low y paso bajo en Band k High (siguen al display), de
#          orden 2 / 4 / 8 según Slope, aplicado por FFT con su respuesta causal exacta (overlap-save).
#          El Audio Filter CHOP no vale: en el corte da −9,7 dB (no −3) y +2 dB en la banda de paso.
#   bandsRaw → gate_det (Script, por frame: abierto / cerrado con histéresis) → bband1..3
#                      └→ gate_state (Table DAT, solo se reescribe al cambiar) → readout_g1..3
#   readout_g1..3 (Text TOP: "B1"/"B2"/"B3" en el color de la banda con el gate abierto)
#          + readout → readout_all (Composite) → display
#
# El gate decide una vez por frame con el valor de la banda (energía × Gain de Output, antes del
# suavizado, la misma escala que el Kick) y el volumen va en rampa lineal dentro del bloque de
# audio de cada frame: sin clics.

comp = me.parent()
VERSION = '2.1.0'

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

def num(pg, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = pg.appendFloat(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (página Band Audio)
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Band Audio':
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Header'):
				saved[p.name] = p.val
		pg.destroy()

pg = comp.appendCustomPage('Band Audio')
p = pg.appendMenu('Slope', label='Filter Slope (dB/oct)')[0]
p.menuNames, p.menuLabels = ['12', '24', '48'], ['12 dB/oct', '24 dB/oct', '48 dB/oct']
p.default = p.val = '24'
for k in range(1, 4):
	p = num(pg, 'Audiogain%d' % k, 'Band %d Audio Gain (dB)' % k, 0.0, -24, 24, (True, True), cmin=-60, cmax=40)
	p.startSection = True
	num(pg, 'Gatethresh%d' % k, 'Band %d Gate Threshold (0 = open)' % k, 0.0, 0, 1, (True, False))
	num(pg, 'Gateattack%d' % k, 'Band %d Gate Attack (ms)' % k, 2.0, 0, 50, (True, False))
	num(pg, 'Gaterelease%d' % k, 'Band %d Gate Release (ms)' % k, 80.0, 0, 500, (True, False))

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)

# About (lo crea build1 con 2.0.0)
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
try:
	comp.sortCustomPages(*[n for n in ('Source', 'Bands', 'Smoothing', 'Output', 'Band Audio', 'Kick', 'Level', 'Viewer', 'About')
						   if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
GATE_DET = '''# gate_det: por frame, gate abierto (1) o cerrado (0) por banda, con el valor de bandsRaw
# (energía × Gain de Output, antes del suavizado). Abre al llegar al umbral y cierra al bajar del
# 90 % (histéresis: no tiembla en el borde). Umbral 0 = siempre abierto.
# gate_state (Table DAT) solo se reescribe al cambiar: lo leen las etiquetas del panel.
HYST = 0.9
_open = {}

def onCook(scriptOp):
	scriptOp.clear()
	comp = parent()
	raw = op('bandsRaw')
	st = op('gate_state')
	for k in (1, 2, 3):
		thr = float(getattr(comp.par, 'Gatethresh%d' % k).eval())
		v = float(raw['band%d' % k]) if raw is not None and raw['band%d' % k] is not None else 0.0
		key = (comp.path, k)
		was = _open.get(key, False)
		if thr <= 0.0:
			on = True
		elif was:
			on = v >= thr * HYST
		else:
			on = v >= thr
		_open[key] = on
		scriptOp.appendChan('gate%d' % k)[0] = 1.0 if on else 0.0
		tag = '1' if (on and thr > 0.0) else '0'
		if st is not None and st.numRows >= k and st[k - 1, 0].val != tag:
			st[k - 1, 0] = tag
	return
'''
BAND_AUDIO = '''# bband1..3: audio de la banda = Butterworth (paso alto en Low, paso bajo en High) × Gain (dB) × gate.
#
# Filtro: sin scipy, por FFT. Se guarda la historia de N muestras por canal; en cada bloque,
# y = irfft(rfft(historia) × H) y se quedan las últimas n (overlap-save). H es la respuesta en
# frecuencia exacta de la cascada de biquads Butterworth (RBJ, con prewarp: −3 dB justo en el corte),
# causal: misma fase que el filtro IIR y sin latencia añadida. N = potencia de 2 que cubre el bloque
# más lo que tarda en apagarse la respuesta (~100 dB): una banda grave y estrecha necesita más.
#
# Gate: el objetivo (0 / 1) llega de gate_det una vez por frame; la ganancia se mueve hacia él a
# ritmo lineal (1 / Attack al abrir, 1 / Release al cerrar) y dentro del bloque va en rampa lineal
# desde el valor del bloque anterior: sin saltos en la onda.
import math
import numpy as np

QS = {'12': (0.70711,), '24': (0.54120, 1.30656), '48': (0.50980, 0.60134, 0.89998, 2.56292)}
_g = {}
_hist = {}
_H = {}

def _biquad(kind, fc, q, sr, zinv):
	w0 = 2.0 * math.pi * fc / sr
	cs, al = math.cos(w0), math.sin(w0) / (2.0 * q)
	if kind == 'hp':
		b = ((1.0 + cs) / 2.0, -(1.0 + cs), (1.0 + cs) / 2.0)
	else:
		b = ((1.0 - cs) / 2.0, 1.0 - cs, (1.0 - cs) / 2.0)
	a = (1.0 + al, -2.0 * cs, 1.0 - al)
	z1, z2 = zinv, zinv * zinv
	return (b[0] + b[1] * z1 + b[2] * z2) / (a[0] + a[1] * z1 + a[2] * z2)

def _length(lo, hi, slope, sr):
	# muestras hasta ~−100 dB: 11,5 constantes de tiempo del polo más lento (τ = Q / (π f))
	qmax = max(QS[slope])
	f = lo if lo > 10.0 else max(hi, 10.0)
	return int(11.5 * qmax / (math.pi * f) * sr)

def response(N, sr, lo, hi, slope):
	key = (N, sr, lo, hi, slope)
	H = _H.get(key)
	if H is None:
		zinv = np.exp(-2j * np.pi * np.arange(N // 2 + 1) / N)
		H = np.ones(N // 2 + 1, dtype=np.complex128)
		for q in QS[slope]:
			if lo > 10.0:
				H *= _biquad('hp', lo, q, sr, zinv)
			if hi < sr * 0.45:
				H *= _biquad('lp', hi, q, sr, zinv)
		H = H.astype(np.complex64)
		if len(_H) > 24:
			_H.clear()
		_H[key] = H
	return H

def onCook(scriptOp):
	scriptOp.clear()
	src = scriptOp.inputs[0] if scriptOp.inputs else None
	if src is None or src.numChans == 0 or src.numSamples == 0:
		return
	scriptOp.copy(src)
	comp = parent()
	k = int(scriptOp.name[-1])
	key = scriptOp.path
	sr = float(src.rate)
	n = src.numSamples
	a = src.numpyArray()
	lo = float(getattr(comp.par, 'B%dlo' % k).eval())
	hi = float(getattr(comp.par, 'B%dhi' % k).eval())
	lo, hi = min(lo, hi), max(lo, hi)
	slope = comp.par.Slope.eval()
	N = 1 << int(math.ceil(math.log2(n + _length(lo, hi, slope, sr) + 1)))
	N = max(1024, min(N, 1 << 17))
	h = _hist.get(key)
	if h is None or h.shape[0] != a.shape[0]:
		h = np.zeros((a.shape[0], N), dtype=np.float32)
	elif h.shape[1] != N:                      # cambió el tamaño: conservar lo más reciente
		nh = np.zeros((a.shape[0], N), dtype=np.float32)
		m = min(N, h.shape[1])
		nh[:, N - m:] = h[:, h.shape[1] - m:]
		h = nh
	h = np.concatenate((h[:, n:], a), axis=1) if n < N else a[:, -N:].copy()
	_hist[key] = h
	y = np.fft.irfft(np.fft.rfft(h, axis=1) * response(N, sr, lo, hi, slope), n=N, axis=1)[:, -n:]

	det = op('gate_det')
	target = float(det['gate%d' % k]) if det is not None and det['gate%d' % k] is not None else 1.0
	dt = n / sr
	g0 = _g.get(key, target)
	if target > g0:
		t = float(getattr(comp.par, 'Gateattack%d' % k).eval()) / 1000.0
	else:
		t = float(getattr(comp.par, 'Gaterelease%d' % k).eval()) / 1000.0
	step = 1.0 if t <= 0.0 else dt / t
	g1 = min(target, g0 + step) if target > g0 else max(target, g0 - step)
	_g[key] = g1
	amp = 10.0 ** (float(getattr(comp.par, 'Audiogain%d' % k).eval()) / 20.0)
	if g0 == g1:
		env = np.float32(g1 * amp)
	else:
		env = (np.linspace(g0, g1, n + 1, dtype=np.float32)[1:] * amp).astype(np.float32)
	for i, ch in enumerate(scriptOp.chans()):
		ch.copyNumpyArray((y[i] * env).astype(np.float32))
	return
'''

gd_cb = make(textDAT, 'gate_det_callbacks', 1225, -1450)
setpar(gd_cb, 'language', 'python')
gd_cb.text = GATE_DET
ba_cb = make(textDAT, 'band_audio_callbacks', 1400, -1450)
setpar(ba_cb, 'language', 'python')
ba_cb.text = BAND_AUDIO

gs = make(tableDAT, 'gate_state', 1050, -1450)
if gs.numRows != 3 or gs.numCols != 1:
	gs.clear()
	for _ in range(3):
		gs.appendRow(['0'])

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
src = comp.op('src')
br = comp.op('bandsRaw')

gd = make(scriptCHOP, 'gate_det', 875, -1450)
connect(gd, 0, br)
setpar(gd, 'callbacks', 'gate_det_callbacks')
for d in list(gd.docked):                      # el Script CHOP crea y acopla su propio callbacks DAT: fuera
	d.destroy()

for o in list(comp.children):                  # restos de una versión con Audio Filter CHOPs
	if o.name[:3] in ('bhp', 'blp') or o.name.startswith('bgate'):
		o.destroy()
X0, Y0 = 525, -1600
for k in range(1, 4):
	y = Y0 - (k - 1) * 150
	bb = make(scriptCHOP, 'bband%d' % k, X0, y)
	connect(bb, 0, src)
	setpar(bb, 'callbacks', 'band_audio_callbacks')
	for d in list(bb.docked):
		d.destroy()
	o = make(outCHOP, 'out%d' % (6 + k), X0 + 175, y)
	connect(o, 0, bb)
	setpar(o, 'label', 'Band %d Audio' % k)

# ---------------------------------------------------------------------------
# 4. Panel: B1 / B2 / B3 en el color de la banda con el gate abierto
# ---------------------------------------------------------------------------
ro = comp.op('readout')
COPY = ('outputresolution', 'resolutionw', 'resolutionh', 'font', 'typeface', 'fontsizex', 'fontsizey',
		'fontautosize', 'alignx', 'aligny', 'borderspace1', 'borderspace2', 'linespacing', 'keepfontratio')
comp_in = []
for k in range(1, 4):
	t = make(textTOP, 'readout_g%d' % k, 700, -1000 - k * 125)
	for n in COPY:
		sp = getattr(ro.par, n, None)
		dp = getattr(t.par, n, None)
		if sp is not None and dp is not None:
			try:
				dp.val = sp.eval()
			except Exception as e:
				print('build2: AVISO, copiar %s:' % n, e)
	# "B1" en la línea de su banda, encima del texto blanco del readout; solo cambia con gate_state
	setexpr(t, 'text', "chr(10) * %d + ('B%d' if op('gate_state')[%d, 0] == '1' else '')" % (k - 1, k, k - 1))
	setexpr(t, 'fontcolorr', P + 'Band%dcolr' % k)
	setexpr(t, 'fontcolorg', P + 'Band%dcolg' % k)
	setexpr(t, 'fontcolorb', P + 'Band%dcolb' % k)
	comp_in.append(t)
ra = make(compositeTOP, 'readout_all', 875, -1125)
setpar(ra, 'operand', 'over')
for i, t in enumerate(comp_in + [ro]):         # input 0 encima
	connect(ra, i, t)
# readout cocina cada frame cuando el panel se ve: que haga cocinar gate_det (si nadie usa las
# salidas de audio, las etiquetas siguen al día)
expr = ro.par.text.expr
if 'gate_det' not in expr:
	ro.par.text.expr = expr + " + ('' if op('gate_det').numChans else '')"
connect(comp.op('display'), 0, ra)
print('build2: hecho')

# audioCTRL — build1: 3 bandas de audio con entrada de audio y fuente elegible (revisión de audioReact)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 (In CHOP) ─┐
#   audioIn (Audio Device In, activo solo si hace falta) ─┴→ src (Switch: Source) ─┬→ out4 (Audio Thru)
#                                                                                   └→ toMono (avg × In Gain)
#   toMono → spectrum (FFT 4096 lineal) → bandsRaw (Script, numpy) → selB/lagB ×3 → mergeBands
#          → shape (Min/Max/Int) → bandsOut → sel1..3 → out1..3 (band1, band2, band3)
#   toMono → level_rms → level_gain → level_lag → level_clamp → level_name → out6 (level)
#   bandsRaw → kick_sel → kick_trig (Trigger CHOP) → kick_name → out5 (kick)
#   spectrum → specTex → viz (GLSL) ; readout → display (Over) → panel (tile del COMP)
#   util (Source / Device) · panelExec (arrastrar en el panel = fijar la banda activa)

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(pg, name, label, vals):
	for sub, v in zip(pg.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

# ---------------------------------------------------------------------------
# 1. Parámetros (defaults = los valores con los que el autor usaba audioReact)
# ---------------------------------------------------------------------------
# Páginas de audioReact (en castellano) y de este build: se sustituyen todas
OLD = ('Audio', 'Bandas', 'Suavizado', 'Salida', 'Visor')
PAGES = ('Source', 'Bands', 'Smoothing', 'Output', 'Kick', 'Level', 'Viewer', 'About')
saved = snapshot(OLD + PAGES)
for pg in list(comp.customPages):
	if pg.name in OLD + PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Source')
menu(pg, 'Source', 'Source', ['auto', 'input', 'device'],
	 ['Auto (Input if wired, else Device)', 'Input (in1)', 'Device'], 'auto')
p = pg.appendStrMenu('Device', label='Device')[0]
p.default = p.val = 'default'                         # menuSource al final, cuando ya existe audioIn
num(pg, 'f', 'Ingain', 'In Gain', 0.3, 0, 20, (True, False))
menu(pg, 'Activeband', 'Active Band (drag on panel)', ['1', '2', '3'], ['Band 1', 'Band 2', 'Band 3'], '1')

pg = comp.appendCustomPage('Bands')
for k, (lo, hi) in enumerate(((40.0, 58.3636), (299.49, 627.356), (5038.58, 6707.21)), 1):
	num(pg, 'f', 'B%dlo' % k, 'Band %d Low (Hz)' % k, lo, 20, 20000, (True, True))
	num(pg, 'f', 'B%dhi' % k, 'Band %d High (Hz)' % k, hi, 20, 20000, (True, True))

pg = comp.appendCustomPage('Smoothing')
for k, rel in enumerate((0.08, 0.59, 0.64), 1):
	p = num(pg, 'f', 'Attack%d' % k, 'Band %d Attack (s)' % k, 0.0, 0, 1, (True, False))
	if k > 1:
		p.startSection = True
	num(pg, 'f', 'Release%d' % k, 'Band %d Release (s)' % k, rel, 0, 2, (True, False))

pg = comp.appendCustomPage('Output')
for k, g in enumerate((6.0, 10.0, 29.0), 1):           # B2 10 (2.2; antes 41: la banda media salía siempre alta)
	p = num(pg, 'f', 'B%dgain' % k, 'Band %d Gain' % k, g, 0, 200)
	if k > 1:
		p.startSection = True
	num(pg, 'f', 'B%dmin' % k, 'Band %d Min' % k, 0.0, 0, 1)
	num(pg, 'f', 'B%dmax' % k, 'Band %d Max' % k, 1.0, 0, 1)
	toggle(pg, 'B%dint' % k, 'Band %d Integer' % k)

pg = comp.appendCustomPage('Kick')
menu(pg, 'Kickband', 'Kick Band', ['1', '2', '3'], ['Band 1', 'Band 2', 'Band 3'], '1')
num(pg, 'f', 'Kickthreshold', 'Kick Threshold (band, before smoothing)', 0.5, 0, 2, (True, False))
num(pg, 'f', 'Kicklength', 'Kick Length (s, decay to 0)', 0.15, 0, 1, (True, False))

pg = comp.appendCustomPage('Level')
num(pg, 'f', 'Levelgain', 'Level Gain', 10.0, 0, 100, (True, False))
num(pg, 'f', 'Levellag', 'Level Lag (s)', 0.1, 0, 1, (True, False))

pg = comp.appendCustomPage('Viewer')
num(pg, 'f', 'Fmin', 'Fmin (Hz)', 40.0, 20, 20000, (True, True))
num(pg, 'f', 'Fmax', 'Fmax (Hz)', 10000.0, 20, 20000, (True, True))
num(pg, 'f', 'Amp', 'Viewer Gain', 3.7, 0, 20, (True, False))
num(pg, 'f', 'Floor', 'Noise Floor', 0.0003, 0, 0.01, (True, False))
num(pg, 'f', 'Gamma', 'Gamma', 0.576, 0.2, 1.5, (True, False), cmin=0.05)
p = num(pg, 'i', 'Bars', 'Bars', 128, 8, 128, (True, True)); p.startSection = True
num(pg, 'f', 'Gap', 'Gap', 0.0, 0, 0.6, (True, True))
num(pg, 'f', 'Edgew', 'Bar Cap Width', 0.0045, 0, 0.05, (True, True))
num(pg, 'f', 'Bandlinew', 'Band Line Width', 0.0, 0, 0.02, (True, True))
num(pg, 'f', 'Needlew', 'Level Needle Width', 0.0072, 0, 0.03, (True, True))
p = num(pg, 'f', 'Lomid', 'Low/Mid Color Split (Hz)', 250.0, 20, 20000, (True, True)); p.startSection = True
num(pg, 'f', 'Midhi', 'Mid/High Color Split (Hz)', 4000.0, 20, 20000, (True, True))
rgb(pg, 'Band1col', 'Low Color', (1.0, 0.574, 0.0))
rgb(pg, 'Band2col', 'Mid Color', (0.0, 1.0, 0.85))
rgb(pg, 'Band3col', 'High Color', (1.0, 0.554, 0.940533))

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', '2.0.0'),
						 ('Module', 'Module', 'audioCTRL · Módulo 10 · CTRL (antes audioReact)'),
						 ('Docs', 'Docs', 'docs/modulos/audioCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: fuente de audio (lo usan src.index y audioIn.active).
def use_input(comp, in_chans):
	# Auto = la entrada si trae canales; si no, el dispositivo. in_chans crea la dependencia
	# (op('in1').numChans cambia al conectar o desconectar el cable).
	mode = comp.par.Source.eval()
	if mode == 'input':
		return True
	if mode == 'device':
		return False
	return in_chans > 0

def src_index(comp, in_chans):
	return 0 if use_input(comp, in_chans) else 1

# Device: el par del COMP guarda el NOMBRE legible del dispositivo (lo que se ve en el menú);
# audioIn recibe el identificador interno de Windows de esta máquina. Así el campo se lee bien
# y el valor sigue valiendo en otro ordenador (el id cambia; el nombre, no).
class _Menu:
	def __init__(self, names, labels):
		self.menuNames = names
		self.menuLabels = labels

def device_menu(comp):
	labels = list(comp.op('audioIn').par.device.menuLabels)
	return _Menu(labels, labels)

def device_id(comp, value):
	p = comp.op('audioIn').par.device
	names, labels = list(p.menuNames), list(p.menuLabels)
	if value in labels:
		return names[labels.index(value)]
	if value in names:          # valor guardado por 2.1.0 (id interno)
		return value
	return 'default'            # dispositivo que no está en esta máquina
'''
u = make(textDAT, 'util', 0, 350)
setpar(u, 'language', 'python')
u.text = UTIL

BANDS = '''# bandsRaw: energía por banda = pico de los bins FFT en [low, high] × gain.
# numpy directo del CHOP y rangos de bins cacheados (se recalculan solo si cambian los límites,
# el nº de bins o la frecuencia de muestreo de la fuente).
import numpy as np

_cache = {}

def onCook(scriptOp):
	scriptOp.clear()
	names = ('band1', 'band2', 'band3')
	spec = scriptOp.inputs[0] if scriptOp.inputs else None
	if spec is None or spec.numChans == 0 or spec.numSamples == 0:
		for n in names:
			scriptOp.appendChan(n)[0] = 0.0
		return
	mag = spec.numpyArray()[0]
	N = mag.shape[0]
	sr = float(op('toMono').rate)
	p = parent().par
	bands = [(p.B1lo.eval(), p.B1hi.eval(), p.B1gain.eval()),
			 (p.B2lo.eval(), p.B2hi.eval(), p.B2gain.eval()),
			 (p.B3lo.eval(), p.B3hi.eval(), p.B3gain.eval())]
	key = (N, sr) + tuple((b[0], b[1]) for b in bands)
	if _cache.get('key') != key:
		freqs = np.linspace(0.0, sr / 2.0, N)
		rngs = []
		for lo, hi, g in bands:
			lo, hi = min(lo, hi), max(lo, hi)
			sel = np.nonzero((freqs >= lo) & (freqs <= hi))[0]
			rngs.append((int(sel[0]), int(sel[-1]) + 1) if len(sel) else None)
		_cache['key'] = key
		_cache['rngs'] = rngs
	for n, r, b in zip(names, _cache['rngs'], bands):
		v = float(mag[r[0]:r[1]].max()) if r else 0.0
		scriptOp.appendChan(n)[0] = v * b[2]
	return
'''
SHAPE = '''# shape: clamp 0..1 (el Gain define la sensibilidad), remapeo a [Min, Max] e INT opcional, por banda.
# Todas las muestras: los Lag son time-sliced y con frames perdidos llegan varias (2.0.0 solo
# tocaba la primera y la salida, que lee la última, salía sin clamp).
import numpy as np

def onCook(scriptOp):
	src = scriptOp.inputs[0] if scriptOp.inputs else None
	scriptOp.clear()
	if src is None or src.numChans == 0:
		return
	scriptOp.copy(src)
	p = parent().par
	cfg = {'band1': (p.B1min.eval(), p.B1max.eval(), p.B1int.eval()),
		   'band2': (p.B2min.eval(), p.B2max.eval(), p.B2int.eval()),
		   'band3': (p.B3min.eval(), p.B3max.eval(), p.B3int.eval())}
	for ch in scriptOp.chans():
		lo, hi, asint = cfg.get(ch.name, (0.0, 1.0, False))
		v = lo + (hi - lo) * np.clip(ch.numpyArray(), 0.0, 1.0)
		ch.copyNumpyArray((np.round(v) if asint else v).astype(np.float32))
	return
'''
PANEL = '''# panelExec: arrastrar en el panel fija Low/High de la banda activa (eje X logarítmico Fmin..Fmax).
def _uToHz(u):
	u = min(1.0, max(0.0, u))
	fmin = parent().par.Fmin.eval()
	fmax = parent().par.Fmax.eval()
	return fmin * (fmax / fmin) ** u

def _apply(a, b):
	lo, hi = (a, b) if a <= b else (b, a)
	band = int(parent().par.Activeband.eval())
	setattr(parent().par, 'B%dlo' % band, lo)
	setattr(parent().par, 'B%dhi' % band, hi)

def onOffToOn(panelValue):
	hz = _uToHz(float(op('panel').panel.u))
	me.store('dragStart', hz)
	_apply(hz, hz)
	return

def whileOn(panelValue):
	u = float(op('panel').panel.u)
	start = me.fetch('dragStart', _uToHz(u))
	_apply(start, _uToHz(u))
	return

def onOnToOff(panelValue):
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	return
'''
VIZ = '''out vec4 fragColor;

uniform vec2 uB1;
uniform vec2 uB2;
uniform vec2 uB3;
uniform float uNyq;
uniform float uAmp;
uniform float uGamma;
uniform float uFloor;
uniform float uFmin;
uniform float uFmax;
uniform float uEdgeW;
uniform float uBars;
uniform float uGap;
uniform float uBandW;
uniform float uNeedleW;
uniform float uLomid;    // corte graves/medios (Hz)
uniform float uMidhi;    // corte medios/agudos (Hz)
uniform vec3  uCol1;     // color graves
uniform vec3  uCol2;     // color medios
uniform vec3  uCol3;     // color agudos
uniform vec3  uLvl;

float xToFreq(float x){ return uFmin * pow(uFmax/uFmin, x); }
float freqToX(float f){ return log(f/uFmin) / log(uFmax/uFmin); }

float barEnergy(float xL, float xR){
	float fL = xToFreq(xL);
	float fR = xToFreq(xR);
	const int STEPS = 24;
	float mag = 0.0;
	for(int i=0; i<STEPS; i++){
		float t   = float(i) / float(STEPS-1);
		float f   = mix(fL, fR, t);
		float bin = clamp(f / uNyq, 0.0, 1.0);
		mag = max(mag, texture(sTD2DInputs[0], vec2(bin, 0.5)).r);
	}
	float m = max(0.0, mag - uFloor);
	return clamp(pow(m * uAmp, uGamma), 0.0, 1.0);
}

void main(){
	vec2 uv = vUV.st;

	float barF   = uv.x * uBars;
	float barIdx = floor(barF);
	float barFr  = barF - barIdx;
	float xL = barIdx / uBars;
	float xR = (barIdx + 1.0) / uBars;
	float h = barEnergy(xL, xR);

	float f = xToFreq(uv.x);

	// color fijo por rango, con mezcla suave en los cortes
	float xLM = freqToX(uLomid);
	float xMH = freqToX(uMidhi);
	float bl  = 0.04;
	vec3 rangeCol = uCol1;
	rangeCol = mix(rangeCol, uCol2, smoothstep(xLM-bl, xLM+bl, uv.x));
	rangeCol = mix(rangeCol, uCol3, smoothstep(xMH-bl, xMH+bl, uv.x));

	// selección del usuario (bandas B1/B2/B3)
	float sel = 0.0;
	if(f >= uB1.x && f <= uB1.y) sel = 1.0;
	if(f >= uB2.x && f <= uB2.y) sel = 1.0;
	if(f >= uB3.x && f <= uB3.y) sel = 1.0;
	float inten = mix(0.45, 1.0, sel);

	vec3 col = vec3(0.06 + 0.06*sel);

	vec3 lvl = clamp(uLvl, 0.0, 1.0);
	bool inBar = (barFr > uGap*0.5) && (barFr < 1.0 - uGap*0.5);
	if(inBar){
		if(uv.y < h) col = mix(col, rangeCol*inten, 0.85);
		if(h > 0.002 && abs(uv.y - h) < uEdgeW) col = clamp(rangeCol*inten*1.5, 0.0, 1.0);
	}

	// agujas de nivel (blanco)
	if(f >= uB1.x && f <= uB1.y && abs(uv.y - lvl.x) < uNeedleW) col = vec3(0.95);
	if(f >= uB2.x && f <= uB2.y && abs(uv.y - lvl.y) < uNeedleW) col = vec3(0.95);
	if(f >= uB3.x && f <= uB3.y && abs(uv.y - lvl.z) < uNeedleW) col = vec3(0.95);

	// líneas de corte de la selección (blanco)
	if(abs(uv.x - freqToX(uB1.x)) < uBandW || abs(uv.x - freqToX(uB1.y)) < uBandW) col = vec3(1.0);
	if(abs(uv.x - freqToX(uB2.x)) < uBandW || abs(uv.x - freqToX(uB2.y)) < uBandW) col = vec3(1.0);
	if(abs(uv.x - freqToX(uB3.x)) < uBandW || abs(uv.x - freqToX(uB3.y)) < uBandW) col = vec3(1.0);

	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
# Restos de audioReact (si el build se ejecuta sobre el COMP antiguo)
for name in ('out1', 'out2', 'out3', 'script1_callbacks', 'script1_callbacks1', 'glsl1_pixel',
			 'glsl1_compute', 'glsl1_info'):
	o = comp.op(name)
	if o is not None and name.startswith(('script1', 'glsl1')):
		o.destroy()

P = 'parent().par.'
i1 = make(inCHOP, 'in1', 0, 0)
ad = make(audiodeviceinCHOP, 'audioIn', 0, -150)
setexpr(ad, 'device', "mod('util').device_id(parent(), parent().par.Device.eval())")
setexpr(ad, 'active', "not mod('util').use_input(parent(), op('in1').numChans)")   # libera el dispositivo
src = make(switchCHOP, 'src', 175, -75)
connect(src, 0, i1)
connect(src, 1, ad)
setexpr(src, 'index', "mod('util').src_index(parent(), op('in1').numChans)")
o4 = make(outCHOP, 'out4', 350, -250)          # Audio Thru: la fuente elegida, tal cual
connect(o4, 0, src)

tm = make(mathCHOP, 'toMono', 350, -75)
connect(tm, 0, src)
setpar(tm, 'chanop', 'avg')
setexpr(tm, 'gain', P + 'Ingain')
sp = make(audiospectrumCHOP, 'spectrum', 525, -75)
connect(sp, 0, tm)
setpar(sp, 'fftsize', '4096')
setpar(sp, 'frequencylog', 0.0)                # bins lineales (#63)
setpar(sp, 'highfreqboost', 0.0)

bc = make(textDAT, 'bands_callbacks', 700, 100)
setpar(bc, 'language', 'python')
bc.text = BANDS
br = make(scriptCHOP, 'bandsRaw', 700, -75)
connect(br, 0, sp)
setpar(br, 'callbacks', 'bands_callbacks')
for d in list(br.docked):                      # el Script CHOP crea y acopla su propio callbacks DAT: fuera
	d.destroy()

mg = make(mergeCHOP, 'mergeBands', 1225, -75)
for k in range(1, 4):
	y = -75 + (2 - k) * 125
	s = make(selectCHOP, 'selB%d' % k, 875, y)
	connect(s, 0, br)
	setpar(s, 'channames', 'band%d' % k)
	lg = make(lagCHOP, 'lagB%d' % k, 1050, y)
	connect(lg, 0, s)
	setexpr(lg, 'lag1', P + 'Attack%d' % k)
	setexpr(lg, 'lag2', P + 'Release%d' % k)
	connect(mg, k - 1, lg)
old = comp.op('shape')
if old is not None and old.par.callbacks.eval() is not None and old.par.callbacks.eval().name != 'shape_callbacks':
	old.par.callbacks = ''
sc = make(textDAT, 'shape_callbacks', 1400, 100)
setpar(sc, 'language', 'python')
sc.text = SHAPE
sh = make(scriptCHOP, 'shape', 1400, -75)
connect(sh, 0, mg)
setpar(sh, 'callbacks', 'shape_callbacks')
for d in list(sh.docked):
	d.destroy()
bo = make(nullCHOP, 'bandsOut', 1575, -75)
connect(bo, 0, sh)
for k in range(1, 4):                          # salidas compatibles con audioReact
	y = 50 - (k - 1) * 125
	s = make(selectCHOP, 'sel%d' % k, 1750, y)
	connect(s, 0, bo)
	setpar(s, 'channames', 'band%d' % k)
	o = make(outCHOP, 'out%d' % k, 1925, y)
	connect(o, 0, s)

# level: RMS del audio mono → ganancia → lag → 0..1
lr = make(analyzeCHOP, 'level_rms', 525, -450)
connect(lr, 0, tm)
setpar(lr, 'function', 'rmspower')
lgn = make(mathCHOP, 'level_gain', 700, -450)
connect(lgn, 0, lr)
setexpr(lgn, 'gain', P + 'Levelgain')
ll = make(lagCHOP, 'level_lag', 875, -450)
connect(ll, 0, lgn)
setexpr(ll, 'lag1', P + 'Levellag')
setexpr(ll, 'lag2', P + 'Levellag')
lc = make(limitCHOP, 'level_clamp', 1050, -450)
connect(lc, 0, ll)
setpar(lc, 'type', 'clamp')
setpar(lc, 'min', 0)
setpar(lc, 'max', 1)
ln = make(renameCHOP, 'level_name', 1225, -450)
connect(ln, 0, lc)
setpar(ln, 'renamefrom', '*')
setpar(ln, 'renameto', 'level')

# kick: banda elegida sin suavizar → Trigger CHOP (umbral; decay = Kick Length)
ks = make(selectCHOP, 'kick_sel', 875, -600)
connect(ks, 0, br)
setexpr(ks, 'channames', "'band' + parent().par.Kickband.eval()")
kt = make(triggerCHOP, 'kick_trig', 1050, -600)
connect(kt, 0, ks)
setexpr(kt, 'threshup', P + 'Kickthreshold')
setpar(kt, 'threshold', True)
setpar(kt, 'triggeron', 'increase')
setpar(kt, 'attack', 0)
setpar(kt, 'peak', 1)
setpar(kt, 'peaklen', 0)
setexpr(kt, 'decay', P + 'Kicklength')   # 1 en el golpe y cae a 0 en Kick Length
setpar(kt, 'sustain', 0)
setpar(kt, 'minsustain', 0)
setpar(kt, 'release', 0)
kn = make(renameCHOP, 'kick_name', 1225, -600)
connect(kn, 0, kt)
setpar(kn, 'renamefrom', '*')
setpar(kn, 'renameto', 'kick')
# Una salida por señal: out5 = kick, out6 = level (antes iban juntos en out5 por un Merge)
if comp.op('extras') is not None:
	comp.op('extras').destroy()
o5 = make(outCHOP, 'out5', 1400, -600)
connect(o5, 0, kn)
o6 = make(outCHOP, 'out6', 1400, -450)
connect(o6, 0, ln)
# Etiquetas de los conectores (se ven al pasar el ratón por la salida del COMP)
for name, label in (('out1', 'Band 1'), ('out2', 'Band 2'), ('out3', 'Band 3'),
					('out4', 'Audio Thru'), ('out5', 'Kick'), ('out6', 'Level')):
	setpar(comp.op(name), 'label', label)

# Visor
st = make(choptoTOP, 'specTex', 700, -850)
setpar(st, 'chop', 'spectrum')
vp = make(textDAT, 'viz_pixel', 875, -700)
setpar(vp, 'language', 'glsl')
vp.text = VIZ
vz = make(glslTOP, 'viz', 875, -850)
for d in list(vz.docked):                      # el GLSL crea los suyos acoplados: fuera
	d.destroy()
connect(vz, 0, st)
setpar(vz, 'pixeldat', 'viz_pixel')
setpar(vz, 'computedat', '')
setpar(vz, 'outputresolution', 'custom')
setpar(vz, 'resolutionw', 1024)
setpar(vz, 'resolutionh', 256)
setpar(vz, 'format', 'rgba8fixed')             # la entrada (espectro, 1 canal) es mono: heredarla lo deja gris
unis = [('uB1', (P + 'B1lo', P + 'B1hi')), ('uB2', (P + 'B2lo', P + 'B2hi')), ('uB3', (P + 'B3lo', P + 'B3hi')),
		('uNyq', ("op('toMono').rate / 2",)), ('uAmp', (P + 'Amp',)), ('uGamma', (P + 'Gamma',)),
		('uFmin', (P + 'Fmin',)), ('uFmax', (P + 'Fmax',)),
		('uLvl', ("op('mergeBands')['band1']", "op('mergeBands')['band2']", "op('mergeBands')['band3']")),
		('uFloor', (P + 'Floor',)), ('uEdgeW', (P + 'Edgew',)), ('uBars', (P + 'Bars',)), ('uGap', (P + 'Gap',)),
		('uBandW', (P + 'Bandlinew',)), ('uNeedleW', (P + 'Needlew',)), ('uLomid', (P + 'Lomid',)),
		('uMidhi', (P + 'Midhi',)),
		('uCol1', (P + 'Band1colr', P + 'Band1colg', P + 'Band1colb')),
		('uCol2', (P + 'Band2colr', P + 'Band2colg', P + 'Band2colb')),
		('uCol3', (P + 'Band3colr', P + 'Band3colg', P + 'Band3colb'))]
vz.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(vz, 'vec%dname' % n, uname)
	for cn in 'xyzw':
		pv = getattr(vz.par, 'vec%dvalue%s' % (n, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, e in zip('xyzw', exprs):
		setexpr(vz, 'vec%dvalue%s' % (n, cn), e)
vi = make(infoDAT, 'viz_info', 1050, -700)
setpar(vi, 'op', 'viz')

ro = make(textTOP, 'readout', 875, -1000)
setpar(ro, 'outputresolution', 'custom')
setpar(ro, 'resolutionw', 1024)
setpar(ro, 'resolutionh', 256)
setexpr(ro, 'text', "('B1  %.2f' % op('bandsOut')['band1']) + chr(10) + ('B2  %.2f' % op('bandsOut')['band2'])"
					" + chr(10) + ('B3  %.2f' % op('bandsOut')['band3']) + chr(10) + ('LV  %.2f' % op('level_name')['level'])"
					" + chr(10) + ('KICK' if op('kick_name')['kick'] > 0.5 else '')")
setpar(ro, 'fontsizex', 11.3)
setpar(ro, 'alignx', 'left')
setpar(ro, 'aligny', 'top')
setpar(ro, 'borderspace1', 20)
setpar(ro, 'borderspace2', 20)
dp = make(overTOP, 'display', 1050, -925)
connect(dp, 0, ro)
connect(dp, 1, vz)

pn = make(containerCOMP, 'panel', 1225, -925)
setpar(pn, 'w', 1024)
setpar(pn, 'h', 256)
setpar(pn, 'top', 'display')
setpar(pn, 'topfill', 'horizontal')
pe = make(panelexecuteDAT, 'panelExec', 1400, -925)
setpar(pe, 'language', 'python')
setpar(pe, 'panels', 'panel')
setpar(pe, 'offtoon', True)
setpar(pe, 'whileon', True)
setpar(pe, 'ontooff', True)
pe.text = PANEL

# Menú Device = el del Audio Device In (dispositivos de esta máquina). Se pone ahora: si se
# evalúa antes de crear audioIn deja un error de script registrado y run() lanza al final.
# Menú con las etiquetas legibles (names = labels); el par guarda el nombre que se ve.
comp.par.Device.menuSource = "me.op('util').module.device_menu(me)"   # en un par del COMP, `me` = el COMP
_dv = comp.par.Device.eval()
_dn = list(ad.par.device.menuNames)
if _dv in _dn:                                           # valor de la 2.1.0 (id interno) → su etiqueta
	comp.par.Device.val = list(ad.par.device.menuLabels)[_dn.index(_dv)]
comp.par.opviewer = './panel'
comp.showCustomOnly = True
print('build1: hecho')

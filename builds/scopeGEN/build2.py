# scopeGEN — build2: paneles Scope (out2) y Bands (out3) (fase 2)
# Ejecutar DENTRO del COMP después de build1 (Text DAT build2 → Run Script). Idempotente.
#
#   Scope: null_aud → scope_data (Script TOP numpy: últimos Window ms del audio, con disparo en el cruce por cero
#          ascendente; reducido a Points puntos: min, max, valor) → scope_glsl (GLSL Multi) → scope_sw → out2
#   Bands: null_aud → bands_data (Script TOP numpy: FFT con ventana de Hann, bandas log / lineales, dB con
#          inclinación, subida / caída suavizadas, picos con retención) → bands_glsl → bands_sw → out3
#   Cabeceras: scope_title / scope_info, bands_title / bands_info (Text TOP). Estilo: style_tex (build1).
#   El GLSL común (fondo, rejilla, cabecera, marco) sale del Text DAT glsl_common (build1).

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se CREAN solo si faltan y se ACTUALIZAN si existen (sin destruir páginas: destruirlas rompía un
# instante las expresiones de los otros paneles que las leen y Run Script avisaba de una excepción). Los valores
# del usuario se conservan; los menús con un valor que ya no existe vuelven al default.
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

def text(pg, name, label, default, kind='str'):
	fn = {'str': pg.appendStr, 'file': pg.appendFile, 'strmenu': pg.appendStrMenu}[kind]
	p, new = _get(name, lambda: fn(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def color(pg, name, label, rgba, alpha=False):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, rgba):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

C = {'bg': (0.043, 0.043, 0.043, 1.0), 'motif': (0.863, 1.0, 0.18), 'accent': (0.929, 0.929, 0.918),
	 'dim': (0.36, 0.36, 0.345), 'headbg': (0.11, 0.11, 0.106), 'headtext': (0.929, 0.929, 0.918),
	 'frame': (0.929, 0.929, 0.918), 'grid': (0.929, 0.929, 0.918)}
CL = {'bg': 'Background', 'motif': 'Motif', 'accent': 'Accent', 'dim': 'Dim', 'headbg': 'Header Background',
	  'headtext': 'Header Text', 'frame': 'Frame', 'grid': 'Grid'}

def panel_head(pg, pfx, out, title, size):
	toggle(pg, pfx + 'on', 'Enable (%s)' % out, True)
	for sub in size2(pg, pfx + 'size', 'Size', size).tuplet:
		sub.enableExpr = "me.par.Sizemode == 'panel'"
	text(pg, pfx + 'title', 'Title', title)
	head_info(pg, pfx)

PER = ('bg', 'motif', 'headbg')                 # colores que puede cambiar cada panel; el resto, siempre comunes

def head_info(pg, pfx):
	"""Lado derecho de la cabecera: Auto (info técnica del panel), Custom (texto propio) u Off."""
	menu(pg, pfx + 'infomode', 'Header Right', ['auto', 'custom', 'off'], ['Auto (panel info)', 'Custom Text', 'Off'], 'auto')
	text(pg, pfx + 'infotext', 'Header Right Text', '')
	comp.par[pfx + 'infotext'].enableExpr = "me.par.%sinfomode == 'custom'" % pfx

def panel_colors(pg, pfx):
	"""Background, Motif y Header Background por panel (con Colors = Per Panel); quita los de versiones previas."""
	for k in C:
		if k not in PER and getattr(comp.par, pfx + k + 'r', None) is not None:
			getattr(comp.par, pfx + k + 'r').destroy()   # destruye la tupla RGB entera
	first = True
	for k in PER:
		p = color(pg, pfx + k, CL[k], C[k], alpha=(k == 'bg'))
		if first:
			p.startSection = True
			first = False
		for sub in p.tuplet:
			sub.enableExpr = "me.par.Colormode == 'panel'"

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Scope')
panel_head(pg, 'Scope', 'out2', 'SCOPE', (1280, 320))
p = num(pg, 'f', 'Scopewindow', 'Window (ms)', 20.0, 2.0, 200.0, (True, True))
p.startSection = True
num(pg, 'i', 'Scopepoints', 'Points (resolution)', 512, 16, 2048, (True, True))
menu(pg, 'Scopetrigger', 'Trigger', ['free', 'rising'], ['Free Running', 'Rising Zero Crossing (still wave)'], 'rising')
menu(pg, 'Scopestyle', 'Style', ['line', 'dots', 'filled'], ['Line', 'Dots', 'Filled (from center)'], 'line')
num(pg, 'f', 'Scopegain', 'Vertical Gain', 1.0, 0.1, 16.0)
panel_colors(pg, 'Scope')

pg = page('Bands')
panel_head(pg, 'Bands', 'out3', 'BANDS', (1280, 320))
p = num(pg, 'i', 'Bandscount', 'Bands', 32, 4, 128, (True, True))
p.startSection = True
menu(pg, 'Bandsscale', 'Frequency Scale', ['log', 'linear'], ['Log (octaves)', 'Linear'], 'log')
num(pg, 'f', 'Bandsfmin', 'Min Frequency (Hz)', 30.0, 10.0, 2000.0, (True, True))
num(pg, 'f', 'Bandsfmax', 'Max Frequency (Hz)', 16000.0, 500.0, 22000.0, (True, True))
num(pg, 'f', 'Bandsdbmin', 'Floor (dB)', -60.0, -120.0, -12.0, (True, True))
num(pg, 'f', 'Bandstilt', 'Tilt (dB / octave)', 3.0, -6.0, 9.0, (True, True))
menu(pg, 'Bandsfft', 'FFT Size', ['1024', '2048', '4096', '8192'], ['1024', '2048', '4096', '8192'], '4096')
p = num(pg, 'f', 'Bandsrise', 'Rise (s)', 0.02, 0.0, 1.0, (True, True))
p.startSection = True
num(pg, 'f', 'Bandsfall', 'Fall (s)', 0.25, 0.0, 3.0, (True, True))
toggle(pg, 'Bandspeak', 'Peak Hold', True)
num(pg, 'f', 'Bandspeakhold', 'Peak Hold Time (s)', 0.6, 0.0, 5.0, (True, True))
num(pg, 'f', 'Bandspeakfall', 'Peak Fall (full scale / s)', 0.8, 0.05, 10.0, (True, True))
p = menu(pg, 'Bandsstyle', 'Style', ['bars', 'segments', 'line'], ['Bars', 'Segments (LED)', 'Line'], 'bars')
p.startSection = True
num(pg, 'i', 'Bandssegs', 'Segments', 16, 2, 64, (True, True))
num(pg, 'f', 'Bandsgap', 'Gap', 0.25, 0.0, 0.9, (True, True))
panel_colors(pg, 'Bands')

comp.par.Bandssegs.enableExpr = "me.par.Bandsstyle == 'segments'"
for n in ('Bandspeakhold', 'Bandspeakfall'):
	comp.par[n].enableExpr = 'me.par.Bandspeak'

try:
	order = ['Audio', 'Waveform', 'Scope', 'Bands', 'BPM', 'Dial', 'Bars', 'Colors', 'Style', 'Tempo', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Datos (Script TOP con numpy; estado en un dict del módulo, no en el storage: bucle de dependencias)
# ---------------------------------------------------------------------------
SCOPE_DATA = '''# scope_data (Script TOP): los últimos Window ms del audio para el Scope, reducidos a Points puntos.
# Guarda las últimas 3 ventanas; con Trigger = Rising, la ventana empieza en el último cruce por cero ascendente
# que deja una ventana completa (la onda se queda quieta); si no hay, la más reciente.
# Textura Points × 1: r min, g max, b valor del punto. Con Freeze no cambia.
import numpy as np

STATE = {}


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = comp.par
	a = comp.op('null_aud')
	sr = float(a.rate) if a is not None and a.numChans else 44100.0
	W = max(2, int(sr * p.Scopewindow.eval() / 1000.0))
	pts = int(p.Scopepoints.eval())
	R = W * 3
	st = STATE.get(scriptOp.path)
	if st is None or st['key'] != (sr, R, pts):
		st = {'key': (sr, R, pts), 'buf': np.zeros(R, dtype=np.float32), 'img': np.zeros((1, pts, 4), dtype=np.float32)}
		STATE[scriptOp.path] = st
	if not p.Freeze.eval():
		if a is not None and a.numChans:
			x = a[0].numpyArray()
			b = st['buf']
			if len(x) >= R:
				b[:] = x[-R:]
			elif len(x):
				b[:-len(x)] = b[len(x):]
				b[-len(x):] = x
		b = st['buf']
		start = R - W
		if p.Scopetrigger.eval() == 'rising':
			z = np.nonzero((b[:-1] < 0.0) & (b[1:] >= 0.0))[0] + 1
			z = z[z <= R - W]
			if len(z):
				start = int(z[-1])
		seg = b[start:start + W]
		img = st['img']
		if W >= pts:
			e = np.linspace(0, W, pts + 1).astype(np.int64)
			img[0, :, 0] = np.minimum.reduceat(seg, e[:-1])
			img[0, :, 1] = np.maximum.reduceat(seg, e[:-1])
			img[0, :, 2] = seg[np.minimum((e[:-1] + e[1:]) // 2, W - 1)]
		else:
			v = np.interp(np.linspace(0.0, W - 1.0, pts), np.arange(W), seg)
			img[0, :, 0] = v
			img[0, :, 1] = v
			img[0, :, 2] = v
		img[0, :, 3] = 1.0
	scriptOp.copyNumpyArray(st['img'])
	return
'''

BANDS_DATA = '''# bands_data (Script TOP): espectro por bandas. FFT (ventana de Hann) de las últimas FFT Size muestras; bandas
# log (por octavas) o lineales entre Min y Max Frequency (en cada banda, el máximo de sus bins; si es más
# estrecha que un bin, el bin más cercano); dB + Tilt (dB / octava respecto a 1 kHz) → 0..1 entre Floor y 0 dB;
# subida / caída exponenciales (Rise / Fall s) y pico con retención (Hold) y caída lineal.
# Textura Bands × 1: r nivel, g pico. Con Freeze no cambia.
import numpy as np

STATE = {}


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = comp.par
	a = comp.op('null_aud')
	sr = float(a.rate) if a is not None and a.numChans else 44100.0
	n = int(p.Bandscount.eval())
	N = int(p.Bandsfft.eval())
	st = STATE.get(scriptOp.path)
	if st is None or st['key'] != (sr, N, n):
		st = {'key': (sr, N, n), 'buf': np.zeros(N, dtype=np.float32), 'win': np.hanning(N).astype(np.float32),
			  'lvl': np.zeros(n, dtype=np.float32), 'pk': np.zeros(n, dtype=np.float32),
			  'pkt': np.zeros(n, dtype=np.float32), 't': absTime.seconds, 'img': np.zeros((1, n, 4), dtype=np.float32)}
		STATE[scriptOp.path] = st
	now = absTime.seconds
	dt = min(max(now - st['t'], 0.0), 0.25)
	st['t'] = now
	if not p.Freeze.eval():
		if a is not None and a.numChans:
			x = a[0].numpyArray()
			b = st['buf']
			if len(x) >= N:
				b[:] = x[-N:]
			elif len(x):
				b[:-len(x)] = b[len(x):]
				b[-len(x):] = x
		w = st['win']
		spec = np.abs(np.fft.rfft(st['buf'] * w)) * (2.0 / w.sum())
		bk = (float(p.Bandsfmin.eval()), float(p.Bandsfmax.eval()), p.Bandsscale.eval(), float(p.Bandstilt.eval()))
		if st.get('bk') != bk:                   # bordes de las bandas e inclinación: solo al cambiar los pars
			f0 = max(bk[0], 1.0)
			f1 = max(bk[1], f0 * 1.01)
			edges = np.geomspace(f0, f1, n + 1) if bk[2] == 'log' else np.linspace(f0, f1, n + 1)
			idx = np.minimum(np.searchsorted(np.fft.rfftfreq(N, 1.0 / sr), edges), len(spec) - 1)
			st['idx'] = idx.astype(np.int64)
			st['tilt'] = (bk[3] * np.log2(np.sqrt(edges[:-1] * edges[1:]) / 1000.0)).astype(np.float32)
			st['bk'] = bk
		# máximo de los bins de cada banda (bordes contiguos); una banda más estrecha que un bin toma su bin
		v = np.maximum.reduceat(spec, st['idx'])[:n]
		db = 20.0 * np.log10(v + 1e-9) + st['tilt']
		lo = float(p.Bandsdbmin.eval())
		tgt = np.clip((db - lo) / -lo, 0.0, 1.0).astype(np.float32)
		lvl = st['lvl']
		rise, fall = float(p.Bandsrise.eval()), float(p.Bandsfall.eval())
		ar = 1.0 if rise <= 1e-4 else 1.0 - np.exp(-dt / rise)
		af = 1.0 if fall <= 1e-4 else 1.0 - np.exp(-dt / fall)
		lvl += (tgt - lvl) * np.where(tgt > lvl, ar, af)
		pk, pkt = st['pk'], st['pkt']
		up = lvl >= pk
		pk[up] = lvl[up]
		pkt[up] = now
		old = (~up) & (now - pkt > float(p.Bandspeakhold.eval()))
		pk[old] -= float(p.Bandspeakfall.eval()) * dt
		np.maximum(pk, lvl, out=pk)
		img = st['img']
		img[0, :, 0] = lvl
		img[0, :, 1] = pk
		img[0, :, 3] = 1.0
	scriptOp.copyNumpyArray(st['img'])
	return
'''

SCOPE = '''// scope_glsl: panel Scope. Entrada 0 = scope_data (Points × 1: min, max, valor).
uniform vec4 uP;      // puntos, estilo (0 line, 1 dots, 2 filled), ganancia vertical, ·
out vec4 fragColor;

vec4 pt(int i) { return texelFetch(sTD2DInputs[0], ivec2(clamp(i, 0, int(uP.x) - 1), 0), 0); }

float segDist(vec2 p, vec2 a, vec2 b)
{
	vec2 ab = b - a;
	float t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
	return length(p - (a + ab * t));
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	float inside = inBox(p, r);
	vec4 L = S(10);
	float lw = L.x;
	float n = uP.x;
	float dx = sz.x / max(n - 1.0, 1.0);
	float half_ = sz.y * 0.5, yc = r.y + half_;
	float fi = (p.x - r.x) / dx;
	int i = int(floor(fi + 0.5));
	vec3 mc = S(1).rgb;
	if (uP.y < 0.5 || uP.y > 1.5) {              // line / filled
		float d = 1e9;
		for (int k = -2; k <= 1; k++) {
			vec4 A = pt(i + k), B = pt(i + k + 1);
			vec2 a = vec2(r.x + float(i + k) * dx, yc + clamp(A.z * uP.z, -1.0, 1.0) * half_);
			vec2 b = vec2(r.x + float(i + k + 1) * dx, yc + clamp(B.z * uP.z, -1.0, 1.0) * half_);
			d = min(d, segDist(p, a, b));
			// densidad dentro del punto (min..max): una raya vertical fina
			float y0 = yc + clamp(A.x * uP.z, -1.0, 1.0) * half_, y1 = yc + clamp(A.y * uP.z, -1.0, 1.0) * half_;
			float dv = max(abs(p.x - a.x), max(y0 - p.y, p.y - y1));
			d = min(d, max(dv, 0.0) + lw * 0.25);
		}
		if (uP.y > 1.5) {
			vec4 A = pt(int(floor(fi))), B = pt(int(floor(fi)) + 1);
			float yv = yc + clamp(mix(A.z, B.z, fract(fi)) * uP.z, -1.0, 1.0) * half_;
			float lo = min(yc, yv), hi = max(yc, yv);
			over(c, mc, clamp(min(p.y - lo, hi - p.y) + 0.5, 0.0, 1.0) * L.y * inside);
		}
		over(c, mc, lineCov(d, lw) * inside);
	} else {                                     // dots
		float d = 1e9;
		for (int k = -1; k <= 1; k++) {
			vec4 A = pt(i + k);
			vec2 a = vec2(r.x + float(i + k) * dx, yc + clamp(A.z * uP.z, -1.0, 1.0) * half_);
			d = min(d, length(p - a));
		}
		over(c, mc, clamp(lw * 0.75 + 0.5 - d, 0.0, 1.0) * inside);
	}
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

BANDS = '''// bands_glsl: panel Bands. Entrada 0 = bands_data (Bands × 1: nivel, pico).
uniform vec4 uB;      // bandas, estilo (0 bars, 1 segments, 2 line), segmentos, hueco
uniform vec4 uQ;      // pico on, ·, ·, ·
out vec4 fragColor;

vec4 bd(int k) { return texelFetch(sTD2DInputs[0], ivec2(clamp(k, 0, int(uB.x) - 1), 0), 0); }

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	float inside = inBox(p, r);
	vec4 L = S(10);
	float lw = L.x;
	float n = uB.x;
	float cw = sz.x / n;
	float fk = (p.x - r.x) / cw;
	int k = int(floor(fk));
	vec4 b = bd(k);
	float gap = uB.w * 0.5;
	float x0 = r.x + (float(k) + gap) * cw, x1 = r.x + (float(k) + 1.0 - gap) * cw;
	vec3 mc = S(1).rgb;
	if (uB.y < 0.5) {                            // bars
		over(c, mc, inBox(p, vec4(x0, r.y, x1, r.y + b.x * sz.y)) * inside);
	} else if (uB.y < 1.5) {                     // segments (LED): encendidos Motif, apagados Dim
		float S_ = uB.z;
		float sh = sz.y / S_;
		float s = floor((p.y - r.y) / sh);
		float g = max(1.0, sh * uB.w * 0.5);
		float a = inBox(p, vec4(x0, r.y + s * sh + g * 0.5, x1, r.y + (s + 1.0) * sh - g * 0.5));
		bool lit = (s + 0.5) / S_ <= b.x;
		over(c, lit ? mc : S(3).rgb, a * inside);
	} else {                                     // line: por los centros de las bandas, con relleno debajo
		float d = 1e9;
		float yv = r.y;
		for (int j = -1; j <= 1; j++) {
			int q = int(floor(fk - 0.5)) + j;
			vec2 A = vec2(r.x + (float(q) + 0.5) * cw, r.y + bd(q).x * sz.y);
			vec2 B = vec2(r.x + (float(q) + 1.5) * cw, r.y + bd(q + 1).x * sz.y);
			vec2 ab = B - A;
			float t = clamp(dot(p - A, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
			d = min(d, length(p - (A + ab * t)));
			if (p.x >= A.x && p.x < B.x) yv = mix(A.y, B.y, (p.x - A.x) / max(B.x - A.x, 1e-6));
		}
		over(c, mc, clamp(yv - p.y + 0.5, 0.0, 1.0) * step(r.y, p.y) * L.y * inside);
		over(c, mc, lineCov(d, lw) * inside);
	}
	if (uQ.x > 0.5 && b.y > 0.002) {             // pico: raya Accent
		float yp = r.y + b.y * sz.y;
		over(c, S(2).rgb, lineCov(abs(p.y - yp), max(lw, 1.0)) * step(x0, p.x) * step(p.x, x1) * inside);
	}
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

# ---------------------------------------------------------------------------
# 3. Red de cada panel
# ---------------------------------------------------------------------------
U = "op('util').module."
P = 'parent().par.'
COMMON = comp.op('glsl_common').text

def docked_shader(g, name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	d.dock = g
	return d

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = len(unis)
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def header_text(name, panel, pfx, x, y, info):
	t = make(textTOP, name, x, y)
	setpar(t, 'outputresolution', 'custom')
	setexpr(t, 'resolutionw', "%shead_res(parent(), '%s')[0]" % (U, panel))
	setexpr(t, 'resolutionh', "%shead_res(parent(), '%s')[1]" % (U, panel))
	setexpr(t, 'text', ("%sinfo(parent(), '%s')" % (U, panel)) if info else (P + pfx + 'title'))
	setexpr(t, 'font', P + 'Headerfont')
	setexpr(t, 'fontfile', P + 'Headerfontfile')
	setexpr(t, 'bold', P + 'Headerbold')
	setpar(t, 'fontsizexunit', 'pixels')
	setexpr(t, 'fontsizex', P + 'Headersize')
	setpar(t, 'keepfontratio', True)
	setexpr(t, 'trackingx', P + 'Headertracking')
	setpar(t, 'alignx', 'right' if info else 'left')
	setpar(t, 'aligny', 'center')
	setpar(t, 'positionunit', 'pixels')
	setexpr(t, 'positionx', ('-' if info else '') + P + 'Headerpad')
	setpar(t, 'positiony', 0)
	for ch, v in (('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgalpha', 0)):
		setpar(t, ch, v)
	return t

def build_panel(panel, pfx, idx, out, label, data_text, shader, unis, x0, y0):
	dd = make(textDAT, panel + '_data_callbacks', x0, y0 + 150)
	dd.par.language = 'python'
	dd.text = data_text
	sd = make(scriptTOP, panel + '_data', x0, y0)
	for d in list(sd.docked):
		if d is not dd:
			d.destroy()
	setpar(sd, 'callbacks', panel + '_data_callbacks')
	setpar(sd, 'format', 'rgba32float')
	ttl = header_text(panel + '_title', panel, pfx, x0 + 175, y0 - 150, False)
	inf = header_text(panel + '_info', panel, pfx, x0 + 175, y0 - 300, True)
	g = make(glslmultiTOP, panel + '_glsl', x0 + 350, y0)
	ins = [sd, comp.op('style_tex'), ttl, inf]
	if [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors][:4] != ins:
		for ic in reversed(list(g.inputConnectors)):
			ic.disconnect()
		for j, s in enumerate(ins):
			g.inputConnectors[j].connect(s)
	ds = docked_shader(g, panel + '_glsl_shader', '#define PANEL %d\n' % idx + COMMON + shader, x0 + 350, y0 + 100)
	for d in list(g.docked):
		if d is not ds:
			d.destroy()
	setpar(g, 'pixeldat', panel + '_glsl_shader')
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'custom')
	setexpr(g, 'resolutionw', "%ssize(parent(), '%s')[0]" % (U, panel))
	setexpr(g, 'resolutionh', "%ssize(parent(), '%s')[1]" % (U, panel))
	setpar(g, 'format', 'rgba8fixed')
	setpar(g, 'inputfiltertype', 'nearest')
	glsl_uniforms(g, unis)
	sw = make(switchTOP, panel + '_sw', x0 + 525, y0)
	connect(sw, 0, comp.op('blank'))
	connect(sw, 1, g)
	setexpr(sw, 'index', '1 if %s%son else 0' % (P, pfx))
	o = make(outTOP, out, x0 + 700, y0)
	connect(o, 0, sw)
	o.par.label = label

build_panel('scope', 'Scope', 1, 'out2', 'Scope', SCOPE_DATA, SCOPE,
			[('uP', (P + 'Scopepoints', "['line', 'dots', 'filled'].index(%sScopestyle.eval())" % P, P + 'Scopegain', '0'))],
			1400, -700)
build_panel('bands', 'Bands', 2, 'out3', 'Bands', BANDS_DATA, BANDS,
			[('uB', (P + 'Bandscount', "['bars', 'segments', 'line'].index(%sBandsstyle.eval())" % P, P + 'Bandssegs', P + 'Bandsgap')),
			 ('uQ', ('float(%sBandspeak)' % P, '0', '0', '0'))],
			1400, -1200)
comp.op('util').module.write_style(comp)
print('build2: hecho')

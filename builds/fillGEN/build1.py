# fillGEN — build1: motor (texto, figura o imagen), rellenos Color / Contour / Lines y trazo
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   text_src / in1 → shape_mask (cobertura de la forma, ya colocada) → field (distancia al borde, jump flooding en un solo
#     GLSL de varias pasadas; solo cocina si cambia la forma) → fill (4 capas y trazo) → out1 · mask_out → out2
#   depth_max = profundidad máxima de la forma (degradado Edge to Center). Medidas en px de un lienzo de 1080 de lado corto.
#   El texto se encaja midiendo su tinta (util.fit_text, lo llaman param_exec y canvas_exec).

comp = me.parent()
VERSION = '0.1.0'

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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def rgba(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGBA(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, vals):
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

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

FIGS = ['circle', 'square', 'triangle', 'polygon', 'star', 'heart', 'cross', 'ring']
SRC = ['text', 'figure', 'input']
pg = page('Shape')
menu(pg, 'Source', 'Shape From', SRC, ['Text', 'Figure', 'Input (in1)'], 'text')
text(pg, 'Text', 'Text', 'A')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Typeface', 'Bold')
num(pg, 'f', 'Tracking', 'Tracking', 0.0, -0.2, 0.5)
menu(pg, 'Figure', 'Figure', FIGS, ['Circle', 'Square', 'Triangle', 'Polygon', 'Star', 'Heart', 'Cross', 'Ring'], 'star')
num(pg, 'i', 'Sides', 'Sides / Points', 5, 3, 24, (True, True))
num(pg, 'f', 'Inner', 'Inner', 0.45, 0.05, 0.95, (True, True))
num(pg, 'f', 'Round', 'Round Corners', 0.0, 0.0, 1.0, (True, True))
menu(pg, 'Maskfrom', 'Input Mask', ['alpha', 'luma', 'dark'], ['Alpha', 'Bright Areas', 'Dark Areas'], 'alpha')
num(pg, 'f', 'Threshold', 'Input Threshold', 0.5, 0.01, 0.99, (True, True))
num(pg, 'f', 'Size', 'Size', 0.8, 0.05, 2.0, (True, False))
num(pg, 'f', 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Posx', 'Position X', 0.0, -1.0, 1.0)
num(pg, 'f', 'Posy', 'Position Y', 0.0, -1.0, 1.0)
for n_ in ('Text', 'Font', 'Typeface', 'Tracking'):
	enable(getattr(comp.par, n_), "me.par.Source == 'text'")
enable(comp.par.Figure, "me.par.Source == 'figure'")
enable(comp.par.Sides, "me.par.Source == 'figure' and me.par.Figure.eval() in ('polygon', 'star')")
enable(comp.par.Inner, "me.par.Source == 'figure' and me.par.Figure.eval() in ('star', 'cross', 'ring')")
enable(comp.par.Round, "me.par.Source == 'figure' and me.par.Figure.eval() not in ('circle', 'ring')")
for n_ in ('Maskfrom', 'Threshold'):
	enable(getattr(comp.par, n_), "me.par.Source == 'input'")

TYPES = ['color', 'contour', 'lines']
GRADS = ['flat', 'linear', 'radial', 'edge']
PATS = ['stripes', 'grid', 'waves']
DEF = [   # On, tipo, color A, color B, degradado, espaciado, grosor
	(True, 'color', (0.10, 0.08, 0.16, 1.0), (0.45, 0.10, 0.60, 1.0), 'edge', 40.0, 0.5),
	(True, 'contour', (0.83, 1.0, 0.18, 1.0), (1.0, 0.36, 0.96, 1.0), 'edge', 26.0, 0.4),
	(False, 'lines', (1.0, 0.36, 0.96, 1.0), (0.83, 1.0, 0.18, 1.0), 'flat', 30.0, 0.4),
	(False, 'lines', (0.96, 0.96, 0.94, 1.0), (0.2, 0.7, 1.0, 1.0), 'flat', 60.0, 0.15),
]
for i, (on, typ, ca, cb, grad, spc, wid) in enumerate(DEF, 1):
	pg = page('Fill %d' % i)
	F = 'F%d' % i
	toggle(pg, F + 'on', 'On', on)
	menu(pg, F + 'type', 'Fill', TYPES, ['Color', 'Contour', 'Lines'], typ)
	num(pg, 'f', F + 'opacity', 'Opacity', 1.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'margin', 'Margin', 0.0, 0.0, 100.0, (True, False))
	menu(pg, F + 'colormode', 'Color Mode', GRADS, ['Flat', 'Linear', 'Radial', 'Edge to Center'], grad)
	rgba(pg, F + 'colora', 'Color A', ca)
	rgba(pg, F + 'colorb', 'Color B', cb)
	num(pg, 'f', F + 'gradangle', 'Gradient Angle (deg)', 90.0, -180.0, 180.0)
	num(pg, 'f', F + 'gradrepeat', 'Gradient Repeat', 1.0, 0.1, 8.0, (True, False))
	num(pg, 'f', F + 'gradoffset', 'Gradient Offset', 0.0, -1.0, 1.0)
	toggle(pg, F + 'alternate', 'Alternate A / B', False)
	num(pg, 'f', F + 'spacing', 'Spacing', spc, 4.0, 200.0, (True, False))
	num(pg, 'f', F + 'width', 'Line Width', wid, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'offset', 'Offset', 0.0, -1.0, 1.0)
	menu(pg, F + 'pattern', 'Pattern', PATS, ['Stripes', 'Grid', 'Waves'], 'stripes')
	num(pg, 'f', F + 'angle', 'Angle (deg)', 45.0, -180.0, 180.0)
	num(pg, 'f', F + 'waveamount', 'Wave Amount', 12.0, 0.0, 100.0, (True, False))
	num(pg, 'f', F + 'wavelength', 'Wave Length', 120.0, 10.0, 600.0, (True, False))
	num(pg, 'f', F + 'bend', 'Bend at Edge', 0.0, -2.0, 2.0)
	num(pg, 'f', F + 'bendsize', 'Bend Size', 60.0, 5.0, 300.0, (True, False))
	t_ = "me.par.%stype.eval()" % F
	alt = "(%s != 'color' and me.par.%salternate)" % (t_, F)
	enable(getattr(comp.par, F + 'colormode'), 'not ' + alt)
	enable(getattr(comp.par, F + 'colorbr'), "%s or me.par.%scolormode != 'flat'" % (alt, F))
	enable(getattr(comp.par, F + 'gradangle'), "me.par.%scolormode == 'linear' and not %s" % (F, alt))
	for n_ in ('gradrepeat', 'gradoffset'):
		enable(getattr(comp.par, F + n_), "me.par.%scolormode != 'flat' and not %s" % (F, alt))
	for n_ in ('alternate', 'spacing', 'width', 'offset'):
		enable(getattr(comp.par, F + n_), t_ + " != 'color'")
	for n_ in ('pattern', 'angle', 'bend'):
		enable(getattr(comp.par, F + n_), t_ + " == 'lines'")
	enable(getattr(comp.par, F + 'bendsize'), "%s == 'lines' and me.par.%sbend != 0" % (t_, F))
	for n_ in ('waveamount', 'wavelength'):
		enable(getattr(comp.par, F + n_), "%s == 'lines' and me.par.%spattern == 'waves'" % (t_, F))

pg = page('Stroke')
toggle(pg, 'Stroke', 'Stroke', True)
menu(pg, 'Strokestyle', 'Style', ['line', 'double'], ['Line', 'Double'], 'line')
num(pg, 'f', 'Strokewidth', 'Width', 8.0, 0.0, 80.0, (True, False))
num(pg, 'f', 'Strokegap', 'Double Gap', 12.0, 0.0, 80.0, (True, False))
menu(pg, 'Strokealign', 'Align', ['center', 'inside', 'outside'], ['Center', 'Inside', 'Outside'], 'center')
rgba(pg, 'Strokecolor', 'Color', (0.96, 0.96, 0.94, 1.0))
num(pg, 'f', 'Wobble', 'Wobble', 0.0, 0.0, 40.0, (True, False))
num(pg, 'f', 'Wobblesize', 'Wobble Size', 60.0, 5.0, 300.0, (True, False))
num(pg, 'i', 'Wobbleseed', 'Wobble Seed', 1, 0, 100, (True, False))
enable(comp.par.Strokegap, "me.par.Strokestyle == 'double'")
for n_ in ('Wobblesize', 'Wobbleseed'):
	enable(getattr(comp.par, n_), 'me.par.Wobble > 0')

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
enable(p, "me.par.Outres == 'custom'")
rgba(pg, 'Bgcolor', 'Background', (0.0, 0.0, 0.0, 0.0))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'fillGEN · Módulo 78 · GEN')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Código
# ---------------------------------------------------------------------------
UTIL = '''# util de fillGEN: lienzo, texto encajado en el lienzo y medidas de la forma.
import numpy as np

def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def _font(t, comp):
	f = str(comp.par.Font.eval()).strip() or 'Arial'
	if t.par.font.eval() != f:
		t.par.font = f
	names = list(t.par.typeface.menuNames)
	want = str(comp.par.Typeface.eval()).strip()
	if names and want not in names:
		want = next((n for n in ('Bold', 'Regular') if n in names), names[0])
	if want and t.par.typeface.eval() != want:
		t.par.typeface = want

def fit_text(comp):
	"""Mide la tinta en text_measure y deja text_src con el texto lo más grande que cabe a Size (como mucho 1)."""
	m, t, meta = comp.op('text_measure'), comp.op('text_src'), comp.op('shape_meta')
	txt = str(comp.par.Text.eval())
	W, H = canvas(comp)
	for o in (m, t):
		_font(o, comp)
		o.par.text = txt
	tr = float(comp.par.Tracking.eval())
	fs, ink = 200.0, None
	for _ in range(5):
		m.par.fontsizex = fs
		m.par.trackingx = tr * fs
		m.cook(force=True)
		a = m.numpyArray(delayed=False)
		on = a[..., -1] > (0.5 if a.dtype != np.uint8 else 127)
		ys, xs = np.nonzero(on.any(axis=1))[0], np.nonzero(on.any(axis=0))[0]
		if not len(ys):
			break
		if xs[0] < 2 or xs[-1] > a.shape[1] - 3 or ys[0] < 2 or ys[-1] > a.shape[0] - 3:
			fs *= 0.5          # se sale: más pequeño
			continue
		ink = ((xs[-1] - xs[0] + 1) / fs, (ys[-1] - ys[0] + 1) / fs)
		break
	if ink is None:
		t.par.text = ''
		vals = (0.5, 0.5)
	else:
		t.cook(force=True)
		w, h = t.width, t.height       # la licencia puede dejarlo por debajo del lienzo pedido
		s = min(float(comp.par.Size.eval()), 1.0)
		f = min(s * (w - 4) / ink[0], s * (h - 4) / ink[1])
		t.par.fontsizex = f
		t.par.trackingx = tr * f
		vals = (0.5 * ink[0] * f / h / s, 0.5 * ink[1] * f / h / s)
	for i, v in enumerate(vals):
		if str(meta[i, 1]) != '%.5f' % v:
			meta[i, 1] = '%.5f' % v

def extent(comp):
	"""medio ancho y medio alto de la forma, en altos de lienzo"""
	W, H = canvas(comp)
	s = float(comp.par.Size.eval())
	src = comp.par.Source.eval()
	meta = comp.op('shape_meta')
	if src == 'text':
		return s * float(meta[0, 1]), s * float(meta[1, 1])
	if src == 'input':
		i = comp.op('shape_src')
		k = min(W / max(i.width, 1), H / max(i.height, 1))
		return s * 0.5 * i.width * k / H, s * 0.5 * i.height * k / H
	return s * 0.5 * min(W, H) / H, s * 0.5 * min(W, H) / H

def passes(comp):
	"""siembra + saltos de N/2 a 1 + uno más de 1 + distancia"""
	return int(max(canvas(comp)) - 1).bit_length() + 3
'''

PEXEC = '''# Vuelve a encajar el texto cuando cambia algo que le afecta.
NAMES = ('Text', 'Font', 'Typeface', 'Tracking', 'Size', 'Source', 'Outres', 'Outsize1', 'Outsize2')

def fit():
	c = me.parent()
	if c.par.Source.eval() == 'text':
		c.op('util').module.fit_text(c)

def onValueChange(par, prev):
	if par.name in NAMES:
		fit()
	return

def onValuesChanged(changes):
	return

def onPulse(par):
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

RESEXEC = '''# El lienzo del proyecto ha cambiado de tamaño: el texto se encaja otra vez.
def onValueChange(channel, sampleIndex, val, prev):
	c = me.parent()
	if c.par.Source.eval() == 'text':
		c.op('util').module.fit_text(c)
	return

def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return
'''

MASK = '''// fillGEN: la forma como cobertura 0..1 (0.5 = borde), ya con tamaño, giro y posición.
uniform vec4 uT;    // Size, Rotate (rad), Position X, Position Y
uniform vec4 uM;    // Source (0 text, 1 figure, 2 input), Input Mask, Threshold, 0
uniform vec4 uF;    // Figure, Sides, Inner, Round
out vec4 fragColor;
const float PI = 3.14159265;

float Seg(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, e = b - a; return length(q - e * clamp(dot(q, e) / dot(e, e), 0.0, 1.0)); }
float Box(vec2 p, vec2 b) { vec2 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }

// polígono o estrella de n puntas; ri = radio de los vértices interiores
float Star(vec2 p, float n, float ri, float R) {
	float an = PI / n;
	float a = mod(atan(p.x, p.y) + an, 2.0 * an) - an;
	vec2 q = length(p) * vec2(abs(sin(a)), cos(a));
	vec2 v0 = vec2(0.0, R), v1 = ri * vec2(sin(an), cos(an));
	float d = Seg(q, v0, v1);
	vec2 e = v1 - v0, w = q - v0;
	return (e.x * w.y - e.y * w.x) < 0.0 ? -d : d;
}

float Heart(vec2 p) {
	p.x = abs(p.x);
	if (p.y + p.x > 1.0) return length(p - vec2(0.25, 0.75)) - sqrt(2.0) / 4.0;
	vec2 a = p - vec2(0.0, 1.0);
	vec2 b = p - 0.5 * max(p.x + p.y, 0.0);
	return sqrt(min(dot(a, a), dot(b, b))) * sign(p.x - p.y);
}

float Figure(vec2 p) {
	int f = int(uF.x + 0.5);
	float n = uF.y, k = uF.z, r = uF.w * 0.35;
	if (f == 0) return length(p) - 1.0;
	if (f == 7) return abs(length(p) - (1.0 + k) * 0.5) - (1.0 - k) * 0.5;
	if (f == 1) return Box(p, vec2(1.0 - r)) - r;
	if (f == 5) return (Heart(p / 1.66 * (1.0 + r) + vec2(0.0, 0.55)) * 1.66 / (1.0 + r)) - r * 0.6;
	if (f == 6) {
		float t = mix(0.1, 0.6, k);
		float rr = r * t;
		vec2 q = abs(p);
		if (q.y > q.x) q = q.yx;
		return Box(q, vec2(1.0 - rr, t - rr)) - rr;
	}
	if (f == 2) n = 3.0;
	float ri = f == 4 ? k : cos(PI / n);
	// redondeo: figura encogida que se vuelve a engordar lo mismo
	float s = 1.0 - r;
	if (f == 2) p.y += 0.25;
	return Star(p, n, ri * s, s) - r * (f == 4 ? 0.35 : 0.7);
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = (vUV.st - 0.5) * res - 0.5 * res * uT.zw;
	float cs = cos(uT.y), sn = sin(uT.y);
	p = vec2(cs * p.x + sn * p.y, -sn * p.x + cs * p.y);
	float size = max(uT.x, 1e-3), c = 0.0;
	if (uM.x < 0.5) {
		vec2 uv = p / max(size, 1.0) / res + 0.5;
		if (all(greaterThan(uv, vec2(0.0))) && all(lessThan(uv, vec2(1.0)))) c = texture(sTD2DInputs[0], uv).a;
	} else if (uM.x < 1.5) {
		float R = 0.5 * min(res.x, res.y) * size;
		c = clamp(0.5 - Figure(p / R) * R, 0.0, 1.0);
	} else {
		vec2 ir = uTD2DInfos[1].res.zw;
		float k = min(res.x / ir.x, res.y / ir.y) * size;
		vec2 uv = p / k / ir + 0.5;
		float fr = clamp(0.5 - Box(p, 0.5 * k * ir), 0.0, 1.0);      // borde de la propia imagen, suavizado
		if (fr > 0.0) {
			vec4 t = texture(sTD2DInputs[1], uv);
			float l = dot(t.rgb, vec3(0.2126, 0.7152, 0.0722));
			float v = uM.y < 0.5 ? t.a : (uM.y < 1.5 ? l : t.a - l);
			// el umbral pasa a 0.5 sin perder el degradado del borde
			c = v < uM.z ? 0.5 * v / uM.z : 0.5 + 0.5 * (v - uM.z) / (1.0 - uM.z);
			c = min(c, fr);
		}
	}
	fragColor = vec4(c, 0.0, 0.0, 1.0);
}
'''

FIELD = '''// fillGEN: distancia al borde por jump flooding, varias pasadas en el mismo operador.
//   pasada 0: puntos del borde con precisión de subpíxel · siguientes: saltos N/2 … 1, 1 · última: distancia
//   salida: (distancia en px, + dentro; punto del borde más cercano x, y; 1 si hay borde)
uniform vec4 uP;    // nº de pasadas
out vec4 fragColor;

float C(ivec2 q, ivec2 r) { return texelFetch(sTD2DInputs[1], clamp(q, ivec2(0), r - 1), 0).r - 0.5; }

void main() {
	ivec2 r = ivec2(uTDOutputInfo.res.zw + 0.5);
	ivec2 q = ivec2(gl_FragCoord.xy);
	vec2 pc = vec2(q) + 0.5;
	int N = int(uP.x + 0.5);
	if (uTDPass == 0) {
		float c = C(q, r);
		float l = C(q - ivec2(1, 0), r), e = C(q + ivec2(1, 0), r), d = C(q - ivec2(0, 1), r), u = C(q + ivec2(0, 1), r);
		// siembra el píxel del par que está más cerca del borde (los dos, si empatan)
		float m = abs(c) - 1e-4;
		bool s = c >= 0.0;
		if (((l >= 0.0) != s && abs(l) >= m) || ((e >= 0.0) != s && abs(e) >= m) ||
			((d >= 0.0) != s && abs(d) >= m) || ((u >= 0.0) != s && abs(u) >= m)) {
			vec2 g = vec2(e - l, u - d);
			float L = max(length(g), 1e-5);
			float slope = mix(0.5 * L, 1.0, smoothstep(0.7, 0.95, L));    // borde nítido = 1 px; borde difuminado, su pendiente
			vec2 o = -g / L * clamp(c / max(slope, 1e-4), -1.0, 1.0);
			fragColor = vec4(0.0, pc + o, 1.0);
		} else fragColor = vec4(0.0);
		return;
	}
	if (uTDPass < N - 1) {
		int st = 1 << max(N - 3 - uTDPass, 0);
		vec4 best = vec4(0.0);
		float bd = 1e20;
		for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
			ivec2 n = q + ivec2(x, y) * st;
			if (any(lessThan(n, ivec2(0))) || any(greaterThanEqual(n, r))) continue;
			vec4 t = texelFetch(sTD2DInputs[0], n, 0);
			if (t.w < 0.5) continue;
			vec2 v = t.yz - pc;
			float dd = dot(v, v);
			if (dd < bd) { bd = dd; best = t; }
		}
		fragColor = best;
		return;
	}
	vec4 t = texelFetch(sTD2DInputs[0], q, 0);
	float sg = C(q, r) >= 0.0 ? 1.0 : -1.0;
	fragColor = t.w > 0.5 ? vec4(sg * distance(t.yz, pc), t.yz, 1.0) : vec4(sg * 1e4, pc, 0.0);
}
'''

FILL = '''// fillGEN: capas de relleno y trazo a partir de la distancia al borde. Medidas en px de un lienzo de 1080 de lado corto.
uniform vec4 uT;    // Position X, Position Y, medio ancho y medio alto de la forma (en altos de lienzo)
uniform vec4 uA1; uniform vec4 uA2; uniform vec4 uA3; uniform vec4 uA4;   // tipo (0 = apagada), Opacity, Margin, Alternate
uniform vec4 uB1; uniform vec4 uB2; uniform vec4 uB3; uniform vec4 uB4;   // Color Mode, ángulo (rad), Repeat, Offset
uniform vec4 uD1; uniform vec4 uD2; uniform vec4 uD3; uniform vec4 uD4;   // Spacing, Width, Offset, Pattern
uniform vec4 uE1; uniform vec4 uE2; uniform vec4 uE3; uniform vec4 uE4;   // Angle (rad), Wave Amount, Wave Length, 0
uniform vec4 uH1; uniform vec4 uH2; uniform vec4 uH3; uniform vec4 uH4;   // Bend, Bend Size, 0, 0
uniform vec4 uJ1; uniform vec4 uJ2; uniform vec4 uJ3; uniform vec4 uJ4;   // Color A
uniform vec4 uK1; uniform vec4 uK2; uniform vec4 uK3; uniform vec4 uK4;   // Color B
uniform vec4 uS;    // Stroke on, Width, Align, Style
uniform vec4 uSc;
uniform vec4 uW;    // Double Gap, Wobble, Wobble Size, Wobble Seed
uniform vec4 uBg;
out vec4 fragColor;

float gD, gMax, gU;     // distancia al borde, profundidad máxima (px), px de salida por px de 1080
vec2 gP, gN, gExt;      // posición desde el centro de la forma, dirección hacia dentro, medio tamaño (px)

vec4 Pre(vec4 c) { return vec4(c.rgb * c.a, c.a); }

vec4 Paint(vec4 B, vec4 a, vec4 b) {
	int m = int(B.x + 0.5);
	if (m == 0) return Pre(a);
	float t;
	if (m == 1) {
		vec2 n = vec2(cos(B.y), sin(B.y));
		t = dot(gP, n) / max(dot(abs(n), gExt), 1.0) * 0.5 + 0.5;
	} else if (m == 2) t = length(gP) / max(max(gExt.x, gExt.y), 1.0);
	else t = clamp(gD / max(gMax, 1.0), 0.0, 1.0);
	t = t * B.z + B.w;
	t = 1.0 - abs(fract(t * 0.5) * 2.0 - 1.0);    // ida y vuelta: sin saltos al repetir o desplazar
	return Pre(mix(a, b, t));
}

// línea del periodo S (px) en la coordenada u, con pendiente g: x = cobertura de las pares, y = de las impares
vec2 Line(float u, float S, float w, float off, float g) {
	float f = u / S - off;
	float i = floor(f), e = abs(f - i - 0.5) * S, h = 0.5 * w * S;
	float side = f - i > 0.5 ? 1.0 : -1.0;
	float k = clamp(h, 0.0, 1.0);                   // Width 0 = nada
	float c0 = clamp((h - e) / g + 0.5, 0.0, 1.0) * k;
	float c1 = clamp((h - (S - e)) / g + 0.5, 0.0, 1.0) * k;
	bool odd = mod(i, 2.0) > 0.5;
	return odd ? vec2(c1, c0) : vec2(c0, c1);
}

vec4 Layer(vec4 A, vec4 B, vec4 D, vec4 E, vec4 H, vec4 ca, vec4 cb) {
	if (A.x < 0.5) return vec4(0.0);
	float cov = clamp(gD - A.z * gU + 0.5, 0.0, 1.0) * A.y;
	if (cov <= 0.0) return vec4(0.0);
	if (A.x < 1.5) return Paint(B, ca, cb) * cov;
	float S = max(D.x * gU, 2.0);
	vec2 c;
	if (A.x < 2.5) {
		c = Line(gD - A.z * gU, S, D.y, D.z, 1.0);
	} else {
		vec2 n = vec2(cos(E.x), sin(E.x)), t = vec2(-n.y, n.x);
		float bs = max(H.y * gU, 1.0), ex = exp(-max(gD, 0.0) / bs);
		float bend = H.x * bs * ex;
		vec2 gb = -H.x * ex * gN;                      // gradiente de la curva
		float u = dot(gP, n) + bend;
		vec2 g = n + gb;
		if (D.w > 1.5) {
			float k = 6.2831853 / max(E.z * gU, 1.0), v = dot(gP, t);
			u += E.y * gU * sin(v * k);
			g += t * E.y * gU * k * cos(v * k);
		}
		c = Line(u, S, D.y, D.z, max(length(g), 0.05));
		if (D.w > 0.5 && D.w < 1.5) {
			vec2 c2 = Line(dot(gP, t) + bend, S, D.y, D.z, max(length(t + gb), 0.05));
			c = vec2(min(c.x + c.y, 1.0), min(c2.x + c2.y, 1.0));
			c.x *= 1.0 - c.y;                          // rejilla: la segunda dirección pasa por encima
		}
	}
	if (A.w > 0.5) return (Pre(ca) * c.x + Pre(cb) * c.y) * cov;
	return Paint(B, ca, cb) * min(c.x + c.y, 1.0) * cov;
}

uint Hs(uvec2 v) { v = v * 1664525u + 1013904223u; v.x += v.y * 1664525u; v.y += v.x * 1664525u; v ^= v >> 16u; v.x += v.y * 1664525u; return v.x ^ (v.x >> 16u); }
float Rn(ivec2 i, int s) { return float(Hs(uvec2(i + 32768) + uvec2(s * 7919, s * 104729)) & 65535u) / 65535.0; }
float Noise(vec2 p, int s) {
	ivec2 i = ivec2(floor(p));
	vec2 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(mix(Rn(i, s), Rn(i + ivec2(1, 0), s), f.x), mix(Rn(i + ivec2(0, 1), s), Rn(i + ivec2(1, 1), s), f.x), f.y) * 2.0 - 1.0;
}

void Over(inout vec4 dst, vec4 src) { dst = src + dst * (1.0 - src.a); }

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec4 fd = texelFetch(sTD2DInputs[0], ivec2(gl_FragCoord.xy), 0);
	gU = min(res.x, res.y) / 1080.0;
	gD = fd.x;
	gMax = min(texelFetch(sTD2DInputs[1], ivec2(0), 0).x, 1e4);
	gP = (vUV.st - 0.5) * res - 0.5 * res * uT.xy;
	gExt = uT.zw * res.y;
	vec2 v = (vUV.st * res - fd.yz) * sign(gD);
	gN = length(v) > 1e-3 ? normalize(v) : vec2(0.0);
	vec4 col = Pre(uBg);
	Over(col, Layer(uA1, uB1, uD1, uE1, uH1, uJ1, uK1));
	Over(col, Layer(uA2, uB2, uD2, uE2, uH2, uJ2, uK2));
	Over(col, Layer(uA3, uB3, uD3, uE3, uH3, uJ3, uK3));
	Over(col, Layer(uA4, uB4, uD4, uE4, uH4, uJ4, uK4));
	if (uS.x > 0.5 && uS.y > 0.0 && fd.w > 0.5) {
		float h = 0.5 * uS.y * gU, gap = uS.w > 0.5 ? 0.5 * uW.x * gU + h : 0.0;
		float total = gap + h;
		float x = gD - (uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? total : -total));
		if (uW.y > 0.0) {                              // el ruido se lee en el borde: el grosor no cambia
			vec2 q = fd.yz / max(uW.z * gU, 1.0);
			int s = int(uW.w + 0.5);
			x += uW.y * gU * (Noise(q, s) * 0.7 + Noise(q * 2.3 + 17.0, s + 1) * 0.3);
		}
		float c = clamp(h - abs(abs(x) - gap) + 0.5, 0.0, 1.0) * clamp(2.0 * h, 0.0, 1.0);
		Over(col, Pre(uSc) * c);
	}
	fragColor = TDOutputSwizzle(col);
}
'''

OUTMASK = '''// fillGEN: máscara de la forma.
out vec4 fragColor;
void main() {
	float c = clamp(texelFetch(sTD2DInputs[0], ivec2(gl_FragCoord.xy), 0).x + 0.5, 0.0, 1.0);
	fragColor = TDOutputSwizzle(vec4(c));
}
'''

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def glsl(name, shader, x, y, inputs, unis, fmt):
	g = make(glslTOP, name, x, y)
	for i, s in enumerate(inputs):
		connect(g, i, s)
	d = code(name + '_shader', shader, x, y + 150, 'glsl')
	d.dock = g
	for o in list(g.docked):
		if o is not d:
			o.destroy()
	setpar(g, 'pixeldat', name + '_shader')
	setpar(g, 'outputresolution', 'custom')
	setexpr(g, 'resolutionw', U + 'canvas(parent())[0]')
	setexpr(g, 'resolutionh', U + 'canvas(parent())[1]')
	setpar(g, 'format', fmt)
	g.seq.vec.numBlocks = max(1, len(unis))
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			q = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			q.mode = ParMode.CONSTANT
			q.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)
	return g

U = "op('util').module."
P = 'parent().par.'
idx = lambda par, names_: '{}.index({}{}.eval())'.format(names_, P, par)
rad = lambda par: 'math.radians(' + P + par + ')'
four = lambda par: tuple(P + par + c for c in 'rgba')

code('util', UTIL, 0, 300)
meta = make(tableDAT, 'shape_meta', 175, 300)
if meta.numRows != 2 or meta.numCols != 2:
	meta.clear()
	meta.appendRow(['halfw', 0.5])
	meta.appendRow(['halfh', 0.5])

for n_, x_, y_ in (('text_src', 0, 0), ('text_measure', 0, 450)):
	t = make(textTOP, n_, x_, y_)
	for k_, v_ in (('outputresolution', 'custom'), ('fontautosize', 'nofit'), ('fontsizexunit', 'pixels'), ('keepfontratio', True),
				   ('alignx', 'center'), ('aligny', 'center'), ('alignxmode', 'bbox'), ('alignymode', 'bbox'), ('wordwrap', False),
				   ('borderspace1', 0), ('borderspace2', 0), ('bgalpha', 0), ('fontalpha', 1), ('fontcolorr', 1), ('fontcolorg', 1),
				   ('fontcolorb', 1), ('dispmethod', 'polygon'), ('format', 'rgba8fixed')):
		setpar(t, k_, v_)
m = comp.op('text_measure')
setpar(m, 'resolutionw', 1280)
setpar(m, 'resolutionh', 512)
t = comp.op('text_src')
setexpr(t, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(t, 'resolutionh', U + 'canvas(parent())[1]')
comp.par.Font.menuSource = "me.op('text_src').par.font"
comp.par.Typeface.menuSource = "me.op('text_src').par.typeface"

fe = make(constantTOP, 'empty', -350, -250)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', -175, -125)
inp.par.label = 'Shape'
connect(inp, 0, fe)
sw = make(switchTOP, 'shape_src', 0, -125)
connect(sw, 0, fe)
connect(sw, 1, inp)
setexpr(sw, 'index', "int(parent().par.Source.eval() == 'input')")

ms = glsl('shape_mask', MASK, 200, 0, [t, sw], [
	('uT', (P + 'Size', rad('Rotate'), P + 'Posx', P + 'Posy')),
	('uM', (idx('Source', SRC), idx('Maskfrom', ['alpha', 'luma', 'dark']), P + 'Threshold')),
	('uF', (idx('Figure', FIGS), P + 'Sides', P + 'Inner', P + 'Round')),
], 'mono16float')
setpar(ms, 'inputfiltertype', 'linear')
fl = glsl('field', FIELD, 400, 0, [ms, ms], [('uP', (U + 'passes(parent())',))], 'rgba32float')
setexpr(fl, 'npasses', U + 'passes(parent())')
dp = make(analyzeTOP, 'depth_max', 600, -125)
connect(dp, 0, fl)
setpar(dp, 'op', 'maximum')
setpar(dp, 'analyzechannel', 'independent')
unis = [('uT', (P + 'Posx', P + 'Posy', U + 'extent(parent())[0]', U + 'extent(parent())[1]'))]
for i in range(1, 5):
	F = 'F%d' % i
	unis += [
		('uA%d' % i, ('(1 + %s) * int(%s%son)' % (idx(F + 'type', TYPES), P, F), P + F + 'opacity', P + F + 'margin',
					  'int(%s%salternate)' % (P, F))),
		('uB%d' % i, (idx(F + 'colormode', GRADS), rad(F + 'gradangle'), P + F + 'gradrepeat', P + F + 'gradoffset')),
		('uD%d' % i, (P + F + 'spacing', P + F + 'width', P + F + 'offset', idx(F + 'pattern', PATS))),
		('uE%d' % i, (rad(F + 'angle'), P + F + 'waveamount', P + F + 'wavelength')),
		('uH%d' % i, (P + F + 'bend', P + F + 'bendsize')),
		('uJ%d' % i, four(F + 'colora')), ('uK%d' % i, four(F + 'colorb')),
	]
unis += [
	('uS', ('int(' + P + 'Stroke)', P + 'Strokewidth', idx('Strokealign', ['center', 'inside', 'outside']),
			idx('Strokestyle', ['line', 'double']))),
	('uSc', four('Strokecolor')),
	('uW', (P + 'Strokegap', P + 'Wobble', P + 'Wobblesize', P + 'Wobbleseed')),
	('uBg', four('Bgcolor')),
]
fg = glsl('fill', FILL, 800, 0, [fl, dp], unis, 'rgba8fixed')
om = glsl('mask_out', OUTMASK, 800, -250, [fl], [], 'rgba8fixed')
no = make(nullTOP, 'null_out', 1000, 0)
connect(no, 0, fg)
o1 = make(outTOP, 'out1', 1175, 0)
connect(o1, 0, no)
o1.par.label = 'Image'
o2 = make(outTOP, 'out2', 1175, -250)
connect(o2, 0, om)
o2.par.label = 'Shape Mask'

pe = make(parameterexecuteDAT, 'param_exec', 350, 300)
pe.text = PEXEC
for n_, v_ in (('op', '..'), ('pars', '*'), ('valuechange', True), ('onpulse', False), ('custom', True), ('builtin', False),
			   ('active', True)):
	setpar(pe, n_, v_)
rc = make(constantCHOP, 'canvas_size', 525, 300)
rc.seq.const.numBlocks = 2
for n_, c_ in enumerate('wh'):
	setpar(rc, 'const%dname' % n_, c_)
	setexpr(rc, 'const%dvalue' % n_, U + 'canvas(parent())[%d]' % n_)
ce = make(chopexecuteDAT, 'canvas_exec', 700, 300)
ce.text = RESEXEC
for n_, v_ in (('chop', 'canvas_size'), ('valuechange', True), ('offtoon', False), ('ontooff', False), ('active', True)):
	setpar(ce, n_, v_)

comp.par.opviewer = './out1'
comp.viewer = True
comp.op('util').module.fit_text(comp)
print('build1: hecho')

# gradientGEN — build1: paleta, motor de patrones, 6 salidas y acabado
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Patrones hechos con degradados de una paleta común de 2–4 colores. Cada salida lee la rampa de la paleta a lo
#   largo de una forma (Linear, Radial, Half Circle, Capsule, Box, Diamond, Angular, Wave) dentro de una estructura
#   de celdas (Full, Columns, Rows, Grid, Blocks) y cada celda la varía (desfase, repeticiones, suavidad, giro).
#
#   params (Script TOP 12 × 7, 32f: fila 0 = paleta, acabado y movimiento global, fila k = salida k; solo cocina
#     al cambiar un par)
#     → grad_glsl (GLSL Multi: un color buffer por salida; 4 muestras solo en los bordes; 16f)
#     → por salida k: sel_k (Render Select k − 1) → blur_k → bsw_k (sin Blur: directo) → fin_k (grano + dither,
#       8 bits) → osw_k (Enable off: vacío) → out_k
#   El movimiento (reloj, audio) lo añade build2 sustituyendo las regiones <<uniforms>> y <<motion>> del shader y
#   las funciones motion_* del util: después de re-ejecutar build1, re-ejecutar build2.

comp = me.parent()
VERSION = '1.0.0'
OUTS = [1, 2, 3, 4, 5, 6]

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

# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas, #342).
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

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, rgb):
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAL = [(1.0, 0.239, 0.6), (0.035, 0.42, 0.18), (0.075, 0.039, 0.239), (0.98, 0.93, 0.86)]

pg = page('Palette')
menu(pg, 'Colors', 'Colors', ['2', '3', '4'], ['2', '3', '4'], '3')
for i, c in enumerate(PAL):
	p = color(pg, 'Color%d' % (i + 1), 'Color %d' % (i + 1), c)
	for sub in p.tuplet:
		sub.enableExpr = "int(me.par.Colors.eval()) >= %d" % (i + 1) if i >= 2 else ''
menu(pg, 'Paletteorder', 'Order', ['ramp', 'mirror', 'cycle'],
	 ['Ramp 1→N (cut back to 1)', 'Mirror 1→N→1', 'Cycle 1→N→1 (all colors equal)'], 'mirror')
num(pg, 'f', 'Softness', 'Softness (0 = cut)', 1.0, 0.0, 1.0, (True, True))
num(pg, 'i', 'Steps', 'Steps (0 = continuous)', 0, 0, 16, (True, False))
num(pg, 'f', 'Bias', 'Bias', 0.0, -1.0, 1.0, (True, True))
menu(pg, 'Mixspace', 'Mix Space', ['oklab', 'rgb'], ['OKLab (vivid)', 'RGB'], 'oklab')

SHAPES = ['linear', 'radial', 'halfcircle', 'capsule', 'box', 'diamond', 'angular', 'wave']
SHAPEL = ['Linear', 'Radial', 'Half Circle', 'Capsule', 'Box', 'Diamond', 'Angular', 'Wave']
LAYOUTS = ['full', 'columns', 'rows', 'grid', 'blocks']
LAYOUTL = ['Full', 'Columns', 'Rows', 'Grid', 'Blocks']
OFFM = ['step', 'mirror', 'random', 'wave']
OFFML = ['Step', 'Mirror from Center', 'Random', 'Wave']

def out_page(k, d):
	"""Página Out k; d = defaults propios de esta salida (el resto, los comunes)."""
	P = 'O%d' % k
	g = lambda n, v: d.get(n, v)
	pg = page('Out %d' % k)
	toggle(pg, P + 'enable', 'Enable', g('enable', True))
	menu(pg, P + 'shape', 'Shape', SHAPES, SHAPEL, g('shape', 'linear'))
	num(pg, 'f', P + 'angle', 'Angle', g('angle', 90.0), -180.0, 180.0, (False, False))
	num(pg, 'f', P + 'centerx', 'Center X', 0.0, -1.0, 1.0, (False, False))
	num(pg, 'f', P + 'centery', 'Center Y', 0.0, -1.0, 1.0, (False, False))
	num(pg, 'f', P + 'scale', 'Scale', 1.0, 0.05, 4.0, (True, False))
	num(pg, 'f', P + 'repeat', 'Repeat', g('repeat', 1.0), 0.1, 16.0, (True, False))
	num(pg, 'f', P + 'chirp', 'Chirp', g('chirp', 0.0), -1.0, 1.0, (True, True))
	num(pg, 'f', P + 'phase', 'Phase', 0.0, 0.0, 1.0, (False, False))
	num(pg, 'f', P + 'flow', 'Flow (cycles per bar)', g('flow', 0.0), -4.0, 4.0, (False, False))
	menu(pg, P + 'extend', 'Outside the Shape', ['repeat', 'hold'], ['Repeat', 'Hold End Colors'], g('extend', 'repeat'))
	num(pg, 'f', P + 'waveamount', 'Wave Amount', 0.5, 0.0, 1.0, (True, False))
	num(pg, 'f', P + 'wavefreq', 'Wave Frequency', 2.0, 0.25, 16.0, (True, False))
	menu(pg, P + 'layout', 'Layout', LAYOUTS, LAYOUTL, g('layout', 'columns'))
	num(pg, 'i', P + 'cellsx', 'Columns', g('cellsx', 14), 1, 64, (True, False))
	num(pg, 'i', P + 'cellsy', 'Rows', g('cellsy', 6), 1, 64, (True, False))
	num(pg, 'i', P + 'depth', 'Block Depth', 4, 1, 8, (True, True))
	num(pg, 'i', P + 'seed', 'Seed', g('seed', 1), 0, 999, (True, False))
	num(pg, 'f', P + 'offset', 'Cell Offset', g('offset', 0.07), -1.0, 1.0, (False, False))
	menu(pg, P + 'offsetmode', 'Offset Mode', OFFM, OFFML, g('offsetmode', 'mirror'))
	num(pg, 'f', P + 'repeatvar', 'Repeat Variation', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', P + 'softsweep', 'Softness Sweep', 0.0, -1.0, 1.0, (True, True))
	toggle(pg, P + 'flip', 'Flip Alternate', False)
	toggle(pg, P + 'mirrorx', 'Mirror X', False)
	toggle(pg, P + 'mirrory', 'Mirror Y', False)
	num(pg, 'f', P + 'palshift', 'Palette Shift', g('palshift', 0.0), 0.0, 1.0, (False, False))
	toggle(pg, P + 'invert', 'Invert', False)
	par = lambda n: getattr(comp.par, P + n)
	lay = "me.par.%slayout" % P
	par('angle').enableExpr = "me.par.%sshape != 'radial'" % P
	par('waveamount').enableExpr = par('wavefreq').enableExpr = "me.par.%sshape == 'wave'" % P
	par('cellsx').enableExpr = "%s in ('columns', 'grid')" % lay
	par('cellsy').enableExpr = "%s in ('rows', 'grid')" % lay
	par('depth').enableExpr = "%s == 'blocks'" % lay
	for n in ('offset', 'offsetmode', 'repeatvar', 'softsweep', 'flip'):
		par(n).enableExpr = "%s != 'full'" % lay
	return pg

# Seis patrones distintos de partida (la paleta es común): columnas en espejo, bloques con chirp, cápsulas,
# semicírculos que pasan de corte a suave, rejilla de cajas y escalera de rayas.
OUT_DEFAULTS = {
	1: {'flow': 0.25},
	2: {'layout': 'blocks', 'chirp': 0.6, 'repeat': 4.0, 'offset': 0.0, 'seed': 3},
	3: {'layout': 'columns', 'cellsx': 3, 'shape': 'capsule', 'extend': 'hold', 'offset': 0.33, 'offsetmode': 'step', 'flow': -0.25},
	4: {'layout': 'rows', 'cellsy': 4, 'shape': 'halfcircle', 'angle': -90.0, 'extend': 'hold', 'offset': 0.0, 'palshift': 0.34},
	5: {'layout': 'grid', 'cellsx': 6, 'cellsy': 3, 'shape': 'box', 'repeat': 3.0, 'offset': 0.0, 'flow': 0.125},
	6: {'layout': 'columns', 'cellsx': 9, 'repeat': 2.0, 'chirp': 0.5, 'offset': 0.1, 'offsetmode': 'step', 'flow': 0.5, 'palshift': 0.67},
}
for k in OUTS:
	out_page(k, OUT_DEFAULTS.get(k, {}))

pg = page('Finish')
num(pg, 'i', 'Pixelate', 'Pixelate (px, 0 = off)', 0, 0, 64, (True, False))
num(pg, 'f', 'Blur', 'Blur (px)', 0.0, 0.0, 64.0, (True, False))
num(pg, 'f', 'Grain', 'Grain', 0.15, 0.0, 1.0, (True, False))
num(pg, 'i', 'Grainsize', 'Grain Size (px)', 1, 1, 8, (True, False))

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'gradientGEN · Módulo 41 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/gradientGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Palette', 'Presets'] + ['Out %d' % k for k in range(1, 7)] + ['Motion', 'Audio', 'Tempo', 'Finish', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: lienzo y textura de parámetros
# ---------------------------------------------------------------------------
UTIL = '''# util de gradientGEN: lienzo y textura de parámetros (fila 0 = paleta y acabado, fila k = salida k).
# La lee el Script TOP params: al leer los pars aquí durante su cook, solo recocina cuando cambia uno.
import math

import numpy as np

NOUT = 6
SHAPES = ['linear', 'radial', 'halfcircle', 'capsule', 'box', 'diamond', 'angular', 'wave']
LAYOUTS = ['full', 'columns', 'rows', 'grid', 'blocks']
OFFM = ['step', 'mirror', 'random', 'wave']
ORDERS = ['ramp', 'mirror', 'cycle']


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def ix(comp, name, opts, default=0):
	v = pv(comp, name, None)
	return opts.index(v) if v in opts else default


def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080


def has_out(comp, k):
	return getattr(comp.par, 'O%denable' % k, None) is not None


def out_on(comp, k):
	return bool(pv(comp, 'O%denable' % k, False))


def params(comp):
	a = np.zeros((1 + NOUT, 12, 4), dtype=np.float32)
	ok = pv(comp, 'Mixspace', 'oklab') == 'oklab'
	for i in range(4):
		c = [pv(comp, 'Color%d%s' % (i + 1, ch), 0) for ch in 'rgb']
		a[0, i] = tuple(oklab(c) if ok else c) + (1,)       # ya en el espacio de mezcla (el shader no convierte)
	a[0, 4] = (int(pv(comp, 'Colors', '3')), ix(comp, 'Paletteorder', ORDERS, 1), pv(comp, 'Softness', 1.0), pv(comp, 'Steps', 0))
	a[0, 5] = (pv(comp, 'Bias', 0.0), float(pv(comp, 'Mixspace', 'oklab') == 'oklab'), pv(comp, 'Pixelate', 0), pv(comp, 'Grain', 0.0))
	a[0, 6] = (pv(comp, 'Grainsize', 1), 0, 0, 0)
	a[0, 8:12] = motion_globals(comp)
	for k in range(1, NOUT + 1):
		if not has_out(comp, k):
			continue
		P = 'O%d' % k
		v = lambda n, d=0.0: pv(comp, P + n, d)
		a[k, 0] = (float(v('enable')), ix(comp, P + 'shape', SHAPES), math.radians(v('angle')), v('scale', 1.0))
		a[k, 1] = (v('centerx'), v('centery'), v('repeat', 1.0), v('chirp'))
		a[k, 2] = (v('phase'), ix(comp, P + 'layout', LAYOUTS), v('cellsx', 1), v('cellsy', 1))
		a[k, 3] = (v('depth', 4), v('seed', 0), v('offset'), ix(comp, P + 'offsetmode', OFFM))
		a[k, 4] = (v('repeatvar'), v('softsweep'), float(v('flip')), float(v('mirrorx')))
		a[k, 5] = (float(v('mirrory')), v('palshift'), float(v('invert')), float(v('extend', 'repeat') == 'hold'))
		a[k, 6] = (v('waveamount', 0.5), v('wavefreq', 2.0), 0, 0)
		a[k, 7] = motion_row(comp, k)
	return a


def oklab(c):
	c = np.clip(np.array(c, dtype=np.float64), 0, 1)
	lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
	M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
				   [0.0883024619, 0.2817188376, 0.6299787005]])
	M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
				   [0.0259040371, 0.7827717662, -0.8086757660]])
	return list(M2 @ np.cbrt(M1 @ lin))


def motion_row(comp, k):
	"""Texel 7 de cada salida: Flow (ciclos de la rampa por compás de 4 beats)."""
	return (pv(comp, 'O%dflow' % k, 0.0), 0.0, 0.0, 0.0)


def motion_globals(comp):
	"""Texels 8–11 de la fila 0: movimiento común y audio (build2 la redefine). Sin build2: quieto."""
	return np.zeros((4, 4), dtype=np.float32)
'''
ut = make(textDAT, 'util', 0, 300)
ut.par.language = 'python'
ut.text = UTIL

PCB = '''# params (Script TOP): textura de parámetros desde util.params (solo cocina al cambiar un par que lee).
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	scriptOp.copyNumpyArray(comp.op('util').module.params(comp))
	return
'''
pcb = make(textDAT, 'params_callbacks', 0, 150)
pcb.par.language = 'python'
pcb.text = PCB
pt = make(scriptTOP, 'params', 0, 0)
for d in list(pt.docked):
	if d is not pcb:
		d.destroy()
setpar(pt, 'callbacks', 'params_callbacks')
setpar(pt, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 3. Shader de patrones
# ---------------------------------------------------------------------------
GRAD = '''// gradientGEN: patrones de degradados. Entrada 0 = params (texelFetch(texel, fila); fila 0 = paleta, k = salida k).
// Por píxel y salida: celda (layout) → coordenada de la forma t → chirp, repeticiones, desfase de la celda → posición
// en la paleta u (Ramp / Mirror / Cycle, Invert, Bias, Steps) → color (mezcla con Softness en OKLab o RGB).
// 1 muestra por píxel (los cortes se suavizan lo justo con el ancho del píxel) y 4 solo donde la posición en la
// paleta salta (bordes de celda, vuelta de la rampa, Steps, rayas finas); con Pixelate, una por bloque.
#define PI 3.14159265
// <<uniforms
// uniforms>>

vec4 P(int t, int row) { return texelFetch(sTD2DInputs[0], ivec2(t, row), 0); }

uint pcg(uint v) {
	uint s = v * 747796405u + 2891336453u;
	uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
	return (w >> 22u) ^ w;
}
float h01(uint v) { return float(pcg(v)) * (1.0 / 4294967295.0); }

vec3 lin2srgb(vec3 c) { c = max(c, 0.0); return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
vec3 oklab2lin(vec3 c) {
	vec3 lms = vec3(c.x + 0.3963377774 * c.y + 0.2158037573 * c.z,
					c.x - 0.1055613458 * c.y - 0.0638541728 * c.z,
					c.x - 0.0894841775 * c.y - 1.2914855480 * c.z);
	lms = lms * lms * lms;
	return vec3( 4.0767416621 * lms.x - 3.3077115913 * lms.y + 0.2309699292 * lms.z,
				-1.2684380046 * lms.x + 2.6097574011 * lms.y - 0.3413193965 * lms.z,
				-0.0041960863 * lms.x - 0.7034186147 * lms.y + 1.7076147010 * lms.z);
}

// Bloques: subdivisión guillotina por hash (cada nodo decide con su propio hash: coherente en todo el bloque).
void blocks(vec2 uv, vec2 vres, float depth, float seed, out vec2 lo, out vec2 hi, out uint id) {
	lo = vec2(0.0); hi = vec2(1.0);
	uint h = pcg(uint(seed) + 12345u);
	int D = int(depth + 0.5);
	for (int l = 0; l < 8; l++) {
		if (l >= D) break;
		if (l >= 2 && h01(h ^ 0x9e3779b9u) < 0.22) break;     // algunos bloques se quedan grandes
		vec2 sz = (hi - lo) * vres;
		bool sx = sz.x > sz.y;
		if (h01(h + 0x51u) < 0.25) sx = !sx;
		float m = mix(0.3, 0.7, h01(h * 3u + 0x7fu));
		uint child;
		if (sx) { float c = mix(lo.x, hi.x, m); if (uv.x < c) { hi.x = c; child = 0u; } else { lo.x = c; child = 1u; } }
		else    { float c = mix(lo.y, hi.y, m); if (uv.y < c) { hi.y = c; child = 0u; } else { lo.y = c; child = 1u; } }
		h = pcg(h * 2u + child + 1u);
	}
	id = h;
}

// Datos comunes, leídos una vez por píxel en main (las funciones de movimiento de build2 también los usan).
vec3 gC[4];        // paleta en el espacio de mezcla
int gN, gOrd;      // nº de colores, Order
float gShift;      // Palette Shift + Palette Cycle de la salida que se está pintando (en colores)
vec4 gPal, gFin, gG8, gG9, gG10, gG11;

vec3 palCyc(float x) {
	float fx = floor(x);
	int j0 = ((int(fx) % gN) + gN) % gN;
	return mix(gC[j0], gC[(j0 + 1) % gN], x - fx);
}

// Posición en el camino de la paleta X (tramo i0 = floor(X), f = fract(X)) y suavidad sc → color. El tramo se
// recorre por la paleta cíclica desplazada gShift colores: al rotar, cada punto pasa de un color al siguiente (como
// mucho 2 colores mezclados). w = ancho de un píxel en X: suaviza el corte lo justo para que no tenga dientes.
vec3 colAt(vec2 v, float w) {
	float i0 = floor(v.x), f = v.x - i0;
	f = clamp((f - 0.5 + 1e-4) / max(v.y, w) + 0.5, 0.0, 1.0);    // empate exacto (Steps) → el siguiente color
	return palCyc(i0 + f + gShift);
}

// <<motion   (build2 sustituye esta región por el movimiento a tempo y el audio)
float flowPhase(int o, vec4 m) { return 0.0; }
float cellMotion(int o, float kv, float kn) { return 0.0; }
float repMotion(int o) { return 1.0; }
float palMotion(int o, vec4 m) { return 0.0; }
float softMotion(int o, vec4 m) { return 0.0; }
float waveMotion(int o, vec4 m) { return 0.0; }
float rerollSeed(int o, out float gm) { gm = 1.0; return 0.0; }
// motion>>

struct OutP { vec4 a0, a1, a2, a3, a4, a5, a6, a7; };

// Una muestra: (X, suavidad de la celda). X = posición continua en el camino de la paleta (0 … N − 1; Cycle: 0 … N).
vec2 sampleOut(int o, vec2 px, vec2 res, OutP p) {
	vec4 a0 = p.a0, a1 = p.a1, a2 = p.a2, a3 = p.a3, a4 = p.a4, a5 = p.a5, a6 = p.a6, a7 = p.a7;
	vec2 uv = px / res;
	vec2 vres = res;
	if (a4.w > 0.5) { uv.x = abs(uv.x - 0.5) * 2.0; vres.x *= 0.5; }
	if (a5.x > 0.5) { uv.y = abs(uv.y - 0.5) * 2.0; vres.y *= 0.5; }
	int lay = int(a2.y + 0.5);
	float seed = a3.y;
	float nx = 1.0, ny = 1.0, ci = 0.0, cj = 0.0;
	vec2 lo = vec2(0.0), hi = vec2(1.0);
	if (lay == 1 || lay == 3) { nx = max(1.0, floor(a2.z + 0.5)); ci = clamp(floor(uv.x * nx), 0.0, nx - 1.0); lo.x = ci / nx; hi.x = (ci + 1.0) / nx; }
	if (lay == 2 || lay == 3) { ny = max(1.0, floor(a2.w + 0.5)); cj = clamp(floor(uv.y * ny), 0.0, ny - 1.0); lo.y = cj / ny; hi.y = (cj + 1.0) / ny; }
	uint cid = uint(ci) + uint(cj) * 1031u + uint(seed) * 7919u;
	float kv = ci + cj, kn = nx + ny - 1.0;
	float km = abs(ci - (nx - 1.0) * 0.5) + abs(cj - (ny - 1.0) * 0.5);
	float knorm = kn > 1.0 ? kv / (kn - 1.0) : 0.5;
	float par = mod(ci + cj, 2.0);
	if (lay == 4) {
		blocks(uv, vres, a3.x, seed, lo, hi, cid);
		vec2 cc = (lo + hi) * 0.5;
		float nb = exp2(floor(a3.x * 0.5));
		kv = (cc.x + cc.y) * nb; kn = 2.0 * nb;
		km = (abs(cc.x - 0.5) + abs(cc.y - 0.5)) * 2.0 * nb;
		knorm = (cc.x + cc.y) * 0.5;
		par = float(cid & 1u);
	}
	// variación por celda
	int om = int(a3.w + 0.5);
	float kk = om == 0 ? kv : om == 1 ? km : om == 2 ? h01(cid * 3u + 11u) * kn : sin(kv / max(kn, 1.0) * 2.0 * PI) * kn / (2.0 * PI);
	float ph = a2.x + a3.z * kk + flowPhase(o, a7) + cellMotion(o, kv, kn);
	float rep = max(a1.z, 0.01) * repMotion(o);
	if (a4.x > 0.0) rep *= exp2(floor(h01(cid * 5u + 7u) * (1.0 + 4.0 * a4.x)));
	float sc = clamp(gPal.z + softMotion(o, a7) + a4.y * (knorm * 2.0 - 1.0), 0.0, 1.0);
	bool flip = a4.z > 0.5 && par > 0.5;
	// forma en px de la celda
	vec2 csz = (hi - lo) * vres;
	vec2 cen = lo + (hi - lo) * (0.5 + 0.5 * a1.xy);
	vec2 q = (uv - cen) * vres;
	vec2 d = vec2(cos(a0.z), sin(a0.z)), n = vec2(-d.y, d.x);
	float s = max(a0.w, 0.01);
	float L = abs(d.x) * csz.x + abs(d.y) * csz.y, Lp = abs(n.x) * csz.x + abs(n.y) * csz.y;
	vec2 qr = vec2(dot(q, d), dot(q, n));
	int sh = int(a0.y + 0.5);
	float t;
	if (sh == 0) t = qr.x / (L * s) + 0.5;
	else if (sh == 1) t = length(q) / (0.5 * min(csz.x, csz.y) * s);
	else if (sh == 2) t = length(q + d * L * 0.5) / (L * s);
	else if (sh == 3) { float R = 0.5 * Lp; float hl = max(0.0, 0.5 * L - R); t = length(q - d * clamp(qr.x, -hl, hl)) / (R * s); }
	else if (sh == 4) t = max(abs(qr.x) / (0.5 * csz.x), abs(qr.y) / (0.5 * csz.y)) / s;
	else if (sh == 5) t = (abs(qr.x) / (0.5 * csz.x) + abs(qr.y) / (0.5 * csz.y)) / s;
	else if (sh == 6) t = fract(atan(qr.y, qr.x) / (2.0 * PI) + 0.5);
	else t = qr.x / (L * s) + 0.5 + a6.x * 0.25 * sin(2.0 * PI * (a6.y * qr.y / Lp + waveMotion(o, a7)));
	if (flip) t = 1.0 - t;
	// chirp (las repeticiones se aprietan hacia un extremo), repeticiones y desfase
	float c = a1.w, tc = t;
	if (c > 0.0) tc = sign(t) * pow(abs(t), 1.0 + 4.0 * c);
	else if (c < 0.0) tc = 1.0 - sign(1.0 - t) * pow(abs(1.0 - t), 1.0 - 4.0 * c);
	if (a5.w > 0.5) tc = clamp(tc, 0.0, 0.99999);
	float g = tc * rep + ph;
	float u = gOrd == 1 ? 1.0 - abs(fract(g) * 2.0 - 1.0) : fract(g);
	if (a5.z > 0.5) u = 1.0 - u;
	u = clamp(u, 0.0, 1.0);
	if (gFin.x != 0.0) u = pow(u, exp2(gFin.x * 1.5));
	if (gPal.w >= 2.0) u = min(floor(u * gPal.w) / (gPal.w - 1.0), 1.0);
	return vec2(u * float(gOrd == 2 ? gN : gN - 1), sc);
}

// Color de una submuestra (sin suavizado de píxel); con Reroll + Glide funde el patrón anterior (semilla − 1).
vec3 sub(int o, vec2 px, vec2 res, OutP q, OutP q0, float gm) {
	vec3 c = colAt(sampleOut(o, px, res, q), 0.0);
	if (gm < 1.0) c = mix(colAt(sampleOut(o, px, res, q0), 0.0), c, gm);
	return c;
}

vec4 render(int o) {
	vec2 res = uTDOutputInfo.res.zw;
	OutP p = OutP(P(0, o), P(1, o), P(2, o), P(3, o), P(4, o), P(5, o), P(6, o), P(7, o));
	if (p.a0.x < 0.5) return vec4(0.0, 0.0, 0.0, 1.0);
	gShift = (p.a5.y + palMotion(o, p.a7)) * float(gN);
	vec2 px = vUV.st * res;
	float pix = gFin.z;
	bool pixel = pix >= 1.5;
	if (pixel) px = (floor(px / pix) + 0.5) * pix;
	float gm;
	float so = rerollSeed(o, gm);
	OutP q = p, q0 = p;
	q.a3.y += so;
	q0.a3.y += so - 1.0;
	vec2 v = sampleOut(o, px, res, q);
	vec2 v0 = gm < 1.0 ? sampleOut(o, px, res, q0) : v;
	// ancho de un píxel en X: en un degradado o un corte suave es pequeño (se suaviza el corte lo justo); > 0,5 = salto
	// (borde de celda, vuelta de la rampa, Steps, rayas más finas que un píxel) → 4 muestras solo ahí.
	float w = pixel ? 0.0 : fwidth(v.x), w0 = pixel ? 0.0 : fwidth(v0.x);
	vec3 col;
	if (max(w, w0) > 0.5) {
		col = 0.25 * (sub(o, px + vec2( 0.375,  0.125), res, q, q0, gm) + sub(o, px + vec2(-0.125,  0.375), res, q, q0, gm)
					+ sub(o, px + vec2(-0.375, -0.125), res, q, q0, gm) + sub(o, px + vec2( 0.125, -0.375), res, q, q0, gm));
	} else {
		col = colAt(v, w);
		if (gm < 1.0) col = mix(colAt(v0, w0), col, gm);
	}
	if (gFin.y > 0.5) col = lin2srgb(oklab2lin(col));
	return vec4(clamp(col, 0.0, 1.0), 1.0);
}

// Una salida por color buffer (las apagadas salen al momento: no gastan).
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragColor1;
layout(location = 2) out vec4 fragColor2;
layout(location = 3) out vec4 fragColor3;
layout(location = 4) out vec4 fragColor4;
layout(location = 5) out vec4 fragColor5;
void main() {
	gPal = P(4, 0); gFin = P(5, 0);
	gG8 = P(8, 0); gG9 = P(9, 0); gG10 = P(10, 0); gG11 = P(11, 0);
	gN = clamp(int(gPal.x + 0.5), 2, 4);
	gOrd = int(gPal.y + 0.5);
	for (int i = 0; i < 4; i++) gC[i] = P(i, 0).rgb;     // ya en el espacio de mezcla (util.params)
	fragColor  = TDOutputSwizzle(render(1));
	fragColor1 = TDOutputSwizzle(render(2));
	fragColor2 = TDOutputSwizzle(render(3));
	fragColor3 = TDOutputSwizzle(render(4));
	fragColor4 = TDOutputSwizzle(render(5));
	fragColor5 = TDOutputSwizzle(render(6));
}
'''

FIN = '''// gradientGEN: acabado por salida. Grano (luminancia, a su tamaño en px) + dither de 1/255 (sin bandas en 8 bits).
uniform vec4 uG;    // grano, tamaño (px), semilla, salida
out vec4 fragColor;
uint pcg(uint v) {
	uint s = v * 747796405u + 2891336453u;
	uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
	return (w >> 22u) ^ w;
}
float h01(uint v) { return float(pcg(v)) * (1.0 / 4294967295.0); }
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	uvec2 g = uvec2(floor(gl_FragCoord.xy / max(uG.y, 1.0)));
	uint base = uint(uG.z) * 2654435761u + uint(uG.w) * 97u;
	float n = h01(g.x * 73856093u ^ g.y * 19349663u ^ base) - 0.5;
	uvec2 p = uvec2(gl_FragCoord.xy);
	float dt = h01(p.x * 83492791u ^ p.y * 2971215073u ^ base ^ 0x5bd1e995u) - h01(p.x * 1597334677u ^ p.y * 3812015801u ^ base);
	c.rgb += n * uG.x * 0.35 + dt / 255.0;
	fragColor = TDOutputSwizzle(vec4(clamp(c.rgb, 0.0, 1.0), 1.0));
}
'''

def docked_shader(g, name, txt, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = txt
	d.dock = g
	return d

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = max(1, len(unis))
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pvv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pvv.mode = ParMode.CONSTANT
			pvv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def clean_docked(g, keep):
	for d in list(g.docked):
		if d not in keep:
			d.destroy()

U = "op('util').module."
gg = make(glslmultiTOP, 'grad_glsl', 350, 0)
connect(gg, 0, pt)
gsh = comp.op('grad_glsl_shader')
if gsh is None or not gsh.text.startswith('// gradientGEN: patrones'):
	gsh = docked_shader(gg, 'grad_glsl_shader', GRAD, 350, 150)
else:                                           # build2 sustituye las regiones <<…>>: build1 rehace el texto entero
	gsh.text = GRAD
	gsh.dock = gg
setpar(gg, 'pixeldat', 'grad_glsl_shader')
setpar(gg, 'computedat', '')
setpar(gg, 'outputresolution', 'custom')
setexpr(gg, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(gg, 'resolutionh', U + 'canvas(parent())[1]')
setpar(gg, 'format', 'rgba16float')
setpar(gg, 'inputfiltertype', 'nearest')
setpar(gg, 'numcolorbufs', len(OUTS))
glsl_uniforms(gg, [])
setpar(gg, 'vec0name', '')
clean_docked(gg, [gsh])

fsh = make(textDAT, 'fin_shader', 1050, 300)
fsh.par.language = 'glsl'
fsh.text = FIN

blank = make(constantTOP, 'blank', 1225, 150)
setpar(blank, 'outputresolution', 'custom')
setpar(blank, 'resolutionw', 16)
setpar(blank, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(blank, ch, 0.0)

def out_chain(k):
	y = -(k - 1) * 150
	sel = make(renderselectTOP, 'sel_%d' % k, 525, y)
	setpar(sel, 'top', 'grad_glsl')
	setpar(sel, 'bufferindex', k - 1)
	bl = make(blurTOP, 'blur_%d' % k, 700, y)
	connect(bl, 0, sel)
	setexpr(bl, 'size', 'parent().par.Blur')
	setpar(bl, 'type', 'gaussian')
	setpar(bl, 'extend', 'mirror')
	bs = make(switchTOP, 'bsw_%d' % k, 875, y)
	connect(bs, 0, sel)
	connect(bs, 1, bl)
	setexpr(bs, 'index', '1 if parent().par.Blur > 0 else 0')
	fn = make(glslTOP, 'fin_%d' % k, 1050, y)
	connect(fn, 0, bs)
	setpar(fn, 'pixeldat', 'fin_shader')
	setpar(fn, 'format', 'rgba8fixed')
	glsl_uniforms(fn, [('uG', ('parent().par.Grain', 'parent().par.Grainsize', '0', str(k)))])
	clean_docked(fn, [])
	osw = make(switchTOP, 'osw_%d' % k, 1225, y)
	connect(osw, 0, blank)
	connect(osw, 1, fn)
	setexpr(osw, 'index', "1 if %sout_on(parent(), %d) else 0" % (U, k))
	o = make(outTOP, 'out%d' % k, 1400, y)
	connect(o, 0, osw)
	o.par.label = 'Pattern %d' % k
	return o

for k in OUTS:
	out_chain(k)

if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
pt.cook(force=True)
print('build1: hecho (salidas %s; re-ejecutar build2 si existe)' % OUTS)

# transformFX — build5 (1.1): Repeat Path (formas), zona visible animable y página Coverage. Hasta 128 copias.
# Ejecutar DENTRO del COMP después de build1 → build2 → build3 (sobre una 1.0 basta con este). Idempotente; conserva
# el panel. Re-ejecutar build1, build2 o build3 obliga a re-ejecutar este. build5.py = build5_src.py + transform.glsl
# (assemble5.py).
#
#   path_in → path_pts (256 puntos a distancias iguales) → uPath ;  perm_in → perm_pts → uPerm (Coverage al azar)

comp = me.parent()
VERSION = '1.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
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

g = comp.op('transform')
util = comp.op('util')
choreo = comp.op('choreo')
if g is None or util is None or choreo is None or 'def phase(comp)' not in util.text:
	raise Exception('build5: ejecuta antes build1, build2 y build3')

# ---------------------------------------------------------------------------
# 1. Parámetros (se añaden; nada se destruye)
# ---------------------------------------------------------------------------
def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def add(pg, kind, name, label, default, lo=None, hi=None, clamp=(False, False), items=None, section=False):
	p = getattr(comp.par, name, None)
	if p is None:
		f = {'float': pg.appendFloat, 'int': pg.appendInt, 'menu': pg.appendMenu, 'toggle': pg.appendToggle}[kind]
		p = f(name, label=label)[0]
		if items:
			p.menuNames, p.menuLabels = items
		if lo is not None:
			p.normMin, p.normMax = lo, hi
			p.clampMin, p.clampMax = clamp
			if clamp[0]:
				p.min = lo
			if clamp[1]:
				p.max = hi
		p.default = p.val = default
	p.startSection = section
	return p

EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
LOW, BOTH = (True, False), (True, True)

rp = comp.par.Repeat
if 'path' not in rp.menuNames:
	cur = rp.eval()
	rp.menuNames, rp.menuLabels = list(rp.menuNames) + ['path'], list(rp.menuLabels) + ['Path']
	rp.val = cur

pg = page('Repeat')
add(pg, 'menu', 'Pathshape', 'Path Shape', 'wave', items=(['wave', 'zigzag', 'lissajous', 'polygon', 'star', 'rose', 'heart'],
	['Wave', 'Zigzag', 'Lissajous', 'Polygon', 'Star', 'Rose', 'Heart']), section=True)
add(pg, 'float', 'Pathsize', 'Path Size', 0.8, 0.0, 2.0, LOW)
add(pg, 'float', 'Pathamp', 'Path Amplitude', 0.4, 0.0, 1.0)
add(pg, 'float', 'Pathfreq', 'Path Frequency (X)', 2.0, 0.0, 8.0, LOW)
add(pg, 'int', 'Pathfreqy', 'Frequency Y (Lissajous)', 3, 1, 8, LOW)
add(pg, 'int', 'Pathsides', 'Sides / Points / Petals', 5, 2, 12, LOW)
add(pg, 'float', 'Pathphase', 'Shape Phase', 0.0, 0.0, 1.0)

add(pg, 'float', 'Zonestart', 'Visible Start', 0.0, 0.0, 1.0, section=True)
add(pg, 'float', 'Zonelength', 'Visible Length', 1.0, 0.0, 1.0, BOTH)
add(pg, 'int', 'Zonesegments', 'Visible Segments', 1, 1, 12, LOW)
add(pg, 'float', 'Zonesoft', 'Visible Soft Edge', 0.3, 0.0, 1.0, BOTH)
add(pg, 'toggle', 'Zonefit', 'Fit Copies In Zone', False)
add(pg, 'menu', 'Zonemode', 'Visible Animate', 'off', items=(['off', 'slide', 'draw', 'pingpong'],
	['Off', 'Slide', 'Draw', 'Ping-Pong']))
add(pg, 'menu', 'Zoneevery', 'Animate Every (beats)', '4', items=EV)

pg = page('Coverage')
add(pg, 'float', 'Coverage', 'Coverage', 1.0, 0.0, 1.0, BOTH)
add(pg, 'menu', 'Covorder', 'Order', 'index',
	items=(['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'],
		   ['In Order', 'Reverse', 'Middle Out', 'Ends In', 'Left to Right', 'Top to Bottom', 'From Screen Center', 'Random']))
add(pg, 'menu', 'Covtrans', 'Transition', 'scale', items=(['cut', 'fade', 'scale'], ['Cut', 'Fade', 'Scale']))
add(pg, 'float', 'Covsoft', 'Softness', 0.1, 0.0, 1.0, BOTH)
add(pg, 'menu', 'Covsource', 'Source', 'manual', items=(['manual', 'build', 'pulse', 'audio'],
	['Manual', 'Beat Build', 'Beat Pulse', 'Audio Level']), section=True)
add(pg, 'menu', 'Covevery', 'Source Every (beats)', '4', items=EV)
add(pg, 'menu', 'Covshuffle', 'Reshuffle (Random)', 'off', items=(['off', 'beat', 'hit'], ['Off', 'Beats', 'Audio Hit']),
	section=True)
add(pg, 'menu', 'Covshevery', 'Reshuffle Every (beats)', '1', items=EV)
add(pg, 'int', 'Covseed', 'Random Seed', 1, 0, 999, LOW)

add(page('Motion'), 'float', 'Pathflow', 'Shape Flow (cycles/beat)', 0.0, -2.0, 2.0)

p = comp.par.Copies
p.max = 128
p.normMax = 128

def when(names, expr):
	for n in names:
		comp.par[n].enableExpr = expr

R = "me.par.Repeat.eval() in "
LOOP = "('radial', 'line', 'spiral', 'path')"
when(('Copies', 'Copysize'), R + "('radial', 'line', 'spiral', 'scatter', 'path')")
when(('Angle', 'Phase', 'Flow', 'Repeatspin'), R + LOOP)
when(('Orient',), R + "('radial', 'spiral', 'path')")
when(('Pathshape', 'Pathsize'), R + "('path',)")
S_ = R + "('path',) and me.par.Pathshape.eval() in "
when(('Pathamp',), S_ + "('wave', 'zigzag', 'star', 'rose')")
when(('Pathfreq',), S_ + "('wave', 'zigzag', 'lissajous')")
when(('Pathfreqy',), S_ + "('lissajous',)")
when(('Pathsides',), S_ + "('polygon', 'star', 'rose')")
when(('Pathphase', 'Pathflow'), S_ + "('wave', 'zigzag', 'lissajous')")
when(('Zonestart', 'Zonelength', 'Zonesegments', 'Zonesoft', 'Zonefit', 'Zonemode'), R + LOOP)
when(('Zoneevery',), R + LOOP + " and me.par.Zonemode != 'off'")
when(('Coverage', 'Covorder', 'Covtrans', 'Covsource'), "me.par.Repeat != 'none'")
when(('Covsoft',), "me.par.Repeat != 'none' and me.par.Covtrans != 'cut'")
when(('Covevery',), "me.par.Repeat != 'none' and me.par.Covsource.eval() in ('build', 'pulse')")
when(('Covshuffle', 'Covseed'), "me.par.Repeat != 'none' and me.par.Covorder == 'random'")
when(('Covshevery',), "me.par.Repeat != 'none' and me.par.Covorder == 'random' and me.par.Covshuffle != 'off'")

# ---------------------------------------------------------------------------
# 2. util y poses
# ---------------------------------------------------------------------------
UTIL11 = '''# ---- 1.1: Path, zona visible y Coverage ----
LOOPS = ('radial', 'line', 'spiral', 'path')

def phase_turn(comp):
	# vueltas completas de Phase + Flow: cada copia conserva su identidad al correr
	v = val(comp, 'Phase')
	f = comp.par.Flow.eval()
	if f:
		v += f * beats(comp)
	return int(math.floor(v)) % 4096

def shape_phase(comp):
	if comp.par.Repeat.eval() != 'path':
		return 0.0
	v = comp.par.Pathphase.eval()
	f = comp.par.Pathflow.eval()
	return (v + f * beats(comp)) % 1.0 if f else v

def zone(comp):
	# (inicio, largo, tramos, borde suave) de la zona visible
	if comp.par.Repeat.eval() not in LOOPS:
		return 0.0, 1.0, 1, 0.0
	start = comp.par.Zonestart.eval()
	length = min(max(comp.par.Zonelength.eval(), 0.0), 1.0)
	seg = max(int(comp.par.Zonesegments.eval()), 1)
	mode = comp.par.Zonemode.eval()
	if mode != 'off':
		b = beats(comp) / max(float(comp.par.Zoneevery.eval()), 0.0625)
		if mode == 'slide':
			start += b % 1.0
		elif mode == 'draw':                       # se dibuja en la primera mitad y se borra en la segunda
			x = b % 1.0
			if x < 0.5:
				length *= smooth(x * 2.0)
			else:
				e = smooth(x * 2.0 - 1.0)
				start += length * e / seg
				length *= 1.0 - e
		else:
			start += (1.0 - length) / seg * smooth(1.0 - abs(b % 2.0 - 1.0))
	return start % 1.0, length, seg, comp.par.Zonesoft.eval()

def coverage(comp):
	# (cantidad, orden, entrada, suavidad)
	if comp.par.Repeat.eval() == 'none':
		return 1.0, 0, 2, 0.0
	amt = comp.par.Coverage.eval()
	src = comp.par.Covsource.eval()
	if src == 'build':
		x = (beats(comp) / max(float(comp.par.Covevery.eval()), 0.0625)) % 1.0
		amt *= min(x / 0.875, 1.0)
	elif src == 'pulse':
		ph = event(comp, comp.par.Covevery.eval(), False)[1]
		amt *= max(1.0 - ph, 0.0) ** 2
	elif src == 'audio' and am(comp).hits_live(comp):
		amt *= am(comp).band(comp, 'full')
	order = ['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'].index(comp.par.Covorder.eval())
	trans = ['cut', 'fade', 'scale'].index(comp.par.Covtrans.eval())
	return amt, order, trans, comp.par.Covsoft.eval()

def cov_n(comp):
	if comp.par.Repeat.eval() in ('grid', 'brick'):
		return max(int(comp.par.Columns.eval()), 1) * max(int(comp.par.Rows.eval()), 1)
	return min(max(int(comp.par.Copies.eval()), 1), 128)

def cov_seed(comp):
	if comp.par.Covorder.eval() != 'random' or comp.par.Repeat.eval() == 'none':
		return 0
	seed = int(comp.par.Covseed.eval())
	mode = comp.par.Covshuffle.eval()
	if mode != 'off':
		k = event(comp, comp.par.Covshevery.eval(), mode == 'hit')[0]
		seed = seed * 100003 + int(k) % 100000
	return seed % 16000000
'''
MARK = '# ---- 1.1:'
t = util.text
if MARK in t:                                  # solo su bloque: lo que venga detrás de otra marca se conserva
	head, tail = t.split(MARK, 1)
	i = tail.find('\n# ---- ', 1)
	t = head + (tail[i + 1:] if i >= 0 else '')
util.text = t.rstrip() + '\n\n' + UTIL11

t = choreo.text
if "'Coverage'" not in t:
	if "'Repeat', 'Per Copy'" in t:
		choreo.text = t.replace("'Repeat', 'Per Copy'", "'Repeat', 'Coverage', 'Per Copy'")
	else:
		print('build5: AVISO, no encontré POSE_PAGES: las poses no guardan Coverage')

# ---------------------------------------------------------------------------
# 3. Forma y permutación (solo cocinan al cambiar su entrada)
# ---------------------------------------------------------------------------
PATH_CB = '''# path_pts: la forma de Repeat = Path como 256 puntos a distancias iguales (medios lados cortos) y su tangente
import math
import numpy as np

N, DENSE = 256, 4096

def contour(shape, fx, fy, amp, sides, phase, ax, ay):
	# (x, y, abierta) de la forma, en sentido horario desde arriba
	u = np.linspace(0.0, 1.0, DENSE + 1)
	a = u * 2.0 * math.pi
	if shape in (0, 1):                                 # onda y zigzag: de lado a lado
		w = fx * u + phase
		y = np.sin(2.0 * math.pi * w) if shape == 0 else 1.0 - 4.0 * np.abs((w + 0.25) % 1.0 - 0.5)
		return (u * 2.0 - 1.0) * ax, y * amp * ay, True
	if shape == 2:
		kx, ky = max(int(round(fx)), 1), max(int(round(fy)), 1)
		return np.sin(a * kx), np.sin(a * ky + phase * 2.0 * math.pi), False
	if shape in (3, 4):                                 # polígono y estrella: vértices
		n = max(int(sides), 2 if shape == 4 else 3)
		m = n if shape == 3 else n * 2
		va = math.pi / 2.0 - 2.0 * math.pi * np.arange(m + 1) / m
		r = np.ones(m + 1)
		if shape == 4:
			r[1::2] = max(1.0 - amp, 0.05)
		k = np.linspace(0.0, 1.0, m + 1)
		return np.interp(u, k, r * np.cos(va)), np.interp(u, k, r * np.sin(va)), False
	if shape == 5:                                      # rosa: un lóbulo por pétalo
		n = max(int(sides), 1)
		d = min(max(amp * 2.0, 0.0), 1.0)
		r = 1.0 - d + d * np.abs(np.cos(a * n * 0.5))
		return r * np.sin(a), r * np.cos(a), False
	x = 16.0 * np.sin(a) ** 3                           # corazón
	y = 13.0 * np.cos(a) - 5.0 * np.cos(2 * a) - 2.0 * np.cos(3 * a) - np.cos(4 * a)
	return x / 16.0, (y + 2.5) / 16.0, False

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.inputs[0]
	v = {ch.name: float(ch[0]) for ch in c.chans()}
	x, y, open_ = contour(int(v['shape']), v['fx'], v['fy'], v['amp'], v['sides'], v['phase'], v['ax'], v['ay'])
	s = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))))
	total = max(s[-1], 1e-6)
	q = np.linspace(0.0, total, N) if open_ else np.arange(N) * total / N
	px, py = np.interp(q, s, x), np.interp(q, s, y)
	e = total / N * 0.5
	if open_:
		a, b = np.clip(q - e, 0.0, total), np.clip(q + e, 0.0, total)
	else:
		a, b = (q - e) % total, (q + e) % total
	tx, ty = np.interp(b, s, x) - np.interp(a, s, x), np.interp(b, s, y) - np.interp(a, s, y)
	l = np.maximum(np.hypot(tx, ty), 1e-9)
	scriptOp.clear()
	scriptOp.numSamples = N
	for name, arr in (('x', px), ('y', py), ('tx', tx / l), ('ty', ty / l)):
		scriptOp.appendChan(name).vals = arr.tolist()
	return
'''
PERM_CB = '''# perm_pts: puesto de cada copia cuando Coverage va al azar (permutación exacta de n según la semilla)
import numpy as np

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.inputs[0]
	n, seed = max(int(c['n'][0]), 1), int(c['seed'][0])
	p = np.random.RandomState(seed).permutation(n).astype(float)[:256]
	out = np.zeros(256)
	out[:len(p)] = p
	scriptOp.clear()
	scriptOp.numSamples = 256
	scriptOp.appendChan('rank').vals = out.tolist()
	return
'''

def script_chop(name, cb_name, code, src, x, y):
	d = make(textDAT, cb_name, x, y + 150)
	d.par.language = 'python'
	d.text = code
	o = make(scriptCHOP, name, x, y)
	dflt = o.par.callbacks.eval()
	setpar(o, 'callbacks', cb_name)
	if dflt is not None and dflt != d and dflt.name.startswith(name):
		dflt.destroy()
	if not o.inputConnectors[0].connections:
		o.inputConnectors[0].connect(src)
	return o

def const_chop(name, chans, x, y):
	o = make(constantCHOP, name, x, y)
	o.seq.const.numBlocks = len(chans)
	for i, (cn, expr) in enumerate(chans):
		setpar(o, 'const%dname' % i, cn)
		setexpr(o, 'const%dvalue' % i, expr)
	return o

U = "op('util').module."
P = 'parent().par.'
CANVAS = U + 'canvas(parent())'
pin = const_chop('path_in', (
	('shape', "['wave', 'zigzag', 'lissajous', 'polygon', 'star', 'rose', 'heart'].index(%sPathshape.eval())" % P),
	('fx', P + 'Pathfreq'), ('fy', P + 'Pathfreqy'), ('amp', P + 'Pathamp'), ('sides', P + 'Pathsides'),
	('phase', U + 'shape_phase(parent())'),
	('ax', '%s[0] / max(min(%s), 1)' % (CANVAS, CANVAS)), ('ay', '1.0')), -1000, -450)
path = script_chop('path_pts', 'path_callbacks', PATH_CB, pin, -825, -450)
perm_in = const_chop('perm_in', (('n', U + 'cov_n(parent())'), ('seed', U + 'cov_seed(parent())')), -1000, -750)
perm = script_chop('perm_pts', 'perm_callbacks', PERM_CB, perm_in, -825, -750)

# ---------------------------------------------------------------------------
# 4. Shader y uniforms
# ---------------------------------------------------------------------------
SHADER = '''// transform: por píxel, hacia atrás. Vista -> simetría -> qué copia lo cubre -> variación de esa copia
// -> imagen en su ventana. Entradas: 0 = imagen, 1 = imagen B (sin cable = la 0), 2 = espectro (64 x 1).
// Coordenadas en px con el origen en el centro del lienzo.
out vec4 fragColor;
uniform vec4 uImg;    // fit (0 fill, 1 fit, 2 stretch, 3 native), escala, stretch x, stretch y
uniform vec4 uPos;    // posición x, y (medias ventanas), giro (rad), fuera de la imagen (0 transp, 1 hold, 2 repeat, 3 mirror)
uniform vec4 uAnc;    // ancla x, y, flip x (+-1), flip y (+-1)
uniform vec4 uCrop;   // izquierda, derecha, abajo, arriba
uniform vec4 uScroll; // scroll x, y (vueltas), activo, -
uniform vec4 uView;   // zoom, pan x, pan y, giro (rad)
uniform vec4 uSym;    // modo (0 no, 1 x, 2 y, 3 quad, 4 kaleido), segmentos, ángulo (rad), otro lado
uniform vec4 uSymC;   // centro x, y
uniform vec4 uRep;    // modo (0 no, 1 grid, 2 brick, 3 radial, 4 line, 5 spiral, 6 scatter, 7 path), columnas, filas, gap
uniform vec4 uRep2;   // desplazamiento de ladrillo, espejo alterno (0 no, 1 col, 2 filas, 3 ambos), copias, tamaño
uniform vec4 uRep3;   // radio, separación, ángulo (rad), arco (rad)
uniform vec4 uRep4;   // orientar, giro por copia (rad), escala final, fade
uniform vec4 uRep5;   // vueltas, fase, semilla, nº de vuelta de la fase (identidad de la copia)
uniform vec4 uGrad;   // orden (0 índice, 1 x, 2 y, 3 centro, 4 azar), tono final (rad), -, -
uniform vec4 uTint;   // color final, a = cantidad
uniform vec4 uAlt;    // alternas: flip (0 no, 1 x, 2 y, 3 ambos), giro (rad), escala, imagen B (0 no, 1 alternas, 2 azar, 3 mitad)
uniform vec4 uWave;   // modo (0 no, 1 beats, 2 golpe, 3 seno), fase (intervalos), reparto, caída
uniform vec4 uWaveA;  // escala, giro (rad), x, y
uniform vec4 uWaveB;  // atenuar las demás, tono (rad), -, -
uniform vec4 uSpec;   // activo, escala, altura, giro (rad)
uniform vec4 uSpecB;  // subir, fade, graves al centro, -
uniform vec4 uBg;
uniform vec4 uDly;    // retraso por copia (intervalos entre la primera y la última), suavidad del Step, Pulse a las copias
uniform vec4 uStep;   // (0 no, 1 beats, 2 golpe), nº de disparo, intervalos desde él, ángulo (rad)
uniform vec4 uPul;    // (0 no, 1 beats, 2 golpe), intervalos desde el disparo, caída, tamaño
uniform vec4 uFlp;    // (0 no, 1 beats, 2 golpe), intervalos desde el disparo, volteo ahora y antes (1 x, 2 y, 3 ambos)
uniform vec4 uSpace;  // modo (0 no, 1 polar, 2 túnel, 3 Droste), vueltas alrededor, espejo en la costura, hueco
uniform vec4 uSpace2; // profundidad del túnel, escala Droste, forma (0 rect, 1 círculo), torsión (rad)
uniform vec4 uSpace3; // centro x, y, giro (rad), avance
uniform vec4 uTilt;   // inclinación x, y (rad), ángulo de cámara (rad), plano (0 solo, 1 repetir, 2 espejo)
uniform vec4 uWarp;   // onda x, onda y, frecuencia, remolino (rad)
uniform vec4 uWarp2;  // onda circular, su frecuencia, fase 0..1, atenuar la lejanía

uniform vec4 uPathB;  // tamaño de la forma, abierta, -, -
uniform vec4 uZone;   // zona visible: inicio, largo, tramos, borde suave
uniform vec4 uZoneB;  // copias dentro de la zona, -, -, -
uniform vec4 uCov;    // coverage, orden (0 índice, 1 revés, 2 del medio, 3 de los extremos, 4 x, 5 arriba-abajo, 6 centro, 7 azar), entrada (0 corte, 1 fundido, 2 escala), suavidad
uniform vec4 uPath[256];   // forma a distancias iguales: x, y (medios lados cortos), tangente x, y
uniform float uPerm[256];  // Coverage al azar: puesto de cada copia

const float TAU = 6.28318530718;
vec2 res;

struct Var { float scale; float rot; float height; vec2 off; vec2 flip; float alpha; float hue; float tint; bool b; vec4 img; };

mat2 Rot(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

float Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16;
	return float(x & 0xFFFFFFu) / 16777216.0;
}

// El disparo visto con retraso d: (nº, intervalos desde él, 0..1)
vec2 Late(float mode, float k, float ph, float d)
{
	float a = ph - d;
	if (a < 0.0) return vec2(k - 1.0, mode > 1.5 ? 1.0 : fract(a));
	return vec2(k, min(a, 1.0));
}

// Lo que distingue a una copia: u = su puesto 0..1 en el orden, alt = copia alterna, hr = azar propio.
Var Vary(float u, bool alt, float hr)
{
	Var v;
	v.scale = mix(1.0, uRep4.z, u);
	v.alpha = 1.0 - uRep4.w * u;
	v.hue = uGrad.y * u;
	v.tint = uTint.a * u;
	v.rot = 0.0;
	v.height = 1.0;
	v.off = vec2(0.0);
	v.flip = vec2(1.0);
	v.img = vec4(0.0, 1.0, 1.0, 1.0);                    // dentro de la ventana: giro, escala, volteo
	int ib = int(uAlt.w + 0.5);
	v.b = (ib == 1 && alt) || (ib == 2 && hr < 0.5) || (ib == 3 && u > 0.5);
	if (alt)
	{
		int f = int(uAlt.x + 0.5);
		if (f == 1 || f == 3) v.flip.x = -1.0;
		if (f == 2 || f == 3) v.flip.y = -1.0;
		v.rot += uAlt.y;
		v.scale *= uAlt.z;
	}
	int wave = int(uWave.x + 0.5);
	if (wave > 0)                                        // una ola que recorre las copias
	{
		float d = uWave.y - u * uWave.z;
		float e;
		if (wave == 3) e = 0.5 - 0.5 * cos(TAU * d);
		else
		{
			if (wave == 1) d = fract(d);
			e = d < 0.0 ? 0.0 : max(1.0 - d / max(uWave.w, 0.02), 0.0);
			e *= e;
		}
		v.scale *= max(1.0 + uWaveA.x * e, 0.0);
		v.rot += uWaveA.y * e;
		v.off += uWaveA.zw * e;
		v.alpha *= 1.0 - uWaveB.x * (1.0 - e);
		v.hue += uWaveB.y * e;
	}
	float late = u * uDly.x;                             // Step, Pulse y Flip llegan más tarde a cada copia
	if (uStep.x > 0.5)
	{
		vec2 e = Late(uStep.x, uStep.y, uStep.z, late);
		float t = uDly.y > 0.0 ? smoothstep(0.0, uDly.y, e.y) : 1.0;
		v.img.x += uStep.w * (e.x - 1.0 + t);
	}
	if (uPul.x > 0.5)
	{
		float ph = Late(uPul.x, 0.0, uPul.y, late).y;
		float e = max(1.0 - ph / uPul.z, 0.0);
		float f = max(1.0 + uPul.w * e * e, 0.0);
		if (uDly.z > 0.5) v.scale *= f;
		else v.img.y *= f;
	}
	if (uFlp.x > 0.5)
	{
		int f = int((Late(uFlp.x, 1.0, uFlp.y, late).x > 0.5 ? uFlp.z : uFlp.w) + 0.5);
		if (f == 1 || f == 3) v.img.z = -1.0;
		if (f == 2 || f == 3) v.img.w = -1.0;
	}
	if (uSpec.x > 0.5)                                   // cada copia, su frecuencia
	{
		float s = uSpecB.z > 0.5 ? abs(u * 2.0 - 1.0) : u;
		float lv = textureLod(sTD2DInputs[2], vec2((s * 63.0 + 0.5) / 64.0, 0.5), 0.0).r;
		v.scale *= max(1.0 + uSpec.y * lv, 0.0);
		v.height = mix(1.0, lv, uSpec.z);
		v.rot += uSpec.w * lv;
		v.off.y += uSpecB.x * lv;
		v.alpha *= mix(1.0, lv, uSpecB.y);
	}
	return v;
}

// La imagen en una ventana de semiejes half (px). k = px de salida por unidad de la ventana.
vec4 Window(vec2 local, vec2 half_, float k, bool b, vec4 im)
{
	vec2 m = clamp((half_ - abs(local)) * k + 0.5, 0.0, 1.0);
	float mask = m.x * m.y;
	if (mask <= 0.0) return vec4(0.0);

	vec2 inres = b ? uTD2DInfos[1].res.zw : uTD2DInfos[0].res.zw;
	int fit = int(uImg.x + 0.5);
	vec2 win = half_ * 2.0;
	vec2 sc = win / inres;
	if (fit == 0) sc = vec2(max(sc.x, sc.y));
	else if (fit == 1) sc = vec2(min(sc.x, sc.y));
	else if (fit == 3) sc = vec2(1.0);
	vec2 size = inres * sc * uImg.y * im.y * uImg.zw;
	if (size.x < 1e-3 || size.y < 1e-3) return vec4(0.0);

	int edge = int(uPos.w + 0.5);
	vec2 q = local - uPos.xy * half_;
	bool scroll = uScroll.z > 0.5 && (uRep.x < 0.5 || uRep.x > 2.5);   // en Grid / Brick se mueve la rejilla
	if (scroll && edge < 2)
	{
		vec2 per = win + size;                     // sale por un lado y entra por el otro
		q = mod(q - uScroll.xy * per + per * 0.5, per) - per * 0.5;
	}
	vec2 A = uAnc.xy * size * 0.5;
	vec2 i = Rot(-(uPos.z + im.x)) * (q - A) + A;
	vec2 uv = i / size * uAnc.zw * im.zw + 0.5;

	vec2 lo = uCrop.xz;
	vec2 span = vec2(1.0 - uCrop.y, 1.0 - uCrop.w) - lo;
	if (span.x <= 1e-4 || span.y <= 1e-4) return vec4(0.0);
	vec2 cuv = (uv - lo) / span;
	if (scroll && edge >= 2) cuv -= uScroll.xy;
	if (edge == 0)
	{
		vec2 d = clamp(min(cuv, 1.0 - cuv) * span * size * k + 0.5, 0.0, 1.0);
		mask *= d.x * d.y;
		if (mask <= 0.0) return vec4(0.0);
		cuv = clamp(cuv, 0.0, 1.0);
	}
	else if (edge == 1) cuv = clamp(cuv, 0.0, 1.0);
	else if (edge == 2) cuv = fract(cuv);
	else cuv = 1.0 - abs(mod(cuv, 2.0) - 1.0);

	vec2 half_texel = 0.5 / inres;
	vec2 suv = clamp(lo + cuv * span, lo + half_texel, lo + span - half_texel);
	vec2 texels = inres / (size * k);              // téxeles por píxel de salida (mipmap al reducir)
	float lod = max(log2(max(texels.x, texels.y)), 0.0);
	if (lod < 0.01) lod = 0.0;
	vec4 s = b ? textureLod(sTD2DInputs[1], suv, lod) : textureLod(sTD2DInputs[0], suv, lod);
	return s * mask;
}

// Una copia: d = píxel respecto a su centro, th = su giro, k = px de salida por unidad.
vec4 Copy(vec2 d, vec2 half_, float th, float k, Var v)
{
	if (v.scale <= 1e-4 || v.alpha <= 0.0 || v.height <= 1e-3) return vec4(0.0);
	vec2 q = Rot(-(th + v.rot)) * (d - v.off * half_) / v.scale * v.flip;
	if (v.height != 1.0) q.y = (q.y + half_.y) / v.height - half_.y;     // crece desde su base
	vec4 c = Window(q, half_, k * v.scale, v.b, v.img);
	if (c.a <= 0.0 && c.r + c.g + c.b <= 0.0) return vec4(0.0);
	if (v.hue != 0.0)
	{
		const vec3 g = vec3(0.57735027);
		float cs = cos(v.hue), sn = sin(v.hue);
		c.rgb = clamp(c.rgb * cs + cross(g, c.rgb) * sn + g * dot(g, c.rgb) * (1.0 - cs), 0.0, c.a);
	}
	c.rgb = mix(c.rgb, uTint.rgb * c.a, v.tint);
	return c * v.alpha;
}

float Order(int order, float index, vec2 c, float hr)
{
	if (order == 1) return clamp(c.x / res.x + 0.5, 0.0, 1.0);
	if (order == 2) return clamp(c.y / res.y + 0.5, 0.0, 1.0);
	if (order == 3) return clamp(length(c) / (0.5 * length(res)), 0.0, 1.0);
	if (order == 4) return hr;
	return clamp(index, 0.0, 1.0);
}

float Tri(float x) { return 1.0 - abs(mod(x, 2.0) - 1.0); }

// Punto de la forma en s (0..1)
vec4 PathAt(float s)
{
	bool open = uPathB.y > 0.5;
	float f = open ? clamp(s, 0.0, 1.0) * 255.0 : fract(s) * 256.0;
	int i = min(int(f), 255);
	int j = open ? min(i + 1, 255) : (i + 1) % 256;
	return mix(uPath[i], uPath[j], f - floor(f));
}

// Zona visible: q = sitio de la copia a lo largo del recorrido (0..1)
float Zone(float q)
{
	float len = clamp(uZone.y, 0.0, 1.0);
	if (len >= 0.9999) return 1.0;
	float w = fract((q - uZone.x) * max(uZone.z, 1.0) + 1e-5);
	if (w >= len) return 0.0;
	float e = uZone.w * len * 0.5;
	return e > 1e-4 ? clamp(min(w, len - w) / e, 0.0, 1.0) : 1.0;
}

// Coverage: i = puesto de la copia en la secuencia, n = cuántas hay, c = dónde está
float Cover(int i, int n, vec2 c)
{
	float amt = clamp(uCov.x, 0.0, 1.0);
	if (amt >= 0.9999) return 1.0;
	if (amt <= 1e-4) return 0.0;
	float last = float(n - 1);
	int order = int(uCov.y + 0.5);
	float r = float(i);
	if (order == 1) r = last - r;
	else if (order == 2) r = abs(r * 2.0 - last);
	else if (order == 3) r = last - abs(r * 2.0 - last);
	else if (order == 4) r = clamp(c.x / res.x + 0.5, 0.0, 1.0) * last;
	else if (order == 5) r = clamp(0.5 - c.y / res.y, 0.0, 1.0) * last;
	else if (order == 6) r = clamp(length(c) / (0.5 * length(res)), 0.0, 1.0) * last;
	else if (order == 7) r = uPerm[((i % n) + n) % n % 256];
	if (uCov.z < 0.5) return r + 0.5 < amt * float(n) ? 1.0 : 0.0;
	float k = max(uCov.w * float(n), 1.0);
	return clamp((amt * (last + k) - r) / k, 0.0, 1.0);
}

// La zona y el Coverage sobre una copia; false = no se ve
bool Show(inout Var v, float zone, float cov)
{
	if (zone <= 0.0 || cov <= 0.0) return false;
	v.scale *= zone;
	int trans = int(uCov.z + 0.5);
	if (trans == 1) v.alpha *= cov;
	else v.scale *= cov;
	return true;
}

// Vista -> ondas -> inclinación -> espacio -> plano. p: del lienzo a la composición;
// k: px de salida por unidad de composición (para el antialias y el mipmap); a: opacidad que queda.
bool Place(inout vec2 p, inout float k, inout float a, out float inner)
{
	inner = 0.0;                                   // Droste: escala de la copia interior
	float S = min(res.x, res.y) * 0.5;
	float ph = TAU * uWarp2.z;

	// ondas
	if (uWarp.x != 0.0 || uWarp.y != 0.0)
	{
		vec2 w = vec2(sin(TAU * p.y / res.y * uWarp.z + ph), sin(TAU * p.x / res.x * uWarp.z + ph));
		p += uWarp.xy * w * S * 0.25;
	}
	if (uWarp2.x != 0.0)
	{
		float r = max(length(p), 1e-3);
		p *= 1.0 + uWarp2.x * S * 0.15 * sin(TAU * r / S * uWarp2.y * 0.5 - ph) / r;
	}
	if (uWarp.w != 0.0)
	{
		float fall = clamp(1.0 - length(p) / (0.5 * length(res)), 0.0, 1.0);
		p = Rot(uWarp.w * fall * fall) * p;
	}

	// inclinación: el lienzo es un plano visto por una cámara con perspectiva
	if (uTilt.x != 0.0 || uTilt.y != 0.0)
	{
		float dist = res.y * 0.5 / tan(clamp(uTilt.z, 0.1, 2.6) * 0.5);
		float cx = cos(uTilt.x), sx = sin(uTilt.x), cy = cos(uTilt.y), sy = sin(uTilt.y);
		vec3 ex = vec3(cy, 0.0, -sy);
		vec3 ey = vec3(sy * sx, cx, cy * sx);
		vec3 n = cross(ex, ey);
		vec3 o = vec3(0.0, 0.0, dist);
		vec3 dir = vec3(p, -dist);
		float den = dot(dir, n);
		float t = den < -1e-4 ? -dot(o, n) / den : -1.0;
		vec3 hit = o + max(t, 0.0) * dir;
		vec2 q = vec2(dot(hit, ex), dot(hit, ey));
		float foot = sqrt(length(dFdx(q)) * length(dFdy(q)));
		float base = sqrt(length(dFdx(p)) * length(dFdy(p)));
		k *= base / max(foot, 1e-5);
		p = q;
		if (t <= 0.0 || t > 40.0) return false;
		a *= mix(1.0, clamp(2.0 - t, 0.0, 1.0), uWarp2.w);
	}

	// espacio
	int space = int(uSpace.x + 0.5);
	if (space > 0)
	{
		vec2 c = uSpace3.xy * res * 0.5;
		vec2 q = p - c;
		float r = max(length(q), 0.5);
		if (space == 3)                                   // Droste: la composición dentro de sí misma
		{
			float s = clamp(uSpace2.y, 0.05, 0.95);
			vec2 h = res * 0.5;
			float n = uSpace2.z > 0.5 ? r / S : max(abs(q.x) / h.x, abs(q.y) / h.y);
			n = max(n, 1e-4);
			float lv = log(n) / log(s);
			float f = fract(lv - uSpace3.w);
			float m = pow(s, f) / n;
			q = Rot(uSpace3.z + uSpace2.w * (lv - uSpace3.w)) * q * m;
			k /= m;
			p = q + c;
			inner = s;
		}
		else
		{
			float around = max(uSpace.y, 1.0);
			float u = (atan(q.x, q.y) + uSpace3.z) / TAU + 0.5;
			float t = u * around;
			bool mirror = uSpace.z > 0.5;
			t = mirror ? Tri(t * 2.0) : fract(t);
			float dx = res.x * around * (mirror ? 2.0 : 1.0) / (TAU * r);
			float y, dy;
			if (space == 1)                               // polar: la imagen enrollada en un disco
			{
				float hole = clamp(uSpace.w, 0.0, 0.95);
				float rr = (r / S - hole) / (1.0 - hole);
				if (rr < 0.0 || rr > 1.0) return false;
				if (uSpace3.w != 0.0) rr = fract(rr - uSpace3.w);
				y = (rr - 0.5) * res.y;
				dy = res.y / ((1.0 - hole) * S);
			}
			else                                          // túnel: la profundidad es 1 / radio
			{
				float depth = max(uSpace2.x, 0.01) * S * 0.5;
				y = (Tri(depth / r + uSpace3.w) - 0.5) * res.y;
				dy = res.y * depth / (r * r);
				float near = smoothstep(uSpace.w * 0.6, uSpace.w * 0.6 + 0.5, r / S);
				a *= mix(1.0, near, uWarp2.w);
				if (r / S < uSpace.w) return false;
			}
			k /= max(sqrt(dx * dy), 1e-4);
			p = vec2((t - 0.5) * res.x, y);
		}
	}

	int tile = int(uTilt.w + 0.5);
	if (tile == 1) p = mod(p + res * 0.5, res) - res * 0.5;
	else if (tile == 2) p = vec2(Tri(p.x / res.x + 0.5), Tri(p.y / res.y + 0.5)) * res - res * 0.5;
	return true;
}

// La composición (simetría + copias) en el punto p, sin fondo. k: px de salida por unidad.
vec4 Compose(vec2 p, float k)
{
	float S = min(res.x, res.y) * 0.5;

	// 2. Simetría
	int sym = int(uSym.x + 0.5);
	if (sym > 0)
	{
		vec2 c = uSymC.xy * res * 0.5;
		vec2 q = Rot(-uSym.z) * (p - c);
		float side = uSym.w > 0.5 ? -1.0 : 1.0;
		if (sym == 1 || sym == 3) q.x = -side * abs(q.x);
		if (sym == 2 || sym == 3) q.y = side * abs(q.y);
		if (sym == 4)
		{
			float seg = TAU / max(uSym.y, 2.0);
			float a = mod(atan(q.y, q.x), seg);
			if (a > seg * 0.5) a = seg - a;
			if (uSym.w > 0.5) a += seg * 0.5;
			q = length(q) * vec2(cos(a), sin(a));
		}
		p = Rot(uSym.z) * q + c;
	}

	// 3. Copias
	int rep = int(uRep.x + 0.5);
	int order = int(uGrad.x + 0.5);
	uint seed = uint(uRep5.z) * 1009u;
	vec4 col = vec4(0.0);
	if (rep == 0)
		col = Copy(p, res * 0.5, 0.0, k, Vary(0.0, false, 1.0));
	else if (rep <= 2)
	{
		vec2 n = max(floor(uRep.yz + 0.5), vec2(1.0));
		vec2 cell = res / n;
		vec2 shift = uScroll.z > 0.5 ? uScroll.xy * cell : vec2(0.0);
		vec2 g = p + res * 0.5 - shift;
		float row = floor(g.y / cell.y);
		if (rep == 2)
		{
			float off = uRep2.x * cell.x * mod(row, 2.0);
			g.x -= off;
			shift.x += off;
		}
		float column = floor(g.x / cell.x);
		vec2 centre = (vec2(column, row) + 0.5) * cell;
		vec2 local = g - centre;
		int mir = int(uRep2.y + 0.5);
		if ((mir == 1 || mir == 3) && mod(column, 2.0) > 0.5) local.x = -local.x;
		if ((mir == 2 || mir == 3) && mod(row, 2.0) > 0.5) local.y = -local.y;
		vec2 sc = centre + shift - res * 0.5;           // dónde está la celda en el lienzo
		vec2 at = clamp(floor((sc + res * 0.5) / cell), vec2(0.0), n - 1.0);
		float count = n.x * n.y;
		float hr = Hash(seed + uint(int(column) + 4096) * 7919u + uint(int(row) + 4096) * 104729u);
		float u = Order(order, ((n.y - 1.0 - at.y) * n.x + at.x) / max(count - 1.0, 1.0), sc, hr);
		bool alt = mod(column + row, 2.0) > 0.5;
		Var v = Vary(u, alt, hr);
		int seat = int((n.y - 1.0 - at.y) * n.x + at.x);
		if (Show(v, 1.0, Cover(seat, int(count), sc)))
			col = Copy(local, cell * 0.5 * (1.0 - uRep.w), uRep4.y * u * (count - 1.0), k, v);
	}
	else
	{
		int N = clamp(int(uRep2.z + 0.5), 1, 128);
		vec2 inres = uTD2DInfos[0].res.zw;
		float fit = min(res.x / inres.x, res.y / inres.y);
		vec2 half0 = inres * fit * 0.5 * uRep2.w;    // ventana con la proporción de la imagen
		if (half0.x < 0.5 || half0.y < 0.5) N = 0;
		float reach = length(half0) + 1.0;
		for (int j = 0; j < N; j++)                  // en orden: las siguientes quedan encima
		{
			float t = float(j) + (rep == 6 ? 0.0 : fract(uRep5.y));
			int id = rep == 6 ? j : j - int(uRep5.w);
			vec2 c = vec2(0.0);
			float th = uRep4.y * t;
			// sitio en el recorrido y zona visible (Radial, Line, Spiral, Path)
			float zone = 1.0;
			if (rep != 6)
			{
				bool mid = rep == 4 || (rep == 7 && uPathB.y > 0.5);
				float q = (t + (mid ? 0.5 : 0.0)) / float(N);
				if (uZoneB.x > 0.5)                       // todas las copias dentro de la zona
				{
					float seg = max(uZone.z, 1.0);
					float part = q * seg;
					float w = fract(part);
					float len = clamp(uZone.y, 0.0, 1.0);
					float e = uZone.w * 0.5;
					if (len <= 1e-4) zone = 0.0;
					else if (len < 0.9999 && e > 1e-4) zone = clamp(min(w, 1.0 - w) / e, 0.0, 1.0);
					q = uZone.x + (floor(part) + w * len) / seg;
					t = q * float(N) - (mid ? 0.5 : 0.0);  // Radial, Line y Spiral la colocan con t
				}
				else zone = Zone(q);
				if (zone <= 0.0) continue;
			}
			if (rep == 3)
			{
				float a = uRep3.z + (uRep3.w > TAU - 0.001 ? -TAU * t / float(N)
					: uRep3.w * (0.5 - t / float(max(N - 1, 1))));
				c = uRep3.x * S * vec2(-sin(a), cos(a));
				if (uRep4.x > 0.5) th += a;
			}
			else if (rep == 4)
				c = uRep3.y * S * 2.0 * (t - float(N - 1) * 0.5) * vec2(cos(uRep3.z), sin(uRep3.z));
			else if (rep == 5)
			{
				float w = t / float(N);
				float a = uRep3.z - TAU * uRep5.x * w;
				c = uRep3.x * S * w * vec2(-sin(a), cos(a));
				if (uRep4.x > 0.5) th += a;
			}
			else if (rep == 7)
			{
				float q = (t + (uPathB.y > 0.5 ? 0.5 : 0.0)) / float(N);
				vec4 pt = PathAt(q);
				c = Rot(uRep3.z) * pt.xy * uPathB.x * S;
				if (uRep4.x > 0.5) th += uRep3.z + atan(pt.w, pt.z);
			}
			else
			{
				uint h = seed + uint(j) * 7919u;
				c = (vec2(Hash(h + 1u), Hash(h + 2u)) * 2.0 - 1.0) * uRep3.x * res * 0.5;
				th = uRep4.y * (Hash(h + 3u) * 2.0 - 1.0) * 4.0;
			}
			float hr = Hash(seed + uint(id + 8192) * 15485863u);
			float u = Order(order, t / float(max(N - 1, 1)), c, hr);
			Var v = Vary(u, (id & 1) != 0, hr);
			int order7 = int(uCov.y + 0.5);
			if (!Show(v, zone, Cover(order7 == 7 ? id : j, N, c))) continue;
			vec2 d = p - c;
			float far = reach * v.scale * max(2.0 * v.height - 1.0, 1.0) + length(v.off * half0);
			if (dot(d, d) > far * far) continue;
			vec4 s = Copy(d, half0, th, k, v);
			col = s + col * (1.0 - s.a);
		}
	}
	return col;
}

void main()
{
	res = uTDOutputInfo.res.zw;
	float S = min(res.x, res.y) * 0.5;
	vec2 p = gl_FragCoord.xy - res * 0.5;

	// 1. Vista
	float zoom = max(uView.x, 1e-4);
	p = Rot(-uView.w) * (p - uView.yz * res * 0.5) / zoom;
	float k = zoom, seen = 1.0;
	float inner;
	vec4 col = vec4(0.0);
	if (Place(p, k, seen, inner))
	{
		col = Compose(p, k);
		if (inner > 0.0)                               // Droste: detrás, las copias mayores (se ven si hay hueco)
		{
			vec2 c = uSpace3.xy * res * 0.5;
			float m = 1.0;
			for (int i = 0; i < 3 && col.a < 0.996; i++)
			{
				m *= inner;
				col += Compose(c + (p - c) * m, k / m) * (1.0 - col.a);
			}
		}
	}

	col *= seen;
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	fragColor = TDOutputSwizzle(col + bg * (1.0 - col.a));
}
'''
comp.op('transform_shader').text = SHADER

names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
for n in ('uPathB', 'uZone', 'uZoneB', 'uCov'):
	if n not in names:
		names.append(n)
g.seq.vec.numBlocks = len(names)
for n in ('uPathB', 'uZone', 'uZoneB', 'uCov'):
	setpar(g, 'vec%dname' % names.index(n), n)

def uni(name, cn, expr):
	setexpr(g, 'vec%dvalue%s' % (names.index(name), cn), expr)

setexpr(g, 'vec%dvaluex' % names.index('uRep'),
		"['none', 'grid', 'brick', 'radial', 'line', 'spiral', 'scatter', 'path'].index(%sRepeat.eval())" % P)
uni('uRep5', 'w', U + 'phase_turn(parent())')
uni('uPathB', 'x', P + 'Pathsize')
uni('uPathB', 'y', "1 if %sPathshape.eval() in ('wave', 'zigzag') else 0" % P)
# Python solo cuando algo se anima; quieto, los pares directos
for cn, i, par in (('x', 0, 'Zonestart'), ('y', 1, 'Zonelength')):
	uni('uZone', cn, "%s%s if %sZonemode.eval() == 'off' else %szone(parent())[%d]" % (P, par, P, U, i))
uni('uZone', 'z', P + 'Zonesegments')
uni('uZone', 'w', P + 'Zonesoft')
uni('uCov', 'x', "%sCoverage if %sCovsource.eval() == 'manual' else %scoverage(parent())[0]" % (P, P, U))
uni('uCov', 'y', "['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'].index(%sCovorder.eval())" % P)
uni('uCov', 'z', "['cut', 'fade', 'scale'].index(%sCovtrans.eval())" % P)
uni('uCov', 'w', P + 'Covsoft')
uni('uZoneB', 'x', P + 'Zonefit')

g.seq.array.numBlocks = 2
for i, (n, typ, chop) in enumerate((('uPath', 'vec4', 'path_pts'), ('uPerm', 'float', 'perm_pts'))):
	setpar(g, 'array%dname' % i, n)
	setpar(g, 'array%dtype' % i, typ)
	setpar(g, 'array%dchop' % i, chop)
	setpar(g, 'array%darraytype' % i, 'uniformarray')

# ---------------------------------------------------------------------------
# 5. Modulate (destinos nuevos), versión y orden de páginas
# ---------------------------------------------------------------------------
TGT = [(n.lower(), lab, n) for n, lab in (
	('Scale', 'Transform · Scale'), ('Rotate', 'Transform · Rotate'), ('Posx', 'Transform · Position X'),
	('Posy', 'Transform · Position Y'), ('Viewzoom', 'View · Zoom'), ('Viewrotate', 'View · Rotate'),
	('Copysize', 'Repeat · Copy Size'), ('Radius', 'Repeat · Radius'), ('Gap', 'Repeat · Gap'),
	('Symangle', 'Symmetry · Axis Angle'), ('Phase', 'Repeat · Phase'))]
am = comp.op('audiomod').module
am.install(comp, {
	'auto_targets': True, 'input': 'in2', 'targets': TGT,
	'int_ok': ('Columns', 'Rows', 'Copies', 'Segments', 'Spacerepeat', 'Pathsides', 'Zonesegments'),
	'no_pages': ('Motion', 'Live'), 'no_pars': ('Seed', 'Covseed'),
	'defaults': ['scale', 'rotate', 'viewzoom', 'copysize', 'posx', 'gap'], 'pos': (-600, 1000)})
am.relink(comp)

p = comp.par.Version
p.readOnly = False
p.val = p.default = VERSION
p.readOnly = True

order = ['Transform', 'View', 'Space', 'Warp', 'Symmetry', 'Repeat', 'Coverage', 'Per Copy', 'Wave', 'Spectrum', 'Motion',
		 'Live', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)
print('build5: hecho')

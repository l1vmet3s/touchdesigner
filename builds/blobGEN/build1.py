# blobGEN — build1: motor (esqueletos, campo de distancia, aspecto básico) y Mutate
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Formas líquidas / tribales: gusanos (esqueletos de 16 puntos) con grosor que respira, extremos en gota o en
#   punta, espinas que salen del cuerpo y gotas sueltas con cola; todo se funde con una unión suave (Melt).
#
#   poses (Script TOP 20 × 56, 32f: por fila una cadena, por texel (lado A, lado B); solo cocina al cambiar un par
#     o al mutar) → skel_glsl (47 × 56, 32f: curva Catmull-Rom de cada cadena, posición y radio + caja de la cadena
#     en la columna 46) → field_glsl (distancia con signo, a Full / Half / Quarter, 16f) → look_glsl (borde a resolución
#     de salida, premultiplicado) → null_out → out1
#   rates → speed_time → null_time (Cook Always): reloj, bamboleo, ondulado y respiración integrados (sin saltos al
#   cambiar las velocidades). mstate: t0 de la última mutación. Mutate (pulso) → util.mutate.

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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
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
pg = page('Shape')
num(pg, 'i', 'Seed', 'Seed', 1, 0, 999)
num(pg, 'i', 'Worms', 'Worms', 5, 0, 12, (True, True))
num(pg, 'f', 'Length', 'Length', 1.0, 0.3, 2.0)
num(pg, 'f', 'Curl', 'Curl', 0.7, 0.0, 2.5)
num(pg, 'f', 'Spread', 'Spread', 0.7, 0.2, 1.2)
num(pg, 'f', 'Compact', 'Compact', 0.7, 0.0, 1.0, (True, True))
num(pg, 'f', 'Thickness', 'Thickness', 0.12, 0.0, 0.3)
num(pg, 'f', 'Thickvar', 'Thickness Var', 0.35, 0.0, 1.0, (True, True))
num(pg, 'f', 'Dropends', 'Drop Ends', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Spikes', 'Spikes', 1.3, 0.3, 3.0)
num(pg, 'f', 'Bulge', 'Bulge', 0.3, 0.0, 1.0)
num(pg, 'f', 'Bulgespeed', 'Bulge Speed', 0.8, 0.0, 4.0, (False, False))
num(pg, 'f', 'Melt', 'Melt', 0.25, 0.0, 0.5)
num(pg, 'i', 'Thorns', 'Thorns per Worm', 1, 0, 3, (True, True))
num(pg, 'f', 'Thornchance', 'Thorn Chance', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Thornlength', 'Thorn Length', 1.0, 0.2, 2.5)
num(pg, 'i', 'Drops', 'Drops', 2, 0, 8, (True, True))
num(pg, 'f', 'Dropsize', 'Drop Size', 1.0, 0.0, 3.0)
num(pg, 'f', 'Droptail', 'Drop Tail', 1.0, 0.0, 2.5)

pg = page('Motion')
num(pg, 'f', 'Wobble', 'Wobble', 1.0, 0.0, 4.0)
num(pg, 'f', 'Wobblespeed', 'Wobble Speed', 1.0, 0.0, 4.0, (False, False))
num(pg, 'f', 'Warp', 'Warp', 0.012, 0.0, 0.2)
num(pg, 'f', 'Warpscale', 'Warp Scale', 1.5, 0.2, 8.0)
num(pg, 'f', 'Warpspeed', 'Warp Speed', 1.0, 0.0, 4.0, (False, False))

pg = page('Mutate')
pulse(pg, 'Mutate', 'Mutate')
num(pg, 'f', 'Glide', 'Glide (s)', 0.45, 0.0, 4.0)
num(pg, 'f', 'Overshoot', 'Overshoot', 0.6, 0.0, 1.5)
num(pg, 'f', 'Mutateamount', 'Mutate Amount', 1.0, 0.0, 1.0, (True, True))

pg = page('Look')
color(pg, 'Color', 'Color', (0.83, 1.0, 0.0))
num(pg, 'f', 'Opacity', 'Opacity', 1.0, 0.0, 1.0, (True, True))
color(pg, 'Bgcolor', 'Background', (0.0, 0.0, 0.0))
num(pg, 'f', 'Bgalpha', 'Background Alpha', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Softness', 'Edge Softness (px)', 1.0, 1.0, 40.0)

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"
menu(pg, 'Fieldres', 'Field Resolution', ['1', '2', '4'], ['Full', 'Half', 'Quarter'], '2')

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'blobGEN · Módulo 59 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/blobGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Shape', 'Motion', 'Mutate', 'Tempo', 'Audio', 'Modulate', 'Look', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: lienzo, poses y Mutate
# ---------------------------------------------------------------------------
UTIL = '''# util de blobGEN: lienzo, poses (lado A / B por cadena) y Mutate.
# Cadenas: filas 0..MW-1 gusanos (K puntos), luego MW*NS espinas (NT puntos, NS por gusano) y ND gotas (centro + cola).
# Columnas de un lado (2 valores por texel; el texel guarda A en xy y B en zw):
#   0..15 puntos (x, y) · gotas: 0 centro, 1 dirección de la cola
#   16 (azar de grosor / de Thorn Chance / de tamaño de gota, -) · 17 (azar extremo 1, azar extremo 2)
#   18 (fase de los bultos, frecuencia) · 19 (índice del punto del gusano del que sale la espina, -)
# Las poses salen de una semilla (Seed × 100003 + nº de mutación) y de los pars de forma: cambiar Length, Curl,
# Spread o Thorn Length rehace la pose al momento. Una mutación a medio Glide congela lo que se ve como lado A.
import math
import numpy as np
K, MW, NS, NT, ND, COLS = 16, 12, 3, 6, 8, 20
ROWS = MW + MW * NS + ND
def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default
def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080
def aspect(comp):
	w, h = canvas(comp)
	return w / max(h, 1)
def field_size(comp, axis):
	d = int(pv(comp, 'Fieldres', '2'))
	return max(16, canvas(comp)[axis] // d)
def gen_side(comp, n, asp):
	rng = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 100003 + int(n))
	S = np.zeros((ROWS, COLS, 2), dtype=np.float32)
	L = 0.11 * pv(comp, 'Length', 1.0)
	curl = pv(comp, 'Curl', 1.0)
	sp = pv(comp, 'Spread', 0.85)
	tl = 0.09 * pv(comp, 'Thornlength', 1.0)
	# Compact: los gusanos nacen junto a un núcleo común (con algo de juego) y salen hacia fuera, pero un radio
	# (menor cuanto más Compact) los hace volver hacia el núcleo y el margen al borde crece → una sola masa con
	# brazos dentro del cuadro; 0 = repartidos por la zona de Spread. Los sorteos se hacen siempre (la pose no cambia
	# de familia).
	cp = pv(comp, 'Compact', 0.0)
	bx, by = asp * 0.95 - 0.2 * cp, 0.92 - 0.2 * cp
	cx, cy = rng.uniform(-0.25, 0.25) * asp * sp, rng.uniform(-0.2, 0.2) * sp
	for w in range(MW):
		x, y = rng.uniform(-asp * sp, asp * sp), rng.uniform(-sp, sp)
		a, c = rng.uniform(0, 2 * math.pi), rng.uniform(-1, 1)
		jr, ja, jo = rng.uniform(0.0, 0.35), rng.uniform(0, 2 * math.pi), rng.uniform(-0.6, 0.6)
		if cp > 0.0:
			x = x + (cx + math.cos(ja) * jr * sp - x) * cp
			y = y + (cy + math.sin(ja) * jr * sp - y) * cp
			out = math.atan2(y - cy, x - cx) if (x - cx) ** 2 + (y - cy) ** 2 > 1e-6 else ja
			da = math.atan2(math.sin(out + jo - a), math.cos(out + jo - a))
			a += da * cp
		pts, angs = [], []
		R = max(sp * (1.3 - 0.45 * cp), 0.15)
		for k in range(K):
			pts.append((x, y))
			angs.append(a)
			c = min(1.3, max(-1.3, c + rng.uniform(-0.22, 0.22)))
			a += c * 0.33 * curl
			if cp > 0.0:
				dx, dy = (x - cx) / max(asp * 0.8, 1.0), y - cy
				d = math.hypot(dx, dy)
				if d > R:
					back = math.atan2(cy - y, cx - x)
					db = math.atan2(math.sin(back - a), math.cos(back - a))
					a += db * min(1.0, (d - R) / (0.3 * R)) * 0.22 * cp
			x += math.cos(a) * L
			y += math.sin(a) * L
			if abs(x) > bx:
				a = math.pi - a
				x = math.copysign(bx, x)
			if abs(y) > by:
				a = -a
				y = math.copysign(by, y)
		S[w, :K] = pts
		S[w, 16] = (rng.random(), 0)
		S[w, 17] = (rng.random(), rng.random())
		S[w, 18] = (rng.uniform(0, 2 * math.pi), rng.uniform(2.5, 5))
		for t in range(NS):
			r = MW + w * NS + t
			j = int(rng.integers(3, K - 4))
			side = 1 if rng.random() < 0.5 else -1
			sa = angs[j] + side * rng.uniform(0.7, 1.4)
			sc = -side * rng.uniform(0.25, 0.55) * max(curl, 0.2)
			sx, sy = pts[j]
			for q in range(NT):
				S[r, q] = (sx, sy)
				sa += sc
				sx += math.cos(sa) * tl
				sy += math.sin(sa) * tl
			S[r, 16] = (rng.random(), 0)
			S[r, 19] = (j, 0)
	for d in range(ND):
		r = MW + MW * NS + d
		a = rng.uniform(0, 2 * math.pi)
		dx, dy = rng.uniform(-asp * sp, asp * sp), rng.uniform(-sp, sp)
		S[r, 0] = (dx + (cx - dx) * cp * 0.6, dy + (cy - dy) * cp * 0.6)
		S[r, 1] = (math.cos(a), math.sin(a))
		S[r, 16] = (rng.random(), 0)
	return S
def state(comp):
	st = comp.fetch('blob_state', None)
	if not isinstance(st, dict) or 'A' not in st:
		st = {'A': ('seed', 0), 'B': ('seed', 0), 'n': 0}
		comp.store('blob_state', st)
	return st
def side(comp, spec, asp):
	if spec[0] == 'arr' and getattr(spec[1], 'shape', None) == (ROWS, COLS, 2):
		return spec[1]
	n = spec[1] if spec[0] == 'seed' else 0
	# caché (~2 ms por pose): la clave lee todos los pars de la pose, así el Script TOP sigue dependiendo de ellos
	key = (comp.path, int(n), round(asp, 4)) + tuple(pv(comp, k, 0.0) for k in
		('Seed', 'Length', 'Curl', 'Spread', 'Thornlength', 'Compact'))
	S = _SIDES.get(key)
	if S is None:
		S = gen_side(comp, n, asp)
		if len(_SIDES) > 12:
			_SIDES.pop(next(iter(_SIDES)))
		_SIDES[key] = S
	return S
_SIDES = {}
def poses(comp):
	st = state(comp)
	asp = aspect(comp)
	a = np.zeros((ROWS, COLS, 4), dtype=np.float32)
	a[..., 0:2] = side(comp, st['A'], asp)
	a[..., 2:4] = side(comp, st['B'], asp)
	return a
def swell(comp):
	"""Factor de grosor por el audio (build3 lo redefine con la página Audio)."""
	return 1.0
def glide_s(comp):
	"""Glide en segundos (build2 lo redefine con Unit = Beats)."""
	return pv(comp, 'Glide', 0.45)
def ease(comp):
	t = comp.op('null_time')['t'].eval()
	t0 = comp.op('mstate')['t0'].eval()
	g = glide_s(comp)
	f = 1.0 if g <= 1e-3 else min(1.0, max(0.0, (t - t0) / g))
	c1 = pv(comp, 'Overshoot', 0.6) * 2.0
	u = f - 1.0
	return f, 1.0 + (c1 + 1.0) * u * u * u + c1 * u * u, t
def mutate(comp):
	"""Figura nueva desde lo que se ve. Mutate Amount < 1: solo ese tanto del camino hacia la nueva."""
	st = state(comp)
	f, e, t = ease(comp)
	asp = aspect(comp)
	if f < 1.0:
		A = side(comp, st['A'], asp)
		B = side(comp, st['B'], asp)
		st['A'] = ('arr', (A + (B - A) * e).astype(np.float32))
	else:
		st['A'] = st['B']
	st['n'] = int(st.get('n', 0)) + 1
	amt = pv(comp, 'Mutateamount', 1.0)
	if amt >= 0.999:
		st['B'] = ('seed', st['n'])
	else:
		A = side(comp, st['A'], asp)
		N = gen_side(comp, st['n'], asp)
		st['B'] = ('arr', (A + (N - A) * amt).astype(np.float32))
	comp.store('blob_state', st)
	comp.op('mstate').par.const0value = t
	comp.op('poses').cook(force=True)
'''
ut = make(textDAT, 'util', 0, 300)
ut.par.language = 'python'
ut.text = UTIL

PCB = '''# poses (Script TOP): lados A / B de todas las cadenas (solo cocina al cambiar un par que lee o al mutar).
def onSetupParameters(scriptOp):
	return
def onPulse(par):
	return
def onCook(scriptOp):
	comp = scriptOp.parent()
	scriptOp.copyNumpyArray(comp.op('util').module.poses(comp))
	return
'''
pcb = make(textDAT, 'poses_callbacks', 0, 150)
pcb.par.language = 'python'
pcb.text = PCB
pt = make(scriptTOP, 'poses', 0, 0)
for d in list(pt.docked):
	if d is not pcb:
		d.destroy()
setpar(pt, 'callbacks', 'poses_callbacks')
setpar(pt, 'format', 'rgba32float')

# reloj y velocidades integradas
rt = make(constantCHOP, 'rates', 0, -300)
for i, (n, e) in enumerate((('t', '1'), ('wob', 'parent().par.Wobblespeed'), ('warp', 'parent().par.Warpspeed'),
							('bulge', 'parent().par.Bulgespeed'))):
	setpar(rt, 'const%dname' % i, n)
	setexpr(rt, 'const%dvalue' % i, e)
sp = make(speedCHOP, 'speed_time', 175, -300)
connect(sp, 0, rt)
nt = make(nullCHOP, 'null_time', 350, -300)
connect(nt, 0, sp)
setpar(nt, 'cooktype', 'always')
ms = make(constantCHOP, 'mstate', 0, -425)
setpar(ms, 'const0name', 't0')

# ---------------------------------------------------------------------------
# 3. Shaders
# ---------------------------------------------------------------------------
SKEL = '''// blobGEN: esqueleto actual. Entrada 0 = poses (texel (c, fila) = lado A en xy, lado B en zw).
// Salida 47 x ROWS: columnas 0..45 = puntos de la curva (x, y, radio, nº de puntos de la cadena); columna 46 = caja
// (min xy, max xy) de lo visible de la cadena (vacía: min > max).
uniform vec4 uA;   // Thickness, Thickness Var, Drop Ends, Spikes
uniform vec4 uB;   // Bulge, Wobble, -, -
uniform vec4 uC;   // Worms, Thorns per Worm, Thorn Chance, Drops
uniform vec4 uD;   // Drop Size, Drop Tail, -, -
uniform vec4 uT;   // reloj (s), bamboleo, ondulado, respiración (integrados)
uniform vec4 uG;   // t0 de la mutación, Glide, Overshoot, -
uniform vec4 uE;   // Swell (× grosor por el audio), -, -, -
uniform vec4 uP;   // giro de las partes (rad, integrado, envuelto a 4 vueltas), Parts Variation, -, -
#define K 16
#define MW 12
#define NS 3
#define NT 6
#define ND 8
out vec4 fragColor;
float gE;
vec4 S(int c, int r) { return texelFetch(sTD2DInputs[0], ivec2(c, r), 0); }
vec2 M(vec4 v) { return mix(v.xy, v.zw, gE); }
float easeMix() {
	float f = uG.y <= 1e-3 ? 1.0 : clamp((uT.x - uG.x) / uG.y, 0.0, 1.0);
	float c1 = uG.z * 2.0, u = f - 1.0;
	return 1.0 + (c1 + 1.0) * u * u * u + c1 * u * u;
}
float endS(float u, float bulb) {
	float pt = pow(clamp(u / 0.5, 0.0, 1.0), uA.w);
	float q = (u - 0.07) / 0.09;
	float bu = 1.0 + 0.45 * exp(-q * q);
	return mix(pt, bu, bulb);
}
// giro de cada cadena alrededor de su centro: factor por cadena en múltiplos de 1/4 (el ángulo se envuelve a 4
// vueltas: así no salta), Parts Variation 0 = todas igual, 1 = cada una a su velocidad y sentido
float hashR(int r) {
	uint h = uint(r) * 2654435761u + 40503u;
	h ^= h >> 15u; h *= 2246822519u; h ^= h >> 13u;
	return float(h) * (1.0 / 4294967295.0);
}
float partAng(int key) {
	float f = floor(mix(1.0, 2.0 * hashR(key) - 1.0, clamp(uP.y, 0.0, 1.0)) * 4.0 + 0.5) / 4.0;
	return uP.x * f;
}
vec2 rot(vec2 p, vec2 c, float a) {
	vec2 d = p - c;
	float cs = cos(a), sn = sin(a);
	return c + vec2(cs * d.x - sn * d.y, sn * d.x + cs * d.y);
}
vec2 pivotW(int w) {
	vec2 s = vec2(0.0);
	for (int i = 0; i < K; i++) s += M(S(i, w));
	return s / float(K);
}
vec2 wob(int row, float i) {
	float a = uB.y * 0.025;
	return a * vec2(sin(uT.y * 1.2 + i * 0.5 + float(row) * 2.1), cos(uT.y * 1.0 + i * 0.45 + float(row) * 1.3));
}
float wormR(int w, float s) {
	vec4 c16 = S(16, w), c17 = S(17, w), c18 = S(18, w);
	float u = mix(c16.x, c16.z, gE);
	float R = uA.x * uE.x * (1.0 + uA.y * (2.0 * u - 1.0));
	vec2 pf = M(c18);
	float b = max(1.0 + uB.x * sin(s * pf.y + pf.x + uT.w), 0.0);
	float bA = mix(step(c17.x, uA.z), step(c17.z, uA.z), gE);
	float bB = mix(step(c17.y, uA.z * 0.6), step(c17.w, uA.z * 0.6), gE);
	return max(R, 0.0) * b * endS(s, bA) * endS(1.0 - s, bB);
}
// Puntos de control por cadena (gusano K, espina NT, gota NT a lo largo de la cola); la salida los une con una
// curva Catmull-Rom con SUB puntos por tramo: los tramos rectos entre controles se veían como conos de lados rectos.
#define SUB 3
#define OUTW ((K - 1) * SUB + 1)
int ctrlLen(int row) { return row < MW ? K : NT; }
int outLen(int row) { return (ctrlLen(row) - 1) * SUB + 1; }
float dropR(int row) {
	vec4 c16 = S(16, row);
	return uD.x * uE.x * 0.06 * (0.6 + 0.8 * mix(c16.x, c16.z, gE));
}
vec2 ctrlPos(int row, int i) {
	i = clamp(i, 0, ctrlLen(row) - 1);
	bool spin = uP.x != 0.0;
	if (row < MW) {
		vec2 q = M(S(i, row)) + wob(row, float(i));
		return spin ? rot(q, pivotW(row), partAng(row)) : q;
	}
	if (row < MW + MW * NS) {
		int w = (row - MW) / NS;
		float j = floor(M(S(19, row)).x + 0.5);
		vec2 q = M(S(i, row)) + wob(w, j);
		return spin ? rot(q, pivotW(w), partAng(w)) : q;          // la espina sigue a su gusano
	}
	vec2 c = M(S(0, row)) + 0.6 * wob(row, 0.0);
	vec2 dir = M(S(1, row));
	dir = dir / max(length(dir), 1e-5);
	if (spin) dir = rot(dir, vec2(0.0), partAng(row));
	return c + dir * dropR(row) * (1.0 + 2.5 * uD.y) * float(i) / float(NT - 1);
}
// radio a lo largo de la cadena (s = 0..1): analítico, así la curva lo toma exacto en cada punto
float radAt(int row, float s) {
	if (row < MW) return (float(row) < uC.x ? 1.0 : 0.0) * wormR(row, s);
	if (row < MW + MW * NS) {
		int q = row - MW, w = q / NS, slot = q - w * NS;
		float vis = (float(w) < uC.x && float(slot) < uC.y) ? 1.0 : 0.0;
		vec4 c16 = S(16, row);
		float ch = mix(step(c16.x, uC.z), step(c16.z, uC.z), gE);
		float j = floor(M(S(19, row)).x + 0.5);
		return vis * ch * 0.7 * wormR(w, j / float(K - 1)) * pow(1.0 - s, uA.w);
	}
	int d = row - MW - MW * NS;
	float vis = float(d) < uC.w ? 1.0 : 0.0;
	// lágrima: cuerpo redondo y cola que se curva hacia la punta
	return vis * dropR(row) * pow(1.0 - s, 0.6 + 0.6 * uA.w) * (1.0 + 0.25 * sin(3.14159 * min(s * 2.0, 1.0)));
}
vec2 catmull(vec2 p0, vec2 p1, vec2 p2, vec2 p3, float t) {
	float t2 = t * t, t3 = t2 * t;
	return 0.5 * (2.0 * p1 + (p2 - p0) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 + (3.0 * p1 - p0 - 3.0 * p2 + p3) * t3);
}
vec4 outPoint(int row, int o) {
	int len = outLen(row), L = ctrlLen(row);
	if (o >= len) return vec4(0.0, 0.0, 0.0, float(len));
	int seg = o / SUB;
	float t = float(o - seg * SUB) / float(SUB);
	if (seg >= L - 1) { seg = L - 2; t = 1.0; }
	vec2 p = catmull(ctrlPos(row, seg - 1), ctrlPos(row, seg), ctrlPos(row, seg + 1), ctrlPos(row, seg + 2), t);
	return vec4(p, radAt(row, (float(seg) + t) / float(L - 1)), float(len));
}
void main() {
	ivec2 px = ivec2(gl_FragCoord.xy);
	gE = easeMix();
	if (px.x < OUTW) {
		fragColor = outPoint(px.y, px.x);
		return;
	}
	// todos los puntos (también las puntas de radio 0, que cierran el último tramo); vacía si nada se ve
	vec2 lo = vec2(1e9), hi = vec2(-1e9);
	float vis = 0.0;
	int len = outLen(px.y);
	for (int i = 0; i < OUTW; i++) {
		if (i >= len) break;
		vec4 q = outPoint(px.y, i);
		vis = max(vis, q.z);
		lo = min(lo, q.xy - q.z);
		hi = max(hi, q.xy + q.z);
	}
	fragColor = vis > 1e-5 ? vec4(lo, hi) : vec4(1e9, 1e9, -1e9, -1e9);
}
'''

FIELD = '''// blobGEN: distancia con signo a la unión suave de todas las cadenas (unidades: alto del lienzo = 2).
// Entrada 0 = esqueleto (skel_glsl). Cada tramo es una cápsula de radio variable; la unión es el smooth min
// polinómico con k = Melt. Las cadenas cuya caja (+ k) no toca el píxel se saltan.
uniform vec4 uM;   // Melt, Warp, Warp Scale, ondulado (integrado)
uniform vec4 uR;   // aspecto, -, -, -
uniform vec4 uY;   // Symmetry (0 off, 1 X, 2 Y, 3 XY, 4 radial), lado X (-1 izq / +1 der), lado Y (+1 arriba), Segments
uniform vec4 uZ;   // Center X (fracción del semiancho), Center Y, giro de la figura (rad), Seam Softness
uniform vec4 uK;   // Source X, Source Y (fracción del semiancho), giro del origen (rad), -
#define ROWS 56
out vec4 fragColor;
float h21(vec2 p) {
	uvec2 q = uvec2(ivec2(floor(p)) + 32768);
	uint h = q.x * 1597334677u ^ q.y * 3812015801u;
	h = (h ^ (h >> 16u)) * 2246822519u;
	h ^= h >> 13u;
	return float(h) * (1.0 / 4294967295.0);
}
float vnoise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y);
}
vec4 T(int c, int r) { return texelFetch(sTD2DInputs[0], ivec2(c, r), 0); }
// |x| suave: con Seam Softness lo que cruza el eje se une redondeado en vez de en pico
float sabs(float x, float s) { return s > 0.0 ? sqrt(x * x + s * s) - s : abs(x); }
void main() {
	vec2 p = (vUV.st * 2.0 - 1.0) * vec2(uR.x, 1.0);
	// figura girada alrededor del centro (también sus ejes de simetría) y plegada: cada píxel lee el lado elegido
	vec2 c = vec2(uZ.x * uR.x, uZ.y);
	vec2 q = p - c;
	if (uZ.z != 0.0) {
		float cs = cos(-uZ.z), sn = sin(-uZ.z);
		q = vec2(cs * q.x - sn * q.y, sn * q.x + cs * q.y);
	}
	int sym = int(uY.x + 0.5);
	float ss = uZ.w * 0.1;
	if (sym == 1 || sym == 3) q.x = (uY.y < 0.0 ? -1.0 : 1.0) * sabs(q.x, ss);
	if (sym == 2 || sym == 3) q.y = (uY.z < 0.0 ? -1.0 : 1.0) * sabs(q.y, ss);
	if (sym == 4) {
		float n = max(floor(uY.w + 0.5), 1.0), seg = 6.2831853 / n;
		float r = length(q), a = atan(q.y, q.x) - 1.5707963;          // la cuña de origen mira hacia arriba
		float t = a - seg * floor((a + seg * 0.5) / seg);                // -seg/2 .. seg/2
		t = -sabs(r * t, ss) / max(r, 1e-5);       // siempre en espejo: sin espejo quedaban cortes rectos
		q = r * vec2(cos(t + 1.5707963), sin(t + 1.5707963));
	}
	// el origen (lo que se copia) se mueve y gira bajo los ejes: caleidoscopio que cambia
	if (uK.z != 0.0) {
		float cs = cos(-uK.z), sn = sin(-uK.z);
		q = vec2(cs * q.x - sn * q.y, sn * q.x + cs * q.y);
	}
	p = c + q - vec2(uK.x * uR.x, uK.y);
	if (uM.y > 0.0) {
		vec2 q = p * uM.z + vec2(uM.w * 0.31, -uM.w * 0.23);
		p += uM.y * 2.0 * vec2(vnoise(q) - 0.5, vnoise(q + vec2(17.3, 41.7)) - 0.5);
	}
	float k = max(uM.x, 1e-4);
	float d = 10.0;
	for (int row = 0; row < ROWS; row++) {
		vec4 bb = T(46, row);
		if (bb.x > bb.z) continue;
		if (p.x < bb.x - k || p.x > bb.z + k || p.y < bb.y - k || p.y > bb.w + k) continue;
		// dentro de una cadena, unión exacta (un tubo); el smooth min solo entre cadenas: si se fundieran también
		// los tramos de la misma cadena, la cadena engordaría fuera de su caja y al saltarla quedaría un corte
		vec4 a = T(0, row);
		int len = int(a.w + 0.5);
		float dc = 10.0;
		for (int i = 1; i < 46; i++) {
			if (i >= len) break;
			vec4 b = T(i, row);
			if (a.z > 1e-5 || b.z > 1e-5) {
				vec2 pa = p - a.xy, ba = b.xy - a.xy;
				float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-9), 0.0, 1.0);
				dc = min(dc, length(pa - ba * h) - mix(a.z, b.z, h));
			}
			a = b;
		}
		float hh = max(k - abs(d - dc), 0.0) / k;
		d = min(d, dc) - hh * hh * k * 0.25;
	}
	fragColor = vec4(d, 0.0, 0.0, 1.0);
}
'''

LOOK = '''// blobGEN: borde a resolución de salida desde el campo (lectura bilineal) y color premultiplicado.
uniform vec4 uF;   // Color rgb, Opacity
uniform vec4 uBg;  // Background rgb, alpha
uniform vec4 uS;   // Edge Softness (px), alto de salida (px), -, -
uniform vec4 uL;   // Fill (0 color, 1 in1, 2 in1 × color, 3 nada), Outline, Outline Width (px), Inlines
uniform vec4 uLc;  // Line Color rgba
uniform vec4 uI;   // Inline Spacing (px), Inline Width (px), -, -
out vec4 fragColor;
void main() {
	float d = texture(sTD2DInputs[0], vUV.st).r;
	float dp = d * max(uS.y, 1.0) * 0.5;                  // distancia al borde en px de la salida
	float soft = max(uS.x, 1.0);
	float cov = clamp(0.5 - dp / soft, 0.0, 1.0);
	int fm = int(uL.x + 0.5);
	vec4 fill = vec4(uF.rgb, 1.0);
	if (fm == 1) fill = texture(sTD2DInputs[1], vUV.st);
	else if (fm == 2) { vec4 t = texture(sTD2DInputs[1], vUV.st); fill = vec4(t.rgb * uF.rgb, t.a); }
	else if (fm == 3) fill = vec4(0.0);
	vec4 col = fill * (uF.a * cov);                       // premultiplicado
	// contorno centrado en el borde y líneas interiores a Inline Spacing. Dentro, el campo no es una distancia exacta
	// (donde se juntan tubos crece más despacio): la distancia a cada línea se divide por la pendiente local, así el
	// ancho queda en px y no salen manchas donde el campo es casi plano
	// fuera de las formas el campo salta donde termina la caja de una cadena: ahí la pendiente es enorme y no se dibuja
	// nada (si no, salían rayas rectas); las líneas interiores, solo dentro
	float g = max(length(vec2(dFdx(dp), dFdy(dp))), 0.15);
	float ok = g < 3.0 ? 1.0 : 0.0;
	float ln = 0.0;
	if (uL.y > 0.5) ln = clamp((uL.z * 0.5 - abs(dp) / g) / soft + 0.5, 0.0, 1.0);
	for (int i = 1; i <= 8; i++) {
		if (float(i) > uL.w + 0.5) break;
		ln = max(ln, clamp((uI.y * 0.5 - abs(dp + uI.x * float(i)) / g) / soft + 0.5, 0.0, 1.0));
	}
	ln *= ok * (dp < uL.z ? 1.0 : 0.0);
	float la = uLc.a * ln;
	col = vec4(uLc.rgb * la, la) + col * (1.0 - la);
	vec3 rgb = col.rgb + uBg.rgb * uBg.a * (1.0 - col.a);
	float a = col.a + uBg.a * (1.0 - col.a);
	fragColor = TDOutputSwizzle(vec4(rgb, a));
}
'''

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

def shader(g, name, txt, x, y):
	d = comp.op(name)
	if d is None or d.OPType != 'textDAT':
		if d is not None:
			d.destroy()
		d = comp.create(textDAT, name)
	d.nodeX, d.nodeY = x, y
	d.par.language = 'glsl'
	d.text = txt
	d.dock = g
	for o in list(g.docked):
		if o is not d:
			o.destroy()
	setpar(g, 'pixeldat', name)
	return d

U = "op('util').module."
P = 'parent().par.'
T = "op('null_time')"

sk = make(glslTOP, 'skel_glsl', 175, 0)
connect(sk, 0, pt)
shader(sk, 'skel_shader', SKEL, 175, 150)
setpar(sk, 'outputresolution', 'custom')
setpar(sk, 'resolutionw', 47)
setexpr(sk, 'resolutionh', U + 'ROWS')
setpar(sk, 'format', 'rgba32float')
setpar(sk, 'inputfiltertype', 'nearest')
glsl_uniforms(sk, [
	('uA', (P + 'Thickness', P + 'Thickvar', P + 'Dropends', P + 'Spikes')),
	('uB', (P + 'Bulge', P + 'Wobble')),
	('uC', (P + 'Worms', P + 'Thorns', P + 'Thornchance', P + 'Drops')),
	('uD', (P + 'Dropsize', P + 'Droptail')),
	('uT', (T + "['t']", T + "['wob']", T + "['warp']", T + "['bulge']")),
	('uG', ("op('mstate')['t0']", U + 'glide_s(parent())', P + 'Overshoot')),
	('uE', (U + 'swell(parent())',)),
	('uP', ('0', '0')),
])

fd = make(glslTOP, 'field_glsl', 350, 0)
connect(fd, 0, sk)
shader(fd, 'field_shader', FIELD, 350, 150)
setpar(fd, 'outputresolution', 'custom')
setexpr(fd, 'resolutionw', U + 'field_size(parent(), 0)')
setexpr(fd, 'resolutionh', U + 'field_size(parent(), 1)')
setpar(fd, 'format', 'rgba16float')
setpar(fd, 'inputfiltertype', 'nearest')
glsl_uniforms(fd, [
	('uM', (P + 'Melt', P + 'Warp', P + 'Warpscale', T + "['warp']")),
	('uR', (U + 'aspect(parent())',)),
	('uY', ('0',)), ('uZ', ('0',)), ('uK', ('0',)),
])

lk = make(glslTOP, 'look_glsl', 525, 0)
connect(lk, 0, fd)
shader(lk, 'look_shader', LOOK, 525, 150)
setpar(lk, 'outputresolution', 'custom')
setexpr(lk, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(lk, 'resolutionh', U + 'canvas(parent())[1]')
setpar(lk, 'format', 'rgba8fixed')
setpar(lk, 'inputfiltertype', 'linear')
setpar(lk, 'inputextenduv', 'hold')
glsl_uniforms(lk, [
	('uF', (P + 'Colorr', P + 'Colorg', P + 'Colorb', P + 'Opacity')),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgalpha')),
	('uS', (P + 'Softness', U + 'canvas(parent())[1]')),
	('uL', ('0',)), ('uLc', ('0',)), ('uI', ('0',)),
])
# relleno desde in1 (build4): Switch a un vacío transparente mientras no se usa (no cocina nada)
fe = make(constantTOP, 'fill_empty', 350, 450)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
fsw = make(switchTOP, 'fill_src', 525, 300)
connect(fsw, 0, fe)
connect(lk, 1, fsw)

no = make(nullTOP, 'null_out', 700, 0)
connect(no, 0, lk)
o = make(outTOP, 'out1', 875, 0)
connect(o, 0, no)
o.par.label = 'Blobs'

# ---------------------------------------------------------------------------
# 4. Mutate (pulso)
# ---------------------------------------------------------------------------
PE = '''# parexec: Mutate → nueva figura (Glide desde lo que se ve).
def onValueChange(par, prev):
	return
def onValuesChanged(changes):
	return
def onPulse(par):
	if par.name == 'Mutate':
		par.owner.op('util').module.mutate(par.owner)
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
pe = make(parameterexecuteDAT, 'parexec', 0, -575)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Mutate')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
setpar(pe, 'active', True)

if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
pt.cook(force=True)
print('build1: hecho')

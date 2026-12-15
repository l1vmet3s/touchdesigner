# type3D — build3: deformaciones y cintas (fase 3). Se ejecuta DENTRO del COMP, después de build1 y build2. Idempotente.
#   Deform : Twist, Bend, Taper, Wave (eje, frecuencia, velocidad), Noise (escala, velocidad), Inflate. Todo en el vertex shader.
#   Shape  : nueva forma Ribbon (cinta por una curva: Circle, Spiral, Helix, Knot) con Width, Half Twists (Möbius con 1), Loops;
#            cara delantera = Side 1–4 por sector, trasera = Inside / Back.

comp = me.parent()
P = 'parent().par.'
U = "op('util').module."

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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

# ---------------------------------------------------------------------------
# 1. Parámetros: Shape (Ribbon) y página Deform
# ---------------------------------------------------------------------------
SH = ['box', 'prism', 'cylinder', 'cone', 'tube', 'torus', 'sphere', 'ribbon']
sp = comp.par.Shape
old = sp.eval()
sp.menuNames = SH
sp.menuLabels = ['Box', 'Prism (N sides)', 'Cylinder', 'Cone', 'Tube / Ring', 'Torus', 'Sphere', 'Ribbon (band on a curve)']
sp.val = old if old in SH else 'box'
sp.default = 'box'

shape_pg = [pg for pg in comp.customPages if pg.name == 'Shape'][0]
RIB = ('Ribbonpath', 'Ribbonwidth', 'Ribbonturns', 'Ribbonloops')
saved = {}
for n in RIB:
	p = getattr(comp.par, n, None)
	if p is not None:
		saved[n] = (p.mode, p.expr, p.val)
		try:
			p.destroy()
		except Exception as e:
			print('build3: AVISO destroy', n, e)
p = shape_pg.appendMenu('Ribbonpath', label='Ribbon Path')[0]
p.menuNames = ['circle', 'spiral', 'helix', 'knot']
p.menuLabels = ['Circle (loop)', 'Flat Spiral', 'Helix', 'Trefoil Knot']
p.default = p.val = 'helix'
num(shape_pg, 'Ribbonwidth', 'Ribbon Width', 0.6, 0.02, 3.0)
p = shape_pg.appendInt('Ribbonturns', label='Ribbon Half Twists (1 = Möbius)')[0]
p.default = p.val = 0
p.normMin, p.normMax = 0, 8
p.min, p.clampMin = 0, True
num(shape_pg, 'Ribbonloops', 'Ribbon Loops (spiral, helix)', 3.0, 0.25, 8.0)
for n, (mode, expr, val) in saved.items():
	p = getattr(comp.par, n)
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu:
			p.val = str(val)
		else:
			p.val = val
	except Exception as e:
		print('build3 restore', n, e)
for n in RIB:
	comp.par[n].enableExpr = "me.par.Shape == 'ribbon'"
comp.par.Ribbonloops.enableExpr = "me.par.Shape == 'ribbon' and me.par.Ribbonpath in ('spiral', 'helix')"
comp.par.Height.enableExpr = "me.par.Shape not in ('torus', 'sphere') and (me.par.Shape != 'ribbon' or me.par.Ribbonpath == 'helix')"
comp.par.Radius.enableExpr = "me.par.Shape != 'box'"
comp.par.Radiustop.enableExpr = "me.par.Shape == 'cone' or (me.par.Shape == 'ribbon' and me.par.Ribbonpath == 'spiral')"
comp.par.Sectors.enableExpr = "me.par.Shape in ('cylinder', 'cone', 'tube', 'torus', 'sphere', 'ribbon')"
for n in ('Detailu', 'Detailv'):
	comp.par[n].max = comp.par[n].normMax = 256 if n == 'Detailu' else 160

DEFPAGE = ('Deform',)
saved = {}
for pg in comp.customPages:
	if pg.name in DEFPAGE:
		for q in pg.pars:
			if not q.readOnly and q.style not in ('Pulse', 'Momentary'):
				saved[q.name] = (q.mode, q.expr, q.val)
		pg.destroy()
pg = comp.appendCustomPage('Deform')
num(pg, 'Twist', 'Twist (deg over height)', 0.0, -720.0, 720.0, FREE)
num(pg, 'Bend', 'Bend (deg over height)', 0.0, -270.0, 270.0, FREE)
num(pg, 'Taper', 'Taper (top vs bottom)', 0.0, -1.5, 1.5, FREE)
num(pg, 'Inflate', 'Inflate (along normal)', 0.0, -1.0, 1.0, FREE)
num(pg, 'Waveamt', 'Wave Amount', 0.0, 0.0, 1.0)
num(pg, 'Wavefreq', 'Wave Frequency (cycles / unit)', 0.5, 0.05, 4.0)
num(pg, 'Wavespeed', 'Wave Speed (cycles / beat)', 0.25, -2.0, 2.0, FREE)
p = pg.appendMenu('Waveaxis', label='Wave Axis')[0]
p.menuNames = ['y', 'x', 'z']
p.menuLabels = ['Along Y (sway X, Z)', 'Along X (sway Y, Z)', 'Along Z (sway X, Y)']
p.default = p.val = 'y'
num(pg, 'Noiseamt', 'Noise Amount', 0.0, 0.0, 1.0)
num(pg, 'Noisescale', 'Noise Scale', 1.0, 0.1, 6.0)
num(pg, 'Noisespeed', 'Noise Speed (per beat)', 0.25, -2.0, 2.0, FREE)
for n in ('Wavefreq', 'Wavespeed', 'Waveaxis'):
	comp.par[n].enableExpr = 'me.par.Waveamt > 0'
for n in ('Noisescale', 'Noisespeed'):
	comp.par[n].enableExpr = 'me.par.Noiseamt > 0'
for name, (mode, expr, val) in saved.items():
	q = getattr(comp.par, name, None)
	if q is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			q.expr = expr
			q.mode = mode
		elif q.isMenu:
			q.val = str(val)
		else:
			q.val = val
	except Exception as e:
		print('build3 restore', name, e)

# ---------------------------------------------------------------------------
# 2. util: forma Ribbon, referencia de altura, largo de la cinta
# ---------------------------------------------------------------------------
UT = comp.op('util')
t = UT.text
OLD_SH = "SHAPES = ['box', 'prism', 'cylinder', 'cone', 'tube', 'torus', 'sphere']"
NEW_SH = "SHAPES = ['box', 'prism', 'cylinder', 'cone', 'tube', 'torus', 'sphere', 'ribbon']"
if OLD_SH in t:
	t = t.replace(OLD_SH, NEW_SH)
if "if sh == 'ribbon':" not in t:
	t = t.replace("	i = SHAPES.index(sh)\n", "	i = SHAPES.index(sh)\n	if sh == 'ribbon':\n		return (7, S, 1, 0)             # cara delantera por sector + cara trasera\n", 1)
MARK = '# ---- build3: deformaciones y cintas ----'
if MARK in t:
	t = t[:t.index(MARK)]
t = t.rstrip() + '\n\n\n' + MARK + '''
RIBS = ['circle', 'spiral', 'helix', 'knot']


def href(comp):
	"""Largo de referencia en Y para Twist / Bend / Taper."""
	p = comp.par
	sh = p.Shape.eval()
	if sh == 'torus':
		return max(2.0 * (p.Radius.eval() + p.Tuberadius.eval()), 0.1)
	if sh == 'sphere':
		return max(2.0 * p.Radius.eval(), 0.1)
	if sh == 'ribbon':
		if p.Ribbonpath.eval() == 'helix':
			return max(p.Height.eval() + p.Ribbonwidth.eval(), 0.1)
		return max(2.0 * p.Radius.eval(), 0.1)
	if sh == 'box':
		return max(p.Height.eval(), 0.1)
	return max(p.Height.eval(), 0.1)


def ribbon_path(comp):
	return RIBS.index(comp.par.Ribbonpath.eval())


def _curve(path, t, R, H, rin, loops):
	a = 2.0 * math.pi * t
	if path == 0:
		return np.stack([R * np.sin(a), 0 * t, R * np.cos(a)], -1)
	if path == 1:
		b = a * loops
		r = rin + (R - rin) * t
		return np.stack([r * np.sin(b), 0 * t, r * np.cos(b)], -1)
	if path == 2:
		b = a * loops
		return np.stack([R * np.sin(b), H * (t - 0.5), R * np.cos(b)], -1)
	k = R / 3.0
	return np.stack([k * (np.sin(a) + 2 * np.sin(2 * a)), -k * np.sin(3 * a), k * (np.cos(a) - 2 * np.cos(2 * a))], -1)


def ribbon_len(comp):
	"""Largo de la curva (para que el texto no se estire); misma curva que el vertex shader."""
	p = comp.par
	R = float(p.Radius.eval())
	rin = max(float(p.Radiustop.eval()), 0.2 * R)
	c = _curve(ribbon_path(comp), np.linspace(0.0, 1.0, 1500), R, float(p.Height.eval()), rin, float(p.Ribbonloops.eval()))
	return float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum())
'''
UT.text = t

# ---------------------------------------------------------------------------
# 3. Relojes: fase de la onda y tiempo del ruido
# ---------------------------------------------------------------------------
cm = comp.op('move_rate')
setpar(cm, 'const2name', 'wv')
setexpr(cm, 'const2value', P + 'Wavespeed * ' + U + 'bps(parent())')   # ciclos de onda por segundo; la vuelta de 12 es entera
cs = comp.op('spin_rate')
setpar(cs, 'const3name', 'nz')
setexpr(cs, 'const3value', P + 'Noisespeed * ' + U + 'bps(parent())')

# ---------------------------------------------------------------------------
# 4. Vertex shader: Ribbon y Deform
# ---------------------------------------------------------------------------
vx = comp.op('surf_mat_vertex')
s = vx.text

def sub(old, new):
	global s
	if old not in s:
		print('build3: AVISO, no encuentro en el shader: ' + old[:60])
	s = s.replace(old, new, 1)

if 'Deform(' not in s:
	sub('uniform vec4 uLight;\nout vec2 vUV;', '''uniform vec4 uLight;
uniform vec4 uDef1;     // x = Twist (rad por unidad), y = Bend (curvatura), z = Taper por unidad, w = Inflate
uniform vec4 uDef2;     // x = Wave Amount, y = Wave Frequency, z = Wave fase (ciclos), w = eje (0 Y, 1 X, 2 Z)
uniform vec4 uDef3;     // x = Noise Amount, y = Noise Scale, z = Noise tiempo
uniform vec4 uRib;      // x = curva (0 circle, 1 spiral, 2 helix, 3 knot), y = medias vueltas, z = vueltas, w = ancho
uniform vec4 uRib2;     // x = largo de la curva
out vec2 vUV;''')
	sub('vec3 Surf(int pat, vec2 uv, out vec2 L, out int slot)', '''vec3 Curve(float t)
{
	int path = int(uRib.x + 0.5);
	float R = uDim.w;
	float a = 2.0 * PI * t;
	if (path == 0) return vec3(R * sin(a), 0.0, R * cos(a));
	if (path == 1)
	{
		float b = a * uRib.z;
		float rin = max(uDim2.x, 0.2 * R);
		float r = mix(rin, R, t);
		return vec3(r * sin(b), 0.0, r * cos(b));
	}
	if (path == 2)
	{
		float b = a * uRib.z;
		return vec3(R * sin(b), uDim.y * (t - 0.5), R * cos(b));
	}
	float k = R / 3.0;
	return k * vec3(sin(a) + 2.0 * sin(2.0 * a), -sin(3.0 * a), cos(a) - 2.0 * cos(2.0 * a));
}

vec3 RibbonP(float t, float v)
{
	float e = 0.001;
	vec3 T = normalize(Curve(t + e) - Curve(t - e));
	vec3 W = vec3(0.0, 1.0, 0.0) - T * T.y;
	if (length(W) < 0.25) W = vec3(1.0, 0.0, 0.0) - T * T.x;
	W = normalize(W);
	float psi = PI * uRib.y * t;
	W = W * cos(psi) + cross(T, W) * sin(psi);
	return Curve(t) + W * (v - 0.5) * uRib.w;
}

float Hash3(vec3 p)
{
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float Noise3(vec3 x)
{
	vec3 i = floor(x), f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(Hash3(i), Hash3(i + vec3(1, 0, 0)), f.x), mix(Hash3(i + vec3(0, 1, 0)), Hash3(i + vec3(1, 1, 0)), f.x), f.y),
	           mix(mix(Hash3(i + vec3(0, 0, 1)), Hash3(i + vec3(1, 0, 1)), f.x), mix(Hash3(i + vec3(0, 1, 1)), Hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

// deformaciones globales (en el espacio del objeto, antes del giro): Twist, Bend, Taper, Wave, Noise / Inflate
vec3 Deform(vec3 p, vec3 n)
{
	if (abs(uDef1.x) > 1e-6)
	{
		float a = uDef1.x * p.y, c = cos(a), s = sin(a);
		p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z);
	}
	if (abs(uDef1.y) > 1e-4)
	{
		float r = 1.0 / uDef1.y;
		float a = p.y * uDef1.y;
		p = vec3(r - (r - p.x) * cos(a), (r - p.x) * sin(a), p.z);
	}
	if (abs(uDef1.z) > 1e-6)
	{
		float sc = max(1.0 + uDef1.z * p.y, 0.02);
		p.xz *= sc;
	}
	if (uDef2.x > 1e-6)
	{
		int ax = int(uDef2.w + 0.5);
		float d = ax == 0 ? p.y : (ax == 1 ? p.x : p.z);
		float w = 2.0 * PI * (uDef2.y * d + uDef2.z);
		vec2 o = vec2(sin(w), sin(w + 0.5 * PI)) * uDef2.x;
		if (ax == 0) p.xz += o; else if (ax == 1) p.yz += o; else p.xy += o;
	}
	float disp = uDef1.w;
	if (uDef3.x > 1e-6) disp += uDef3.x * (Noise3(p * uDef3.y + vec3(0.37, 0.53, 0.71) * uDef3.z) * 2.0 - 1.0);
	p += n * disp;
	return p;
}

vec3 Surf(int pat, vec2 uv, out vec2 L, out int slot)''')
	sub('	// prism / cylinder / cone / tube\n', '''	if (shape == 7)
	{
		bool back = pat >= nS;
		int k = back ? pat - nS : pat;
		float uu = back ? 1.0 - u : u;
		slot = back ? 6 : k % 4;
		L = vec2(uRib2.x / float(nS), uRib.w);
		return RibbonP((float(k) + uu) / float(nS), v);
	}
	// prism / cylinder / cone / tube
''')
	sub('''	n = length(n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
	mat3 M''', '''	n = length(n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
	p0 = Deform(p0, n); pu = Deform(pu, n); pv = Deform(pv, n);
	n = cross(pu - p0, pv - p0);
	n = length(n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
	mat3 M''')
	vx.text = s

sm = comp.op('surf_mat')
names = {sm.par['vec%dname' % i].eval(): i for i in range(sm.seq.vec.numBlocks)}
for nm in ('uDef1', 'uDef2', 'uDef3', 'uRib', 'uRib2'):
	if nm not in names:
		sm.seq.vec.numBlocks += 1
		i = sm.seq.vec.numBlocks - 1
		names[nm] = i
		setpar(sm, 'vec%dname' % i, nm)
		for cn in 'xyzw':
			q = getattr(sm.par, 'vec%dvalue%s' % (i, cn))
			q.mode = ParMode.CONSTANT
			q.val = 0

def ex(nm, e4):
	i = names[nm]
	for cn, e in zip('xyzw', e4):
		if e is not None:
			setexpr(sm, 'vec%dvalue%s' % (i, cn), e)

ex('uDef1', ('math.radians(%sTwist.eval()) / %shref(parent())' % (P, U), 'math.radians(%sBend.eval()) / %shref(parent())' % (P, U),
             '%sTaper.eval() / %shref(parent())' % (P, U), P + 'Inflate'))
ex('uDef2', (P + 'Waveamt', P + 'Wavefreq', "op('null_move')['wv']", "['y', 'x', 'z'].index(%sWaveaxis.eval())" % P))
ex('uDef3', (P + 'Noiseamt', P + 'Noisescale', "op('null_spin')['nz']", None))
ex('uRib', (U + 'ribbon_path(parent())', P + 'Ribbonturns', P + 'Ribbonloops', P + 'Ribbonwidth'))
ex('uRib2', (U + 'ribbon_len(parent())', None, None, None))

try:
	comp.sortCustomPages('Shape', 'Deform', 'Text', 'Faces', 'Look', 'Motion', 'Tempo', 'Camera', 'Output')
except Exception as e:
	print('build3: AVISO sortCustomPages', e)
print('build3: hecho')

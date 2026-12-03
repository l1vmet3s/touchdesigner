# smearFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → smear (GLSL: por píxel, de qué punto leer; 1 lectura, 3 con Fringe) → null_fx
#   null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#   time_rate (Constant: wave / liq / clock por segundo) → time_speed (integra) → null_time
#
# Orden en el shader, en coordenadas de la región (girada con Angle):
#   1. Liquify  — campo de ruido suave que deforma todo (también el contorno de la región)
#   2. Region   — máscara Full / Band con Feather, calculada sobre lo deformado
#   3. Wave     — desplazamiento en X (según Y) o en Y (según X): sine / triangle / noise
#   4. Stretch  — un eje se comprime hacia el Anchor: Amount 1 = arrastre de una sola línea
#   5. Look     — Edge Glitch (filas desplazadas en los bordes de la banda) y Fringe (RGB)
# Unidades: posiciones y tamaños en fracción del cuadro; amplitudes y escalas en fracción del alto.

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
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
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
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Region', 'Stretch', 'Wave', 'Liquify', 'Look', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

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

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
pg = comp.appendCustomPage('Region')
pmenu(pg, 'Shape', 'Shape', ['full', 'band'], ['Full Frame', 'Band'], 'band')
num(pg, 'Centerx', 'Center X', 0.6, 0.0, 1.0, FREE)
num(pg, 'Centery', 'Center Y', 0.5, 0.0, 1.0, FREE)
num(pg, 'Width', 'Width', 0.3, 0.0, 1.0)
num(pg, 'Height', 'Height', 0.5, 0.0, 1.0)
num(pg, 'Angle', 'Angle (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Feather', 'Feather', 0.0, 0.0, 0.2)                 # fracción del alto, hacia dentro
for n in ('Centerx', 'Centery', 'Width', 'Height', 'Feather'):
	comp.par[n].enableExpr = "me.par.Shape == 'band'"

pg = comp.appendCustomPage('Stretch')
pmenu(pg, 'Stretchaxis', 'Axis', ['horizontal', 'vertical'], ['Horizontal', 'Vertical'], 'horizontal')
num(pg, 'Anchor', 'Anchor', -1.0, -1.0, 1.0, (True, True))     # −1 = izquierda / abajo, 0 = centro, 1 = derecha / arriba
num(pg, 'Amount', 'Amount', 1.0, 0.0, 1.0, (True, True))       # 1 = arrastre de una línea, 0,5 = estirado ×2

pg = comp.appendCustomPage('Wave')
pmenu(pg, 'Wavedir', 'Direction', ['x', 'y'], ['Displace X (along Y)', 'Displace Y (along X)'], 'y')
pmenu(pg, 'Waveshape', 'Shape', ['sine', 'triangle', 'noise'], ['Sine', 'Triangle', 'Noise'], 'sine')
num(pg, 'Waveamp', 'Amplitude', 0.01, 0.0, 0.2, FREE)          # fracción del alto
num(pg, 'Wavelength', 'Wavelength', 0.08, 0.005, 1.0)          # fracción del alto
num(pg, 'Wavephase', 'Phase', 0.0, 0.0, 1.0, FREE)             # ciclos
num(pg, 'Wavespeed', 'Speed (cycles/s)', 0.2, -2.0, 2.0, FREE)

pg = comp.appendCustomPage('Liquify')
num(pg, 'Liqamount', 'Amount', 0.0, 0.0, 0.2)                  # fracción del alto
num(pg, 'Liqscale', 'Scale', 0.25, 0.02, 1.0)                  # tamaño de las formas, fracción del alto
num(pg, 'Liqspeed', 'Speed', 0.2, 0.0, 2.0)                    # cambios de forma por segundo
inum(pg, 'Liqdetail', 'Detail', 2, 1, 3, (True, True))         # octavas

pg = comp.appendCustomPage('Look')
num(pg, 'Fringe', 'RGB Fringe (px)', 0.0, 0.0, 20.0)           # separación de canales en el eje del Stretch
num(pg, 'Edgeglitch', 'Edge Glitch', 0.0, 0.0, 1.0)
num(pg, 'Edgewidth', 'Edge Width', 0.03, 0.0, 0.2)             # fracción del alto, a cada lado del borde
comp.par.Edgewidth.enableExpr = "me.par.Shape == 'band' and me.par.Edgeglitch > 0"

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Tiempo: velocidades integradas (cambiar Speed no salta)
# ---------------------------------------------------------------------------
P = 'parent().par.'
tr = make(constantCHOP, 'time_rate', -600, -250)
for i, (n, e) in enumerate((('wave', P + 'Wavespeed'), ('liq', P + 'Liqspeed'), ('clock', '1'))):
	setpar(tr, 'const%dname' % i, n)
	setexpr(tr, 'const%dvalue' % i, e)
ts = make(speedCHOP, 'time_speed', -425, -250)
ts.inputConnectors[0].connect(tr)
nt = make(nullCHOP, 'null_time', -250, -250)
nt.inputConnectors[0].connect(ts)

# ---------------------------------------------------------------------------
# 3. Shader
# ---------------------------------------------------------------------------
SMEAR = '''// smear: por píxel, de qué punto de la imagen leer. Liquify → Region → Wave → Stretch → Look.
out vec4 fragColor;
uniform vec4 uRegion;   // x, y = centro (0..1), z, w = ancho, alto (fracción del cuadro)
uniform vec4 uRegion2;  // x = ángulo (rad), y = feather (fracción del alto), z = shape (0 full, 1 band)
uniform vec4 uStretch;  // x = eje (0 horizontal, 1 vertical), y = ancla (−1..1), z = amount
uniform vec4 uWave;     // x = amplitud, y = longitud de onda (fracción del alto), z = fase (ciclos), w = forma
uniform vec4 uWave2;    // x = dirección (0 desplaza X, 1 desplaza Y)
uniform vec4 uLiq;      // x = amount, y = escala (fracción del alto), z = tiempo (formas), w = octavas
uniform vec4 uLook;     // x = fringe px, y = edge glitch, z = ancho del borde (fracción del alto), w = reloj (s)

const float TAU = 6.28318531;

uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float H1(int i, uint s) { return float(Hash(uint(i + 1048576) * 747796405u + s * 2891336453u) & 0xFFFFFFu) / 16777216.0; }
float H2(ivec2 i, uint s)
{
	uvec2 u = uvec2(i + 1048576);
	return float(Hash(u.x * 1973u + u.y * 9277u * 1024u + s * 26699u) & 0xFFFFFFu) / 16777216.0;   // un solo hash por esquina
}
// ruido de valor suave en [−1, 1]
float Noise1(float x, uint s)
{
	float i = floor(x), f = x - i;
	f = f * f * (3.0 - 2.0 * f);
	return mix(H1(int(i), s), H1(int(i) + 1, s), f) * 2.0 - 1.0;
}
vec2 Rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }

float WaveF(float x, int shape)
{
	if (shape == 0) return sin(TAU * x);
	if (shape == 1) return 1.0 - 4.0 * abs(fract(x + 0.25) - 0.5);
	return Noise1(x * 2.0, 7u);
}

// ruido de valor suave 2D (2 componentes) en [−1, 1] desde la textura 256² (entrada 1): una lectura
// filtrada con la interpolación suavizada a mano; cada semilla lee en otra zona de la textura
vec2 TexNoise(vec2 p, int seed)
{
	vec2 x = p + vec2(H1(seed, 11u), H1(seed, 13u)) * 256.0;
	vec2 i = floor(x), f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return texture(sTD2DInputs[1], fract((i + f + 0.5) / 256.0)).rg * 2.0 - 1.0;
}

// desplazamiento de Liquify (en unidades de escala), formas que cambian con el tiempo: mezcla de 2 semillas
vec2 Liquify(vec2 p, float t, int oct)
{
	int k = int(floor(t));
	float f = fract(t);
	f = f * f * (3.0 - 2.0 * f);
	vec2 d = vec2(0.0);
	float amp = 1.0, norm = 0.0;
	for (int o = 0; o < 3; o++)
	{
		if (o >= oct) break;
		vec2 a = TexNoise(p, k * 4 + o);
		vec2 b = f > 0.0 ? TexNoise(p, k * 4 + 4 + o) : a;
		d += mix(a, b, f) * amp;
		norm += amp;
		p *= 2.03;
		amp *= 0.5;
	}
	return d / norm;
}

void main()
{
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = gl_FragCoord.xy;
	float H = res.y;
	bool full = uRegion2.z < 0.5;
	float ang = uRegion2.x;
	vec2 c = full ? res * 0.5 : uRegion.xy * res;
	vec2 hs = full ? res * 0.5 : max(uRegion.zw * res * 0.5, vec2(0.5));
	vec2 q = Rot(p - c, -ang);                                   // coordenadas de la región
	vec2 s = q;

	// 1. Liquify
	if (uLiq.x > 0.0)
	{
		float sc = max(uLiq.y * H, 1.0);
		s += Liquify(q / sc, uLiq.z, int(uLiq.w + 0.5)) * uLiq.x * H;
	}

	// 2. Region (sobre lo deformado: el contorno sigue al Liquify)
	float m = 1.0;
	if (!full)
	{
		vec2 d2 = abs(s) - hs;
		float d = max(d2.x, d2.y);
		float fw = uRegion2.y * H;
		m = fw > 0.5 ? clamp(-d / fw, 0.0, 1.0) : clamp(0.5 - d, 0.0, 1.0);
	}

	// 3. Wave
	if (uWave.x != 0.0)
	{
		float lam = max(uWave.y * H, 1.0);
		int sh = int(uWave.w + 0.5);
		if (uWave2.x < 0.5) s.x += uWave.x * H * WaveF(s.y / lam + uWave.z, sh);
		else                s.y += uWave.x * H * WaveF(s.x / lam + uWave.z, sh);
	}

	// 4. Stretch hacia el ancla
	int ax = int(uStretch.x + 0.5);
	float a0 = uStretch.y * hs[ax];
	s[ax] = a0 + (s[ax] - a0) * (1.0 - uStretch.z);

	vec2 pos = mix(p, c + Rot(s, ang), m);

	// 5a. Edge Glitch: filas finas desplazadas a lo largo de X local junto a los bordes de arriba / abajo
	float glitch = 0.0;
	if (!full && uLook.y > 0.0)
	{
		float ew = max(uLook.z * H, 1.0);
		float e = abs(abs(q.y) - hs.y);
		if (e < ew && abs(q.x) < hs.x + ew)
		{
			int row = int(floor(q.y / 2.0));
			int tick = int(floor(uLook.w * 15.0));
			float r = H2(ivec2(row, tick), 3u);
			if (r < 0.6 * uLook.y)
			{
				glitch = (1.0 - e / ew);
				float off = (H2(ivec2(row, tick), 5u) * 2.0 - 1.0) * uLook.y * 0.15 * H * glitch;
				pos += Rot(vec2(off, 0.0), ang);
			}
		}
	}

	// 5b. Fringe: R y B separados en el eje del Stretch
	vec2 uv = pos / res;
	float f = uLook.x * max(m, 0.0) + glitch * uLook.y * 12.0;
	vec4 col;
	if (f > 0.01)
	{
		vec2 dir = Rot(ax == 0 ? vec2(1.0, 0.0) : vec2(0.0, 1.0), ang) * f / res;
		vec4 r = texture(sTD2DInputs[0], uv + dir);
		vec4 g = texture(sTD2DInputs[0], uv);
		vec4 b = texture(sTD2DInputs[0], uv - dir);
		col = vec4(r.r, g.g, b.b, max(g.a, max(r.a, b.a)));
	}
	else
		col = texture(sTD2DInputs[0], uv);
	fragColor = TDOutputSwizzle(col);
}
'''
NOISE = '''// textura de ruido 256²: un valor al azar por texel y canal (sin entradas: cocina una vez)
out vec4 fragColor;
uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
void main()
{
	uvec2 p = uvec2(gl_FragCoord.xy);
	uint h = Hash(p.x + p.y * 256u + 12345u);
	vec4 v = vec4(h & 255u, (h >> 8) & 255u, (h >> 16) & 255u, h >> 24) / 255.0;
	fragColor = TDOutputSwizzle(v);
}
'''
i1 = make(inTOP, 'in1', -600, 0)
nd = make(textDAT, 'noise_shader', -775, -150)
nd.par.language = 'glsl'
nd.text = NOISE
nz = make(glslTOP, 'noise_tex', -600, -150)
setpar(nz, 'pixeldat', 'noise_shader')
setpar(nz, 'computedat', '')
setpar(nz, 'outputresolution', 'custom')
setpar(nz, 'resolutionw', 256)
setpar(nz, 'resolutionh', 256)
setpar(nz, 'format', 'rgba8fixed')
for d in list(nz.docked):
	if d is not nd:
		d.destroy()
sd = make(textDAT, 'smear_shader', -425, 150)
sd.par.language = 'glsl'
sd.text = SMEAR
sm = make(glslTOP, 'smear', -425, 0)
sm.inputConnectors[0].connect(i1)
sm.inputConnectors[1].connect(nz)      # ruido de Liquify
setpar(sm, 'pixeldat', 'smear_shader')
setpar(sm, 'computedat', '')
setpar(sm, 'outputresolution', 'useinput')
setpar(sm, 'format', 'useinput')
setpar(sm, 'inputextenduv', 'hold')          # el arrastre y las ondas leen fuera del cuadro

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

# el tiempo solo se lee si hace falta: con Speed 0 / Amount 0 el shader no cocina cada frame
T = "op('null_time')['%s']"
uniforms(sm, [
	('uRegion', (P + 'Centerx', P + 'Centery', P + 'Width', P + 'Height')),
	('uRegion2', ('math.radians(%sAngle.eval())' % P, P + 'Feather', "['full', 'band'].index(%sShape.eval())" % P)),
	('uStretch', ("['horizontal', 'vertical'].index(%sStretchaxis.eval())" % P, P + 'Anchor', P + 'Amount')),
	('uWave', (P + 'Waveamp', P + 'Wavelength',
			   "%sWavephase.eval() + (%s %% 1000.0 if %sWavespeed.eval() != 0 and %sWaveamp.eval() != 0 else 0)" % (P, T % 'wave', P, P),
			   "['sine', 'triangle', 'noise'].index(%sWaveshape.eval())" % P)),
	('uWave2', ("['x', 'y'].index(%sWavedir.eval())" % P,)),
	('uLiq', (P + 'Liqamount', P + 'Liqscale',
			  "(%s %% 10000.0) if %sLiqamount.eval() > 0 and %sLiqspeed.eval() > 0 else 0" % (T % 'liq', P, P),
			  P + 'Liqdetail')),
	('uLook', (P + 'Fringe', P + 'Edgeglitch', P + 'Edgewidth',
			   "(%s %% 10000.0) if %sEdgeglitch.eval() > 0 else 0" % (T % 'clock', P))),
])
for d in list(sm.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'smear_info', -250, 150)
setpar(info, 'op', 'smear')

nf = make(nullTOP, 'null_fx', -250, 0)
nf.inputConnectors[0].connect(sm)
cr = make(crossTOP, 'cross1', -75, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 100, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 275, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'smear'
comp.par.opviewer = './out1'
print('build1: hecho')

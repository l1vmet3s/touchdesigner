# smearFX — build2: varias regiones y Slices (fase 2)
# Ejecutar DENTRO del COMP después de build1 (build1 → build2). Idempotente; conserva el panel.
#
#   - Region: Layout Manual (lista Bands, hasta 8) o Random (Count, Seed, rangos de tamaño, Angle
#     Jitter). La página de build1 (una sola banda) se sustituye; sus valores pasan a la banda 1.
#   - bands (Script CHOP): 2 muestras por banda → array de uniforms uBands del shader
#     (cx, cy, w, h en fracción del cuadro) y (ángulo en rad, índice, 0, 0). Solo cocina al cambiar
#     un parámetro de la región.
#   - Slices: cada banda partida en N tiras; por tira, desfase al azar en X / Y, onda sí / no
#     (Wave Chance) y fase al azar (Phase Spread).
#   - Shader: sustituye al de build1. Liquify pasa a coordenadas del cuadro (común a todas las bandas);
#     cada banda se mezcla encima de la anterior con su máscara (la última, encima).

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

# ---------------------------------------------------------------------------
# 1. Parámetros: Region (nueva) y Slices
# ---------------------------------------------------------------------------
PAGES = ('Region', 'Slices')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.style in ('Pulse', 'Momentary'):
				continue
			saved[p.name] = (p.mode, p.expr, p.val, p.style)
# build1 tenía una sola banda: sus valores pasan a la banda 1
for old, new in (('Centerx', 'Bands0centerx'), ('Centery', 'Bands0centery'), ('Width', 'Bands0width'), ('Height', 'Bands0height')):
	if old in saved and new not in saved:
		saved[new] = saved[old]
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

FREE = (False, False)
pg = comp.appendCustomPage('Region')
pmenu(pg, 'Shape', 'Shape', ['full', 'band'], ['Full Frame', 'Bands'], 'band')
pmenu(pg, 'Layout', 'Layout', ['manual', 'random'], ['Manual (list)', 'Random'], 'manual')
num(pg, 'Angle', 'Angle (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Feather', 'Feather', 0.0, 0.0, 0.2)
inum(pg, 'Count', 'Count', 3, 1, 8, (True, True))
inum(pg, 'Bandseed', 'Seed', 1, 0, 9999)
num(pg, 'Widthmin', 'Width Min', 0.1, 0.0, 1.0)
num(pg, 'Widthmax', 'Width Max', 0.4, 0.0, 1.0)
num(pg, 'Heightmin', 'Height Min', 0.1, 0.0, 1.0)
num(pg, 'Heightmax', 'Height Max', 0.5, 0.0, 1.0)
num(pg, 'Anglejitter', 'Angle Jitter (deg)', 0.0, 0.0, 90.0)
pg.appendSequence('Bands', label='Bands')
num(pg, 'Centerx', 'Center X', 0.6, 0.0, 1.0, FREE)
num(pg, 'Centery', 'Center Y', 0.5, 0.0, 1.0, FREE)
num(pg, 'Width', 'Width', 0.3, 0.0, 1.0)
num(pg, 'Height', 'Height', 0.5, 0.0, 1.0)
comp.seq.Bands.blockSize = 4
comp.seq.Bands.numBlocks = 1
for n in ('Layout', 'Feather'):
	comp.par[n].enableExpr = "me.par.Shape == 'band'"
for n in ('Count', 'Bandseed', 'Widthmin', 'Widthmax', 'Heightmin', 'Heightmax', 'Anglejitter'):
	comp.par[n].enableExpr = "me.par.Shape == 'band' and me.par.Layout == 'random'"

pg = comp.appendCustomPage('Slices')
inum(pg, 'Slices', 'Slices', 1, 1, 32)                          # 1 = sin tiras
pmenu(pg, 'Sliceaxis', 'Strips', ['vertical', 'horizontal'], ['Vertical', 'Horizontal'], 'vertical')
num(pg, 'Sliceoffx', 'Offset X', 0.1, 0.0, 0.5)                 # fracción del ancho, ± al azar por tira
num(pg, 'Sliceoffy', 'Offset Y', 0.0, 0.0, 0.5)                 # fracción del alto
num(pg, 'Slicewave', 'Wave Chance', 1.0, 0.0, 1.0, (True, True))   # tiras con onda (el resto, recta)
num(pg, 'Slicephase', 'Phase Spread', 0.0, 0.0, 1.0, (True, True)) # fase de la onda al azar por tira
inum(pg, 'Sliceseed', 'Seed', 1, 0, 9999)
for n in ('Sliceaxis', 'Sliceoffx', 'Sliceoffy', 'Slicewave', 'Slicephase', 'Sliceseed'):
	comp.par[n].enableExpr = "me.par.Slices > 1"

# restore: primero la longitud de la lista (crea los bloques), después los valores
if 'Bands' in saved:
	comp.seq.Bands.numBlocks = max(1, min(8, int(saved['Bands'][2])))
for name, (mode, expr, val, style) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None or p.style == 'Sequence':
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu:
			if str(val) in p.menuNames:
				p.val = str(val)
			else:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
try:
	comp.sortCustomPages('Region', 'Slices', 'Stretch', 'Wave', 'Liquify', 'Look', 'FX')
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Bandas: Script CHOP → array de uniforms
# ---------------------------------------------------------------------------
BANDS = '''# bands: 2 muestras por banda para el array uBands del shader.
# Muestra 2i: cx, cy, w, h (fracción del cuadro). Muestra 2i + 1: ángulo (rad), índice, 0, 0.
# Lee los parámetros con .eval(): cocina solo cuando cambian.
import math, random

MAXB = 8

def bands(comp):
	ang = comp.par.Angle.eval()
	if comp.par.Shape.eval() == 'full':
		return [(0.5, 0.5, 1.0, 1.0, ang)]
	if comp.par.Layout.eval() == 'manual':
		out = []
		for b in comp.seq.Bands.blocks[:MAXB]:
			out.append((b.par.Centerx.eval(), b.par.Centery.eval(), b.par.Width.eval(), b.par.Height.eval(), ang))
		return out or [(0.5, 0.5, 0.3, 0.5, ang)]
	rng = random.Random(comp.par.Bandseed.eval() * 7919 + 17)
	wl, wh = sorted((comp.par.Widthmin.eval(), comp.par.Widthmax.eval()))
	hl, hh = sorted((comp.par.Heightmin.eval(), comp.par.Heightmax.eval()))
	jit = comp.par.Anglejitter.eval()
	out = []
	for i in range(max(1, min(MAXB, comp.par.Count.eval()))):
		w, h = rng.uniform(wl, wh), rng.uniform(hl, hh)
		cx = rng.uniform(min(w / 2, 0.5), max(1 - w / 2, 0.5))
		cy = rng.uniform(min(h / 2, 0.5), max(1 - h / 2, 0.5))
		out.append((cx, cy, w, h, ang + rng.uniform(-jit, jit)))
	return out

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	b = bands(scriptOp.parent())
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 2 * len(b)
	cols = {'cx': [], 'cy': [], 'w': [], 'h': []}
	for i, (cx, cy, w, h, a) in enumerate(b):
		for k, v in zip(('cx', 'cy', 'w', 'h'), (cx, cy, w, h)):
			cols[k].append(v)
		for k, v in zip(('cx', 'cy', 'w', 'h'), (math.radians(a), float(i), 0.0, 0.0)):
			cols[k].append(v)
	for k in ('cx', 'cy', 'w', 'h'):
		scriptOp.appendChan(k).vals = cols[k]
	return
'''
bd = make(textDAT, 'bands_script', -775, 150)
bd.par.language = 'python'
bd.text = BANDS
bc = make(scriptCHOP, 'bands', -600, 150)
setpar(bc, 'callbacks', 'bands_script')
for d in list(bc.docked):
	if d is not bd:
		d.destroy()
bc.cook(force=True)

# ---------------------------------------------------------------------------
# 3. Shader (sustituye al de build1)
# ---------------------------------------------------------------------------
SMEAR = '''// smear (fase 2): Liquify (cuadro) → por banda: Region → Slices → Wave → Stretch → Edge Glitch → Fringe.
// Entradas: 0 = imagen, 1 = ruido 256².
out vec4 fragColor;
uniform vec4 uBands[16];  // 2 por banda: (cx, cy, w, h) fracción del cuadro; (ángulo rad, índice, 0, 0)
uniform vec4 uRegion2;    // x = nº de bandas, y = feather (fracción del alto), z = shape (0 full, 1 band)
uniform vec4 uSlice;      // x = nº de tiras, y = eje (0 verticales, 1 horizontales), z = offset X, w = offset Y
uniform vec4 uSlice2;     // x = wave chance, y = phase spread, z = semilla
uniform vec4 uStretch;    // x = eje (0 horizontal, 1 vertical), y = ancla (−1..1), z = amount
uniform vec4 uWave;       // x = amplitud, y = longitud de onda (fracción del alto), z = fase (ciclos), w = forma
uniform vec4 uWave2;      // x = dirección (0 desplaza X, 1 desplaza Y)
uniform vec4 uLiq;        // x = amount, y = escala (fracción del alto), z = tiempo (formas), w = octavas
uniform vec4 uLook;       // x = fringe px, y = edge glitch, z = ancho del borde (fracción del alto), w = reloj (s)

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
	int nb = clamp(int(uRegion2.x + 0.5), 1, 8);
	int ax = int(uStretch.x + 0.5);
	int ns = max(int(uSlice.x + 0.5), 1);
	int sax = int(uSlice.y + 0.5);
	uint sseed = uint(uSlice2.z);

	// 1. Liquify en coordenadas del cuadro (común a todas las bandas; deforma también sus contornos)
	vec2 pw = p;
	if (uLiq.x > 0.0)
	{
		float sc = max(uLiq.y * H, 1.0);
		pw += Liquify(p / sc, uLiq.z, int(uLiq.w + 0.5)) * uLiq.x * H;
	}

	vec2 pos = p;
	float fm = 0.0;                 // máscara para el Fringe
	vec2 fdir = vec2(1.0, 0.0);     // eje del Stretch de la banda de encima
	vec2 goff = vec2(0.0);          // Edge Glitch acumulado
	float gw = 0.0;
	for (int i = 0; i < 8; i++)
	{
		if (i >= nb) break;
		vec4 g = uBands[2 * i], e = uBands[2 * i + 1];
		vec2 c = g.xy * res;
		vec2 hs = full ? res * 0.5 : max(g.zw * res * 0.5, vec2(0.5));
		float ang = e.x;
		vec2 s = Rot(pw - c, -ang);

		// Edge Glitch (sobre la banda sin deformar): filas finas desplazadas junto a arriba / abajo
		if (!full && uLook.y > 0.0)
		{
			vec2 q = Rot(p - c, -ang);
			float ew = max(uLook.z * H, 1.0);
			float ed = abs(abs(q.y) - hs.y);
			if (ed < ew && abs(q.x) < hs.x + ew)
			{
				int row = int(floor(q.y / 2.0));
				int tick = int(floor(uLook.w * 15.0)) + i * 7919;
				if (H2(ivec2(row, tick), 3u) < 0.6 * uLook.y)
				{
					float w = 1.0 - ed / ew;
					goff += Rot(vec2((H2(ivec2(row, tick), 5u) * 2.0 - 1.0) * uLook.y * 0.15 * H * w, 0.0), ang);
					gw = max(gw, w);
				}
			}
		}

		// 2. Region
		float m = 1.0;
		if (!full)
		{
			vec2 d2 = abs(s) - hs;
			float d = max(d2.x, d2.y);
			float fw = uRegion2.y * H;
			m = fw > 0.5 ? clamp(-d / fw, 0.0, 1.0) : clamp(0.5 - d, 0.0, 1.0);
		}
		if (m <= 0.0) continue;

		// 3. Slices: tira de esta posición; desfase, onda sí / no y fase por tira
		float wamp = uWave.x, wph = uWave.z;
		if (ns > 1)
		{
			int k = clamp(int(floor((s[sax] + hs[sax]) / (2.0 * hs[sax]) * float(ns))), 0, ns - 1);
			ivec2 id = ivec2(k, i);
			s.x += (H2(id, sseed * 4u + 1u) * 2.0 - 1.0) * uSlice.z * res.x;
			s.y += (H2(id, sseed * 4u + 2u) * 2.0 - 1.0) * uSlice.w * res.y;
			if (H2(id, sseed * 4u + 3u) >= uSlice2.x) wamp = 0.0;
			wph += H2(id, sseed * 4u + 4u) * uSlice2.y;
		}

		// 4. Wave
		if (wamp != 0.0)
		{
			float lam = max(uWave.y * H, 1.0);
			int sh = int(uWave.w + 0.5);
			if (uWave2.x < 0.5) s.x += wamp * H * WaveF(s.y / lam + wph, sh);
			else                s.y += wamp * H * WaveF(s.x / lam + wph, sh);
		}

		// 5. Stretch hacia el ancla
		float a0 = uStretch.y * hs[ax];
		s[ax] = a0 + (s[ax] - a0) * (1.0 - uStretch.z);

		pos = mix(pos, c + Rot(s, ang), m);
		fm = max(fm, m);
		fdir = Rot(ax == 0 ? vec2(1.0, 0.0) : vec2(0.0, 1.0), ang);
	}
	pos += goff;

	// 6. Fringe: R y B separados en el eje del Stretch
	vec2 uv = pos / res;
	float f = uLook.x * fm + gw * uLook.y * 12.0;
	vec4 col;
	if (f > 0.01)
	{
		vec2 dir = fdir * f / res;
		vec4 r = texture(sTD2DInputs[0], uv + dir);
		vec4 gg = texture(sTD2DInputs[0], uv);
		vec4 b = texture(sTD2DInputs[0], uv - dir);
		col = vec4(r.r, gg.g, b.b, max(gg.a, max(r.a, b.a)));
	}
	else
		col = texture(sTD2DInputs[0], uv);
	fragColor = TDOutputSwizzle(col);
}
'''
sm = comp.op('smear')
comp.op('smear_shader').text = SMEAR
setpar(sm, 'array0name', 'uBands')
setpar(sm, 'array0type', 'vec4')
setpar(sm, 'array0arraytype', 'uniformarray')
setpar(sm, 'array0chop', 'bands')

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

P = 'parent().par.'
T = "op('null_time')['%s']"
uniforms(sm, [
	('uRegion2', ("op('bands').numSamples // 2", P + 'Feather', "['full', 'band'].index(%sShape.eval())" % P)),
	('uSlice', (P + 'Slices', "['vertical', 'horizontal'].index(%sSliceaxis.eval())" % P, P + 'Sliceoffx', P + 'Sliceoffy')),
	('uSlice2', (P + 'Slicewave', P + 'Slicephase', P + 'Sliceseed')),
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
comp.par.Edgewidth.enableExpr = "me.par.Shape == 'band' and me.par.Edgeglitch > 0"
print('build2: hecho')

# ditherFX — build1: dithering (v2, fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → grid (Resolution TOP: una muestra por celda de Pixel Size, media por mipmap, 16f)
#   in1 + grid → dither (GLSL: 1 lectura por píxel + umbral del patrón + tono + color) → null_fx
#   null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#
# Patrones (umbral t ∈ [0, 1) por celda, sin estado): Bayer 2 / 4 / 8, Noise (Interleaved Gradient
# Noise: grano fino sin patrón), Random (ruido blanco, animable), Halftone (puntos que crecen),
# Lines (líneas que engordan), Crosshatch (dos tramas). Levels: cuantización con dither entre niveles.
# Color: Mono (tintas 1 y 2) · RGB (cada canal) · Inks 2–4 (RGBA: alpha 0 = transparente).
# Salida premultiplicada; el alpha de la entrada también se tramea.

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
PAGES = ('Dither', 'Tone', 'Color', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES or pg.name == 'Dither':       # la v1 tenía todo en una página Dither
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

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

PATTERNS = ['bayer2', 'bayer4', 'bayer8', 'noise', 'random', 'halftone', 'lines', 'crosshatch']
pg = comp.appendCustomPage('Dither')
pmenu(pg, 'Pattern', 'Pattern', PATTERNS,
	  ['Bayer 2×2', 'Bayer 4×4', 'Bayer 8×8', 'Noise (blue-ish)', 'Random (white)', 'Halftone (dots)', 'Lines', 'Crosshatch'], 'bayer8')
inum(pg, 'Pixelsize', 'Pixel Size (px)', 2, 1, 32)                    # resolución del dither
num(pg, 'Patternscale', 'Pattern Scale (cells)', 1.0, 1.0, 16.0)     # celdas por elemento del patrón
num(pg, 'Patternangle', 'Pattern Angle (deg)', 45.0, -90.0, 90.0, (False, False))
inum(pg, 'Levels', 'Levels', 2, 2, 16)                               # 2 = 1 bit (Mono / RGB)
inum(pg, 'Seed', 'Seed', 1, 0, 9999)
toggle(pg, 'Animate', 'Animate Random', False)
comp.par.Patternangle.enableExpr = "me.par.Pattern in ('halftone', 'lines', 'crosshatch')"
for n in ('Seed', 'Animate'):
	comp.par[n].enableExpr = "me.par.Pattern == 'random'"

pg = comp.appendCustomPage('Tone')
num(pg, 'Brightness', 'Brightness', 0.0, -1.0, 1.0, (False, False))
num(pg, 'Contrast', 'Contrast', 1.0, 0.0, 3.0)
num(pg, 'Gamma', 'Gamma', 1.0, 0.2, 3.0)
num(pg, 'Threshold', 'Threshold', 0.0, -0.5, 0.5, (False, False))   # desplaza el umbral del patrón
toggle(pg, 'Invert', 'Invert', False)

pg = comp.appendCustomPage('Color')
# Mono: tono → entre Shadows y Lights, con Levels. RGB: cada canal con Levels.
# Inks: el tono se reparte entre 2–4 tintas (Shadows → Mid 1 → Mid 2 → Lights) y se tramea entre
# cada dos vecinas. Una tinta con alpha 0 deja ese tramo transparente (p. ej. el fondo).
pmenu(pg, 'Colormode', 'Color Mode', ['mono', 'rgb', 'inks'], ['Mono', 'RGB', 'Inks'], 'mono')
pmenu(pg, 'Inkcount', 'Inks', ['2', '3', '4'], ['2', '3', '4'], '3')
rgba(pg, 'Shadows', 'Shadows', (0.05, 0.05, 0.1, 1.0))
rgba(pg, 'Mid1', 'Mid 1', (0.9, 0.2, 0.25, 1.0))
rgba(pg, 'Mid2', 'Mid 2', (1.0, 0.8, 0.15, 1.0))
rgba(pg, 'Lights', 'Lights', (1.0, 1.0, 1.0, 1.0))
comp.par.Inkcount.enableExpr = "me.par.Colormode == 'inks'"
for ch in 'rgba':
	# int() de un Menu da su índice, no su valor: .eval()
	comp.par['Mid1' + ch].enableExpr = "me.par.Colormode == 'inks' and int(me.par.Inkcount.eval()) >= 3"
	comp.par['Mid2' + ch].enableExpr = "me.par.Colormode == 'inks' and int(me.par.Inkcount.eval()) >= 4"
	comp.par['Shadows' + ch].enableExpr = "me.par.Colormode != 'rgb'"
	comp.par['Lights' + ch].enableExpr = "me.par.Colormode != 'rgb'"
comp.par.Levels.enableExpr = "me.par.Colormode != 'inks'"

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
# v1: resDown / resUp / glsl1 → fuera
for old in ('resDown', 'resUp', 'glsl1', 'glsl1_info', 'dither_pixel', 'glsl1_compute'):
	o = comp.op(old)
	if o is not None:
		o.destroy()

i1 = make(inTOP, 'in1', -600, 0)
# rejilla: una muestra por celda (media de la celda por mipmap); 16f para no perder tono al tramear
gr = make(resolutionTOP, 'grid', -425, -150)
gr.inputConnectors[0].connect(i1)
setpar(gr, 'outputresolution', 'custom')
setexpr(gr, 'resolutionw', "max(1, int(math.ceil(op('in1').width / max(%sPixelsize.eval(), 1))))" % P)
setexpr(gr, 'resolutionh', "max(1, int(math.ceil(op('in1').height / max(%sPixelsize.eval(), 1))))" % P)
setpar(gr, 'inputfiltertype', 'mipmap')
setpar(gr, 'format', 'rgba16float')

DITHER = '''// dither: una lectura de la rejilla por píxel; umbral del patrón por celda; tono; color.
// Entradas: 0 = in1 (resolución de salida), 1 = grid (una muestra por celda, premultiplicada)
out vec4 fragColor;
uniform vec4 uGrid;    // x = Pixel Size px, y = Pattern Scale (celdas), z = ángulo (rad), w = patrón
uniform vec4 uTone;    // x = Brightness, y = Contrast, z = Gamma, w = Threshold
uniform vec4 uMode;    // x = modo (0 mono, 1 rgb, 2 inks), y = Levels, z = nº de tintas, w = Invert
uniform vec4 uSeed;    // x = semilla (Seed, o el frame con Animate)
uniform vec4 uInk0;    // RGBA: Shadows
uniform vec4 uInk1;    // Mid 1
uniform vec4 uInk2;    // Mid 2
uniform vec4 uInk3;    // Lights

float Bayer2(ivec2 p) { return float(((p.x ^ p.y) & 1) * 2 + (p.y & 1)) / 4.0; }   // [[0 2] [3 1]]
float Bayer4(ivec2 p)
{
	return (Bayer2(p) + Bayer2(p >> 1) / 4.0);
}
float Bayer8(ivec2 p)
{
	return (Bayer2(p) + Bayer2(p >> 1) / 4.0 + Bayer2(p >> 2) / 16.0);
}
uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
vec2 Rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }
// área de un círculo de radio r (en celdas) recortado a su celda: lineal en cobertura hasta tapar las esquinas
float DiskArea(float r)
{
	float A = 3.14159265 * r * r;
	if (r > 0.5)
		A -= 4.0 * (r * r * acos(min(0.5 / r, 1.0)) - 0.5 * sqrt(r * r - 0.25));
	return clamp(A, 0.0, 0.9999);
}

// umbral del patrón en [0, 1) para la celda (coordenadas de celda); 1 = hace falta mucha luz
float Threshold(vec2 cell)
{
	int k = int(uGrid.w + 0.5);
	float sc = max(uGrid.y, 1.0);
	if (k <= 2)
	{
		ivec2 q = ivec2(floor(cell / sc));
		float t = k == 0 ? Bayer2(q) : k == 1 ? Bayer4(q) : Bayer8(q);
		float n = k == 0 ? 4.0 : k == 1 ? 16.0 : 64.0;
		return t + 0.5 / n;                       // centro del escalón
	}
	if (k == 3)
	{
		vec2 q = floor(cell / sc);
		return fract(52.9829189 * fract(dot(q, vec2(0.06711056, 0.00583715))));   // IGN
	}
	if (k == 4)
	{
		uvec2 q = uvec2(ivec2(floor(cell / sc)) + 32768);
		return float(Hash(q.x * 1973u + q.y * 9277u + uint(uSeed.x) * 26699u) & 0xFFFFFFu) / 16777216.0;
	}
	// tramas: oscuro donde t < 1 − tono → t = fracción del elemento ya cubierta a esa distancia
	vec2 p = Rot(cell + 0.5, uGrid.z) / sc;
	vec2 f = fract(p) - 0.5;
	if (k == 5) return DiskArea(length(f));                              // puntos: área = oscuridad
	float a = 2.0 * abs(f.y), b = 2.0 * abs(f.x);
	if (k == 6) return a;                                                // líneas: ancho = oscuridad
	return a < 0.5 ? a : 0.5 + 0.5 * b;    // crosshatch: 1.ª trama hasta media celda, la 2.ª desde el 50 % (lineal)
}

float Tone(float v)
{
	v = (v - 0.5) * uTone.y + 0.5 + uTone.x;
	v = pow(clamp(v, 0.0, 1.0), 1.0 / max(uTone.z, 0.01));
	return uMode.w > 0.5 ? 1.0 - v : v;
}

// cuantización con dither: L niveles, t = umbral
float Quant(float v, float L, float t)
{
	return clamp(floor(v * (L - 1.0) + t), 0.0, L - 1.0) / (L - 1.0);
}

// tinta i de n, de oscura a clara: Shadows, (Mid 1), (Mid 2), Lights
vec4 Ink(int i, int n) { return i == 0 ? uInk0 : i == n - 1 ? uInk3 : i == 1 ? uInk1 : uInk2; }

void main()
{
	vec2 px = gl_FragCoord.xy;
	vec2 cell = floor(px / max(uGrid.x, 1.0));
	ivec2 gs = textureSize(sTD2DInputs[1], 0);
	vec4 g = texelFetch(sTD2DInputs[1], clamp(ivec2(cell), ivec2(0), gs - 1), 0);
	vec3 rgb = g.a > 0.0 ? g.rgb / g.a : vec3(0.0);
	float t = clamp(Threshold(cell) - uTone.w, 0.0, 0.9999);
	float a = step(t, g.a);                                           // el alpha de la entrada, trameado
	int mode = int(uMode.x + 0.5);
	vec4 col;
	if (mode == 1)
	{
		float L = max(uMode.y, 2.0);
		vec3 v = vec3(Tone(rgb.r), Tone(rgb.g), Tone(rgb.b));
		col = vec4(Quant(v.r, L, t), Quant(v.g, L, t), Quant(v.b, L, t), 1.0);
	}
	else
	{
		float v = Tone(dot(rgb, vec3(0.299, 0.587, 0.114)));
		if (mode == 0)
		{
			float q = Quant(v, max(uMode.y, 2.0), t);
			col = mix(uInk0, uInk3, q);
		}
		else
		{
			int n = clamp(int(uMode.z + 0.5), 2, 4);
			float s = v * float(n - 1);
			int i = min(int(floor(s)), n - 2);
			col = Ink(s - float(i) > t ? i + 1 : i, n);
		}
	}
	a *= col.a;
	fragColor = TDOutputSwizzle(vec4(col.rgb * a, a));
}
'''
dd = make(textDAT, 'dither_shader', -250, 150)
dd.par.language = 'glsl'
dd.text = DITHER
dt = make(glslTOP, 'dither', -250, 0)
dt.inputConnectors[0].connect(i1)
dt.inputConnectors[1].connect(gr)
setpar(dt, 'pixeldat', 'dither_shader')
setpar(dt, 'computedat', '')
setpar(dt, 'outputresolution', 'useinput')
setpar(dt, 'format', 'rgba8fixed')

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

uniforms(dt, [
	('uGrid', (P + 'Pixelsize', P + 'Patternscale', 'math.radians(%sPatternangle.eval())' % P,
			   "%r.index(%sPattern.eval())" % (PATTERNS, P))),
	('uTone', (P + 'Brightness', P + 'Contrast', P + 'Gamma', P + 'Threshold')),
	('uMode', ("['mono', 'rgb', 'inks'].index(%sColormode.eval())" % P, P + 'Levels', 'int(%sInkcount.eval())' % P, 'float(%sInvert)' % P)),
	('uSeed', ("absTime.frame %% 100000 if %sAnimate.eval() else %sSeed.eval()" % (P, P),)),
	('uInk0', tuple(P + 'Shadows' + c for c in 'rgba')),
	('uInk1', tuple(P + 'Mid1' + c for c in 'rgba')),
	('uInk2', tuple(P + 'Mid2' + c for c in 'rgba')),
	('uInk3', tuple(P + 'Lights' + c for c in 'rgba')),
])
for d in list(dt.docked):
	if d is not dd:
		d.destroy()
info = make(infoDAT, 'dither_info', -75, 150)
setpar(info, 'op', 'dither')

nf = make(nullTOP, 'null_fx', -75, 0)
nf.inputConnectors[0].connect(dt)
# Dry/Wet: input 0 = seco, input 1 = efecto · Bypass: input 1 = seco
cr = make(crossTOP, 'cross1', 100, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 275, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 450, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'dither'
comp.par.opviewer = './out1'
print('build1: hecho')

# stackFX — build1: rack de 4 efectos en cadena (fase 1: motor + efectos sin estado)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → [glsl_slot1 | switch1_slot] → … → [glsl_slot4 | switch4_slot] → null_wet
#       → cross1 (Dry/Wet global: 0 = in1, 1 = cadena) → switch1 (Bypass global) → out1
#   slot_pixel (shader común a los 4 huecos) · util (módulo Python) · param_exec (▲▼)
#
# Cada hueco es un GLSL con todos los efectos; uSlot.x elige cuál y uSlot.y es su Dry/Wet.
# Effect = None, Bypass o Dry/Wet 0 → el Switch del hueco pasa la entrada y su GLSL no cocina.
# Alpha premultiplicado: los efectos de color des-premultiplican, operan y vuelven a multiplicar.

comp = me.parent()
N = 4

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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def slider(p, default, lo, hi, clamp_lo=None, clamp_hi=None):
	"""Float/Int de un componente: slider lo..hi; clamp solo donde se pide (sin techo por defecto)."""
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = clamp_lo is not None
	p.clampMax = clamp_hi is not None
	if clamp_lo is not None:
		p.min = clamp_lo
	if clamp_hi is not None:
		p.max = clamp_hi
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
# 1. Parámetros
# ---------------------------------------------------------------------------
# Efectos de la fase 1 (el índice es el id del shader). build2 añade Trails y Time.
EFFECTS = ['none', 'color', 'gradmap', 'dither', 'chroma', 'mirror']
EFFECT_LABELS = ['None', 'Color', 'Gradmap', 'Dither', 'Chroma', 'Mirror / Kaleido']

PAGES = ('Chain', 'Color', 'Gradmap', 'Dither', 'Chroma', 'Mirror', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Chain')
for k in range(1, N + 1):
	p = menu(pg, 'Effect%d' % k, 'Slot %d Effect' % k, EFFECTS, EFFECT_LABELS, 'none')
	p.startSection = True
	slider(pg.appendFloat('Wet%d' % k, label='Slot %d Dry/Wet' % k)[0], 1.0, 0, 1, 0, 1)
	toggle(pg, 'Bypass%d' % k, 'Slot %d Bypass' % k)
	if k > 1:
		pg.appendPulse('Up%d' % k, label='Slot %d ▲ (swap with %d)' % (k, k - 1))
	if k < N:
		pg.appendPulse('Down%d' % k, label='Slot %d ▼ (swap with %d)' % (k, k + 1))
p = slider(pg.appendFloat('Drywet', label='Dry/Wet')[0], 1.0, 0, 1, 0, 1); p.startSection = True
toggle(pg, 'Bypass', 'Bypass')

pg = comp.appendCustomPage('Color')
slider(pg.appendFloat('Colhue', label='Hue (deg)')[0], 0.0, -180, 180)
slider(pg.appendFloat('Colsat', label='Saturation')[0], 1.0, 0, 2, 0)
slider(pg.appendFloat('Colcontrast', label='Contrast')[0], 1.0, 0, 2, 0)
slider(pg.appendFloat('Colbright', label='Brightness')[0], 0.0, -1, 1)
p = slider(pg.appendFloat('Colblack', label='Black Fade')[0], 0.0, 0, 1, 0, 1); p.startSection = True
slider(pg.appendFloat('Colwhite', label='White Fade')[0], 0.0, 0, 1, 0, 1)
toggle(pg, 'Colinvert', 'Invert')

pg = comp.appendCustomPage('Gradmap')
slider(pg.appendFloat('Gmcontrast', label='Contrast')[0], 0.88, 0, 2, 0)
slider(pg.appendInt('Gmcolors', label='Colors')[0], 4, 2, 4, 2, 4)
menu(pg, 'Gminterp', 'Interpolation', ['smooth', 'steps'], ['Smooth', 'Steps'], 'smooth')
for i, v in enumerate(((0.211, 0.0, 0.0), (1.0, 0.067, 0.244), (1.0, 0.644, 0.194), (0.0, 0.167, 1.0)), 1):
	rgb(pg, 'Gmcolor%d' % i, 'Color %d%s' % (i, ' (shadows)' if i == 1 else ' (lights)' if i == 4 else ''), v)

pg = comp.appendCustomPage('Dither')
slider(pg.appendFloat('Dtpixel', label='Pixel Size (px)')[0], 4.0, 1, 32, 1)
slider(pg.appendFloat('Dtpattern', label='Pattern Size')[0], 1.0, 1, 8, 1)
slider(pg.appendFloat('Dtthreshold', label='Threshold')[0], 0.0, -0.5, 0.5)
menu(pg, 'Dtmode', 'Color Mode', ['mono', 'rgb', 'twocolors'], ['Mono', 'RGB', 'Two Colors'], 'mono')
rgb(pg, 'Dtcolora', 'Color A (lights)', (1.0, 0.92, 0.75))
rgb(pg, 'Dtcolorb', 'Color B (shadows)', (0.05, 0.05, 0.25))
toggle(pg, 'Dtinvert', 'Invert')

pg = comp.appendCustomPage('Chroma')
slider(pg.appendFloat('Chamount', label='Amount')[0], 0.3, 0, 1, 0)
menu(pg, 'Chmode', 'Mode', ['radial', 'directional'], ['Radial', 'Directional'], 'radial')
slider(pg.appendFloat('Chcenterx', label='Center X')[0], 0.5, 0, 1)
slider(pg.appendFloat('Chcentery', label='Center Y')[0], 0.5, 0, 1)
slider(pg.appendFloat('Changle', label='Angle (deg, directional)')[0], 0.0, -180, 180)
slider(pg.appendFloat('Chfalloff', label='Falloff (radial)')[0], 2.0, 1, 5, 1)

pg = comp.appendCustomPage('Mirror')
menu(pg, 'Mimode', 'Mode', ['mirrorx', 'mirrory', 'quad', 'kaleido'],
	 ['Mirror X', 'Mirror Y', 'Quad', 'Kaleido'], 'kaleido')
slider(pg.appendInt('Misegments', label='Segments (kaleido)')[0], 6, 2, 16, 1)
slider(pg.appendFloat('Mirotate', label='Rotation (deg)')[0], 0.0, -180, 180)
slider(pg.appendFloat('Mizoom', label='Zoom')[0], 1.0, 0.25, 4, 0.01)
slider(pg.appendFloat('Micenterx', label='Center X')[0], 0.5, 0, 1)
slider(pg.appendFloat('Micentery', label='Center Y')[0], 0.5, 0, 1)

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', '1.0.0'),
						 ('Module', 'Module', 'stackFX · Módulo 21 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/stackFX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: lo usan las expresiones de los huecos y param_exec.
N = 4
SWAP = ('Effect', 'Wet', 'Bypass')

def on(comp, k):
	# 1 = el hueco k procesa (su Switch muestra el GLSL); 0 = pasa la entrada sin cocinar el GLSL.
	p = comp.par
	return int(getattr(p, 'Effect%d' % k).eval() != 'none'
			   and not getattr(p, 'Bypass%d' % k).eval()
			   and getattr(p, 'Wet%d' % k).eval() > 0)

def fx(comp, k):
	# id del efecto del hueco k para el shader (índice en el menú).
	par = getattr(comp.par, 'Effect%d' % k)
	return list(par.menuNames).index(par.eval())

def swap(comp, a, b):
	# Intercambia dos huecos: efecto, Dry/Wet y Bypass.
	if not (1 <= a <= N and 1 <= b <= N):
		return
	for base in SWAP:
		pa, pb = getattr(comp.par, '%s%d' % (base, a)), getattr(comp.par, '%s%d' % (base, b))
		va, vb = pa.eval(), pb.eval()
		pa.val, pb.val = vb, va
'''
u = make(textDAT, 'util', 350, 250)
setpar(u, 'language', 'python')
u.text = UTIL

PEXEC = '''def onPulse(par):
	n = par.name
	if n.startswith('Up'):
		k = int(n[2:])
		op('util').module.swap(par.owner, k, k - 1)
	elif n.startswith('Down'):
		k = int(n[4:])
		op('util').module.swap(par.owner, k, k + 1)
	return

def onValueChange(par, prev):
	return

def onValuesChanged(changes):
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
pe = make(parameterexecuteDAT, 'param_exec', 525, 250)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', ' '.join(['Up%d' % k for k in range(2, N + 1)] + ['Down%d' % k for k in range(1, N)]))
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
pe.text = PEXEC

# ---------------------------------------------------------------------------
# 3. Shader (común a los 4 huecos)
# ---------------------------------------------------------------------------
SHADER = '''// stackFX slot: un efecto por hueco, elegido por uSlot.x; uSlot.y = Dry/Wet del hueco.
// Alpha premultiplicado: los efectos de color des-premultiplican, operan y vuelven a multiplicar.
uniform vec4 uSlot;     // efecto (0 none, 1 color, 2 gradmap, 3 dither, 4 chroma, 5 mirror), dry/wet
uniform vec4 uCol0;     // hue (grados), saturación, contraste, brillo
uniform vec4 uCol1;     // black fade, white fade, invert
uniform vec4 uGm0;      // contraste, nº de colores, steps
uniform vec4 uGmC1; uniform vec4 uGmC2; uniform vec4 uGmC3; uniform vec4 uGmC4;
uniform vec4 uDt0;      // pixel size (px), pattern size, threshold, modo (0 mono, 1 rgb, 2 dos colores)
uniform vec4 uDt1;      // invert
uniform vec4 uDtA; uniform vec4 uDtB;
uniform vec4 uCh0;      // amount, modo (0 radial, 1 direccional), ángulo (rad), falloff
uniform vec4 uCh1;      // centro x, y (UV)
uniform vec4 uMi0;      // modo (0 X, 1 Y, 2 quad, 3 kaleido), segmentos, giro (rad), zoom
uniform vec4 uMi1;      // centro x, y (UV)

out vec4 fragColor;

vec4 Src(vec2 uv) { return texture(sTD2DInputs[0], uv); }
vec3 Unpremul(vec4 c) { return c.a > 0.0 ? c.rgb / c.a : vec3(0.0); }
float Luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

vec3 Rgb2Hsv(vec3 c) {
	vec4 K = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
	vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
	vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
	float d = q.x - min(q.w, q.y);
	float e = 1.0e-10;
	return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

vec3 Hsv2Rgb(vec3 c) {
	vec4 K = vec4(1.0, 2.0 / 3.0, 1.0 / 3.0, 3.0);
	vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
	return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

// 1 · Color: hue, saturación, contraste, brillo, fades de negros/blancos, invertir (absorbe bwFX)
vec4 FxColor(vec4 c) {
	vec3 rgb = Unpremul(c);
	vec3 hsv = Rgb2Hsv(rgb);
	hsv.x = fract(hsv.x + uCol0.x / 360.0);
	rgb = Hsv2Rgb(hsv);
	rgb = mix(vec3(Luma(rgb)), rgb, uCol0.y);
	rgb = clamp((rgb - 0.5) * uCol0.z + 0.5 + uCol0.w, 0.0, 1.0);
	rgb = uCol1.x + rgb * (1.0 - uCol1.y - uCol1.x);
	if (uCol1.z > 0.5) rgb = 1.0 - rgb;
	return vec4(clamp(rgb, 0.0, 1.0) * c.a, c.a);
}

// 2 · Gradmap: luminancia (con contraste) → 2..4 colores, suave o por bandas
vec4 FxGradmap(vec4 c) {
	float lum = clamp((Luma(Unpremul(c)) - 0.5) * uGm0.x + 0.5, 0.0, 1.0);
	vec3 cols[4] = vec3[4](uGmC1.rgb, uGmC2.rgb, uGmC3.rgb, uGmC4.rgb);
	int n = clamp(int(uGm0.y + 0.5), 2, 4);
	vec3 rgb;
	if (uGm0.z > 0.5) {
		rgb = cols[clamp(int(floor(lum * float(n))), 0, n - 1)];
	} else {
		float s = lum * float(n - 1);
		int idx = clamp(int(floor(s)), 0, n - 2);
		rgb = mix(cols[idx], cols[idx + 1], s - float(idx));
	}
	return vec4(rgb * c.a, c.a);
}

// 3 · Dither: pixelado en el shader (centro de celda) + Bayer 8×8; mono, RGB o dos colores
float Bayer8(ivec2 p) {
	const float b[64] = float[64](
		 0.0, 32.0,  8.0, 40.0,  2.0, 34.0, 10.0, 42.0,
		48.0, 16.0, 56.0, 24.0, 50.0, 18.0, 58.0, 26.0,
		12.0, 44.0,  4.0, 36.0, 14.0, 46.0,  6.0, 38.0,
		60.0, 28.0, 52.0, 20.0, 62.0, 30.0, 54.0, 22.0,
		 3.0, 35.0, 11.0, 43.0,  1.0, 33.0,  9.0, 41.0,
		51.0, 19.0, 59.0, 27.0, 49.0, 17.0, 57.0, 25.0,
		15.0, 47.0,  7.0, 39.0, 13.0, 45.0,  5.0, 37.0,
		63.0, 31.0, 55.0, 23.0, 61.0, 29.0, 53.0, 21.0);
	return b[p.y * 8 + p.x] / 64.0;
}

vec4 FxDither(vec2 uv, vec2 res) {
	float px = max(uDt0.x, 1.0);
	vec2 cell = floor(uv * res / px);
	vec4 c = Src((cell + 0.5) * px / res);
	vec3 rgb = Unpremul(c);
	ivec2 bp = ivec2(mod(floor(cell / max(uDt0.y, 1.0)), 8.0));
	float m = Bayer8(bp) + uDt0.z;
	int mode = int(uDt0.w + 0.5);
	vec3 r;
	if (mode == 1) {
		r = step(vec3(m), rgb);
		if (uDt1.x > 0.5) r = 1.0 - r;
	} else {
		float on = step(m, Luma(rgb));
		if (uDt1.x > 0.5) on = 1.0 - on;
		r = mode == 2 ? mix(uDtB.rgb, uDtA.rgb, on) : vec3(on);
	}
	return vec4(r * c.a, c.a);
}

// 4 · Chroma: R y B desplazados en sentidos opuestos (radial desde el centro o en un ángulo)
vec4 FxChroma(vec2 uv) {
	float amt = uCh0.x * 0.1;
	vec2 off;
	if (uCh0.y < 0.5) {
		vec2 d = uv - uCh1.xy;
		off = d * amt * pow(length(d) + 1e-4, max(uCh0.w, 1.0) - 1.0);
	} else {
		off = vec2(cos(uCh0.z), sin(uCh0.z)) * amt;
	}
	vec4 r = Src(uv + off), g = Src(uv), b = Src(uv - off);
	return vec4(r.r, g.g, b.b, max(max(r.a, g.a), b.a));
}

// 5 · Mirror / Kaleido: se remapean las coordenadas (con aspecto) y se muestrea en espejo
vec2 MirrorWrap(vec2 uv) { return 1.0 - abs(mod(uv, 2.0) - 1.0); }

vec4 FxMirror(vec2 uv, vec2 res) {
	float asp = res.x / res.y;
	vec2 p = (uv - uMi1.xy) * vec2(asp, 1.0);
	float cs = cos(uMi0.z), sn = sin(uMi0.z);
	p = vec2(cs * p.x - sn * p.y, sn * p.x + cs * p.y) / max(uMi0.w, 0.01);
	int mode = int(uMi0.x + 0.5);
	if (mode == 0 || mode == 2) p.x = abs(p.x);
	if (mode == 1 || mode == 2) p.y = abs(p.y);
	if (mode == 3) {
		float seg = 6.2831853 / max(floor(uMi0.y + 0.5), 1.0);
		float a = mod(atan(p.y, p.x), seg);
		a = abs(a - seg * 0.5);
		p = length(p) * vec2(cos(a), sin(a));
	}
	return Src(MirrorWrap(p / vec2(asp, 1.0) + uMi1.xy));
}

void main() {
	vec2 uv = vUV.st;
	vec2 res = uTD2DInfos[0].res.zw;
	vec4 c = Src(uv);
	int fx = int(uSlot.x + 0.5);
	vec4 o = c;
	if (fx == 1)      o = FxColor(c);
	else if (fx == 2) o = FxGradmap(c);
	else if (fx == 3) o = FxDither(uv, res);
	else if (fx == 4) o = FxChroma(uv);
	else if (fx == 5) o = FxMirror(uv, res);
	fragColor = TDOutputSwizzle(mix(c, o, clamp(uSlot.y, 0.0, 1.0)));
}
'''
sh = make(textDAT, 'slot_pixel', 175, 250)
setpar(sh, 'language', 'glsl')
sh.text = SHADER

# ---------------------------------------------------------------------------
# 4. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'

def ix(names, par):
	# Menú → índice por .eval() (siempre crea dependencia; .menuIndex podía quedarse en caché)
	return '%r.index(%s%s.eval())' % (names, P, par)

SHARED = [
	('uCol0', (P + 'Colhue', P + 'Colsat', P + 'Colcontrast', P + 'Colbright')),
	('uCol1', (P + 'Colblack', P + 'Colwhite', 'float(%sColinvert)' % P, None)),
	('uGm0', (P + 'Gmcontrast', P + 'Gmcolors', ix(['smooth', 'steps'], 'Gminterp'), None)),
	('uGmC1', (P + 'Gmcolor1r', P + 'Gmcolor1g', P + 'Gmcolor1b', None)),
	('uGmC2', (P + 'Gmcolor2r', P + 'Gmcolor2g', P + 'Gmcolor2b', None)),
	('uGmC3', (P + 'Gmcolor3r', P + 'Gmcolor3g', P + 'Gmcolor3b', None)),
	('uGmC4', (P + 'Gmcolor4r', P + 'Gmcolor4g', P + 'Gmcolor4b', None)),
	('uDt0', (P + 'Dtpixel', P + 'Dtpattern', P + 'Dtthreshold', ix(['mono', 'rgb', 'twocolors'], 'Dtmode'))),
	('uDt1', ('float(%sDtinvert)' % P, None, None, None)),
	('uDtA', (P + 'Dtcolorar', P + 'Dtcolorag', P + 'Dtcolorab', None)),
	('uDtB', (P + 'Dtcolorbr', P + 'Dtcolorbg', P + 'Dtcolorbb', None)),
	('uCh0', (P + 'Chamount', ix(['radial', 'directional'], 'Chmode'), P + 'Changle * 0.01745329', P + 'Chfalloff')),
	('uCh1', (P + 'Chcenterx', P + 'Chcentery', None, None)),
	('uMi0', (ix(['mirrorx', 'mirrory', 'quad', 'kaleido'], 'Mimode'), P + 'Misegments',
			  P + 'Mirotate * 0.01745329', P + 'Mizoom')),
	('uMi1', (P + 'Micenterx', P + 'Micentery', None, None)),
]

def set_uniforms(g, unis):
	g.seq.vec.numBlocks = len(unis)
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (n, cn), e)
			else:                               # sin uso: limpiar expresiones de builds anteriores
				pv = getattr(g.par, 'vec%dvalue%s' % (n, cn), None)
				if pv is not None:
					pv.mode = ParMode.CONSTANT
					pv.val = 0

i1 = make(inTOP, 'in1', 0, 0)
prev = i1
for k in range(1, N + 1):
	x = 175 + (k - 1) * 350
	g = make(glslmultiTOP, 'glsl_slot%d' % k, x, -175)
	for d in list(g.docked):                    # el GLSL crea _pixel1/_compute/_info propios: fuera
		d.destroy()
	setpar(g, 'pixeldat', 'slot_pixel')
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'useinput')
	setpar(g, 'format', 'useinput')
	setpar(g, 'inputextenduv', 'mirror')
	g.inputConnectors[0].connect(prev)
	set_uniforms(g, [('uSlot', ("mod('util').fx(parent(), %d)" % k, P + 'Wet%d' % k, None, None))] + SHARED)

	s = make(switchTOP, 'switch%d_slot' % k, x + 175, 0)
	s.inputConnectors[0].connect(prev)          # 0 = pasa la entrada
	s.inputConnectors[1].connect(g)             # 1 = el efecto
	setexpr(s, 'index', "mod('util').on(parent(), %d)" % k)
	prev = s

info = make(infoDAT, 'glsl_slot1_info', 175, -335)
setpar(info, 'op', 'glsl_slot1')

nw = make(nullTOP, 'null_wet', 1575, 0)
nw.inputConnectors[0].connect(prev)
cr = make(crossTOP, 'cross1', 1750, 0)
cr.inputConnectors[0].connect(i1)               # 0 = dry
cr.inputConnectors[1].connect(nw)               # 1 = wet
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 1925, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)               # Bypass = la entrada
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 2100, 0)
o.inputConnectors[0].connect(sw)
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build1: hecho')

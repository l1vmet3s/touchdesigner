# transformFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel. Después, build2.
#
#   in1 → transform (GLSL: vista → simetría → copia → imagen en su ventana; 1 lectura por copia) → null_fx
#   null_fx / fit_dry → cross1 (Dry/Wet) → switch1 (Bypass) → out1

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
PAGES = ('Transform', 'View', 'Space', 'Warp', 'Symmetry', 'Repeat', 'Per Copy', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FREE, ONE, MIN = (False, False), (True, True), (True, False)

def num(pg, name, label, default, lo, hi, clamp=FREE):
	p = pg.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def inum(pg, name, label, default, lo, hi, clamp=MIN):
	p = pg.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def when(names, expr):
	for n in names:
		comp.par[n].enableExpr = expr

pg = comp.appendCustomPage('Transform')
menu(pg, 'Fit', 'Fit', ['fill', 'fit', 'stretch', 'native'], ['Fill', 'Fit', 'Stretch', 'Native'], 'fill')
num(pg, 'Scale', 'Scale', 1.0, 0.0, 4.0, MIN)
num(pg, 'Scalex', 'Stretch X', 1.0, 0.0, 4.0, MIN)
num(pg, 'Scaley', 'Stretch Y', 1.0, 0.0, 4.0, MIN)
num(pg, 'Posx', 'Position X', 0.0, -1.0, 1.0)
num(pg, 'Posy', 'Position Y', 0.0, -1.0, 1.0)
num(pg, 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'Anchorx', 'Anchor X', 0.0, -1.0, 1.0)
num(pg, 'Anchory', 'Anchor Y', 0.0, -1.0, 1.0)
toggle(pg, 'Fliph', 'Flip X', False).startSection = True
toggle(pg, 'Flipv', 'Flip Y', False)
num(pg, 'Cropleft', 'Crop Left', 0.0, 0.0, 1.0, ONE).startSection = True
num(pg, 'Cropright', 'Crop Right', 0.0, 0.0, 1.0, ONE)
num(pg, 'Cropbottom', 'Crop Bottom', 0.0, 0.0, 1.0, ONE)
num(pg, 'Croptop', 'Crop Top', 0.0, 0.0, 1.0, ONE)
menu(pg, 'Edge', 'Outside Image', ['transparent', 'hold', 'repeat', 'mirror'],
	 ['Transparent', 'Hold', 'Repeat', 'Mirror'], 'transparent').startSection = True

pg = comp.appendCustomPage('View')
num(pg, 'Viewzoom', 'Zoom', 1.0, 0.1, 4.0, MIN)
num(pg, 'Viewx', 'Pan X', 0.0, -1.0, 1.0)
num(pg, 'Viewy', 'Pan Y', 0.0, -1.0, 1.0)
num(pg, 'Viewrotate', 'Rotate (deg)', 0.0, -180.0, 180.0)

pg = comp.appendCustomPage('Space')
menu(pg, 'Space', 'Space', ['none', 'polar', 'tunnel', 'droste'], ['None', 'Polar', 'Tunnel', 'Droste'], 'none')
inum(pg, 'Spacerepeat', 'Times Around', 1, 1, 12).startSection = True
toggle(pg, 'Spacemirror', 'Mirror Seam', True)
num(pg, 'Spacehole', 'Center Hole', 0.0, 0.0, 0.95, ONE)
num(pg, 'Tunneldepth', 'Tunnel Depth', 1.0, 0.1, 4.0, MIN)
num(pg, 'Drostescale', 'Droste Inner Size', 0.5, 0.05, 0.95, ONE)
menu(pg, 'Drosteshape', 'Droste Frame', ['rect', 'circle'], ['Rectangle', 'Circle'], 'rect')
num(pg, 'Drostetwist', 'Droste Twist (deg)', 0.0, -180.0, 180.0)
num(pg, 'Spacex', 'Center X', 0.0, -1.0, 1.0)
num(pg, 'Spacey', 'Center Y', 0.0, -1.0, 1.0)
num(pg, 'Spacerotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'Spaceoffset', 'Travel Offset', 0.0, 0.0, 1.0)
num(pg, 'Tiltx', 'Tilt X (deg)', 0.0, -80.0, 80.0, ONE).startSection = True
num(pg, 'Tilty', 'Tilt Y (deg)', 0.0, -80.0, 80.0, ONE)
num(pg, 'Tiltfov', 'Perspective (deg)', 50.0, 10.0, 120.0, ONE)
menu(pg, 'Planetile', 'Extend Plane', ['none', 'repeat', 'mirror'], ['None', 'Repeat', 'Mirror'], 'none')
num(pg, 'Depthfade', 'Fade Into Distance', 0.0, 0.0, 1.0, ONE)
S_ = "me.par.Space.eval() in "
when(('Spacex', 'Spacey', 'Spacerotate', 'Spaceoffset'), "me.par.Space != 'none'")
when(('Spacerepeat', 'Spacemirror'), S_ + "('polar', 'tunnel')")
when(('Spacehole',), S_ + "('polar', 'tunnel')")
when(('Tunneldepth',), S_ + "('tunnel',)")
when(('Drostescale', 'Drosteshape', 'Drostetwist'), S_ + "('droste',)")

pg = comp.appendCustomPage('Warp')
num(pg, 'Bendx', 'Wave X', 0.0, -1.0, 1.0)
num(pg, 'Bendy', 'Wave Y', 0.0, -1.0, 1.0)
num(pg, 'Bendfreq', 'Wave Frequency', 2.0, 0.0, 8.0)
num(pg, 'Ripple', 'Ripple', 0.0, -1.0, 1.0).startSection = True
num(pg, 'Ripplefreq', 'Ripple Frequency', 4.0, 0.0, 12.0)
num(pg, 'Twirl', 'Twirl (deg)', 0.0, -360.0, 360.0).startSection = True

pg = comp.appendCustomPage('Symmetry')
menu(pg, 'Symmetry', 'Symmetry', ['none', 'x', 'y', 'quad', 'kaleido'],
	 ['None', 'Mirror X', 'Mirror Y', 'Quad', 'Kaleido'], 'none')
toggle(pg, 'Symflip', 'Other Side', False)
inum(pg, 'Segments', 'Segments', 6, 2, 24)
num(pg, 'Symangle', 'Axis Angle (deg)', 0.0, -180.0, 180.0)
num(pg, 'Symx', 'Center X', 0.0, -1.0, 1.0)
num(pg, 'Symy', 'Center Y', 0.0, -1.0, 1.0)
when(('Symflip', 'Symangle', 'Symx', 'Symy'), "me.par.Symmetry != 'none'")
when(('Segments',), "me.par.Symmetry == 'kaleido'")

pg = comp.appendCustomPage('Repeat')
menu(pg, 'Repeat', 'Repeat', ['none', 'grid', 'brick', 'radial', 'line', 'spiral', 'scatter'],
	 ['None', 'Grid', 'Brick', 'Radial', 'Line', 'Spiral', 'Scatter'], 'none')
inum(pg, 'Columns', 'Columns', 4, 1, 16).startSection = True
inum(pg, 'Rows', 'Rows', 4, 1, 16)
num(pg, 'Gap', 'Gap', 0.0, 0.0, 0.5, ONE)
num(pg, 'Brickshift', 'Brick Shift', 0.5, 0.0, 1.0)
menu(pg, 'Cellmirror', 'Mirror Alternate', ['none', 'x', 'y', 'both'], ['None', 'Columns', 'Rows', 'Both'], 'none')
inum(pg, 'Copies', 'Copies', 8, 1, 64, ONE).startSection = True
num(pg, 'Copysize', 'Copy Size', 0.3, 0.0, 1.0, MIN)
num(pg, 'Radius', 'Radius', 0.6, 0.0, 1.5)
num(pg, 'Spacing', 'Spacing', 0.3, 0.0, 1.0)
num(pg, 'Turns', 'Spiral Turns', 2.0, 0.0, 6.0)
num(pg, 'Angle', 'Angle (deg)', 0.0, -180.0, 180.0)
num(pg, 'Span', 'Span (deg)', 360.0, 0.0, 360.0, ONE)
toggle(pg, 'Orient', 'Orient To Center', True)
num(pg, 'Phase', 'Phase', 0.0, 0.0, 1.0)
inum(pg, 'Seed', 'Seed', 1, 0, 999)

R = "me.par.Repeat.eval() in "
when(('Columns', 'Rows', 'Gap', 'Cellmirror'), R + "('grid', 'brick')")
when(('Brickshift',), R + "('brick',)")
when(('Copies', 'Copysize'), R + "('radial', 'line', 'spiral', 'scatter')")
when(('Radius',), R + "('radial', 'spiral', 'scatter')")
when(('Spacing',), R + "('line',)")
when(('Turns',), R + "('spiral',)")
when(('Angle', 'Phase'), R + "('radial', 'line', 'spiral')")
when(('Span',), R + "('radial',)")
when(('Orient',), R + "('radial', 'spiral')")

pg = comp.appendCustomPage('Per Copy')
menu(pg, 'Order', 'Copy Order', ['index', 'x', 'y', 'center', 'random'],
	 ['Index', 'Left to Right', 'Bottom to Top', 'Center Out', 'Random'], 'index')
num(pg, 'Scaleend', 'Scale End', 1.0, 0.0, 2.0, MIN).startSection = True
num(pg, 'Fade', 'Fade End', 0.0, 0.0, 1.0, ONE)
num(pg, 'Copyrotate', 'Rotate Step (deg)', 0.0, -90.0, 90.0)
num(pg, 'Hueshift', 'Hue Shift End (deg)', 0.0, -180.0, 180.0)
p = pg.appendRGBA('Tint', label='Tint End (alpha = amount)')
for q, v in zip(p, (1.0, 0.2, 0.8, 0.0)):
	q.default = q.val = v
menu(pg, 'Altflip', 'Alternate Flip', ['none', 'x', 'y', 'both'], ['None', 'X', 'Y', 'Both'], 'none').startSection = True
num(pg, 'Altrotate', 'Alternate Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'Altscale', 'Alternate Scale', 1.0, 0.0, 2.0, MIN)
menu(pg, 'Imageb', 'Second Image (in3)', ['off', 'alternate', 'random', 'half'],
	 ['Off', 'Alternate', 'Random', 'Second Half'], 'off')
when(('Order', 'Scaleend', 'Fade', 'Copyrotate', 'Hueshift', 'Tintr', 'Altflip', 'Altrotate', 'Altscale', 'Imageb'),
	 "me.par.Repeat != 'none'")

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Resolution', ['input', 'project', 'custom'], ['Input', 'Project', 'Custom'], 'input')
p = pg.appendInt('Outsize', label='Custom Size', size=2)
for q, v in zip(p, (1280, 720)):
	q.default = q.val = v
	q.min, q.clampMin = 16, True
	q.normMin, q.normMax = 16, 1920
p = pg.appendRGBA('Bgcolor', label='Background')
for q in p:
	q.default = q.val = 0.0
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, ONE).startSection = True
toggle(pg, 'Bypass', 'Bypass', False)
comp.par.Outsize1.enableExpr = comp.par.Outsize2.enableExpr = "me.par.Outres == 'custom'"
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util (lienzo)
# ---------------------------------------------------------------------------
util = make(textDAT, 'util', -600, 300)
util.par.language = 'python'
if 'def beats' not in util.text:          # build2 lo sustituye por el completo
	util.text = '''def project_res():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def canvas(comp):
	mode = comp.par.Outres.eval()
	if mode == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	if mode == 'project':
		return project_res()
	i = comp.op('in1')
	return i.width, i.height
'''

# ---------------------------------------------------------------------------
# 3. Shader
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
uniform vec4 uRep;    // modo (0 no, 1 grid, 2 brick, 3 radial, 4 line, 5 spiral, 6 scatter), columnas, filas, gap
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
		col = Copy(local, cell * 0.5 * (1.0 - uRep.w), uRep4.y * u * (count - 1.0), k, Vary(u, alt, hr));
	}
	else
	{
		int N = clamp(int(uRep2.z + 0.5), 1, 64);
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
			else
			{
				uint h = seed + uint(j) * 7919u;
				c = (vec2(Hash(h + 1u), Hash(h + 2u)) * 2.0 - 1.0) * uRep3.x * res * 0.5;
				th = uRep4.y * (Hash(h + 3u) * 2.0 - 1.0) * 4.0;
			}
			float hr = Hash(seed + uint(id + 8192) * 15485863u);
			float u = Order(order, t / float(max(N - 1, 1)), c, hr);
			Var v = Vary(u, (id & 1) != 0, hr);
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

# ---------------------------------------------------------------------------
# 4. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
empty = make(constantTOP, 'const_empty', -775, 0)
for n in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(empty, n, 0)
setpar(empty, 'outputresolution', 'custom')
setexpr(empty, 'resolutionw', "op('util').module.project_res()[0]")
setexpr(empty, 'resolutionh', "op('util').module.project_res()[1]")
i1 = make(inTOP, 'in1', -600, 0)
if not i1.inputConnectors[0].connections:
	i1.inputConnectors[0].connect(empty)
i1.par.label = 'image'
i1.par.connectorder = 0
i3 = make(inTOP, 'in3', -600, -150)
if not i3.inputConnectors[0].connections:
	i3.inputConnectors[0].connect(i1)
i3.par.label = 'image B'
i3.par.connectorder = 2
# espectro (64 x 1): build2 lo cambia por el de verdad
sp = comp.op('spec_tex') or make(constantTOP, 'spec_tex', -600, 150)
if sp.OPType == 'constantTOP':
	for n in ('colorr', 'colorg', 'colorb'):
		setpar(sp, n, 0)
	setpar(sp, 'outputresolution', 'custom')
	setpar(sp, 'resolutionw', 64)
	setpar(sp, 'resolutionh', 1)

sd = make(textDAT, 'transform_shader', -425, 150)
sd.par.language = 'glsl'
sd.text = SHADER
g = make(glslTOP, 'transform', -425, 0)
for k, src in enumerate((i1, i3, sp)):
	if len(g.inputConnectors) <= k or not g.inputConnectors[k].connections:
		g.inputConnectors[k].connect(src)
setpar(g, 'pixeldat', 'transform_shader')
setpar(g, 'computedat', '')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "op('util').module.canvas(parent())[0]")
setexpr(g, 'resolutionh', "op('util').module.canvas(parent())[1]")
setpar(g, 'format', 'rgba8fixed')
setpar(g, 'inputextenduv', 'hold')
setpar(g, 'inputfiltertype', 'mipmap')

def M(name, names):
	return '%r.index(%s%s.eval())' % (names, P, name)

def rad(name):
	return 'math.radians(%s%s)' % (P, name)

UNIFORMS = [
	('uImg', (M('Fit', ['fill', 'fit', 'stretch', 'native']), P + 'Scale', P + 'Scalex', P + 'Scaley')),
	('uPos', (P + 'Posx', P + 'Posy', rad('Rotate'), M('Edge', ['transparent', 'hold', 'repeat', 'mirror']))),
	('uAnc', (P + 'Anchorx', P + 'Anchory', '-1 if %sFliph else 1' % P, '-1 if %sFlipv else 1' % P)),
	('uCrop', (P + 'Cropleft', P + 'Cropright', P + 'Cropbottom', P + 'Croptop')),
	('uScroll', ()),
	('uView', (P + 'Viewzoom', P + 'Viewx', P + 'Viewy', rad('Viewrotate'))),
	('uSym', (M('Symmetry', ['none', 'x', 'y', 'quad', 'kaleido']), P + 'Segments', rad('Symangle'), P + 'Symflip')),
	('uSymC', (P + 'Symx', P + 'Symy')),
	('uRep', (M('Repeat', ['none', 'grid', 'brick', 'radial', 'line', 'spiral', 'scatter']), P + 'Columns', P + 'Rows', P + 'Gap')),
	('uRep2', (P + 'Brickshift', M('Cellmirror', ['none', 'x', 'y', 'both']), P + 'Copies', P + 'Copysize')),
	('uRep3', (P + 'Radius', P + 'Spacing', rad('Angle'), rad('Span'))),
	('uRep4', (P + 'Orient', rad('Copyrotate'), P + 'Scaleend', P + 'Fade')),
	('uRep5', (P + 'Turns', P + 'Phase', P + 'Seed')),
	('uGrad', (M('Order', ['index', 'x', 'y', 'center', 'random']), rad('Hueshift'))),
	('uTint', (P + 'Tintr', P + 'Tintg', P + 'Tintb', P + 'Tinta')),
	('uAlt', (M('Altflip', ['none', 'x', 'y', 'both']), rad('Altrotate'), P + 'Altscale',
			  M('Imageb', ['off', 'alternate', 'random', 'half']))),
	('uWave', ()), ('uWaveA', ()), ('uWaveB', ()), ('uSpec', ()), ('uSpecB', ()),
	('uSpace', (M('Space', ['none', 'polar', 'tunnel', 'droste']), P + 'Spacerepeat', P + 'Spacemirror', P + 'Spacehole')),
	('uSpace2', (P + 'Tunneldepth', P + 'Drostescale', M('Drosteshape', ['rect', 'circle']), rad('Drostetwist'))),
	('uSpace3', (P + 'Spacex', P + 'Spacey', rad('Spacerotate'), P + 'Spaceoffset')),
	('uTilt', (rad('Tiltx'), rad('Tilty'), rad('Tiltfov'), M('Planetile', ['none', 'repeat', 'mirror']))),
	('uWarp', (P + 'Bendx', P + 'Bendy', P + 'Bendfreq', rad('Twirl'))),
	('uWarp2', (P + 'Ripple', P + 'Ripplefreq', '0', P + 'Depthfade')),
	('uDly', ()), ('uStep', ()), ('uPul', ()), ('uFlp', ()),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgcolora')),
]
g.seq.vec.numBlocks = len(UNIFORMS)
for i, (uname, exprs) in enumerate(UNIFORMS):
	setpar(g, 'vec%dname' % i, uname)
	for k, cn in enumerate('xyzw'):
		q = getattr(g.par, 'vec%dvalue%s' % (i, cn))
		q.mode = ParMode.CONSTANT
		q.val = 0
		if k < len(exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), exprs[k])
for d in list(g.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'transform_info', -250, 150)
setpar(info, 'op', 'transform')

nf = make(nullTOP, 'null_fx', -250, 0)
if not nf.inputConnectors[0].connections:
	nf.inputConnectors[0].connect(g)
# seco: la entrada con el mismo encaje y lienzo que la salida (para el Dry/Wet)
dry = make(fitTOP, 'fit_dry', -250, -150)
if not dry.inputConnectors[0].connections:
	dry.inputConnectors[0].connect(i1)
setexpr(dry, 'fit', "{'fill': 'fitoutside', 'fit': 'fitbest', 'stretch': 'fill', 'native': 'nativeres'}[%sFit.eval()]" % P)
setpar(dry, 'outputresolution', 'custom')
setexpr(dry, 'resolutionw', "op('util').module.canvas(parent())[0]")
setexpr(dry, 'resolutionh', "op('util').module.canvas(parent())[1]")
cr = make(crossTOP, 'cross1', -75, 0)
if not cr.inputConnectors[0].connections:
	cr.inputConnectors[0].connect(dry)
	cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 100, 0)
if not sw.inputConnectors[0].connections:
	sw.inputConnectors[0].connect(cr)
	sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 275, 0)
if not o.inputConnectors[0].connections:
	o.inputConnectors[0].connect(sw)
o.par.label = 'transform'
comp.par.opviewer = './out1'
print('build1: hecho')

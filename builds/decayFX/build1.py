# decayFX — build1: motor (fase 1): Sort + Drip + Blocks con el fader Decay
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → sort_in (Resolution: Full / Half / Quarter) → sort (GLSL compute: pixel sort por línea) → null_sort
#   in1 ─┬→ sort_sw (Switch: el sort solo cocina si su capa actúa) ─┐
#        └──────────────────────────────────────────────────────────┴→ decay (GLSL: Blocks → Drip → color) → null_fx → cross1 → switch1 → out1
#
# Sin estado: todo depende de la imagen y del fader de ese frame (bajar el fader recompone la imagen).
# Mapa de suelta d(uv) (Pattern) común a las capas; cantidad local = clamp((Decay·peso·(1+E) − d) / E).
# 1.1: Affect (máscara por luma / color) multiplica esa cantidad en el origen de cada elemento (MaskV).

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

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

def num(page, name, label, default, lo, hi, clamp=(True, True)):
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
	p.min, p.max = lo, hi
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

def when(names, expr):
	for n in names:
		try:
			comp.par[n].enableExpr = expr
		except Exception as e:
			print('build1: AVISO, enableExpr %s:' % n, e)

FREE = (False, False)
PATTERNS = ['noise', 'direction', 'radial', 'luma', 'random']
# 1.1: Angle / Radial / Circular (al final: los índices viejos no cambian). El motor trabaja en un lienzo de línea
# con el flujo hacia la derecha (índice 3): uSeed.y = min(índice, 3)
DIRS = ['down', 'up', 'left', 'right', 'angle', 'radial', 'radialin', 'circular', 'circularcw']
DIRS_L = ['Down', 'Up', 'Left', 'Right', 'Angle', 'Radial (Out)', 'Radial (In)', 'Circular (CCW)', 'Circular (CW)']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Decay', 'Affect', 'Sort', 'Drip', 'Blocks', 'FX')
AFFECT = ['all', 'highlights', 'midtones', 'shadows', 'luma', 'color', 'both']
AFFECT_L = ['All Image', 'Highlights', 'Midtones', 'Shadows', 'Luma Range', 'Color', 'Luma Range × Color']
AFFECT_MODE = [0, 1, 1, 1, 1, 2, 3]                 # lo que ve el shader: 0 toda, 1 luma, 2 color, 3 luma × color
AFFECT_LO = {'highlights': 0.6, 'midtones': 0.3, 'shadows': 0.0}
AFFECT_HI = {'highlights': 1.0, 'midtones': 0.7, 'shadows': 0.35}
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Decay')
num(pg, 'Decay', 'Decay', 0.0, 0.0, 1.0)
pmenu(pg, 'Direction', 'Direction', DIRS, DIRS_L, 'down')
num(pg, 'Flowangle', 'Flow Angle (deg, 0 = right)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Flowspin', 'Spin (deg / beat)', 0.0, -90.0, 90.0, FREE)
# 1.1: saltos de dirección a beat / con el golpe del audio (se suman a Flow Angle y a Spin)
pmenu(pg, 'Flowjump', 'Jump', ['off', 'beat', 'hit', 'both'], ['Off', 'Beat', 'Audio Hit', 'Beat + Audio Hit'], 'off')
pmenu(pg, 'Flowjumpevery', 'Jump Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16'],
	  ['1/4', '1/2', '1', '2', '4', '8', '16'], '1')
pmenu(pg, 'Flowjumpto', 'Jump To', ['any', 'four', 'eight', 'cycle4', 'cycle8'],
	  ['Any Angle', '4 Directions', '8 Directions (+ diagonals)', 'Cycle 4', 'Cycle 8'], 'four')
toggle(pg, 'Flownorepeat', 'No Repeat', True)
for sub, v in zip(pg.appendFloat('Flowcenter', label='Flow Center', size=2), (0.5, 0.5)):
	sub.default = sub.val = v
	sub.normMin, sub.normMax = 0.0, 1.0
p = pmenu(pg, 'Pattern', 'Pattern', PATTERNS, ['Noise (patches)', 'Direction (sweep)', 'Radial', 'Luma (bright first)', 'Random'], 'noise')
p.startSection = True
num(pg, 'Angle', 'Sweep Angle (deg)', 90.0, -180.0, 180.0, FREE)
for sub, v in zip(pg.appendFloat('Center', label='Radial Center', size=2), (0.5, 0.5)):
	sub.default = sub.val = v
	sub.normMin, sub.normMax = 0.0, 1.0
num(pg, 'Noisescale', 'Noise Scale', 3.0, 0.5, 20.0, (True, False))
toggle(pg, 'Invert', 'Invert Pattern', False)
num(pg, 'Edge', 'Edge Width', 0.25, 0.01, 1.0)
inum(pg, 'Seed', 'Seed', 1, 0, 9999)
when(('Angle',), "me.par.Pattern == 'direction'")
when(('Center1', 'Center2'), "me.par.Pattern == 'radial'")
when(('Noisescale',), "me.par.Pattern == 'noise'")
when(('Flowangle', 'Flowspin', 'Flowjump'), "me.par.Direction not in ('down', 'up', 'left', 'right')")
when(('Flowjumpevery',), "me.par.Direction not in ('down', 'up', 'left', 'right') and me.par.Flowjump in ('beat', 'both', 'hit')")
when(('Flowjumpto',), "me.par.Direction not in ('down', 'up', 'left', 'right') and me.par.Flowjump != 'off'")
when(('Flownorepeat',), "me.par.Direction not in ('down', 'up', 'left', 'right') and me.par.Flowjump != 'off' and me.par.Flowjumpto in ('any', 'four', 'eight')")
when(('Flowcenter1', 'Flowcenter2'), "me.par.Direction in ('radial', 'radialin', 'circular', 'circularcw')")

pg = comp.appendCustomPage('Sort')
num(pg, 'Sortamount', 'Sort Amount', 1.0, 0.0, 1.0)
num(pg, 'Sortlow', 'Sort Range Low (luma)', 0.25, 0.0, 1.0)
num(pg, 'Sorthigh', 'Sort Range High', 0.85, 0.0, 1.0)
pmenu(pg, 'Sortorder', 'Order (along Direction)', ['dark', 'light'], ['Dark First', 'Light First'], 'dark')
pmenu(pg, 'Sortres', 'Sort Resolution', ['1', '2', '4'], ['Full (1,6 ms)', 'Half', 'Quarter'], '2')

# Affect (1.1): a qué zonas de la imagen afecta todo el efecto (pesa sobre el Decay local de cada capa)
pg = comp.appendCustomPage('Affect')
pmenu(pg, 'Affect', 'Affect', AFFECT, AFFECT_L, 'all')
num(pg, 'Affectlow', 'Luma Low', 0.5, 0.0, 1.0)
num(pg, 'Affecthigh', 'Luma High', 1.0, 0.0, 1.0)
p = pg.appendRGB('Keycolor', label='Key Color')
for c, v in zip(p, (1.0, 0.2, 0.1)):
	c.default = c.val = v
	c.normMin, c.normMax = 0.0, 1.0
p[0].startSection = True
num(pg, 'Tolerance', 'Hue Tolerance', 0.15, 0.0, 1.0)
num(pg, 'Satmin', 'Saturation Min', 0.15, 0.0, 1.0)
p = num(pg, 'Softness', 'Softness', 0.1, 0.0, 0.5)
p.startSection = True
toggle(pg, 'Affectinvert', 'Invert (all but the zone)', False)
toggle(pg, 'Showmask', 'Show Mask', False)
when(('Affectlow', 'Affecthigh'), "me.par.Affect in ('luma', 'both')")
when(('Keycolorr', 'Keycolorg', 'Keycolorb', 'Tolerance', 'Satmin'), "me.par.Affect in ('color', 'both')")
when(('Softness', 'Affectinvert', 'Showmask'), "me.par.Affect != 'all'")

pg = comp.appendCustomPage('Drip')
num(pg, 'Dripamount', 'Drip Amount', 1.0, 0.0, 1.0)
num(pg, 'Dripwidth', 'Drip Width (px)', 6.0, 1.0, 64.0, (True, False))
num(pg, 'Dripspacing', 'Drip Spacing (px)', 60.0, 8.0, 400.0, (True, False))
num(pg, 'Driplength', 'Max Length (of the frame)', 0.6, 0.0, 1.0)
num(pg, 'Dripdensity', 'Density', 0.6, 0.0, 1.0)
num(pg, 'Ragged', 'Ragged Ends', 0.5, 0.0, 1.0)
num(pg, 'Grain', 'Streak Grain', 0.3, 0.0, 1.0)

pg = comp.appendCustomPage('Blocks')
num(pg, 'Blockamount', 'Block Amount', 1.0, 0.0, 1.0)
num(pg, 'Blocksize', 'Block Size (px)', 32.0, 4.0, 256.0, (True, False))
num(pg, 'Blockdensity', 'Density', 0.4, 0.0, 1.0)
inum(pg, 'Blockshift', 'Max Shift (blocks)', 3, 0, 16)
num(pg, 'Smear', 'Smear Ratio (stretch first line)', 0.5, 0.0, 1.0)

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0)
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Shaders (el mapa de suelta es el mismo texto en los dos)
# ---------------------------------------------------------------------------
COMMON = '''uniform vec4 uDecay;   // x Decay, y Edge Width, z pattern (0 noise, 1 direction, 2 radial, 3 luma, 4 random), w invertir
uniform vec4 uPat;     // x ángulo (rad), y, z centro (0..1), w escala del ruido
uniform vec4 uSeed;    // x semilla, y dirección (0 down, 1 up, 2 left, 3 right)
uniform vec4 uSort;    // x low, y high, z peso, w claro primero
uniform vec4 uMask;    // Affect (1.1): x modo (0 toda, 1 luma, 2 color, 3 luma × color), y luma low, z luma high, w suavidad
uniform vec4 uMask2;   // rgb color clave, w tolerancia de tono (1 = 180°)
uniform vec4 uMask3;   // x croma mín., y invertir
uniform vec4 uWarp;    // dirección libre (1.1): x modo (0 Down / Up / Left / Right, 1 Angle, 2 Radial, 3 Circular),
                       //   y ángulo / desfase (rad), z al revés (Radial In, Circular CW), w radio máx. (px de la imagen)
uniform vec4 uWarp2;   // xy centro (px de la imagen), zw tamaño ideal del lienzo de línea (px)
uniform vec4 uWarp3;   // xy tamaño de la imagen (px)

uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float H2(ivec2 p, uint s) { return float(Hash(uint(p.x) * 73856093u ^ uint(p.y) * 19349663u ^ (s + 1u) * 83492791u) & 0xFFFFFFu) / 16777216.0; }
float VNoise(vec2 q, uint s)
{
	ivec2 i = ivec2(floor(q));
	vec2 f = fract(q);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(H2(i, s), H2(i + ivec2(1, 0), s), f.x), mix(H2(i + ivec2(0, 1), s), H2(i + ivec2(1, 1), s), f.x), f.y);
}
float Fbm(vec2 q, uint s) { return 0.5 * VNoise(q, s) + 0.3 * VNoise(q * 2.03, s + 7u) + 0.2 * VNoise(q * 4.11, s + 13u); }
float Luma(vec4 c) { return dot(c.rgb, vec3(0.2126, 0.7152, 0.0722)); }

// Lienzo de línea (1.1): con Angle / Radial / Circular el motor trabaja en un lienzo donde el flujo va hacia +x
// (a lo largo = x, a través = y). Angle: la imagen girada en su caja; Radial: x = radio, y = ángulo; Circular:
// x = ángulo, y = radio. Coordenadas en px del lienzo ideal (uWarp2.zw) y de la imagen.
const float TAU = 6.28318530718;
vec2 LineToImgPx(vec2 lp)
{
	int m = int(uWarp.x + 0.5);
	vec2 L = uWarp2.zw;
	if (m == 1)
	{
		vec2 d = vec2(cos(uWarp.y), sin(uWarp.y));
		return (lp.x - 0.5 * L.x) * d + (lp.y - 0.5 * L.y) * vec2(-d.y, d.x) + 0.5 * uWarp3.xy;
	}
	float s = lp.x / L.x, c = lp.y / L.y, r, a;
	if (m == 2) { r = (uWarp.z > 0.5 ? 1.0 - s : s) * uWarp.w; a = c * TAU; }
	else { a = (uWarp.z > 0.5 ? 1.0 - s : s) * TAU; r = c * uWarp.w; }
	a += uWarp.y;
	return uWarp2.xy + r * vec2(cos(a), sin(a));
}
vec2 ImgToLinePx(vec2 ip)
{
	int m = int(uWarp.x + 0.5);
	vec2 L = uWarp2.zw;
	if (m == 1)
	{
		vec2 d = vec2(cos(uWarp.y), sin(uWarp.y));
		vec2 q = ip - 0.5 * uWarp3.xy;
		return vec2(dot(q, d) + 0.5 * L.x, dot(q, vec2(-d.y, d.x)) + 0.5 * L.y);
	}
	vec2 q = ip - uWarp2.xy;
	float r = length(q) / max(uWarp.w, 1e-3);
	float a = fract((atan(q.y, q.x) - uWarp.y) / TAU);
	if (m == 2) return vec2((uWarp.z > 0.5 ? 1.0 - r : r) * L.x, a * L.y);
	return vec2((uWarp.z > 0.5 ? 1.0 - a : a) * L.x, r * L.y);
}
vec2 LineToImg(vec2 u) { return LineToImgPx(u * uWarp2.zw) / uWarp3.xy; }     // uv del lienzo → uv de la imagen
// esquinas del lienzo que nunca se ven (más de 2 px fuera de la imagen): los shaders se las saltan
bool OffImg(vec2 u)
{
	if (uWarp.x < 0.5) return false;
	vec2 ip = LineToImgPx(u * uWarp2.zw);
	return any(lessThan(ip, vec2(-2.0))) || any(greaterThan(ip, uWarp3.xy + 2.0));
}
bool InImg(vec2 iu) { return all(greaterThanEqual(iu, vec2(0.0))) && all(lessThanEqual(iu, vec2(1.0))); }
// a mod n también con a negativo (el % de GLSL con negativos no está definido: cada GPU da otra cosa)
int Wrap(int a, int n) { return a - n * int(floor(float(a) / float(n))); }

// d(uv) ∈ [0, 1]: lo que se rompe primero (0) y lo último (1). rnd = azar del elemento (px, origen, bloque).
// Noise / Direction / Radial se leen del mapa precalculado (textura PATTEX, solo cocina si cambian sus pars)
float PatternGeo(vec2 uv, vec2 res)
{
	int pt = int(uDecay.z + 0.5);
	vec2 a = vec2(res.x / max(res.y, 1.0), 1.0);
	if (pt == 0)
		return clamp((Fbm(uv * a * uPat.w, uint(uSeed.x)) - 0.2) / 0.6, 0.0, 1.0);
	if (pt == 1)
	{
		vec2 dir = vec2(cos(uPat.x), sin(uPat.x));
		float m = 0.5 * (abs(dir.x) * a.x + abs(dir.y) * a.y);
		return clamp(dot((uv - 0.5) * a, dir) / (2.0 * m) + 0.5, 0.0, 1.0);
	}
	return clamp(length((uv - uPat.yz) * a) / (0.5 * length(a)), 0.0, 1.0);
}
#ifdef PATTEX
float PatternD(vec2 uv, vec2 res, float lum, float rnd)
{
	if (uWarp.x > 0.5 && !InImg(LineToImg(uv)))
		return 8.0;                                   // esquinas del lienzo, fuera de la imagen: no se rompen
	int pt = int(uDecay.z + 0.5);
	float d = pt <= 2 ? texture(PATTEX, uv).r : (pt == 3 ? 1.0 - lum : rnd);
	return uDecay.w > 0.5 ? 1.0 - d : d;
}
#endif
// cantidad local de una capa (peso w): 0 con Decay 0, 1 en todo con Decay 1
float Amount(float d, float w)
{
	float e = max(uDecay.y, 1e-3);
	return clamp((uDecay.x * w * (1.0 + e) - d) / e, 0.0, 1.0);
}
bool InRange(float lum) { return lum >= uSort.x && lum <= uSort.y; }

// tono (0..1) y croma (máx − mín: los grises y los oscuros tienen poco)
float Hue(vec3 c, out float chroma)
{
	float mx = max(c.r, max(c.g, c.b)), mn = min(c.r, min(c.g, c.b));
	chroma = mx - mn;
	if (chroma < 1e-5) return 0.0;
	float h;
	if (mx == c.r) h = mod((c.g - c.b) / chroma, 6.0);
	else if (mx == c.g) h = (c.b - c.r) / chroma + 2.0;
	else h = (c.r - c.g) / chroma + 4.0;
	return h / 6.0;
}
// Affect: 1 donde actúa el efecto, 0 donde se protege. Multiplica la cantidad local de cada capa en su
// origen (el píxel, el origen del chorreón, el centro del bloque, el grano): lo que se mueve puede salir de la zona.
float MaskV(vec4 c)
{
	int m = int(uMask.x + 0.5);
	if (m == 0) return 1.0;
	float s = max(uMask.w, 1e-3);
	float k = 1.0;
	if (m != 2)
	{
		float l = Luma(c);
		k = smoothstep(uMask.y - s, uMask.y, l) * (1.0 - smoothstep(uMask.z, uMask.z + s, l));
	}
	if (m >= 2)
	{
		float ch, kch;
		float h = Hue(c.rgb, ch), kh = Hue(uMask2.rgb, kch);
		float dh = abs(h - kh);
		dh = 2.0 * min(dh, 1.0 - dh);                        // 0 mismo tono, 1 el opuesto
		k *= 1.0 - smoothstep(uMask2.w, uMask2.w + s, dh);
		k *= smoothstep(uMask3.x - s, uMask3.x, ch);
	}
	return uMask3.y > 0.5 ? 1.0 - k : k;
}
'''

PATTERN = COMMON + '''
// pattern: el mapa de suelta geométrico (Noise / Direction / Radial) a ¼ de resolución
out vec4 fragColor;
void main()
{
	vec2 res = uTDOutputInfo.res.zw * 4.0;
	vec2 uv = vUV.st;
	if (uWarp.x > 0.5)                               // en el lienzo de línea: la geometría del Pattern es la de la imagen
	{
		uv = LineToImg(uv);
		res = uWarp3.xy;
	}
	fragColor = vec4(PatternGeo(uv, res), 0.0, 0.0, 1.0);
}
'''

SORT_CS = '#define PATTEX sTD2DInputs[1]' + chr(10) + COMMON + '''
// sort: pixel sort por línea (columna con Down / Up, fila con Left / Right). Un grupo de 1024 hilos por línea.
// Tramo = píxeles seguidos con brillo en [low, high] y ya rotos por el fader; los demás no se mueven.
// Clave (nº de tramo, brillo) → bitonic en memoria compartida: cada tramo se ordena por dentro.
layout (local_size_x = 1024) in;
const int N = 2048;
shared float sKey[N];
shared int sIdx[N];
shared int sScan[N];
shared int sTmp[N];
shared int sOff;

bool Masked(ivec2 p, vec2 res, out float lum)
{
	vec4 c = texelFetch(sTD2DInputs[0], p, 0);
	lum = Luma(c);
	if (!InRange(lum))
		return false;
	vec2 uv = (vec2(p) + 0.5) / res;
	return Amount(PatternD(uv, res, lum, H2(p, uint(uSeed.x) + 101u)), uSort.z) * MaskV(c) > 0.5;
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	ivec2 ires = ivec2(res);
	int dir = int(uSeed.y + 0.5);
	bool vert = dir < 2;
	int line = int(gl_WorkGroupID.x);
	int L = vert ? ires.y : ires.x;
	if (line >= (vert ? ires.x : ires.y)) return;
	int t = int(gl_LocalInvocationID.x);
	int Nn = 64;
	while (Nn < L) Nn <<= 1;                         // potencia de 2 que cubre la línea
	// orden a lo largo de la dirección: el índice crece hacia arriba / la derecha
	bool flip = (dir == 0 || dir == 2) != (uSort.w > 0.5);
	for (int e = t; e < Nn; e += 1024)               // máscara una vez por elemento
	{
		int m = 0;
		float lum = 2.0;
		if (e < L)
		{
			m = Masked(vert ? ivec2(line, e) : ivec2(e, line), res, lum) ? 1 : 0;
			if (flip) lum = 1.0 - lum;
		}
		sTmp[e] = m;
		sKey[e] = lum;
		sIdx[e] = e;
	}
	barrier();
	// Circular (1.1): el anillo es cerrado. Se recorre desde su primer píxel que no se ordena (o), así ningún
	// tramo queda partido donde empieza la línea; sIdx guarda el índice real. Sin Circular, o = 0 (como la 1.0).
	int o = 0;
	if (int(uWarp.x + 0.5) == 3)
	{
		if (t == 0) sOff = L;
		barrier();
		for (int e = t; e < L; e += 1024)
			if (sTmp[e] == 0) atomicMin(sOff, e);
		barrier();
		o = sOff >= L ? 0 : sOff;
		int mv[2];
		float kv[2];
		int i = 0;
		for (int e = t; e < Nn; e += 1024, i++)
		{
			int se = e < L ? (e + o) % L : e;
			mv[i] = sTmp[se];
			kv[i] = sKey[se];
		}
		barrier();
		i = 0;
		for (int e = t; e < Nn; e += 1024, i++)
		{
			sTmp[e] = mv[i];
			sKey[e] = kv[i];
			sIdx[e] = e < L ? (e + o) % L : e;
		}
		barrier();
	}
	for (int e = t; e < Nn; e += 1024)               // inicio de tramo: no sigue a otro píxel enmascarado
		sScan[e] = (sTmp[e] == 1 && e > 0 && sTmp[e - 1] == 1) ? 0 : 1;
	barrier();
	for (int off = 1; off < Nn; off <<= 1)           // suma acumulada: nº de tramo
	{
		for (int e = t; e < Nn; e += 1024)
			sTmp[e] = sScan[e] + (e >= off ? sScan[e - off] : 0);
		barrier();
		for (int e = t; e < Nn; e += 1024)
			sScan[e] = sTmp[e];
		barrier();
	}
	for (int e = t; e < Nn; e += 1024)
		sTmp[e] = (e < L) ? sScan[e] : 1000000 + e;     // el relleno, al final
	barrier();
	for (int k = 2; k <= Nn; k <<= 1)
	{
		for (int j = k >> 1; j > 0; j >>= 1)
		{
			if (t < (Nn >> 1))
			{
				int i = 2 * j * (t / j) + (t % j);
				int pp = i + j;
				bool asc = (i & k) == 0;
				int sa = sTmp[i], sb = sTmp[pp];
				float a = sKey[i], b = sKey[pp];
				bool gt = sa > sb || (sa == sb && a > b);   // el tramo manda (entero: sin errores de precisión)
				if (gt == asc)
				{
					sKey[i] = b; sKey[pp] = a;
					sTmp[i] = sb; sTmp[pp] = sa;
					int ti = sIdx[i]; sIdx[i] = sIdx[pp]; sIdx[pp] = ti;
				}
			}
			barrier();
		}
	}
	for (int e = t; e < L; e += 1024)
	{
		int s = sIdx[e];
		int de = (e + o) % L;                         // posición real (o = 0 salvo en Circular)
		ivec2 dst = vert ? ivec2(line, de) : ivec2(de, line);
		ivec2 sp = vert ? ivec2(line, s) : ivec2(s, line);
		TDImageStoreOutput(0, uvec3(dst, 0), texelFetch(sTD2DInputs[0], sp, 0));
	}
}
'''

DECAY = '#define PATTEX sTD2DInputs[2]' + chr(10) + COMMON + '''
// decay: Blocks → Drip → color (del sort en los tramos ordenados, del original fuera). Entradas: 0 original, 1 sort.
uniform vec4 uDrip;    // x peso, y ancho de grupo (px), z separación de orígenes (px), w largo máx. (fracción de la línea)
uniform vec4 uDrip2;   // x densidad, y bordes irregulares, z grano
uniform vec4 uBlock;   // x peso, y tamaño (px), z densidad, w desplazamiento máx. (bloques)
uniform vec4 uBlock2;  // x proporción de estirados
out vec4 fragColor;

ivec2 RES;
int DIR;
// coordenadas de línea: s a lo largo de la dirección (crece en el sentido del flujo), c a través
ivec2 ToLine(ivec2 p)
{
	if (DIR == 0) return ivec2(RES.y - 1 - p.y, p.x);
	if (DIR == 1) return ivec2(p.y, p.x);
	if (DIR == 2) return ivec2(RES.x - 1 - p.x, p.y);
	return ivec2(p.x, p.y);
}
ivec2 FromLine(ivec2 l)
{
	if (DIR == 0) return ivec2(l.y, RES.y - 1 - l.x);
	if (DIR == 1) return ivec2(l.y, l.x);
	if (DIR == 2) return ivec2(RES.x - 1 - l.x, l.y);
	return l;
}
int LineLen() { return DIR < 2 ? RES.y : RES.x; }
vec2 UV(ivec2 p) { return (vec2(p) + 0.5) / vec2(RES); }
vec4 Orig(ivec2 p) { return texelFetch(sTD2DInputs[0], clamp(p, ivec2(0), RES - 1), 0); }

// color en p: del sort si p está en un tramo ordenado
vec4 Color(ivec2 p)
{
	p = clamp(p, ivec2(0), RES - 1);
	vec4 o = Orig(p);
	float lum = Luma(o);
	if (uSort.z > 0.0 && InRange(lum) && Amount(PatternD(UV(p), vec2(RES), lum, H2(p, uint(uSeed.x) + 101u)), uSort.z) * MaskV(o) > 0.5)
		return texture(sTD2DInputs[1], UV(p));
	return o;
}

void main()
{
	RES = ivec2(uTDOutputInfo.res.zw);
	if (OffImg(gl_FragCoord.xy / vec2(RES)))
	{
		fragColor = TDOutputSwizzle(Orig(ivec2(gl_FragCoord.xy)));
		return;
	}
	DIR = int(uSeed.y + 0.5);
	uint seed = uint(uSeed.x);
	ivec2 l = ToLine(ivec2(gl_FragCoord.xy));
	int Ln = LineLen();

	// --- Blocks: el bloque se desplaza a lo largo (copia el de "antes") o se estira desde su primera línea
	if (uBlock.x > 0.0)
	{
		int B = max(int(uBlock.y), 2);
		ivec2 bi = l / B;
		float h = H2(bi, seed + 31u);
		if (h < uBlock.z)
		{
			ivec2 bc = FromLine(bi * B + B / 2);
			vec4 cb = Orig(bc);
			float a = Amount(PatternD(UV(bc), vec2(RES), Luma(cb), H2(bi, seed + 37u)), uBlock.x) * MaskV(cb);
			if (a > H2(bi, seed + 41u))
			{
				if (H2(bi, seed + 43u) < uBlock2.x)
					l.x = bi.x * B;                            // estirado: toda la altura repite su primera línea
				else
					l.x -= B * (1 + int(floor(H2(bi, seed + 47u) * max(uBlock.w, 0.0))));
			}
		}
	}

	// Circular (1.1): las líneas son anillos cerrados; se leen dando la vuelta (sin costura donde empieza el anillo)
	bool WRAP = int(uWarp.x + 0.5) == 3;
	if (WRAP)
		l.x = Wrap(l.x, Ln);

	// --- Drip: chorreones que arrastran el color de su origen en el sentido del flujo
	vec4 col;
	bool dripped = false;
	if (uDrip.x > 0.0)
	{
		int Wd = max(int(uDrip.y), 1);
		int C = max(int(uDrip.z), 4);
		float Cf = float(C);                               // separación de orígenes; en Circular, un nº entero por vuelta
		int NC = 1;
		if (WRAP)
		{
			NC = max(1, int(floor(float(Ln) / Cf + 0.5)));
			Cf = float(Ln) / float(NC);
		}
		int gx = l.y / Wd;
		float maxL = uDrip.w * float(Ln);
		int K = min(int(ceil(maxL / Cf)) + 1, 24);
		int cell = int(floor(float(l.x) / Cf));
		for (int k = 0; k <= K; k++)
		{
			int j = cell - k;
			int jk = WRAP ? Wrap(j, NC) : j;      // la celda de verdad (en Circular, la de la vuelta anterior)
			ivec2 key = ivec2(gx, jk);
			if (H2(key, seed + 53u) >= uDrip2.x) continue;
			float hs = H2(key, seed + 59u);
			int s0 = WRAP ? int(floor((float(j) + hs) * Cf)) : j * C + int(hs * float(C));   // sin Circular, como la 1.0
			if (s0 > l.x || (s0 < 0 && !WRAP)) continue;
			ivec2 po = FromLine(ivec2(WRAP ? Wrap(s0, Ln) : s0, l.y));
			vec4 co = Orig(po);
			float a = Amount(PatternD(UV(po), vec2(RES), Luma(co), H2(key, seed + 61u)), uDrip.x) * MaskV(co);
			float len = maxL * a * (0.35 + 0.65 * H2(key, seed + 67u));
			len *= 1.0 - uDrip2.y * H2(ivec2(l.y, jk), seed + 71u);   // cada columna del grupo acaba en otro sitio
			if (len >= 1.0 && float(l.x - s0) <= len)     // largo 0 (fader a 0): el origen no se toca
			{
				col = Color(po);
				float g = H2(ivec2(l.y, l.x / 3), seed + 73u);         // grano de la estela
				col.rgb *= 1.0 - uDrip2.z * 0.5 * g;
				dripped = true;
				break;
			}
		}
	}
	if (!dripped)
		col = Color(FromLine(l));
	fragColor = TDOutputSwizzle(col);
}
'''

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
i1 = make(inTOP, 'in1', -800, 0)
# 1.1: el motor lee line_src (Switch de build2: in1 o la imagen en el lienzo de línea); sin build2, in1
src = comp.op('line_src') or i1
SRC = src.name
si = make(resolutionTOP, 'sort_in', -625, -200)
connect(si, 0, src)
setpar(si, 'outputresolution', 'custom')
setexpr(si, 'resolutionw', "max(1, op('%s').width // int(%sSortres.eval()))" % (SRC, P))
setexpr(si, 'resolutionh', "max(1, op('%s').height // int(%sSortres.eval()))" % (SRC, P))
setpar(si, 'inputfiltertype', 'mipmap')

pd = make(textDAT, 'pattern_pixel', -625, -400)
pd.par.language = 'glsl'
pd.text = PATTERN
pt = make(glslTOP, 'pattern', -625, -550)
for d in list(pt.docked):
	if d is not pd:
		d.destroy()
setpar(pt, 'pixeldat', 'pattern_pixel')
setpar(pt, 'computedat', '')
setpar(pt, 'outputresolution', 'custom')
setexpr(pt, 'resolutionw', "max(4, op('%s').width // 4)" % SRC)
setexpr(pt, 'resolutionh', "max(4, op('%s').height // 4)" % SRC)
setpar(pt, 'format', 'r16float')
pd.dock = pt
npt = make(nullTOP, 'null_pattern', -450, -550)
connect(npt, 0, pt)

cs = make(textDAT, 'sort_compute', -450, -50)
cs.par.language = 'glsl'
cs.text = SORT_CS
so = make(glslTOP, 'sort', -450, -200)
connect(so, 0, si)
connect(so, 1, npt)
for d in list(so.docked):
	if d is not cs:
		d.destroy()
setpar(so, 'mode', 'compute')
setpar(so, 'glslversion', 'glsl450')
setpar(so, 'computedat', 'sort_compute')
setpar(so, 'pixeldat', '')
setpar(so, 'autodispatchsize', False)
setexpr(so, 'dispatchsizex', "op('sort_in').width if %sDirection.eval() in ('down', 'up') else op('sort_in').height" % P)
setpar(so, 'dispatchsizey', 1)
setpar(so, 'format', 'rgba8fixed')
cs.dock = so
ns = make(nullTOP, 'null_sort', -275, -200)
connect(ns, 0, so)
sw0 = make(switchTOP, 'sort_sw', -100, -200)
connect(sw0, 0, src)
connect(sw0, 1, ns)
setexpr(sw0, 'index', "1 if %sSortamount > 0 and %sDecay > 0 else 0" % (P, P))

ds = make(textDAT, 'decay_pixel', -100, 150)
ds.par.language = 'glsl'
ds.text = DECAY
g = make(glslTOP, 'decay', -100, 0)
cur = [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors]
if [c for c in cur if c is not None] and cur[:3] != [src, sw0, npt]:
	for ic in reversed(list(g.inputConnectors)):       # desconectar todas y conectar en orden (#290)
		ic.disconnect()
connect(g, 0, src)
connect(g, 1, sw0)
connect(g, 2, npt)
for d in list(g.docked):
	if d is not ds:
		d.destroy()
setpar(g, 'pixeldat', 'decay_pixel')
setpar(g, 'computedat', '')
setpar(g, 'inputfiltertype', 'nearest')         # tramos y chorreones nítidos (sort a media resolución: píxel doble)
ds.dock = g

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

# Affect: Highlights / Midtones / Shadows son rangos de luma fijos (Low / High solo cuentan en Luma Range)
MASK_U = [
	('uMask', ("%r[%r.index(%sAffect.eval())]" % (AFFECT_MODE, AFFECT, P),
			   "%r.get(%sAffect.eval(), %sAffectlow.eval())" % (AFFECT_LO, P, P),
			   "%r.get(%sAffect.eval(), %sAffecthigh.eval())" % (AFFECT_HI, P, P),
			   P + 'Softness')),
	('uMask2', (P + 'Keycolorr', P + 'Keycolorg', P + 'Keycolorb', P + 'Tolerance')),
	('uMask3', (P + 'Satmin', 'float(%sAffectinvert)' % P)),
]
COMMON_U = [
	('uDecay', (P + 'Decay', P + 'Edge', "%r.index(%sPattern.eval())" % (PATTERNS, P), 'float(%sInvert)' % P)),
	('uPat', (P + 'Angle * 0.0174532925', P + 'Center1', P + 'Center2', P + 'Noisescale')),
	('uSeed', (P + 'Seed', "min(%r.index(%sDirection.eval()), 3)" % (DIRS, P))),
	('uSort', (P + 'Sortlow', P + 'Sorthigh', P + 'Sortamount', "1.0 if %sSortorder.eval() == 'light' else 0.0" % P)),
] + MASK_U
uniforms(so, COMMON_U)
# el mapa solo depende del Pattern, no del fader: mover Decay no lo recocina
uniforms(pt, [('uDecay', (None, None, "%r.index(%sPattern.eval())" % (PATTERNS, P), None))] + COMMON_U[1:3]
		 + [(u, (None,)) for u in ('uSort', 'uMask', 'uMask2', 'uMask3')])   # declarados en el texto común: sin asignar avisan
uniforms(g, COMMON_U + [
	('uDrip', (P + 'Dripamount', P + 'Dripwidth', P + 'Dripspacing', P + 'Driplength')),
	('uDrip2', (P + 'Dripdensity', P + 'Ragged', P + 'Grain')),
	('uBlock', (P + 'Blockamount', P + 'Blocksize', P + 'Blockdensity', P + 'Blockshift')),
	('uBlock2', (P + 'Smear',)),
])
for n, top, x in (('sort_info', 'sort', -275), ('decay_info', 'decay', 75)):
	inf = make(infoDAT, n, x, 150 if n == 'decay_info' else -50)
	setpar(inf, 'op', top)
	inf.dock = comp.op(top)

nf = make(nullTOP, 'null_fx', 75, 0)
connect(nf, 0, g)
cr = make(crossTOP, 'cross1', 250, 0)
connect(cr, 0, i1)
connect(cr, 1, nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 425, 0)
connect(sw, 0, cr)
connect(sw, 1, i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 600, 0)
connect(o, 0, sw)
o.par.label = 'image'
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build1: hecho')

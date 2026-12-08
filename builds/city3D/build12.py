# city3D — build12: tipos de pared y escaleras de incendios (1.2, fase 11). Ejecutar DENTRO del COMP DESPUÉS de
# build1 → build5 → build7 → build10 → build11 (re-ejecutar build11 o anteriores obliga a re-ejecutar build12:
# parchea el pixel del relleno). Idempotente; conserva el panel.
#
#   Página Walls:
#   - Seis tipos de pared con su Chance: Smooth (la de siempre), Brick (ladrillo visto a matajunta, un tono por pieza),
#     Stone (sillería de hiladas altas y piezas de largo irregular), Panels (placas alineadas con las plantas), Siding
#     (lamas horizontales) y Tile (gresite en cuadrícula pequeña); por edificio o por fachada (Wall Type By), con
#     Pattern Scale y Pattern Strength. El dibujo es una función en metros sobre la cara (como las ventanas): sigue a
#     las fachadas curvas y, de lejos (piezas de pocos px), se funde con el tono medio del muro (sin muaré).
#     En Line las juntas son líneas finas; en Shaded / Palette / Screen / Night, un tono más oscuro y la variación
#     de cada pieza.
#   - Escaleras de incendios (Fire Escapes = probabilidad por fachada, Escape Width en bahías, Escape Max Floors):
#     rellano con barandilla en cada planta desde la 1.ª, tramos en zigzag entre rellanos, escalera de mano bajo el
#     primero y una sombra corta sobre la pared. Solo en caras planas (no chaflanes, curvas ni muro cortina) de
#     volúmenes de hasta Max Floors plantas. Se dibujan en la fachada: sin geometría nueva.
#   Con Smooth = 1, el resto a 0 y Fire Escapes 0 (por defecto) la imagen es la de antes (diferencia 0).
#   Night: las ventanas encendidas por ventana ya no saltan con Drift (la clave del volumen no usa su posición).

import re

comp = me.parent()
TAG = 'build12'

def warn(msg):
	print('%s: AVISO, %s' % (TAG, msg))

for need in ('util', 'fill_mat', 'fill_mat_pixel', 'uni_table', 'ustat'):
	assert comp.op(need) is not None, '%s: falta %s (ejecutar antes build1 → … → build11)' % (TAG, need)
fpx = comp.op('fill_mat_pixel')
assert re.search(r'^#define uWin uS\[\d+\]', fpx.text, re.M), '%s: el relleno no tiene los uniforms de build11' % TAG

# ---------------------------------------------------------------------------
# 1. Parámetros: página Walls (después de Facades; se crean si faltan y conservan su valor)
# ---------------------------------------------------------------------------
pages = {pg.name: pg for pg in comp.customPages}
wp = pages.get('Walls') or comp.appendCustomPage('Walls')

def fnum(name, label, default, lo=0.0, hi=1.0, cmin=0.0, cmax=None):
	p = getattr(comp.par, name, None)
	if p is None:
		p = wp.appendFloat(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = cmin is not None
	if cmin is not None:
		p.min = cmin
	p.clampMax = cmax is not None
	if cmax is not None:
		p.max = cmax
	return p

def inum(name, label, default, lo, hi):
	p = getattr(comp.par, name, None)
	if p is None:
		p = wp.appendInt(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.min = True, lo
	p.clampMax, p.max = True, hi
	return p

fnum('Wallsmooth', 'Wall: Smooth', 1.0)
fnum('Wallbrick', 'Wall: Brick', 0.0)
fnum('Wallstone', 'Wall: Stone', 0.0)
fnum('Wallpanel', 'Wall: Panels', 0.0)
fnum('Wallsiding', 'Wall: Siding', 0.0)
fnum('Walltile', 'Wall: Tile', 0.0)
p = getattr(comp.par, 'Wallby', None)
if p is None:
	p = wp.appendMenu('Wallby', label='Wall Type By')[0]
	p.val = 'building'
p.menuNames = ['building', 'facade']
p.menuLabels = ['Building', 'Facade']
p.default = 'building'
fnum('Wallscale', 'Pattern Scale', 1.0, 0.25, 3.0, 0.1)
fnum('Wallstrength', 'Pattern Strength', 0.6, 0.0, 1.0, 0.0, 1.0)
fnum('Fireescape', 'Fire Escapes', 0.0, 0.0, 1.0, 0.0, 1.0)
inum('Escapewidth', 'Escape Width', 2, 1, 4)
inum('Escapemaxfloors', 'Escape Max Floors', 8, 2, 40)
NEW = ['Wallsmooth', 'Wallbrick', 'Wallstone', 'Wallpanel', 'Wallsiding', 'Walltile', 'Wallby', 'Wallscale',
	'Wallstrength', 'Fireescape', 'Escapewidth', 'Escapemaxfloors']
try:
	wp.sort(*NEW)
except Exception as e:
	warn('no pude ordenar Walls: %s' % e)
names = [pg.name for pg in comp.customPages]
if 'Facades' in names:
	order = [n for n in names if n != 'Walls']
	order.insert(order.index('Facades') + 1, 'Walls')
	try:
		comp.sortCustomPages(*order)
	except Exception as e:
		warn('no pude ordenar las páginas: %s' % e)

# ---------------------------------------------------------------------------
# 2. Uniforms (en uni_table, array ustat: solo cambian con un par)
# ---------------------------------------------------------------------------
P = 'parent().par.'
ROWS = [
	('uWall1', (P + 'Wallsmooth', P + 'Wallbrick', P + 'Wallstone', P + 'Wallpanel')),
	('uWall2', (P + 'Wallsiding', P + 'Walltile', "float(%sWallby.eval() == 'facade')" % P, P + 'Wallscale')),
	('uWall3', (P + 'Wallstrength', P + 'Fireescape', P + 'Escapewidth', P + 'Escapemaxfloors')),
]
tab = comp.op('uni_table')
have = [tab[i, 0].val for i in range(1, tab.numRows)]
for nm, ex in ROWS:
	row = [nm, 'S'] + list(ex)
	if nm in have:
		tab.replaceRow(have.index(nm) + 1, row)
	else:
		tab.appendRow(row)
S_ROWS = [tab[i, 0].val for i in range(1, tab.numRows) if tab[i, 1].val == 'S']
NS = max(1, len(S_ROWS))
IDX = {nm: S_ROWS.index(nm) for nm, _ in ROWS}
try:
	_um = comp.op('util').module
	for k_ in list(_um._cache.keys()):
		if '#uni' in str(k_):
			del _um._cache[k_]
except Exception as e:
	warn('caché de uniforms: %s' % e)

# ---------------------------------------------------------------------------
# 3. Relleno: funciones de pared y de escalera (antes de main) y su uso en la fachada
# ---------------------------------------------------------------------------
DEFS_MARK = '// ---- fase 11 (1.2): tipos de pared y escaleras de incendios ----\n'
FUNCS = DEFS_MARK + '''#define uWall1 uS[{w1}]   // Chance Smooth, Brick, Stone, Panels
#define uWall2 uS[{w2}]   // x = Chance Siding, y = Chance Tile, z = por (0 edificio, 1 fachada), w = Pattern Scale
#define uWall3 uS[{w3}]   // x = Pattern Strength, y = Fire Escapes, z = Escape Width (bahías), w = Escape Max Floors
// distancia (m) a la junta más cercana de piezas de periodo P en un eje
float WJoint(float x, float P) {{ return abs(fract(x / P + 0.5) - 0.5) * P; }}
float SegDist(vec2 p, vec2 a, vec2 b)
{{
	vec2 pa = p - a, ba = b - a;
	float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
	return length(pa - ba * h);
}}
// pared k (1 Brick, 2 Stone, 3 Panels, 4 Siding, 5 Tile) en p = (recorrido, altura) en m: j = juntas (0..1, w px),
// t = tono de la pieza (-1..1), jbar = cobertura media de las juntas (LOD), per = tamaño de la pieza
void WallPat(int k, vec2 p, float fH, float S, float pxm, float wj, uint seed, out float j, out float t, out float jbar,
	out float per)
{{
	j = 0.0; t = 0.0; jbar = 0.0; per = 1e3;
	float h = 1.0, L = 1e3, x = p.x;
	if (k == 1) {{ h = 0.3 * S; L = 0.8 * S; }}
	else if (k == 2) {{ h = 0.6 * S; }}
	else if (k == 3) {{ h = fH * 0.5; L = 1.5 * S; }}
	else if (k == 4) {{ h = 0.22 * S; }}
	else if (k == 5) {{ h = 0.24 * S; L = h; }}
	else return;
	float row = floor(p.y / h);
	uint ur = seed ^ uint(row + 8192.0) * 7919u;
	if (k == 1) x += mod(row, 2.0) * 0.5 * L;                                          // matajunta
	if (k == 2) {{ L = S * (0.9 + 0.9 * NRand(ur, 71.0)); x += NRand(ur, 72.0) * L; }}  // hiladas irregulares
	float col = floor(x / L);
	float w = min(wj, 0.3 * h / max(pxm, 1e-6));                                     // la junta no se come la pieza
	j = max(Ln(WJoint(p.y, h), pxm, w), k == 4 ? 0.0 : Ln(WJoint(x, L), pxm, w));
	uint u = ur ^ uint(col + 65536.0) * 2654435761u;
	t = k == 4 ? (fract(p.y / h) - 0.5) * 2.0                                        // lama: sombra bajo la de arriba
		: (NRand(u, 73.0) * 2.0 - 1.0) * (k == 5 ? 1.0 : k == 2 ? 0.8 : k == 3 ? 0.35 : 0.6);
	per = min(h, L);
	jbar = clamp(wj * per * (1.0 / h + (k == 4 ? 0.0 : 1.0 / L)) * 0.25, 0.0, 0.5);
}}
// escalera de incendios en la planta fl: q = (m desde el centro del tramo, m sobre el suelo de la planta), hw =
// semiancho; rellanos de f0 a f1, tramos entre ellos, escalera de mano bajo el primero (ladder). Tinta 0..1
float FireEscape(vec2 q, float fl, float f0, float f1, float hw, float fH, float pxm, float wl, bool hi, bool ladder)
{{
	float e = 0.0;
	if (fl >= f0 && fl <= f1)
	{{
		e = Cov(SdBox(q - vec2(0.0, 0.1), vec2(hw, 0.1)), pxm);                          // rellano
		float rh = min(1.0, 0.36 * fH);
		float inR = step(abs(q.x), hw) * step(0.0, q.y) * step(q.y, rh);
		e = max(e, Ln(q.y - rh, pxm, wl) * step(abs(q.x), hw));                          // pasamanos
		e = max(e, Ln(abs(q.x) - hw, pxm, wl) * step(0.0, q.y) * step(q.y, rh));        // extremos
		e = max(e, Ln(WJoint(q.x, 0.55), pxm, wl * 0.7) * inR);                          // barrotes
	}}
	if (fl >= f0 && fl < f1)                                                            // tramo al rellano de arriba
	{{
		float s = mod(fl, 2.0) < 0.5 ? 1.0 : -1.0;
		vec2 a = vec2(s * hw * 0.9, 0.12), b = vec2(-s * hw * 0.05, fH);
		float d = SegDist(q, a, b);
		e = max(e, Ln(d, pxm, wl * 1.6));
		if (hi)
			e = max(e, Ln(WJoint(q.y, 0.25), pxm, wl * 0.7) * step(d, 0.2) * step(0.12, q.y));   // peldaños
	}}
	if (ladder && fl == f0 - 1.0)                                                       // escalera de mano
	{{
		float s0 = mod(f0, 2.0) < 0.5 ? 1.0 : -1.0;
		float x0 = s0 * hw * 0.85, y0 = 0.42 * fH;
		float inL = step(y0, q.y) * step(abs(q.x - x0), 0.2);
		e = max(e, max(Ln(abs(q.x - x0) - 0.2, pxm, wl), 0.0) * step(y0, q.y));
		e = max(e, Ln(WJoint(q.y, 0.3), pxm, wl * 0.7) * inL);
	}}
	return e;
}}
'''

# Cada línea insertada termina en F11 y el bloque de la fachada va entre BEG y END: al re-ejecutar se quitan primero
# (el relleno vuelve al de build11) y se insertan otra vez, también si este build cambió.
F11 = '   // f11'
BEG = '\t\t\t// ---- fase 11: tipo de pared y escalera de incendios ----\n'
END = '\t\t\t// ---- fin fase 11 ----\n'
A0 = '\tfloat wc = 0.0;\n'
A1 = A0 + ('\tint wty = Pick6(Rand(vBid, 61.0 + (uWall2.z > 0.5 ? fFace * 7.0 : 0.0)), uWall1, uWall2.xy);' + F11 + '\n'
	'\tfloat wDark = 0.0, wLine = 0.0, escL = 0.0, escS = 0.0;' + F11 + '\n')
B0 = '\t\t\t// nivel de detalle: de lejos (bahía o planta de pocos px) las ventanas se funden con el muro, que toma\n'
B1 = ('''			// ---- fase 11: tipo de pared y escalera de incendios ----
			if (wty > 0)
			{
				float j_, t_, jb_, per_;
				WallPat(wty, vec2(ua - lo, fy * fH), fH, max(uWall2.w, 0.05), pxm, wl * 0.6,
					Hash(uint(vBid + 1.0) * 2654435761u ^ uint(fFace) * 9973u), j_, t_, jb_, per_);
				float lw = smoothstep(2.5, 6.0, per_ / max(pxm, 1e-5));
				wLine = j_ * lw * uWall3.x;
				wDark = uWall3.x * (0.75 * mix(jb_, j_, lw) + 0.15 * t_ * lw);
			}
			if (uWall3.y > 0.0 && vCurve < 0.5 && fFace < 4.5 && fac != 3 && Rand(vBid, 70.0 + fFace) < uWall3.y
				&& ceil(vInfo.y - 0.01) <= uWall3.w + 0.5)
			{
				float W = clamp(floor(uWall3.z + 0.5), 1.0, 4.0);
				if (nb >= W)
				{
					float sb = floor(Rand(vBid, 80.0 + fFace) * (nb - W + 1.0));
					float hw = W * bw * 0.5 - 0.2;
					vec2 q = vec2(ua - lo - (sb + W * 0.5) * bw, fv);
					float f0 = max(1.0, ceil(vInfo.x - 0.01)), f1 = ceil(vInfo.y - 0.01) - 1.0;
					float lE = smoothstep(3.0, 8.0, fH / max(pxm, 1e-5));
					bool lad = vInfo.x < 0.5;
					if (abs(q.x) < hw + 0.6 && f1 >= f0)
					{
						escL = FireEscape(q, fl, f0, f1, hw, fH, pxm, wl, detail >= 2, lad) * lE;
						escS = FireEscape(q + vec2(-0.25, 0.3), fl, f0, f1, hw, fH, pxm * 1.5, wl * 1.5, false, lad) * lE;
					}
					wDark += 0.25 * (1.0 - lE) * step(abs(q.x), hw) * step(f0, fl) * step(fl, f1);   // de lejos, su tono
				}
			}
''' + END + B0)
C0 = '\t\t\tfeat *= lod;\n\t\t\tlines *= lod;\n'
C1 = C0 + ''.join(l + F11 + '\n' for l in (
	'\t\t\tfloat wm = (1.0 - glass) * (1.0 - feat);',                # la pared, no las ventanas
	'\t\t\twLine *= wm;',
	'\t\t\twDark *= wm;',
	'\t\t\tif (style == 0) lines = max(lines, wLine);',
	'\t\t\tlines = max(lines, escL);'))
N0 = '\t\tvec3 col = kind > 0.5 && kind < 1.5 ? uNWall.rgb * 0.7 : uNWall.rgb;\n'
N1 = N0 + '\t\tcol *= 1.0 - 0.6 * wDark;' + F11 + '\n'
S0 = '\t\tfloat tone = kind > 0.5 && kind < 1.5 || top ? 1.0 : mix(0.5, 0.97, light);\n'
S1 = S0 + '\t\ttone = clamp(tone - 0.8 * wDark - 0.35 * escS, 0.0, 1.0);' + F11 + '\n'
H0 = '\t\tvec3 wall = style == 0 ? wallB : mix(shadeC, wallB, light);\n'
H1 = H0 + '\t\tif (style != 0) wall *= 1.0 - wDark;' + F11 + '\n'
F0 = '\t\tcol = mix(col, ft, feat);\n'
F1 = F0 + '\t\tif (style != 0) col *= 1.0 - 0.25 * escS;' + F11 + '\n'   # sombra de la escalera
MAIN = 'void main()\n'

t = fpx.text
funcs = FUNCS.format(w1=IDX['uWall1'], w2=IDX['uWall2'], w3=IDX['uWall3'])
if DEFS_MARK in t:                                          # re-ejecución: fuera lo de la vez anterior
	i0 = t.index(DEFS_MARK)
	t = t[:i0] + t[t.index(MAIN, i0):]
	t = re.sub(re.escape(BEG) + r'.*?' + re.escape(END), '', t, flags=re.S)
	t = ''.join(l for l in t.splitlines(True) if not l.rstrip('\n').endswith(F11.strip()))
assert t.count(MAIN) == 1, '%s: no encuentro main en el relleno' % TAG
t = t.replace(MAIN, funcs + MAIN)
for a, b in ((A0, A1), (B0, B1), (C0, C1), (N0, N1), (S0, S1), (H0, H1), (F0, F1)):
	if t.count(a) != 1:
		warn('no encuentro en el relleno (%d veces): %r' % (t.count(a), a[:70]))
		continue
	t = t.replace(a, b)
fpx.text = t

# el tamaño del array uS en todos los shaders que lo declaran
RX_US = re.compile(r'^uniform vec4 uS\[\d+\];', re.M)
for d in comp.findChildren(type=DAT, depth=1):
	if d.OPType == 'textDAT' and not d.name.startswith('build') and RX_US.search(d.text):
		d.text = RX_US.sub('uniform vec4 uS[%d];' % NS, d.text)

# ---------------------------------------------------------------------------
# 4. Night: la clave de cada volumen para las ventanas encendidas, sin la posición en el mundo
# ---------------------------------------------------------------------------
# Con Drift la caja del volumen se mueve cada frame (y el plano se recalcula en pasos enteros): una clave hecha con
# vLo cambiaba sin parar y las ventanas encendidas (Lit Group Window) saltaban. La clave sale ahora de los datos del
# plano que no cambian (ancho, fondo, planta inicial), en vbox_tex (fila 4, w) → vertex → pixel. Idempotente.
FK = '   // f11k'
def patch(dat_name, pairs):
	d = comp.op(dat_name)
	if d is None:
		warn('falta %s: Night sin arreglar' % dat_name)
		return
	t_ = ''.join(l for l in d.text.splitlines(True) if not l.rstrip('\n').endswith(FK.strip()))
	for a, b, n in pairs:
		if t_.count(a) != n:
			if b in t_ and a not in t_:
				continue                                         # ya aplicado (sustitución sin marca)
			warn('no encuentro en %s (%d veces, esperaba %d): %r' % (dat_name, t_.count(a), n, a[:70]))
			continue
		t_ = t_.replace(a, b)
	if t_ != d.text:
		d.text = t_

GS = 'float gSid = 0.0;'
patch('vbox_pixel', [
	(GS, 'float gVKey = 0.0;' + FK + '\n' + GS, 1),
	('\tfloat f0 = b.x, f1 = b.y;\n',
	 '\tfloat f0 = b.x, f1 = b.y;\n\tgVKey = floor(a.z * 7.0 + a.w * 13.0 + b.x * 31.0);' + FK + '\n', 1),
	('gCurve ? 1.0 : 0.0, 0.0);', 'gCurve ? 1.0 : 0.0, gVKey);', 1),
])
patch('fill_mat_vertex', [
	('flat out float vBid;\n', 'flat out float vBid;\nflat out float vVKey;' + FK + '\n', 1),
	(GS, 'float gVKey = 0.0;' + FK + '\n' + GS, 1),
	('\tbid = m.x;\n', '\tbid = m.x;\n\tgVKey = m.w;' + FK + '\n', 1),
	('\tvInfo = vec4(0.0);\n', '\tvInfo = vec4(0.0);\n\tvVKey = 0.0;' + FK + '\n', 1),
	('\tvInfo = info;\n', '\tvInfo = info;\n\tvVKey = gVKey;' + FK + '\n', 2),
])
VK0 = '\t\tfloat vkey = mod(floor(abs(vLo.x) * 7.0 + abs(vLo.z) * 13.0), 65536.0);\n'
VK1 = '\t\tfloat vkey = mod(vVKey, 65536.0);' + FK + '\n'
patch('fill_mat_pixel', [
	('flat in float vBid;\n', 'flat in float vBid;\nflat in float vVKey;' + FK + '\n', 1),
])
# la línea de la clave: la primera vez sustituye a la vieja; al re-ejecutar, patch() ya la quitó (marca) → otra vez
fp_ = comp.op('fill_mat_pixel')
FF = '\t\tfloat face = fFace;\n'
if fp_.text.count(VK0) == 1:
	fp_.text = fp_.text.replace(VK0, VK1)
elif 'float vkey =' not in fp_.text and fp_.text.count(FF) == 1:
	fp_.text = fp_.text.replace(FF, FF + VK1)
elif 'float vkey =' not in fp_.text:
	warn('no encuentro dónde poner la clave de Night')

comp.op('ustat').cook(force=True)
comp.clearScriptErrors(recurse=True)
print('%s: uWall1-3 en uS[%d..%d] (uS[%d]), clave de Night estable; hecho' % (TAG, IDX['uWall1'], IDX['uWall3'], NS))

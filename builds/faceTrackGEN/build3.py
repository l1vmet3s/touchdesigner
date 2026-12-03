# faceTrackGEN — build3: panel Output / Shape / Borders / Lines, librería de formas, Lines y Corners
# Ejecutar DENTRO del COMP (Text DAT build3 → Run Script). Idempotente.
#
# v2: una sola imagen de salida (build8 compone todas las capas activas). Aquí: los parámetros,
# la librería de formas (shape_lib / shape_core / morph_fn), los shaders del mapa de caras (los usa
# build4), Lines (script_lines → pairs_tex → render_lines) y Corners / Crosshair (bhud_render).
# Leen null_boxes:
#   fila 0: xc yc w h (0..1, arriba-izq)   fila 1: id conf slot -
#
# Formas por SDF en PÍXELES (grosor de borde uniforme con cualquier aspecto):
#   rect, rounded, ellipse, triangle, diamond, hexagon, o random estable por id.
#
# v2 (rendimiento): las capas ya no recorren todas las caras en cada píxel. Un MAPA DE CARAS
# (fmap_base: Render TOP de quads instanciados, uno por cara) escribe en cada píxel el índice de la
# cara más cercana y su distancia con signo; la distancia va también a la profundidad, así el test
# de profundidad deja la menor = la unión de todas las formas. Faces y Borders lo leen una vez.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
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
	o.viewer = True
	return o

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------

# --- conservar los valores del usuario al reconstruir páginas -----------------
def snapshot(pages, skip=()):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style == 'Pulse' or p.name in skip:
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
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

saved = snapshot(('Output', 'Shape', 'Faces', 'Borders', 'Lines'))
for pg in list(comp.customPages):
	if pg.name in ('Output', 'Shape', 'Faces', 'Borders', 'Lines'):
		pg.destroy()

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def color(page, name, label, rgba, alpha):
	t = (page.appendRGBA if alpha else page.appendRGB)(name, label=label)
	for sub, v in zip(t, rgba):
		sub.default = sub.val = v
	return t

SHAPES = ['random', 'rect', 'rounded', 'ellipse', 'triangle', 'diamond', 'hexagon']
pg = comp.appendCustomPage('Shape')
menu(pg, 'Shape', 'Shape', SHAPES,
     ['Random (per id)', 'Rectangle', 'Rounded', 'Ellipse', 'Triangle', 'Diamond', 'Hexagon'], 'rect')
num(pg, 'f', 'Corner', 'Corner Radius', 0.25, 0.0, 1.0)
num(pg, 'f', 'Padding', 'Padding', 0.3, 0.0, 2.0, (True, False))
toggle(pg, 'Square', 'Square Shapes', False)

pg = comp.appendCustomPage('Output')
# Una sola imagen (out1) con las capas activas: vídeo → líneas → caras → relleno / borde → overlay →
# etiquetas. Background 0 = solo gráficos (transparente). Layout: 0 = cada cara en su sitio → 1 = Grid
# (viajan a su celda; overlay, etiquetas, Corners y líneas se desvanecen). View Preview = depuración.
menu(pg, 'View', 'View', ['composite', 'preview'], ['Composite', 'Preview (detector boxes)'], 'composite')
num(pg, 'f', 'Background', 'Background Video', 0.0, 0.0, 1.0)
toggle(pg, 'Faces', 'Faces', True)
num(pg, 'f', 'Facesopacity', 'Faces Opacity', 1.0, 0.0, 1.0)
num(pg, 'f', 'Layout', 'Layout (Original → Grid)', 0.0, 0.0, 1.0)

pg = comp.appendCustomPage('Borders')
toggle(pg, 'Borders', 'Enable', True)
color(pg, 'Bordercolor', 'Color', (1, 1, 1), False)
num(pg, 'f', 'Borderwidth', 'Width (px)', 4.0, 0.0, 40.0, (True, False))
num(pg, 'f', 'Borderopacity', 'Opacity', 1.0, 0.0, 1.0)
# Style: Outline = contorno de la unión de las formas (por fuera); Corners = solo las esquinas de la
# caja de cada cara (visor); Crosshair = mira con hueco en el centro. Grid / Mix usan siempre Outline.
menu(pg, 'Borderstyle', 'Style', ['outline', 'corners', 'crosshair'], ['Outline (union)', 'Corners', 'Crosshair'], 'outline')
num(pg, 'f', 'Cornerlength', 'Corner Length', 0.3, 0.05, 1.0)
color(pg, 'Fillcolor', 'Fill', (1, 1, 1, 0), True)

pg = comp.appendCustomPage('Lines')
toggle(pg, 'Lines', 'Enable', True)
color(pg, 'Linecolor', 'Color', (0, 1, 0.7), False)
num(pg, 'f', 'Linewidth', 'Width (px)', 1.5, 0.0, 20.0, (True, False))
num(pg, 'f', 'Linedist', 'Max Distance', 0.35, 0.0, 1.5, (True, False))
num(pg, 'f', 'Lineopacity', 'Opacity', 0.8, 0.0, 1.0)
num(pg, 'i', 'Linemax', 'Max Links per Face', 0, 0, 10, (True, False))   # 0 = sin límite
# Mode: Nearest = cada cara con las cercanas (Max Distance, Max Links); Chain = en orden de id.
menu(pg, 'Linemode', 'Mode', ['nearest', 'chain'], ['Nearest', 'Chain (by id)'], 'nearest')
num(pg, 'f', 'Distfade', 'Fade by Distance', 0.0, 0.0, 1.0)
menu(pg, 'Curve', 'Curve', ['straight', 'arc'], ['Straight', 'Arc'], 'straight')
num(pg, 'f', 'Curveamount', 'Curve Amount', 0.3, -1.0, 1.0, (False, False))
toggle(pg, 'Dash', 'Dashed', False)
num(pg, 'f', 'Dashlength', 'Dash Length (px)', 8.0, 1.0, 60.0, (True, False))
num(pg, 'f', 'Gaplength', 'Gap Length (px)', 6.0, 1.0, 60.0, (True, False))
num(pg, 'f', 'Dashspeed', 'Dash Speed (px/s)', 0.0, -200.0, 200.0, (False, False))
comp.par.Cornerlength.enableExpr = "me.par.Borderstyle == 'corners'"
comp.par.Curveamount.enableExpr = "me.par.Curve == 'arc'"
for n_ in ('Dashlength', 'Gaplength', 'Dashspeed'):
	comp.par[n_].enableExpr = "me.par.Dash"
restore(saved)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Shaders
# ---------------------------------------------------------------------------
SHAPE_LIB = '''
// ---- librería común: cajas y formas SDF en píxeles (espacio arriba-izq) ----
uniform vec4 uShape;   // x = forma (-1 random, 0 rect .. 5 hexagon), y = corner, z = padding, w = square
const int MAXN = 128;

vec2 PixelPos()
{
	return vec2(vUV.s, 1.0 - vUV.t) * uTD2DInfos[0].res.zw;
}

int NumBoxes()
{
	return min(textureSize(sTD2DInputs[1], 0).x, MAXN);
}

// false si la caja está vacía. c = centro px, hs = media caja px (con padding/square)
bool GetBox(int i, out vec2 c, out vec2 hs, out float id)
{
	vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
	id = texelFetch(sTD2DInputs[1], ivec2(i, 1), 0).x;
	if (b.z <= 0.0 || b.w <= 0.0) return false;
	vec2 res = uTD2DInfos[0].res.zw;
	c = b.xy * res;
	hs = b.zw * 0.5 * res * (1.0 + max(uShape.z, 0.0));
	if (uShape.w > 0.5) hs = vec2(max(hs.x, hs.y));
	return true;
}

// Hash entero (PCG): idéntico en GPU y en CPU, a diferencia de fract(sin()) en float32.
uint Pcg(uint v)
{
	uint s = v * 747796405u + 2891336453u;
	uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
	return (w >> 22u) ^ w;
}

// entero 0..n-1 estable por id; 'salt' separa usos (forma, imagen, giro…)
int PickFor(float id, uint salt, int n)
{
	return int(Pcg(uint(max(id, 0.0)) ^ salt) % uint(max(n, 1)));
}

float Rand01(float id, uint salt)
{
	return float(Pcg(uint(max(id, 0.0)) ^ salt) & 0xFFFFu) / 65535.0;
}

int ShapeFor(float id)
{
	int s = int(uShape.x + 0.5 * sign(uShape.x));
	if (s >= 0) return s;
	return PickFor(id, 0x51u, 6);
}

float SdRoundBox(vec2 q, vec2 hs, float r)
{
	r = min(r, min(hs.x, hs.y));
	vec2 d = abs(q) - hs + r;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}

float SdEllipse(vec2 q, vec2 hs)
{
	float k1 = length(q / hs);
	float k2 = length(q / (hs * hs));
	return k2 > 0.0 ? k1 * (k1 - 1.0) / k2 : -min(hs.x, hs.y);
}

// polígono convexo (exacto, iq)
float SdPoly(vec2 p, vec2 v[6], int n)
{
	float d = dot(p - v[0], p - v[0]);
	float s = 1.0;
	for (int i = 0, j = n - 1; i < n; j = i, i++)
	{
		vec2 e = v[j] - v[i];
		vec2 w = p - v[i];
		vec2 b = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0);
		d = min(d, dot(b, b));
		bvec3 cnd = bvec3(p.y >= v[i].y, p.y < v[j].y, e.x * w.y > e.y * w.x);
		if (all(cnd) || all(not(cnd))) s *= -1.0;
	}
	return s * sqrt(d);
}

// distancia con signo (px) a la forma de una caja; <0 dentro
float SdShape(vec2 q, vec2 hs, int shape)
{
	vec2 v[6];
	if (shape == 0) return SdRoundBox(q, hs, 0.0);
	if (shape == 1) return SdRoundBox(q, hs, uShape.y * min(hs.x, hs.y));
	if (shape == 2) return SdEllipse(q, hs);
	if (shape == 3)
	{   // triángulo con el vértice arriba (y hacia abajo en este espacio)
		v[0] = vec2(0.0, -hs.y); v[1] = vec2(hs.x, hs.y); v[2] = vec2(-hs.x, hs.y);
		return SdPoly(q, v, 3);
	}
	if (shape == 4)
	{
		v[0] = vec2(0.0, -hs.y); v[1] = vec2(hs.x, 0.0); v[2] = vec2(0.0, hs.y); v[3] = vec2(-hs.x, 0.0);
		return SdPoly(q, v, 4);
	}
	v[0] = vec2(-hs.x, 0.0); v[1] = vec2(-0.5 * hs.x, -hs.y); v[2] = vec2(0.5 * hs.x, -hs.y);
	v[3] = vec2(hs.x, 0.0); v[4] = vec2(0.5 * hs.x, hs.y); v[5] = vec2(-0.5 * hs.x, hs.y);
	return SdPoly(q, v, 6);
}

// distancia mínima (unión de todas las formas)
float SceneDist(vec2 p)
{
	float d = 1e9;
	int n = NumBoxes();
	for (int i = 0; i < n; i++)
	{
		vec2 c, hs; float id;
		if (!GetBox(i, c, hs, id)) continue;
		vec2 q = p - c;
		// descarte barato: lejos de la caja no puede ganar
		vec2 o = abs(q) - hs;
		if (max(o.x, o.y) > d) continue;
		d = min(d, SdShape(q, hs, ShapeFor(id)));
	}
	return d;
}
'''

lib = make(textDAT, 'shape_lib', 650, 600)     # build4 (Grid/Mix) la reutiliza
lib.par.language = 'glsl'
lib.text = SHAPE_LIB

# núcleo sin entradas de TOP (hash, forma por id, SDF): lo usan los MAT del mapa y del overlay
CORE = SHAPE_LIB[SHAPE_LIB.index('// Hash entero (PCG)'):SHAPE_LIB.index('// distancia mínima')]
core = make(textDAT, 'shape_core', 650, 750)
core.par.language = 'glsl'
core.text = CORE

# morph de una caja: A = caja con padding, B = su celda del grid; t (ya suavizado) = 0 → A.
# Lo usan el mapa (vertex) y Grid / Mix (para recortar la imagen de la cara del píxel).
MORPH_FN = '''
// uShape, uGrid (x = columnas, y = filas, z = gap) y uGrid2 (x = grosor del borde) declarados antes.
// Augment: la forma se dibuja Amount × la caja, pero el recorte sigue siendo la caja → la cara se ve
// ampliada, y con ella su borde, relleno… (todo lo que usa h).
uniform vec4 uAug;         // x = factor de Augment (1 = sin aumentar)
void MorphBox(vec4 b, float slot, vec2 res, float t, out vec2 ca, out vec2 ha,
			  out vec2 c, out vec2 h, out vec2 crop, out float fade)
{
	ca = b.xy * res;
	ha = b.zw * 0.5 * res * (1.0 + max(uShape.z, 0.0));
	if (uShape.w > 0.5) ha = vec2(max(ha.x, ha.y));
	vec2 hd = ha * max(uAug.x, 0.01);
	c = ca; h = hd; crop = ha; fade = 1.0;
	if (t <= 0.0) return;
	int cols = max(int(uGrid.x + 0.5), 1);
	int rows = max(int(uGrid.y + 0.5), 1);
	float gap = clamp(uGrid.z, 0.0, 0.45);
	vec2 cellSize = res / vec2(float(cols), float(rows));
	vec2 cb = ca, hb = ha, cropB = ha;
	if (slot > -0.5 && slot < float(cols * rows) - 0.5)
	{
		int si = int(slot + 0.5);
		cb = (vec2(float(si % cols), float(si / cols)) + 0.5) * cellSize;
		hb = max(cellSize * 0.5 * (1.0 - 2.0 * gap) - vec2(uGrid2.x), vec2(1.0));
		if (uShape.w > 0.5) hb = vec2(min(hb.x, hb.y));
		vec2 lo = floor(cb - hb + 0.5), hi = floor(cb + hb + 0.5);   // celda en píxeles enteros: bordes nítidos
		cb = (lo + hi) * 0.5;
		hb = max((hi - lo) * 0.5, vec2(1.0));
		float asp = hb.x / hb.y;
		float hh = max(ha.y, ha.x / asp);   // recorte con el aspecto de la celda que contiene la cara
		cropB = vec2(hh * asp, hh);
	}
	else
		fade = 1.0 - t;                    // sin celda: se desvanece hacia el grid
	c = mix(ca, cb, t);
	h = mix(hd, hb, t);
	crop = mix(ha, cropB, t);
}
'''
mfn = make(textDAT, 'morph_fn', 650, 900)
mfn.par.language = 'glsl'
mfn.text = MORPH_FN

MAP_V = '''// fmap (vertex): un quad por cara (instancia = columna de null_boxes) en px arriba-izq, con su morph
// hacia la celda del grid si t > 0; gl_Position directo en clip (sin cámara)
uniform sampler2D sBoxes;
uniform vec4 uRes;     // xy = resolución de in1
uniform vec4 uShape;
uniform vec4 uGrid;    // x = columnas, y = filas, z = gap, w = t (0 = posición real)
uniform vec4 uGrid2;   // x = grosor del borde (encoge la celda), y = margen del quad px (borde + 2)
out vec2 vQ;           // px desde el centro (y hacia abajo)
flat out vec2 vH;      // semitamaño px
flat out float vIdx;
flat out float vId;
''' + MORPH_FN + '''
void main()
{
	int i = TDInstanceID();
	vec4 b = texelFetch(sBoxes, ivec2(i, 0), 0);
	vec4 m = texelFetch(sBoxes, ivec2(i, 1), 0);
	vQ = vec2(0.0); vH = vec2(1.0); vIdx = float(i); vId = m.x;
	if (b.z <= 0.0 || b.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	float t = smoothstep(0.0, 1.0, clamp(uGrid.w, 0.0, 1.0));
	vec2 ca, ha, c, h, crop;
	float fade;
	MorphBox(b, m.z, uRes.xy, t, ca, ha, c, h, crop, fade);
	if (fade <= 0.001) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec3 P0 = TDPos();
	vQ = vec2(P0.x, -P0.y) * 2.0 * (h + uGrid2.y);
	vH = h;
	vec2 px = c + vQ;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
MAP_P = '''// fmap (pixel): distancia con signo (px) a la forma de esta cara. La profundidad = distancia: con el
// test de profundidad cada píxel se queda con la cara más cercana (la unión de todas las formas).
// Salida: r = índice + 1 (0 = ninguna), g = distancia px
uniform vec4 uShape;
uniform vec4 uGrid2;
in vec2 vQ;
flat in vec2 vH;
flat in float vIdx;
flat in float vId;
out vec4 oFragColor;
''' + CORE + '''
void main()
{
	float d = SdShape(vQ, vH, ShapeFor(vId));
	if (d > uGrid2.y) discard;
	gl_FragDepth = clamp(d / 16384.0 + 0.5, 0.0, 1.0);
	oFragColor = vec4(vIdx + 1.0, d, 0.0, 1.0);
}
'''
mv = make(textDAT, 'fmap_vertex', 650, 1050)
mv.par.language = 'glsl'
mv.text = MAP_V
mp = make(textDAT, 'fmap_pixel', 825, 1050)
mp.par.language = 'glsl'
mp.text = MAP_P

BHUD_V = '''// bhud (vertex): un quad por cara (Corners / Crosshair), en px arriba-izq; gl_Position directo en clip
uniform sampler2D sBoxes;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uBorder;      // x = grosor px
uniform vec4 uAug;         // x = factor de Augment
out vec2 vQ;
flat out vec2 vH;
void main()
{
	int i = TDInstanceID();
	vec4 b = texelFetch(sBoxes, ivec2(i, 0), 0);
	vQ = vec2(0.0); vH = vec2(1.0);
	if (b.z <= 0.0 || b.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec2 c = b.xy * uRes.xy;
	vec2 hs = b.zw * 0.5 * uRes.xy * (1.0 + max(uShape.z, 0.0));
	if (uShape.w > 0.5) hs = vec2(max(hs.x, hs.y));
	hs *= max(uAug.x, 0.01);
	vec3 P0 = TDPos();
	vQ = vec2(P0.x, -P0.y) * 2.0 * (hs + max(uBorder.x, 1.0) + 2.0);
	vH = hs;
	vec2 px = c + vQ;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
BHUD_P = '''// bhud (pixel): Corners = anillo de la caja por fuera (como Outline), solo cerca de las esquinas;
// Crosshair = dos segmentos de lado a lado con hueco en el centro. Premultiplicado.
uniform vec4 uBorder;      // x = grosor px, y = opacidad, w = estilo (1 corners, 2 crosshair)
uniform vec4 uBorderColor;
uniform vec4 uHud;         // x = Corner Length
in vec2 vQ;
flat in vec2 vH;
out vec4 oFragColor;
void main()
{
	vec2 p = vQ, hs = vH;
	float w = max(uBorder.x, 1.0);
	float a;
	if (uBorder.w < 1.5)
	{
		vec2 o = abs(p) - hs;
		float d = length(max(o, 0.0)) + min(max(o.x, o.y), 0.0);
		a = smoothstep(-0.5, 0.5, d) * (1.0 - smoothstep(w - 0.5, w + 0.5, d));
		float c = 1.0 - clamp(uHud.x, 0.0, 1.0);
		a *= clamp(abs(p.x) - hs.x * c + 0.5, 0.0, 1.0) * clamp(abs(p.y) - hs.y * c + 0.5, 0.0, 1.0);
	}
	else
	{
		float g = 0.3 * min(hs.x, hs.y);
		float dx = max(max(g - abs(p.x), abs(p.x) - hs.x), 0.0);
		float dy = max(max(g - abs(p.y), abs(p.y) - hs.y), 0.0);
		float d = min(length(vec2(dx, p.y)), length(vec2(dy, p.x)));
		a = clamp(w * 0.5 + 0.5 - d, 0.0, 1.0);
	}
	a *= clamp(uBorder.y, 0.0, 1.0);
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uBorderColor.rgb * a, a));
}
'''

# Lines: NO en GLSL por píxel (con 51 caras = 1275 pares por píxel → 44 ms de GPU).
# Los pares se calculan una vez por frame en numpy (script_lines: a, b = columnas de null_boxes,
# fade) y mat_lines dibuja una tira instanciada por par en px (como blobtrackFX: Arc, Dash, Fade).
LINES_CB = '''# script_lines: un par (a, b) de caras por muestra: a, b = columna de null_boxes, fade = 1 − d / Max
# Distance, spare. Nearest: las cercanas (Max Distance, Max Links); Chain: en orden de id.
import numpy as np

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	p = parent().par
	t = op('sort_faces')                 # mismo orden que las columnas de null_boxes
	src = op('in1')
	W, H = float(src.width), float(src.height)

	A, B, Fd = [], [], []
	if p.Lines.eval() and t.numRows > 2:
		# columnas enteras de una vez (celda a celda costaba ~0,5 ms con 50 caras)
		cols_ = {c.val: i for i, c in enumerate(t.row(0))}
		a = np.array([[float(v.val) for v in t.col(cols_[k])[1:]] for k in ('xc', 'yc', 'w', 'id')])
		idx = np.nonzero(a[2] > 0.0)[0]
		P = np.stack([a[0][idx] * W, a[1][idx] * H], -1)
		n = len(idx)
		maxd = max(p.Linedist.eval() * H, 1e-3)
		# Rewire (build9): nuevo reparto cada N beats / con el golpe
		tm = op('util_tempo')
		rng = None
		if tm is not None and (p.Rewireevery.eval() != 'off' or p.Rewireonhit.eval()):
			rng = np.random.default_rng(tm.module.turn(parent(), 'Rewireevery', 'Rewireonhit') % (2 ** 31))
		if n >= 2:
			d = np.linalg.norm(P[:, None, :] - P[None, :, :], axis=-1)
			if p.Linemode.eval() == 'chain':
				o = np.argsort(a[3][idx]) if rng is None else rng.permutation(n)
				i, j = o[:-1], o[1:]
			else:
				mask = (d <= maxd) & np.triu(np.ones((n, n), dtype=bool), 1)
				k = int(p.Linemax.eval())
				if k > 0:
					dd = d if rng is None else np.where(d <= maxd, rng.random(d.shape) * maxd, d)   # Rewire: vecinos al azar
					order = np.argsort(dd + np.eye(n) * 1e12, axis=1)[:, :k]
					near = np.zeros((n, n), dtype=bool)
					near[np.arange(n)[:, None], order] = True
					mask &= (near | near.T)
				i, j = np.nonzero(mask)
			A, B = idx[i].tolist(), idx[j].tolist()
			Fd = np.clip(1.0 - d[i, j] / maxd, 0.0, 1.0).tolist()

	if not A:
		A, B, Fd = [-1], [-1], [0.0]
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = len(A)
	for name, v in (('a', A), ('b', B), ('fade', Fd), ('spare', [0.0] * len(A))):
		scriptOp.appendChan(name).copyNumpyArray(np.asarray(v, np.float32))
	return
'''
LINE_V = '''// mat_lines (vertex): una instancia = un par (a, b) de pairs_tex; tira Grid 2 × S de u = 0 a 1,
// ensanchada en px perpendicular a la línea; en px arriba-izq; gl_Position directo en clip
uniform sampler2D sBoxes;
uniform sampler2D sPairs;
uniform vec4 uRes;
uniform vec4 uLine;    // x = Width px, y = curva (0 recta, 1 arco), z = Curve Amount, w = Fade by Distance
out vec3 vData;        // x = px a lo largo, y = px de través (con signo), z = alpha
out float vHalf;
vec2 gA, gB, gN;
float gL;
vec2 linePos(float u)
{
	vec2 m = mix(gA, gB, u);
	if (uLine.y > 0.5) m += gN * uLine.z * gL * 0.5 * sin(u * 3.14159265);
	return m;
}
void main()
{
	vec4 pr = texelFetch(sPairs, ivec2(TDInstanceID(), 0), 0);   // a, b, fade
	vData = vec3(0.0); vHalf = 0.0;
	if (pr.x < 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	gA = texelFetch(sBoxes, ivec2(int(pr.x + 0.5), 0), 0).xy * uRes.xy;
	gB = texelFetch(sBoxes, ivec2(int(pr.y + 0.5), 0), 0).xy * uRes.xy;
	vec2 ab = gB - gA;
	gL = length(ab);
	gN = gL > 1e-4 ? vec2(-ab.y, ab.x) / gL : vec2(0.0, 1.0);
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = linePos(min(u + 0.01, 1.0)) - linePos(max(u - 0.01, 0.0));
	dir = dot(dir, dir) > 1e-10 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uLine.x * 0.5 + 1.0;                               // +1 px de borde suave
	vec2 q = linePos(u) + vec2(-dir.y, dir.x) * side * hw;
	gl_Position = vec4(q.x / uRes.x * 2.0 - 1.0, 1.0 - q.y / uRes.y * 2.0, 0.0, 1.0);
	vData = vec3(u * gL, side * hw, mix(1.0, pr.z, uLine.w));
	vHalf = hw;
}
'''
LINE_P = '''// mat_lines (pixel): borde suave de 1 px, fade por distancia, Dash con extremos suaves; premultiplicado
uniform vec4 uLineCol;  // rgb = color, a = opacidad
uniform vec4 uDash;     // x = Dashed, y = Dash (px), z = Gap (px), w = desplazamiento (px)
in vec3 vData;
in float vHalf;
out vec4 oFragColor;
void main()
{
	float a = clamp(vHalf - abs(vData.y), 0.0, 1.0) * vData.z * uLineCol.a;
	if (uDash.x > 0.5)
	{
		float per = uDash.y + uDash.z;
		float m = mod(vData.x - uDash.w, per);
		a *= clamp(min(m, uDash.y - m) + 0.5, 0.0, 1.0);
	}
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''

def mat_uniforms(m, unis):
	m.seq.vec.numBlocks = len(unis)
	for i, (uname, exprs) in enumerate(unis):
		setpar(m, 'vec%dname' % i, uname)
		for cn, e in zip('xyzw', exprs):
			pv = getattr(m.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
			if e is not None:
				setexpr(m, 'vec%dvalue%s' % (i, cn), e)

P = 'parent().par.'
# Menús con .eval() (siempre crea dependencia); .menuIndex podía quedarse en caché
SHAPE_X = "%r.index(parent().par.Shape.eval()) - 1" % SHAPES
SHAPE_U = ('uShape', (SHAPE_X, P + 'Corner', P + 'Padding', 'float(' + P + 'Square)'))

cam0 = make(cameraCOMP, 'cam_lines', 1500, 450)    # la usan todos los Render (los MAT escriben clip)
# v1 / fase 1: capas sueltas y mapa base → ahora una sola imagen (build8) y un solo mapa (build4)
for old in ('glsl_faces', 'glsl_faces_pixel', 'glsl_faces_info', 'null_faces',
			'glsl_borders', 'glsl_borders_pixel', 'glsl_borders_info', 'null_borders',
			'fmap_base', 'fmap_mat_base', 'fmap_geo_base', 'null_fmap_base', 'fmap_mat_base_info',
			'out1', 'out2', 'out3', 'out4', 'out5', 'out6', 'out7', 'out8', 'out9', 'out10', 'out11'):
	o = comp.op(old)
	if o is not None:
		o.destroy()

# Corners / Crosshair por cara (instanciado) → build8 lo compone
for n_, body in (('bhud_vertex', BHUD_V), ('bhud_pixel', BHUD_P)):
	d_ = make(textDAT, n_, 1100 + (175 if n_ == 'bhud_pixel' else 0), 1200)
	d_.par.language = 'glsl'
	d_.text = body
bm = make(glslMAT, 'bhud_mat', 1100, 1050)
setpar(bm, 'vdat', 'bhud_vertex')
setpar(bm, 'pdat', 'bhud_pixel')
setpar(bm, 'blending', True)
setpar(bm, 'srcblend', 'one')
setpar(bm, 'destblend', 'omsa')
setpar(bm, 'depthtest', False)
setpar(bm, 'depthwriting', False)
setpar(bm, 'cullface', 'neither')
bm.seq.sampler.numBlocks = 1
setpar(bm, 'sampler0name', 'sBoxes')
setpar(bm, 'sampler0top', 'null_boxes')
mat_uniforms(bm, [('uRes', ("op('in1').width", "op('in1').height", None, None)), SHAPE_U,
				  ('uBorder', (P + 'Borderwidth', P + 'Borderopacity', None,
							   "['outline', 'corners', 'crosshair'].index(parent().par.Borderstyle.eval())")),
				  ('uBorderColor', (P + 'Bordercolorr', P + 'Bordercolorg', P + 'Bordercolorb', None)),
				  ('uHud', (P + 'Cornerlength', None, None, None)),
				  ('uAug', ("parent().par.Augamount.eval() if parent().par.Augment.eval() else 1.0", None, None, None))])
for d_ in list(bm.docked):
	d_.destroy()
bg_ = make(geometryCOMP, 'bhud_geo', 1275, 1050)
for o in list(bg_.children):
	if o.name != 'quad':
		o.destroy()
q_ = bg_.op('quad') or bg_.create(rectangleSOP, 'quad')
q_.render = q_.display = True
setpar(bg_, 'material', 'bhud_mat')
setpar(bg_, 'instancing', True)
setpar(bg_, 'instancecountmode', 'manual')
setexpr(bg_, 'numinstances', "op('null_boxes').width if parent().par.Borders.eval() and parent().par.Borderstyle.eval() != 'outline' else 0")
br_ = make(renderTOP, 'bhud_render', 1100, 900)
setpar(br_, 'camera', 'cam_lines')
setpar(br_, 'geometry', 'bhud_geo')
setpar(br_, 'lights', '')
setpar(br_, 'antialias', 'aa1')
for ch in 'rgba':
	setpar(br_, 'bgcolor' + ch, 0)
setpar(br_, 'outputresolution', 'custom')
setexpr(br_, 'resolutionw', "op('in1').width")
setexpr(br_, 'resolutionh', "op('in1').height")
setpar(br_, 'format', 'rgba16float')
inf_ = make(infoDAT, 'bhud_mat_info', 1450, 1050)
setpar(inf_, 'op', 'bhud_mat')
for old in ('glsl_lines', 'glsl_lines_pixel', 'glsl_lines_info'):
	o = comp.op(old)
	if o is not None:
		o.destroy()

cb = make(textDAT, 'script_lines_callbacks', 1325, 750)
cb.par.language = 'python'
cb.text = LINES_CB
sl = make(scriptCHOP, 'script_lines', 1325, 600)
setpar(sl, 'callbacks', 'script_lines_callbacks')

ptx = make(choptoTOP, 'pairs_tex', 1325, 900)
setpar(ptx, 'chop', 'script_lines')
setpar(ptx, 'dataformat', 'rgba')                 # una fila: a, b, fade, spare por par
setpar(ptx, 'layout', 'rowscropped')
setpar(ptx, 'format', 'rgba32float')
for n_, body in (('lines_vertex', LINE_V), ('lines_pixel', LINE_P)):
	d_ = make(textDAT, n_, 1500 + (175 if n_ == 'lines_pixel' else 0), 900)
	d_.par.language = 'glsl'
	d_.text = body
mat = make(glslMAT, 'mat_lines', 1500, 750)
setpar(mat, 'vdat', 'lines_vertex')
setpar(mat, 'pdat', 'lines_pixel')
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'omsa')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)
setpar(mat, 'cullface', 'neither')
mat.seq.sampler.numBlocks = 2
setpar(mat, 'sampler0name', 'sBoxes')
setpar(mat, 'sampler0top', 'null_boxes')
setpar(mat, 'sampler1name', 'sPairs')
setpar(mat, 'sampler1top', 'pairs_tex')
mat_uniforms(mat, [
	('uRes', ("op('in1').width", "op('in1').height", None, None)),
	('uLine', (P + 'Linewidth', "float(%sCurve.eval() == 'arc')" % P, P + 'Curveamount', P + 'Distfade')),
	('uLineCol', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb', P + 'Lineopacity')),
	('uDash', ('float(%sDash)' % P, P + 'Dashlength', P + 'Gaplength', "absTime.seconds * %sDashspeed.eval() %% 100000" % P)),
])
for d_ in list(mat.docked):
	d_.destroy()
inf_ = make(infoDAT, 'mat_lines_info', 1675, 750)
setpar(inf_, 'op', 'mat_lines')

geo = make(geometryCOMP, 'geo_lines', 1500, 600)
for ch in list(geo.children):
	if ch.name != 'strip':
		ch.destroy()
st_ = geo.op('strip') or geo.create(gridSOP, 'strip')
setpar(st_, 'rows', 2)
setexpr(st_, 'cols', "24 if parent(2).par.Curve.eval() == 'arc' else 2")     # dentro del Geo: parent(2)
setpar(st_, 'sizex', 1.0)
setpar(st_, 'sizey', 1.0)
setpar(st_, 'orient', 'xy')
st_.render = st_.display = True
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', "op('script_lines').numSamples if parent().par.Lines.eval() else 0")
for par_ in ('instanceop', 'instancetx', 'instancety', 'instancerz', 'instancesx', 'instancesy'):   # de la v1
	setpar(geo, par_, '')
setpar(geo, 'material', 'mat_lines')

cam = make(cameraCOMP, 'cam_lines', 1500, 450)
setpar(cam, 'projection', 'ortho')
setexpr(cam, 'orthowidth', "op('in1').width")
setexpr(cam, 'tx', "op('in1').width * 0.5")
setexpr(cam, 'ty', "-op('in1').height * 0.5")
setpar(cam, 'tz', 10)

g_lines = make(renderTOP, 'render_lines', 1325, 450)
setpar(g_lines, 'camera', 'cam_lines')
setpar(g_lines, 'geometry', 'geo_lines')
setpar(g_lines, 'lights', '')
setpar(g_lines, 'antialias', 'aa1')                # el MAT ya suaviza el borde (1 px)
for ch in 'rgba':
	setpar(g_lines, 'bgcolor' + ch, 0)
setpar(g_lines, 'outputresolution', 'custom')
setexpr(g_lines, 'resolutionw', "op('in1').width")
setexpr(g_lines, 'resolutionh', "op('in1').height")
setpar(g_lines, 'format', 'rgba16float')

# ---------------------------------------------------------------------------
# 3. null_lines (la compone build8; las salidas las crea build8)
# ---------------------------------------------------------------------------
nl_ = make(nullTOP, 'null_lines', g_lines.nodeX, g_lines.nodeY - 150)
nl_.inputConnectors[0].connect(g_lines)
print('build3: hecho')

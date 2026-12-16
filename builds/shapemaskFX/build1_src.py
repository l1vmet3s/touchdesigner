# shapemaskFX — build1: motor (4 figuras combinadas como máscara de una imagen), página Mask y Border
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta con assemble.py desde build1_src.py + la geometría y el shader de shapeGEN.
#
#   geo (Script TOP 1024 × 17, 32f: contornos de las 4 figuras; solo cocina al cambiar un par de forma)
#   in1 ─┬→ glsl_mask (in1, geo, out_src; buffer 1 = máscara) → null_fx → cross1 → switch1 → out1
#        │                                                    └→ mask_sel → null_mask → out2
#        └ sin cable: transparente a la resolución del proyecto
#   in3 (imagen para la zona de fuera, opcional). in2 queda reservado para el audio (fase 2).

comp = me.parent()
VERSION = '1.0.0'
SLOTS = 'ABCD'

SHAPES = [
	('circle', 'Circle'), ('ellipse', 'Ellipse'), ('semicircle', 'Semicircle'), ('arc', 'Arc'), ('ring', 'Ring'),
	('sector', 'Sector'), ('line', 'Line'), ('cross', 'Cross'), ('xmark', 'X'),
	('triangle', 'Triangle'), ('square', 'Square'), ('rectangle', 'Rectangle'), ('rhombus', 'Rhombus'),
	('trapezoid', 'Trapezoid'), ('parallelogram', 'Parallelogram'), ('polygon', 'Polygon (Sides)'),
	('star', 'Star'), ('sunburst', 'Sunburst'), ('gear', 'Gear'),
	('superellipse', 'Superellipse'), ('flower', 'Flower'), ('heart', 'Heart'), ('drop', 'Drop'), ('moon', 'Moon'),
	('lens', 'Lens'), ('capsule', 'Capsule'), ('spiral', 'Spiral'), ('infinity', 'Infinity'),
	('arrow', 'Arrow'), ('chevron', 'Chevron'),
]
USES = {
	'sides': ['polygon', 'star', 'sunburst', 'gear', 'flower'],
	'inner': ['ring', 'sector', 'trapezoid', 'star', 'sunburst', 'gear', 'flower', 'moon', 'lens', 'parallelogram'],
	'thick': ['arc', 'line', 'cross', 'xmark', 'capsule', 'spiral', 'infinity', 'arrow', 'chevron'],
	'aperture': ['arc', 'sector'],
	'exponent': ['superellipse'],
	'turns': ['spiral'],
}
OPS = ['add', 'subtract', 'intersect', 'exclude']
OUTSIDE = ['transparent', 'color', 'dim', 'input']
ALIGN = ['center', 'inside', 'outside']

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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def rgba(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGBA(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Mask')
num(pg, 'f', 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
toggle(pg, 'Invert', 'Invert', False)
num(pg, 'f', 'Feather', 'Feather (px)', 0.0, 0.0, 200.0, (True, False))
num(pg, 'f', 'Grow', 'Grow / Shrink (px)', 0.0, -100.0, 100.0)
menu(pg, 'Outside', 'Outside', OUTSIDE, ['Transparent', 'Color', 'Dim', 'Input (in3)'], 'transparent')
rgba(pg, 'Outcolor', 'Outside Color', (0.02, 0.02, 0.02, 1.0))
num(pg, 'f', 'Dim', 'Dim', 0.75, 0.0, 1.0, (True, True))
enable(comp.par.Outcolorr, "me.par.Outside.eval() == 'color'")
enable(comp.par.Dim, "me.par.Outside.eval() == 'dim'")

# (on, operación, figura, tamaño, posición x)
DEF = {'A': (True, 'add', 'circle', 0.7, 0.0), 'B': (False, 'subtract', 'star', 0.45, 0.0),
	   'C': (False, 'add', 'square', 0.35, 0.6), 'D': (False, 'add', 'triangle', 0.35, -0.6)}
names, labels = [s[0] for s in SHAPES], [s[1] for s in SHAPES]
for s in SLOTS:
	on, oper, shp, size, posx = DEF[s]
	pg = page('Shape ' + s)
	toggle(pg, s + 'on', 'On', on)
	menu(pg, s + 'op', 'Operation', OPS, ['Add', 'Subtract', 'Intersect', 'Exclude'], oper)
	menu(pg, s + 'shape', 'Shape', names, labels, shp)
	num(pg, 'f', s + 'size', 'Size', size, 0.0, 1.5, (True, False))
	num(pg, 'f', s + 'width', 'Width', 1.0, 0.1, 2.0, (True, False))
	num(pg, 'f', s + 'height', 'Height', 1.0, 0.1, 2.0, (True, False))
	num(pg, 'f', s + 'posx', 'Position X', posx, -1.0, 1.0)
	num(pg, 'f', s + 'posy', 'Position Y', 0.0, -1.0, 1.0)
	num(pg, 'f', s + 'rotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
	num(pg, 'f', s + 'round', 'Round Corners', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'i', s + 'sides', 'Sides / Points', 5, 3, 32, (True, True))
	num(pg, 'f', s + 'inner', 'Inner', 0.45, 0.0, 1.0, (True, True))
	num(pg, 'f', s + 'thick', 'Thickness', 0.3, 0.02, 1.0, (True, True))
	num(pg, 'f', s + 'aperture', 'Aperture (deg)', 270.0, 1.0, 360.0, (True, True))
	num(pg, 'f', s + 'exponent', 'Exponent', 4.0, 0.4, 10.0, (True, True))
	num(pg, 'f', s + 'turns', 'Turns', 3.0, 0.5, 8.0, (True, True))
	for n_ in ('op', 'shape', 'size', 'width', 'height', 'posx', 'posy', 'rotate', 'round'):
		enable(getattr(comp.par, s + n_), 'me.par.{}on'.format(s))
	for n_, shapes in USES.items():
		enable(getattr(comp.par, s + n_), 'me.par.{0}on and me.par.{0}shape.eval() in {1!r}'.format(s, shapes))

pg = page('Border')
toggle(pg, 'Border', 'Border', False)
num(pg, 'f', 'Borderwidth', 'Width (px)', 4.0, 0.0, 60.0, (True, False))
rgba(pg, 'Bordercolor', 'Color', (0.96, 0.96, 0.94, 1.0))
menu(pg, 'Borderalign', 'Align', ALIGN, ['Center', 'Inside', 'Outside'], 'center')
for n_ in ('Borderwidth', 'Bordercolorr', 'Borderalign'):
	enable(getattr(comp.par, n_), 'me.par.Border')

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'shapemaskFX · Módulo 69 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/shapemaskFX_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
comp.sortCustomPages('Mask', 'Shape A', 'Shape B', 'Shape C', 'Shape D', 'Border', 'About')
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util y geometría
# ---------------------------------------------------------------------------
UTIL = '''# util de shapemaskFX: resolución sin nada en in1 (la del proyecto, ventana de Perform).
def canvas(comp):
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080
'''

GEO = '''# geo de shapemaskFX (contornos de shapeGEN). Textura 1024 × 17, figura i = 0..3:
#   filas 2i y 2i+1: contornos; texel 0 = (nº de vértices, longitud, abierta, medio grosor), texel 1.. = (x, y, longitud)
#   filas 8 + 2i y 9 + 2i: caja de cada tramo de CH segmentos
#   fila 16: texel i = (encendida, radio máximo, 0, 0)
import math
import numpy as np
W = 1024
TAU = 2.0 * math.pi
OPEN = ('arc', 'line', 'spiral', 'infinity', 'chevron')
CH = 16
CACHE = {}

__GEOM__

def write(tex, row, loops, isopen, hw):
	for i in range(2):
		if i >= len(loops):
			continue
		p = loops[i]
		n = len(p)
		L = cumlen(p)
		tex[row + i, 0] = (n, L[-1], 1.0 if isopen else 0.0, hw)
		tex[row + i, 1:n + 1, 0] = p[:, 0]
		tex[row + i, 1:n + 1, 1] = p[:, 1]
		tex[row + i, 1:n + 1, 2] = L
		for j in range(0, max(n - 1, 0), CH):
			q = p[j:j + CH + 1]
			tex[8 + row + i, j // CH] = (q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max())

def cached(name, P, sx, sy, rnd):
	key = (name, sx, sy, rnd) + tuple(sorted(P.items()))
	hit = CACHE.get(key)
	if hit is None:
		if len(CACHE) > 96:
			CACHE.clear()
		hit = CACHE[key] = build(name, P, sx, sy, rnd)
	return hit

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.parent()
	tex = np.zeros((17, W, 4), dtype=np.float32)
	for i, s in enumerate('ABCD'):
		v = lambda n: getattr(c.par, s + n).eval()
		if not v('on'):
			continue
		P = {'sides': int(v('sides')), 'inner': float(v('inner')), 'thick': float(v('thick')),
			 'aper': float(v('aperture')), 'exp': float(v('exponent')), 'turns': float(v('turns'))}
		loops, isopen, hw = cached(v('shape'), P, max(float(v('width')), 0.02), max(float(v('height')), 0.02),
								   float(v('round')))
		write(tex, 2 * i, loops, isopen, hw)
		radius = max(float(np.hypot(p[:, 0], p[:, 1]).max()) + hw for p in loops)
		tex[16, i] = (1.0, radius, 0.0, 0.0)
	scriptOp.copyNumpyArray(tex)
'''

SHADER = '''// shapemaskFX: distancia con signo a cada figura (textura geo) en px → operaciones en orden → máscara.
uniform vec4 uR;    // ancho, alto (px de salida), Feather, Grow
uniform vec4 uA;    // figura A: Size, Rotate (rad), Position X, Position Y
uniform vec4 uB;
uniform vec4 uC;
uniform vec4 uD;
uniform vec4 uOp;   // operación de cada figura (0 add, 1 subtract, 2 intersect, 3 exclude)
uniform vec4 uM;    // Invert, Outside (0 transparent, 1 color, 2 dim, 3 in3), Dim, -
uniform vec4 uOc;   // color de fuera
uniform vec4 uBd;   // Border on, Width (px), Align (0 center, 1 inside, 2 outside), -
uniform vec4 uBc;
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragMask;

// Shape() de shapeGEN pide el recorte (Trim): aquí siempre entero
#define uTr vec4(0.0, 1.0, 0.0, 0.0)
__SHAPE__

void main() {
	vec2 res = uR.xy;
	float soft = max(uR.z, 1.0), grow = uR.w;
	float bw = (uBd.x > 0.5) ? uBd.y : 0.0;
	float margin = abs(grow) + soft + bw + 2.0;           // px a partir de los que da igual el valor exacto
	float S = min(res.x, res.y);
	vec2 screen = (vUV.st * 2.0 - 1.0) * res / S;          // ±1 = borde del lado corto
	float D = 1e6;
	bool any_ = false;
	for (int i = 0; i < 4; i++) {
		vec4 info = G(i, 16);
		if (info.x < 0.5) continue;
		vec4 t = i == 0 ? uA : (i == 1 ? uB : (i == 2 ? uC : uD));
		int oper = int((i == 0 ? uOp.x : (i == 1 ? uOp.y : (i == 2 ? uOp.z : uOp.w))) + 0.5);
		float size = max(t.x, 0.0);
		float unit = size * S * 0.5;                       // px por unidad local
		float d = 1e6;                                     // Size 0: la figura está vacía
		if (unit > 0.25) {
			vec2 q = screen - t.zw * res / S;
			float cs = cos(t.y), sn = sin(t.y);
			vec2 p = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / size;
			float cap = margin / unit;
			if (length(p) > info.y + cap) {
				d = (length(p) - info.y) * unit;
			} else {
				float sdF, sdS, s, len;
				Shape(2 * i, p, cap, sdF, sdS, s, len);
				d = sdF * unit;
			}
			// las figuras muy pequeñas se desvanecen en vez de dejar un punto
			d += max(1.0 - unit, 0.0) * soft;
		}
		if (!any_) {
			// la primera: si resta o excluye, parte del cuadro entero
			D = (oper == 1 || oper == 3) ? -d : d;
			any_ = true;
		} else if (oper == 0) D = min(D, d);
		else if (oper == 1) D = max(D, -d);
		else if (oper == 2) D = max(D, d);
		else D = min(max(D, -d), max(-D, d));
	}
	D -= grow;
	// borde suave: recto con 1 px (antialias), suavizado en S cuando Feather es grande
	float m = clamp(0.5 - D / soft, 0.0, 1.0);
	if (soft > 1.0) m = mix(m, m * m * (3.0 - 2.0 * m), clamp((soft - 1.0) / 8.0, 0.0, 1.0));
	if (uM.x > 0.5) m = 1.0 - m;

	vec4 img = texture(sTD2DInputs[0], vUV.st);
	int mode = int(uM.y + 0.5);
	vec4 col;
	if (mode == 1) col = mix(vec4(uOc.rgb * uOc.a, uOc.a), img, m);
	else if (mode == 2) col = vec4(img.rgb * mix(1.0 - uM.z, 1.0, m), img.a);
	else if (mode == 3) col = mix(texture(sTD2DInputs[2], vUV.st), img, m);
	else col = img * m;

	if (bw > 0.0) {
		float h = bw * 0.5;
		float off = uBd.z < 0.5 ? 0.0 : (uBd.z < 1.5 ? -h : h);
		float a = uBc.a * clamp(h - abs(D - off) + 0.5, 0.0, 1.0);
		col = vec4(uBc.rgb * a, a) + col * (1.0 - a);
	}
	fragColor = TDOutputSwizzle(col);
	fragMask = TDOutputSwizzle(vec4(m));
}
'''

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

U = "op('util').module."
P = 'parent().par.'

code('util', UTIL, -350, 300)

geo = make(scriptTOP, 'geo', 0, -150)
gs = code('geo_script', GEO, 0, 150)
gs.dock = geo
for o in list(geo.docked):
	if o is not gs:
		o.destroy()
setpar(geo, 'callbacks', 'geo_script')

def constant(name, x, y, expr_res=False):
	c = make(constantTOP, name, x, y)
	for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('colorr', 0),
				   ('colorg', 0), ('colorb', 0), ('alpha', 0)):
		setpar(c, n_, v_)
	if expr_res:
		setexpr(c, 'resolutionw', U + 'canvas(parent())[0]')
		setexpr(c, 'resolutionh', U + 'canvas(parent())[1]')
	return c

# in1: sin cable desde fuera, el In TOP recibe el vacío transparente a la resolución del proyecto
fe1 = constant('in_empty', -350, 0, True)
i1 = make(inTOP, 'in1', -175, 0)
i1.par.label = 'Image'
connect(i1, 0, fe1)
fe3 = constant('out_empty', -350, -300)
i3 = make(inTOP, 'in3', -175, -300)
i3.par.label = 'Outside Image'
connect(i3, 0, fe3)
# in3 solo cocina con Outside = Input
osw = make(switchTOP, 'out_src', 0, -300)
connect(osw, 0, fe3)
connect(osw, 1, i3)
setexpr(osw, 'index', "int(parent().par.Outside.eval() == 'input')")

g = make(glslmultiTOP, 'glsl_mask', 175, 0)
connect(g, 0, i1)
connect(g, 1, geo)
connect(g, 2, osw)
sh = code('mask_shader', SHADER, 175, 150, 'glsl')
sh.dock = g
for o in list(g.docked):
	if o is not sh and o.name != 'glsl_mask_info':
		o.destroy()
setpar(g, 'pixeldat', 'mask_shader')
setpar(g, 'numcolorbufs', 2)
setpar(g, 'outputresolution', 'useinput')
setpar(g, 'inputfiltertype', 'linear')

def idx(par, names_):
	return '{}.index({}{}.eval())'.format(names_, P, par)

def shape_uni(s):
	return (P + s + 'size', 'math.radians(' + P + s + 'rotate)', P + s + 'posx', P + s + 'posy')

UNIS = [
	('uR', ('me.width', 'me.height', P + 'Feather', P + 'Grow')),
	('uA', shape_uni('A')), ('uB', shape_uni('B')), ('uC', shape_uni('C')), ('uD', shape_uni('D')),
	('uOp', tuple(idx(s + 'op', OPS) for s in SLOTS)),
	('uM', ('int(' + P + 'Invert)', idx('Outside', OUTSIDE), P + 'Dim')),
	('uOc', tuple(P + 'Outcolor' + c for c in 'rgba')),
	('uBd', ('int(' + P + 'Border)', P + 'Borderwidth', idx('Borderalign', ALIGN))),
	('uBc', tuple(P + 'Bordercolor' + c for c in 'rgba')),
]
# ancho y alto de salida = los de in1 (leer me.width dentro del propio TOP no vale)
UNIS[0] = ('uR', ("op('in1').width", "op('in1').height", P + 'Feather', P + 'Grow'))
g.seq.vec.numBlocks = len(UNIS)
for n, (uname, exprs) in enumerate(UNIS):
	setpar(g, 'vec%dname' % n, uname)
	for j, cn in enumerate('xyzw'):
		par = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		if j < len(exprs):
			par.expr = exprs[j]
			par.mode = ParMode.EXPRESSION
		else:
			par.mode = ParMode.CONSTANT
			par.val = 0

info = make(infoDAT, 'glsl_mask_info', 175, -150)
setpar(info, 'op', 'glsl_mask')

nf = make(nullTOP, 'null_fx', 350, 0)
connect(nf, 0, g)
ms = make(renderselectTOP, 'mask_sel', 350, -150)
setpar(ms, 'top', 'glsl_mask')
if getattr(ms.par, 'bufferindex', None) is not None:
	setpar(ms, 'bufferindex', 1)
else:
	setpar(ms, 'colorbufindex', 1)
nm = make(nullTOP, 'null_mask', 525, -150)
connect(nm, 0, ms)
cr = make(crossTOP, 'cross1', 525, 0)
connect(cr, 0, i1)
connect(cr, 1, nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 700, 0)
connect(sw, 0, cr)
connect(sw, 1, i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o1 = make(outTOP, 'out1', 875, 0)
connect(o1, 0, sw)
o1.par.label = 'Image'
o2 = make(outTOP, 'out2', 700, -150)
connect(o2, 0, nm)
o2.par.label = 'Mask'

comp.par.opviewer = './out1'
comp.viewer = True
comp.showCustomOnly = True
geo.cook(force=True)
print('build1: hecho')

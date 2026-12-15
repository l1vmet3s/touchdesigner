# type3D — build1: motor (fase 1). Categoría 3D: geometría renderizada, salida premultiplicada con fondo transparente.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de las páginas.
#
#   Texto → textura: una textura de máscara por cara (text_s1…text_s7, Text TOP con Spec DAT) con una fila por segmento
#            (`|`); el periodo de cada fila va en atlas_meta (Script TOP 32 × 1) y lo escribe util.rebuild()
#   Geometría: un solo Grid SOP instanciado por parche (cara / sector / tapa); la superficie se calcula en el
#            vertex shader de surf_mat (box, prism, cylinder, cone, tube, torus, sphere) con (u, v) y largos en unidades de mundo
#   surf_mat: repetición del texto en unidades de mundo (Repeat / Fit / Stretch), Angle, Stagger, 7 caras con su color
#   cam1 → render1 → null_out → out1 (premultiplicado, fondo alpha 0)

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

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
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
PAGES = ('Shape', 'Text', 'Faces', 'Look', 'Camera', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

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

def strmenu(page, name, label, default):
	p = page.appendStrMenu(name, label=label)[0]
	p.default = p.val = default
	return p

def text(page, name, label, default):
	p = page.appendStr(name, label=label)[0]
	p.default = p.val = default
	return p

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

SHAPES = ['box', 'prism', 'cylinder', 'cone', 'tube', 'torus', 'sphere']
pg = comp.appendCustomPage('Shape')
pmenu(pg, 'Shape', 'Shape', SHAPES, ['Box', 'Prism (N sides)', 'Cylinder', 'Cone', 'Tube / Ring', 'Torus', 'Sphere'], 'box')
num(pg, 'Width', 'Width (box)', 1.6, 0.1, 4.0)
num(pg, 'Height', 'Height', 2.2, 0.05, 6.0)
num(pg, 'Depth', 'Depth (box)', 1.6, 0.1, 4.0)
num(pg, 'Radius', 'Radius', 1.0, 0.1, 3.0)
num(pg, 'Radiustop', 'Top Radius (cone)', 0.0, 0.0, 3.0)
num(pg, 'Thickness', 'Wall Thickness (tube)', 0.0, 0.0, 1.5)
num(pg, 'Tuberadius', 'Tube Radius (torus)', 0.45, 0.05, 1.5)
inum(pg, 'Sides', 'Sides (prism)', 5, 3, 16, (True, True))
inum(pg, 'Sectors', 'Sectors (cylinder, cone, tube, torus, sphere)', 1, 1, 12, (True, True))
toggle(pg, 'Caps', 'Caps / Rims', True)
inum(pg, 'Detailu', 'Detail U', 48, 4, 160, (True, True))
inum(pg, 'Detailv', 'Detail V', 24, 4, 160, (True, True))
num(pg, 'Size', 'Size', 1.0, 0.0, 3.0)
num(pg, 'Rotx', 'Rotate X (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Roty', 'Rotate Y (deg)', 30.0, -180.0, 180.0, FREE)
num(pg, 'Rotz', 'Rotate Z (deg)', 0.0, -180.0, 180.0, FREE)
comp.par.Width.enableExpr = comp.par.Depth.enableExpr = "me.par.Shape == 'box'"
comp.par.Height.enableExpr = "me.par.Shape != 'torus' and me.par.Shape != 'sphere'"
comp.par.Radius.enableExpr = "me.par.Shape != 'box'"
comp.par.Radiustop.enableExpr = "me.par.Shape == 'cone'"
comp.par.Thickness.enableExpr = "me.par.Shape == 'tube'"
comp.par.Tuberadius.enableExpr = "me.par.Shape == 'torus'"
comp.par.Sides.enableExpr = "me.par.Shape == 'prism'"
comp.par.Sectors.enableExpr = "me.par.Shape in ('cylinder', 'cone', 'tube', 'torus', 'sphere')"
comp.par.Caps.enableExpr = "me.par.Shape in ('prism', 'cylinder', 'cone', 'tube')"

pg = comp.appendCustomPage('Text')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Style', 'Bold')
pmenu(pg, 'Case', 'Case', ['astyped', 'upper', 'lower'], ['As Typed', 'UPPERCASE', 'lowercase'], 'upper')
num(pg, 'Rowheight', 'Row Height (world)', 0.25, 0.05, 3.0)
num(pg, 'Textscale', 'Text Scale (in row)', 1.0, 0.2, 1.2)
pmenu(pg, 'Fill', 'Fill', ['repeat', 'fit', 'stretch'], ['Repeat (exact size)', 'Fit (whole repeats)', 'Stretch (one copy)'], 'fit')
num(pg, 'Angle', 'Angle (deg)', 0.0, -90.0, 90.0, FREE)
num(pg, 'Stagger', 'Row Stagger', 0.0, 0.0, 1.0, (False, False))
num(pg, 'Gap', 'Gap between copies (em)', 0.5, 0.0, 3.0)
toggle(pg, 'Swapuv', 'Rotate text 90°', False)
pmenu(pg, 'Quality', 'Quality (texture width)', ['1024', '2048', '4096'], ['1024', '2048', '4096 (needs license)'], '2048')
comp.par.Fill.enableExpr = "abs(me.par.Angle) < 0.5"

FACE_NAMES = ['Side 1 (front)', 'Side 2', 'Side 3', 'Side 4', 'Top', 'Bottom', 'Inside / Back']
DEF_TEXT = ['BIG ENERGY ★ BOLD MOVES', 'ABRA / CCADABRA /', 'BIG ENERGY ★ BOLD MOVES', 'ABRA / CCADABRA /', '', '', 'BIG ENERGY ★ BOLD MOVES']
DEF_TC = [(1.0, 0.05, 0.30, 1), (0.05, 0.05, 0.05, 1), (0.96, 0.94, 0.88, 1), (1, 1, 1, 1), (0.05, 0.05, 0.05, 1), (1, 1, 1, 1), (1, 1, 1, 1)]
DEF_BG = [(0.92, 0.90, 0.0, 1), (0.96, 0.94, 0.88, 1), (0.07, 0.07, 0.07, 1), (0.0, 0.40, 0.75, 1), (1.0, 0.35, 0.10, 1), (0.18, 0.18, 0.18, 1), (0.0, 0.40, 0.75, 1)]
pg = comp.appendCustomPage('Faces')
toggle(pg, 'Linkfaces', 'All faces use Face 1', False)
for i in range(7):
	text(pg, 'Text%d' % (i + 1), '%s · Text' % FACE_NAMES[i], DEF_TEXT[i])
	rgba(pg, 'Color%d' % (i + 1), '%s · Text Color' % FACE_NAMES[i], DEF_TC[i])
	rgba(pg, 'Back%d' % (i + 1), '%s · Background' % FACE_NAMES[i], DEF_BG[i])

pg = comp.appendCustomPage('Look')
num(pg, 'Shade', 'Shade (0 = flat)', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Lightaz', 'Light Azimuth (deg)', 35.0, -180.0, 180.0, FREE)
num(pg, 'Lightel', 'Light Elevation (deg)', 40.0, -90.0, 90.0, (True, True))

pg = comp.appendCustomPage('Camera')
pmenu(pg, 'Projection', 'Projection', ['perspective', 'ortho'], ['Perspective', 'Orthographic'], 'perspective')
num(pg, 'Fov', 'FOV (deg)', 35.0, 5.0, 120.0, (True, True))
num(pg, 'Orthosize', 'Ortho Size', 4.0, 0.5, 20.0)
num(pg, 'Camdist', 'Distance', 9.0, 1.5, 30.0)
num(pg, 'Camazim', 'Orbit Azimuth (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Camelev', 'Orbit Elevation (deg)', 20.0, -89.0, 89.0, (True, True))
comp.par.Fov.enableExpr = "me.par.Projection == 'perspective'"
comp.par.Orthosize.enableExpr = "me.par.Projection == 'ortho'"

pg = comp.appendCustomPage('Output')
pmenu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 16
	sub.clampMin = True
	sub.normMax = 3840
	sub.enableExpr = "me.par.Outres == 'custom'"
pmenu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2×', '4×', '8×'], 'aa4')
restore(saved)

# ---------------------------------------------------------------------------
# 2. util: valores de los uniforms, atlas de texto (rebuild) y cámara
# ---------------------------------------------------------------------------
UTIL = r'''# util: valores para uniforms, atlas de texto y cámara.
import math
import numpy as np

K = 3                 # segmentos (filas) por cara
NSLOT = 7
F0 = 200.0            # tamaño fijo de medida
CAPFRAC = 0.72        # las mayúsculas ocupan esta fracción del alto de su fila
ROWMAX = 256          # alto máximo de una fila (px)
SHAPES = ['box', 'prism', 'cylinder', 'cone', 'tube', 'torus', 'sphere']
MW = {}               # (fuente, texto) -> ancho a F0
CAL = {}              # fuente -> (arriba, abajo) de las mayúsculas, en fracciones de F
LIMIT = {'w': None}


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def out_size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


# ---- forma ----
def shape_info(comp):
	"""(índice de forma, parches de pared, hay pared interior, hay tapas)"""
	p = comp.par
	sh = p.Shape.eval()
	S = int(p.Sectors.eval())
	N = int(p.Sides.eval())
	caps = bool(p.Caps.eval())
	i = SHAPES.index(sh)
	if sh == 'box':
		return (0, 6, 0, 0)
	if sh == 'prism':
		return (1, N, 0, int(caps))
	if sh in ('cylinder', 'cone'):
		return (i, S, 0, int(caps))
	if sh == 'tube':
		return (4, S, 1, int(caps and p.Thickness.eval() > 0.001))
	return (i, S, 0, 0)


def patch_count(comp):
	i, n, inner, caps = shape_info(comp)
	return max(1, n * (2 if inner else 1) + (2 if caps else 0))


def su(comp, k):
	return shape_info(comp)[k]


def pv(comp, name):
	return comp.par[name].eval()


def light(comp, i):
	az = math.radians(comp.par.Lightaz.eval())
	el = math.radians(comp.par.Lightel.eval())
	return (math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az))[i]


def cam(comp, i):
	p = comp.par
	az = math.radians(p.Camazim.eval())
	el = math.radians(p.Camelev.eval())
	d = p.Camdist.eval()
	return (d * math.cos(el) * math.sin(az), d * math.sin(el), d * math.cos(el) * math.cos(az))[i]


# ---- atlas de texto ----
def _fkey(comp):
	p = comp.par
	return (str(p.Font.eval()).strip() or 'Arial', str(p.Typeface.eval()), str(p.Fontfile.eval()) if hasattr(p, 'Fontfile') else '')


def _font_to(t, fk):
	if t.par.font.eval() != fk[0]:
		t.par.font = fk[0]
	names = list(t.par.typeface.menuNames)
	tf = fk[1] if fk[1] in names else ('Regular' if 'Regular' in names else (names[0] if names else ''))
	if tf and t.par.typeface.eval() != tf:
		t.par.typeface = tf


def _calib(comp, fk):
	"""Dónde caen las mayúsculas dentro de la caja de texto (fracciones de F) y el ancho máximo de textura."""
	cal = comp.op('calib')
	if fk not in CAL or LIMIT['w'] is None:
		_font_to(cal, fk)
		sp = comp.op('spec_calib')
		sp.clear()
		sp.appendRow(['x', 'y', 'text'])
		sp.appendRow([50, 50, 'H'])
		cal.par.resolutionw = 4096              # sonda: la licencia recorta a un máximo (aquí 1280 por lado)
		cal.par.resolutionh = 16
		cal.cook(force=True)
		LIMIT['w'] = int(cal.width)
		cal.par.resolutionw = 512
		cal.par.resolutionh = 512
		cal.cook(force=True)
		a = cal.numpyArray()[..., 3]
		ys = np.where((a > 0.5).any(axis=1))[0]
		h = a.shape[0]
		top = h - 1 - ys.max()
		bot = h - 1 - ys.min()
		CAL[fk] = (bot - top + 1) / F0                 # alto de las mayúsculas en fracciones de F (la línea base es y, medida desde ABAJO)
		cal.par.resolutionw = 64
		cal.par.resolutionh = 64
	return CAL[fk]


def _width(comp, fk, s):
	key = (fk, s)
	if key not in MW:
		MW[key] = float(comp.op('metrics').evalTextSize(s)[0])
	return MW[key]


def segments(comp, s):
	t = str(comp.par['Text%d' % (s + 1)].eval())
	case = comp.par.Case.eval()
	if case == 'upper':
		t = t.upper()
	elif case == 'lower':
		t = t.lower()
	segs = [x.strip() for x in t.split('|')]
	return [x for x in segs if x][:K]


def rebuild(comp):
	"""Recalcula las 7 texturas de texto y la tabla de periodos. Solo al cambiar texto, fuente, Case, Gap o Quality."""
	fk = _fkey(comp)
	met = comp.op('metrics')
	_font_to(met, fk)
	if met.par.fontsizex.eval() != F0:
		met.par.fontsizex = F0
	capk = max(_calib(comp, fk), 0.1)
	W = min(int(comp.par.Quality.eval()), LIMIT['w'] or 1280)
	gap = float(comp.par.Gap.eval())
	rows = [['i', 'periodrows', 'periodw', 'nseg']]
	for s in range(NSLOT):
		t = comp.op('text_s%d' % (s + 1))
		sp = comp.op('spec_s%d' % (s + 1))
		segs = segments(comp, s)
		for k in range(K):
			rows.append([s * K + k, 0, 0, len(segs) if k == 0 else 0])
		sp.clear()
		sp.appendRow(['x', 'y', 'text'])
		if not segs:
			t.par.resolutionw = 16
			t.par.resolutionh = 16
			continue
		_font_to(t, fk)
		ws = [_width(comp, fk, g) / F0 for g in segs]
		F = min((W - 4.0) / (max(ws) + gap), ROWMAX * CAPFRAC / capk)
		F = max(F, 6.0)
		rowpx = int(math.ceil(F * capk / CAPFRAC))
		t.par.fontsizex = F
		t.par.resolutionw = W
		t.par.resolutionh = rowpx * len(segs)
		for k, g in enumerate(segs):
			y = rowpx * len(segs) - k * rowpx - rowpx / 2.0 - capk * F / 2.0      # línea base desde abajo, mayúsculas centradas en la fila
			sp.appendRow(['%.2f' % (gap * F / 2.0), '%.2f' % y, g])
			per = ws[k] * F + gap * F
			rows[1 + s * K + k][1:3] = ['%.6f' % (per / rowpx), '%.6f' % (per / W)]
	tab = comp.op('atlas_info')
	old = [[c.val for c in tab.row(r)] for r in range(tab.numRows)]
	new = [[str(c) for c in r] for r in rows]
	if old != new:
		tab.clear()
		for r in rows:
			tab.appendRow(r)
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Atlas: medida, calibración, 7 texturas de máscara y la tabla de periodos
# ---------------------------------------------------------------------------
def basetext(t):
	setpar(t, 'text', '')
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'keepfontratio', True)
	setpar(t, 'fontautosize', 'nofit')
	setpar(t, 'bgalpha', 0)
	setpar(t, 'fontalpha', 1)
	for n in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
		setpar(t, n, 1)
	setpar(t, 'wordwrap', False)
	setpar(t, 'format', 'rgba8fixed')

mt = make(textTOP, 'metrics', -600, 900)
basetext(mt)
setpar(mt, 'resolutionw', 16)
setpar(mt, 'resolutionh', 16)
setpar(mt, 'fontsizex', 200)
sc = make(tableDAT, 'spec_calib', -775, 1050)
sc.clear()
sc.appendRow(['x', 'y', 'text'])
cal = make(textTOP, 'calib', -600, 1050)
basetext(cal)
setpar(cal, 'specdat', sc.name)
setpar(cal, 'fontsizex', 200)
setpar(cal, 'resolutionw', 64)
setpar(cal, 'resolutionh', 64)

for i in range(7):
	sp = make(tableDAT, 'spec_s%d' % (i + 1), -425 + i * 175, 900)
	if sp.numRows == 0 or sp[0, 0].val != 'x':
		sp.clear()
		sp.appendRow(['x', 'y', 'text'])
	t = make(textTOP, 'text_s%d' % (i + 1), -425 + i * 175, 1050)
	basetext(t)
	setpar(t, 'specdat', sp.name)
	setpar(t, 'resolutionw', 16)
	setpar(t, 'resolutionh', 16)
	setpar(t, 'fontsizex', 100)

ai = make(tableDAT, 'atlas_info', 925, 900)
if ai.numRows == 0 or ai[0, 0].val != 'i':
	ai.clear()
	ai.appendRow(['i', 'periodrows', 'periodw', 'nseg'])
META = '''# atlas_meta: una muestra por fila de texto (cara × segmento): R = periodo en alturas de fila,
# G = periodo / ancho de la textura, A = nº de segmentos de la cara (en el segmento 0). Solo cocina al cambiar atlas_info.
import numpy as np


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	t = op('atlas_info')
	arr = np.zeros((1, 32, 4), np.float32)
	for r in range(1, t.numRows):
		i = int(float(t[r, 0].val))
		if 0 <= i < 32:
			arr[0, i, 0] = float(t[r, 1].val)
			arr[0, i, 1] = float(t[r, 2].val)
			arr[0, i, 3] = float(t[r, 3].val)
	scriptOp.copyNumpyArray(arr)
	return
'''
mcb = make(textDAT, 'atlas_meta_cb', 925, 750)
mcb.par.language = 'python'
mcb.text = META
am = make(scriptTOP, 'atlas_meta', 1100, 900)
setpar(am, 'callbacks', mcb.name)
setpar(am, 'format', 'rgba32float')
setpar(am, 'filtertype', 'nearest')
for d in list(am.docked):
	if d is not mcb:
		d.destroy()

PEX = '''# pexec: recalcula el atlas al cambiar un texto, la fuente, Case, Gap, Quality o Link
def onValueChange(par, prev):
	if par.name in ('Quality', 'Gap', 'Case', 'Font', 'Typeface') or par.name.startswith('Text'):
		mod('util').rebuild(me.parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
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
for d in list(comp.children):
	if d.name == 'pexec_cb':
		d.destroy()
pe = make(parameterexecuteDAT, 'pexec', 1100, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Text* Font Typeface Case Gap Quality')
setpar(pe, 'valuechange', True)
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
pe.text = PEX

# ---------------------------------------------------------------------------
# 4. Geometría: un Grid SOP instanciado por parche
# ---------------------------------------------------------------------------
sg = make(geometryCOMP, 'surf_geo', 0, 0)
for o in list(sg.children):
	if o.name != 'grid1':
		o.destroy()
gr = make(gridSOP, 'grid1', 0, 0, sg)
setpar(gr, 'surftype', 'triangles')
setpar(gr, 'sizex', 1)
setpar(gr, 'sizey', 1)
setexpr(gr, 'cols', 'parent(2).par.Detailu + 1')
setexpr(gr, 'rows', 'parent(2).par.Detailv + 1')
gr.render = gr.display = True
setpar(sg, 'instancing', True)
setpar(sg, 'instancecountmode', 'manual')
setexpr(sg, 'numinstances', U + 'patch_count(parent())')
setpar(sg, 'material', 'surf_mat')

# ---------------------------------------------------------------------------
# 5. Shaders
# ---------------------------------------------------------------------------
SURF_V = r'''// surf_mat (vertex): superficie paramétrica por parche. Una instancia = un parche (cara, sector, tapa).
// (u, v) en 0..1 desde el Grid SOP; largos del parche en unidades de mundo para que el texto no se deforme.
uniform vec4 uShape;    // x = forma (0 box, 1 prism, 2 cylinder, 3 cone, 4 tube, 5 torus, 6 sphere), y = parches de pared, z = pared interior, w = tapas
uniform vec4 uDim;      // x = Width, y = Height, z = Depth, w = Radius
uniform vec4 uDim2;     // x = Top Radius, y = Wall Thickness, z = Tube Radius, w = Sectors / Sides
uniform vec4 uXf;       // xyz = giro (rad), w = Size
uniform vec4 uLight;
out vec2 vUV;
out vec2 vLen;
flat out int vSlot;
out vec3 vN;
const float PI = 3.14159265359;

vec3 Surf(int pat, vec2 uv, out vec2 L, out int slot)
{
	int shape = int(uShape.x + 0.5);
	int nS = int(uShape.y + 0.5);
	bool inner = uShape.z > 0.5;
	bool caps = uShape.w > 0.5;
	float u = uv.x, v = uv.y;
	float H = uDim.y, R = uDim.w;
	vec3 hs = uDim.xyz * 0.5;
	L = vec2(1.0);
	slot = 0;
	if (shape == 0)
	{
		if (pat == 0) { slot = 0; L = vec2(uDim.x, uDim.y); return vec3(hs.x * (2.0 * u - 1.0), hs.y * (2.0 * v - 1.0), hs.z); }
		if (pat == 1) { slot = 1; L = vec2(uDim.z, uDim.y); return vec3(hs.x, hs.y * (2.0 * v - 1.0), -hs.z * (2.0 * u - 1.0)); }
		if (pat == 2) { slot = 2; L = vec2(uDim.x, uDim.y); return vec3(-hs.x * (2.0 * u - 1.0), hs.y * (2.0 * v - 1.0), -hs.z); }
		if (pat == 3) { slot = 3; L = vec2(uDim.z, uDim.y); return vec3(-hs.x, hs.y * (2.0 * v - 1.0), hs.z * (2.0 * u - 1.0)); }
		if (pat == 4) { slot = 4; L = vec2(uDim.x, uDim.z); return vec3(hs.x * (2.0 * u - 1.0), hs.y, -hs.z * (2.0 * v - 1.0)); }
		slot = 5; L = vec2(uDim.x, uDim.z); return vec3(hs.x * (2.0 * u - 1.0), -hs.y, hs.z * (2.0 * v - 1.0));
	}
	if (shape == 5)
	{
		float a0 = 2.0 * PI * float(pat) / float(nS), a1 = 2.0 * PI * float(pat + 1) / float(nS);
		float a = mix(a0, a1, u);
		float b = 2.0 * PI * (v - 0.5);
		float r = uDim2.z;
		slot = pat % 4;
		L = vec2((a1 - a0) * R, 2.0 * PI * r);
		float rr = R + r * cos(b);
		return vec3(rr * sin(a), r * sin(b), rr * cos(a));
	}
	if (shape == 6)
	{
		float a0 = 2.0 * PI * float(pat) / float(nS), a1 = 2.0 * PI * float(pat + 1) / float(nS);
		float a = mix(a0, a1, u);
		float b = PI * (v - 0.5);
		slot = pat % 4;
		L = vec2((a1 - a0) * R, PI * R);
		return R * vec3(cos(b) * sin(a), sin(b), cos(b) * cos(a));
	}
	// prism / cylinder / cone / tube
	int nIn = inner ? nS : 0;
	int nWall = nS + nIn;
	float rIn = max(R - uDim2.y, 0.001);
	float rTop = (shape == 3) ? uDim2.x : R;
	if (pat < nWall)
	{
		bool ins = pat >= nS;
		int k = ins ? pat - nS : pat;
		float a0 = 2.0 * PI * float(k) / float(nS), a1 = 2.0 * PI * float(k + 1) / float(nS);
		float rb = ins ? rIn : R;
		float rt = ins ? rIn : rTop;
		float r = mix(rb, rt, v);
		float uu = ins ? 1.0 - u : u;
		slot = ins ? 6 : k % 4;
		vec3 p;
		if (shape == 1)
		{
			vec3 c0 = vec3(sin(a0), 0.0, cos(a0)), c1 = vec3(sin(a1), 0.0, cos(a1));
			vec3 c = mix(c0, c1, uu) * r;
			p = vec3(c.x, H * (v - 0.5), c.z);
			L = vec2(2.0 * r * sin(PI / float(nS)), H);
		}
		else
		{
			float a = mix(a0, a1, uu);
			p = vec3(sin(a) * r, H * (v - 0.5), cos(a) * r);
			L = vec2((a1 - a0) * 0.5 * (rb + rt), sqrt(H * H + (rb - rt) * (rb - rt)));
		}
		return p;
	}
	int c = pat - nWall;                         // 0 = tapa superior, 1 = tapa inferior
	if (shape == 4)
	{
		float rr = mix(rIn, R, v);
		L = vec2(PI * (R + rIn), R - rIn);
		if (c == 0) { float a = 2.0 * PI * (1.0 - u); slot = 4; return vec3(sin(a) * rr, 0.5 * H, cos(a) * rr); }
		float a = 2.0 * PI * u; slot = 5; return vec3(sin(a) * rr, -0.5 * H, cos(a) * rr);
	}
	float rc = (c == 0) ? rTop : R;
	float sx = 2.0 * u - 1.0, sy = 2.0 * v - 1.0;
	vec2 d = vec2(sx * sqrt(max(1.0 - 0.5 * sy * sy, 0.0)), sy * sqrt(max(1.0 - 0.5 * sx * sx, 0.0)));
	L = vec2(2.0 * rc);
	if (c == 0)
	{
		if (shape == 1)
		{
			float ang = atan(d.x, -d.y);
			float w = 2.0 * PI / float(nS);
			d *= cos(PI / float(nS)) / cos(mod(ang + 2.0 * PI, w) - PI / float(nS));
		}
		slot = 4;
		return vec3(d.x * rc, 0.5 * H, -d.y * rc);
	}
	if (shape == 1)
	{
		float ang = atan(d.x, d.y);
		float w = 2.0 * PI / float(nS);
		d *= cos(PI / float(nS)) / cos(mod(ang + 2.0 * PI, w) - PI / float(nS));
	}
	slot = 5;
	return vec3(d.x * rc, -0.5 * H, d.y * rc);
}

mat3 Rot(vec3 a)
{
	float cx = cos(a.x), sx = sin(a.x), cy = cos(a.y), sy = sin(a.y), cz = cos(a.z), sz = sin(a.z);
	mat3 mx = mat3(1.0, 0.0, 0.0, 0.0, cx, sx, 0.0, -sx, cx);
	mat3 my = mat3(cy, 0.0, -sy, 0.0, 1.0, 0.0, sy, 0.0, cy);
	mat3 mz = mat3(cz, sz, 0.0, -sz, cz, 0.0, 0.0, 0.0, 1.0);
	return mz * my * mx;
}

void main()
{
	int pat = TDInstanceID();
	vec2 uv = TDPos().xy + 0.5;
	vec2 L; int slot;
	vec3 p0 = Surf(pat, uv, L, slot);
	vec2 L2; int s2;
	float e = 0.002;
	vec3 pu = Surf(pat, uv + vec2(e, 0.0), L2, s2);
	vec3 pv = Surf(pat, uv + vec2(0.0, e), L2, s2);
	vec3 n = cross(pu - p0, pv - p0);
	n = length(n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
	mat3 M = Rot(uXf.xyz);
	vec3 w = M * (p0 * uXf.w);
	vUV = uv;
	vLen = L * uXf.w;
	vSlot = slot;
	vN = M * n;
	vec4 view = uTDMats[TDCameraIndex()].cam * vec4(w, 1.0);
	gl_Position = uTDMats[TDCameraIndex()].proj * view;
}
'''

SURF_P = r'''// surf_mat (pixel): el texto repetido sobre la superficie en unidades de mundo; color de texto y de fondo por cara.
uniform sampler2D sTx1;
uniform sampler2D sTx2;
uniform sampler2D sTx3;
uniform sampler2D sTx4;
uniform sampler2D sTx5;
uniform sampler2D sTx6;
uniform sampler2D sTx7;
uniform sampler2D sMeta;
uniform vec4 uText;     // x = Row Height, y = Text Scale, z = Fill (0 repeat, 1 fit, 2 stretch), w = Angle (rad)
uniform vec4 uText2;    // x = Stagger, y = rotar 90°, z = Link, w = Shade
uniform vec4 uLight;
uniform vec4 uTc1; uniform vec4 uTc2; uniform vec4 uTc3; uniform vec4 uTc4; uniform vec4 uTc5; uniform vec4 uTc6; uniform vec4 uTc7;
uniform vec4 uBg1; uniform vec4 uBg2; uniform vec4 uBg3; uniform vec4 uBg4; uniform vec4 uBg5; uniform vec4 uBg6; uniform vec4 uBg7;
in vec2 vUV;
in vec2 vLen;
flat in int vSlot;
in vec3 vN;
layout(location = 0) out vec4 oFragColor;

vec4 PickTc(int s)
{
	if (s == 0) return uTc1; if (s == 1) return uTc2; if (s == 2) return uTc3; if (s == 3) return uTc4;
	if (s == 4) return uTc5; if (s == 5) return uTc6; return uTc7;
}
vec4 PickBg(int s)
{
	if (s == 0) return uBg1; if (s == 1) return uBg2; if (s == 2) return uBg3; if (s == 3) return uBg4;
	if (s == 4) return uBg5; if (s == 5) return uBg6; return uBg7;
}
float Mask(int s, vec2 t, vec2 gx, vec2 gy)
{
	if (s == 0) return textureGrad(sTx1, t, gx, gy).a;
	if (s == 1) return textureGrad(sTx2, t, gx, gy).a;
	if (s == 2) return textureGrad(sTx3, t, gx, gy).a;
	if (s == 3) return textureGrad(sTx4, t, gx, gy).a;
	if (s == 4) return textureGrad(sTx5, t, gx, gy).a;
	if (s == 5) return textureGrad(sTx6, t, gx, gy).a;
	return textureGrad(sTx7, t, gx, gy).a;
}

void main()
{
	TDCheckDiscard();
	int slot = uText2.z > 0.5 ? 0 : vSlot;
	vec2 uv = vUV;
	vec2 L = vLen;
	if (uText2.y > 0.5) { uv = vec2(uv.y, 1.0 - uv.x); L = L.yx; }       // girar el texto 90°
	float pitch = max(uText.x, 1e-3);
	float gs = max(uText.y, 0.05);
	int fillm = int(uText.z + 0.5);
	float ang = uText.w;
	bool rot = abs(ang) > 0.0087;
	float nrows = max(1.0, floor(L.y / pitch + 0.5));
	float pe = rot ? pitch : L.y / nrows;                                // alto de fila efectivo (filas enteras)
	vec2 p = uv * L - 0.5 * L;
	float ca = cos(ang), sa = sin(ang);
	vec2 q = rot ? vec2(ca * p.x + sa * p.y, -sa * p.x + ca * p.y) : p;
	float r = (q.y + 0.5 * L.y) / pe;
	float row = floor(r);
	float fv = r - row;
	vec4 m0 = texelFetch(sMeta, ivec2(slot * 3, 0), 0);
	int nseg = int(m0.a + 0.5);
	float fn = float(max(nseg, 1));
	int k = int(row - fn * floor(row / fn));
	vec4 m = texelFetch(sMeta, ivec2(slot * 3 + k, 0), 0);
	float band = pe / gs;                                                // alto en el mundo de la banda de una fila de la textura
	float Pw = max(m.x * band, 1e-4);                                    // periodo del texto en el mundo
	float x = q.x + 0.5 * L.x;
	float xp;
	if (rot || fillm == 0) xp = x / Pw;
	else if (fillm == 1) { float nf = floor(L.x / Pw + 0.5); xp = nf >= 1.0 ? x / L.x * nf : x / Pw; }   // si no cabe ni una copia, se repite sin comprimir
	else xp = x / L.x;
	float tv = (fv - 0.5) / gs + 0.5;
	float tx = fract(xp + row * uText2.x) * m.y;
	float ty = (fn - 1.0 - float(k) + clamp(tv, 0.0, 1.0)) / fn;
	vec2 gx = vec2(dFdx(xp) * m.y, dFdx(r) / (gs * fn));
	vec2 gy = vec2(dFdy(xp) * m.y, dFdy(r) / (gs * fn));
	float mask = Mask(slot, vec2(tx, ty), gx, gy);
	if (nseg == 0 || tv < 0.0 || tv > 1.0 || m.y <= 0.0) mask = 0.0;
	vec4 tc = PickTc(slot);
	vec4 bg = PickBg(slot);
	vec4 c = vec4(mix(bg.rgb * bg.a, tc.rgb * tc.a, mask), mix(bg.a, tc.a, mask));
	vec3 n = normalize(vN);
	if (!gl_FrontFacing) n = -n;
	float sh = mix(1.0, 0.4 + 0.6 * max(dot(n, normalize(uLight.xyz)), 0.0), uText2.w);
	c.rgb *= sh;
	oFragColor = TDOutputSwizzle(c);
}
'''

def shader(name, txt, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = txt
	return d

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)
		setpar(m, 'sampler%dfilter' % i, 'mipmaplinear' if sname.startswith('sTx') else 'nearest')
		setpar(m, 'sampler%danisotropy' % i, '8x' if sname.startswith('sTx') else 'off')
		for ax in 'uvw':
			setpar(m, 'sampler%dextend%s' % (i, ax), 'hold')

v = shader('surf_mat_vertex', SURF_V, 0, 300)
pdat = shader('surf_mat_pixel', SURF_P, 175, 300)
sm = make(glslMAT, 'surf_mat', 0, 150)
setpar(sm, 'vdat', v.name)
setpar(sm, 'pdat', pdat.name)
setpar(sm, 'blending', True)
setpar(sm, 'srcblend', 'one')
setpar(sm, 'destblend', 'omsa')
setpar(sm, 'cullface', 'backfaces')
for d in list(sm.docked):
	if d not in (v, pdat):
		d.destroy()
samplers(sm, [('sTx%d' % (i + 1), 'text_s%d' % (i + 1)) for i in range(7)] + [('sMeta', 'atlas_meta')])
FILLS = ['repeat', 'fit', 'stretch']
items = [
	('uShape', tuple(U + 'su(parent(), %d)' % i for i in range(4))),
	('uDim', (P + 'Width', P + 'Height', P + 'Depth', P + 'Radius')),
	('uDim2', (P + 'Radiustop', P + 'Thickness', P + 'Tuberadius', None)),
	('uXf', ('math.radians(%sRotx.eval())' % P, 'math.radians(%sRoty.eval())' % P, 'math.radians(%sRotz.eval())' % P, P + 'Size')),
	('uLight', tuple(U + 'light(parent(), %d)' % i for i in range(3)) + (None,)),
	('uText', (P + 'Rowheight', P + 'Textscale', "%r.index(%sFill.eval())" % (FILLS, P), 'math.radians(%sAngle.eval())' % P)),
	('uText2', (P + 'Stagger', 'float(%sSwapuv)' % P, 'float(%sLinkfaces)' % P, P + 'Shade')),
]
for i in range(7):
	items.append(('uTc%d' % (i + 1), tuple('%sColor%d%s' % (P, i + 1, c) for c in 'rgba')))
for i in range(7):
	items.append(('uBg%d' % (i + 1), tuple('%sBack%d%s' % (P, i + 1, c) for c in 'rgba')))
uniforms(sm, items)

# ---------------------------------------------------------------------------
# 6. Cámara, render y salida
# ---------------------------------------------------------------------------
tg = make(nullCOMP, 'cam_target', 800, 150)
cam = make(cameraCOMP, 'cam1', 800, 0)
for i, a in enumerate('xyz'):
	setexpr(cam, 't' + a, U + 'cam(parent(), %d)' % i)
setpar(cam, 'lookat', 'cam_target')
setexpr(cam, 'projection', P + 'Projection')
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', P + 'Orthosize')
setexpr(cam, 'near', 'max(0.05, %sCamdist.eval() - 6 * %sSize.eval())' % (P, P))
setexpr(cam, 'far', '%sCamdist.eval() + 6 * %sSize.eval()' % (P, P))
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')
rd = make(renderTOP, 'render1', 975, 0)
setpar(rd, 'geometry', 'surf_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', P + 'Antialias')
no = make(nullTOP, 'null_out', 1150, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 1325, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'type'
comp.par.opviewer = './null_out'

mod('util').rebuild(comp)
print('build1: hecho')

# fillGEN — build2: motor completo (fases 1 y 2). Sustituye a build1: es el único que hay que ejecutar.
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script). Idempotente; conserva los valores del panel.
#
#   text_src / in1 → shape_mask (cobertura de la forma) → field (distancia al borde, jump flooding) → fill (4 capas y trazo)
#     → out1 · mask_out → out2. depth_max = profundidad máxima. in2 / in3 = símbolos o imagen.
#   Rejilla y azar de símbolos, celdas e imagen: enteros en el shader. Pack, filas que siguen el contorno y longitud del borde:
#   util.tick lee field_small y los calcula en CPU solo si cambia la forma o un ajuste suyo → layer_map (qué pieza o fila toca a
#   cada píxel, un canal por capa), edge_map (borde), poly (contornos remuestreados), pack_data (círculos).
#   Medidas en px de un lienzo de 1080 de lado corto.

comp = me.parent()
VERSION = '0.2.1'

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
	if not new:
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def reorder(pg, names_, after):
	# coloca pars ya creados detrás de otro (en una instancia anterior se añaden al final de la página)
	try:
		o = []
		for q in pg.pars:
			if q.tupletName not in o:
				o.append(q.tupletName)
		o = [n for n in o if n not in names_]
		i = o.index(after) + 1
		pg.sort(*(o[:i] + names_ + o[i:]))
	except Exception as e:
		print('build2: AVISO, no pude ordenar la página {}: {}'.format(pg.name, e))

FIGS = ['circle', 'square', 'triangle', 'polygon', 'star', 'heart', 'cross', 'ring']
SRC = ['text', 'figure', 'input']
pg = page('Shape')
menu(pg, 'Source', 'Shape From', SRC, ['Text', 'Figure', 'Input (in1)'], 'text')
text(pg, 'Text', 'Text', 'A')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Typeface', 'Bold')
num(pg, 'f', 'Tracking', 'Tracking', 0.0, -0.2, 0.5)
menu(pg, 'Figure', 'Figure', FIGS, ['Circle', 'Square', 'Triangle', 'Polygon', 'Star', 'Heart', 'Cross', 'Ring'], 'star')
num(pg, 'i', 'Sides', 'Sides / Points', 5, 3, 24, (True, True))
num(pg, 'f', 'Inner', 'Inner', 0.45, 0.05, 0.95, (True, True))
num(pg, 'f', 'Round', 'Round Corners', 0.0, 0.0, 1.0, (True, True))
menu(pg, 'Maskfrom', 'Input Mask', ['alpha', 'luma', 'dark'], ['Alpha', 'Bright Areas', 'Dark Areas'], 'alpha')
num(pg, 'f', 'Threshold', 'Input Threshold', 0.5, 0.01, 0.99, (True, True))
num(pg, 'f', 'Size', 'Size', 0.8, 0.05, 2.0, (True, False))
num(pg, 'f', 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Posx', 'Position X', 0.0, -1.0, 1.0)
num(pg, 'f', 'Posy', 'Position Y', 0.0, -1.0, 1.0)
for n_ in ('Text', 'Font', 'Typeface', 'Tracking'):
	enable(getattr(comp.par, n_), "me.par.Source == 'text'")
enable(comp.par.Figure, "me.par.Source == 'figure'")
enable(comp.par.Sides, "me.par.Source == 'figure' and me.par.Figure.eval() in ('polygon', 'star')")
enable(comp.par.Inner, "me.par.Source == 'figure' and me.par.Figure.eval() in ('star', 'cross', 'ring')")
enable(comp.par.Round, "me.par.Source == 'figure' and me.par.Figure.eval() not in ('circle', 'ring')")
for n_ in ('Maskfrom', 'Threshold'):
	enable(getattr(comp.par, n_), "me.par.Source == 'input'")

TYPES = ['color', 'contour', 'lines', 'symbols', 'pack', 'cells', 'image']
GRADS = ['flat', 'linear', 'radial', 'edge', 'random']
SYMS = ['dot', 'square', 'triangle', 'star', 'heart', 'cross', 'ring', 'in2', 'in3', 'mix']
SYML = ['Dot', 'Square', 'Triangle', 'Star', 'Heart', 'Cross', 'Ring', 'Input 2', 'Input 3', 'Mix 2 + 3']
LAYS = ['grid', 'random', 'contour']
FITS = ['cover', 'contain', 'stretch', 'tile']
PATS = ['stripes', 'grid', 'waves']
DEF = [   # On, tipo, color A, color B, degradado, espaciado, grosor
	(True, 'color', (0.10, 0.08, 0.16, 1.0), (0.45, 0.10, 0.60, 1.0), 'edge', 40.0, 0.5),
	(True, 'contour', (0.83, 1.0, 0.18, 1.0), (1.0, 0.36, 0.96, 1.0), 'edge', 26.0, 0.4),
	(False, 'lines', (1.0, 0.36, 0.96, 1.0), (0.83, 1.0, 0.18, 1.0), 'flat', 30.0, 0.4),
	(False, 'lines', (0.96, 0.96, 0.94, 1.0), (0.2, 0.7, 1.0, 1.0), 'flat', 60.0, 0.15),
]
for i, (on, typ, ca, cb, grad, spc, wid) in enumerate(DEF, 1):
	pg = page('Fill %d' % i)
	F = 'F%d' % i
	toggle(pg, F + 'on', 'On', on)
	menu(pg, F + 'type', 'Fill', TYPES, ['Color', 'Contour', 'Lines', 'Symbols', 'Pack', 'Cells', 'Image'], typ)
	num(pg, 'f', F + 'opacity', 'Opacity', 1.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'margin', 'Margin', 0.0, 0.0, 100.0, (True, False))
	menu(pg, F + 'colormode', 'Color Mode', GRADS, ['Flat', 'Linear', 'Radial', 'Edge to Center', 'Random per Piece'], grad)
	rgba(pg, F + 'colora', 'Color A', ca)
	rgba(pg, F + 'colorb', 'Color B', cb)
	num(pg, 'f', F + 'gradangle', 'Gradient Angle (deg)', 90.0, -180.0, 180.0)
	num(pg, 'f', F + 'gradrepeat', 'Gradient Repeat', 1.0, 0.1, 8.0, (True, False))
	num(pg, 'f', F + 'gradoffset', 'Gradient Offset', 0.0, -1.0, 1.0)
	toggle(pg, F + 'alternate', 'Alternate A / B', False)
	num(pg, 'f', F + 'spacing', 'Spacing', spc, 4.0, 200.0, (True, False))
	num(pg, 'f', F + 'width', 'Line Width', wid, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'offset', 'Offset', 0.0, -1.0, 1.0)
	menu(pg, F + 'pattern', 'Pattern', PATS, ['Stripes', 'Grid', 'Waves'], 'stripes')
	num(pg, 'f', F + 'angle', 'Angle (deg)', 45.0, -180.0, 180.0)
	num(pg, 'f', F + 'waveamount', 'Wave Amount', 12.0, 0.0, 100.0, (True, False))
	num(pg, 'f', F + 'wavelength', 'Wave Length', 120.0, 10.0, 600.0, (True, False))
	num(pg, 'f', F + 'bend', 'Bend at Edge', 0.0, -2.0, 2.0)
	num(pg, 'f', F + 'bendsize', 'Bend Size', 60.0, 5.0, 300.0, (True, False))
	menu(pg, F + 'symbol', 'Symbol', SYMS, SYML, 'dot')
	menu(pg, F + 'layout', 'Layout', LAYS, ['Grid', 'Random', 'Follow Contour'], 'grid')
	num(pg, 'f', F + 'size', 'Symbol Size', 0.7, 0.0, 1.3, (True, True))
	num(pg, 'f', F + 'sizerandom', 'Size Random', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'rotate', 'Symbol Rotate (deg)', 0.0, -180.0, 180.0)
	num(pg, 'f', F + 'rotaterandom', 'Rotate Random', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'border', 'Border Width', 0.0, 0.0, 30.0, (True, False))
	rgba(pg, F + 'bordercolor', 'Border Color', (0.96, 0.96, 0.94, 1.0))
	menu(pg, F + 'edge', 'At the Edge', ['cut', 'fit'], ['Cut', 'Shrink to Fit'], 'cut')
	toggle(pg, F + 'tint', 'Tint Input Symbols', False)
	num(pg, 'f', F + 'maxsize', 'Pack Max Size', 160.0, 8.0, 800.0, (True, False))
	num(pg, 'f', F + 'minsize', 'Pack Min Size', 14.0, 6.0, 200.0, (True, False))
	num(pg, 'f', F + 'gap', 'Gap', 5.0, 0.0, 60.0, (True, False))
	num(pg, 'f', F + 'irregular', 'Irregularity', 0.8, 0.0, 1.0, (True, True))
	num(pg, 'i', F + 'seed', 'Seed', 1, 0, 100, (True, False))
	menu(pg, F + 'imagefrom', 'Image', ['in2', 'in3'], ['Input 2', 'Input 3'], 'in2')
	menu(pg, F + 'fit', 'Image Fit', FITS, ['Cover', 'Contain', 'Stretch', 'Tile'], 'cover')
	num(pg, 'f', F + 'imagescale', 'Image Scale', 1.0, 0.05, 4.0, (True, False))
	t_ = "me.par.%stype.eval()" % F
	alt = "(%s in ('contour', 'lines') and me.par.%salternate)" % (t_, F)
	img = "%s == 'image'" % t_
	sym = "(%s in ('symbols', 'pack'))" % t_
	def on(names_, cond):
		for n_ in names_:
			enable(getattr(comp.par, F + n_), cond)
	on(['colormode'], 'not %s and not %s' % (alt, img))
	on(['colorar'], 'not ' + img)
	on(['colorbr'], "not %s and (%s or me.par.%scolormode != 'flat')" % (img, alt, F))
	on(['gradangle'], "me.par.%scolormode == 'linear' and not %s and not %s" % (F, alt, img))
	on(['gradrepeat', 'gradoffset'], "me.par.%scolormode.eval() in ('linear', 'radial', 'edge') and not %s and not %s" % (F, alt, img))
	on(['alternate', 'width'], t_ + " in ('contour', 'lines')")
	on(['spacing'], t_ + " in ('contour', 'lines', 'symbols', 'cells')")
	on(['offset'], t_ + " in ('contour', 'lines', 'symbols', 'cells')")
	on(['pattern', 'bend'], t_ + " == 'lines'")
	on(['angle'], "%s in ('lines', 'cells', 'image') or (%s == 'symbols' and me.par.%slayout != 'contour')" % (t_, t_, F))
	on(['bendsize'], "%s == 'lines' and me.par.%sbend != 0" % (t_, F))
	on(['waveamount', 'wavelength'], "%s == 'lines' and me.par.%spattern == 'waves'" % (t_, F))
	on(['symbol', 'size', 'rotate', 'rotaterandom'], sym)
	on(['layout', 'sizerandom'], t_ + " == 'symbols'")
	on(['edge'], "%s == 'symbols' and me.par.%slayout != 'contour'" % (t_, F))
	on(['tint'], "%s and me.par.%ssymbol.eval() in ('in2', 'in3', 'mix')" % (sym, F))
	on(['maxsize', 'minsize'], t_ + " == 'pack'")
	on(['gap'], t_ + " in ('pack', 'cells')")
	on(['irregular'], "%s == 'cells' or (%s == 'symbols' and me.par.%slayout == 'random')" % (t_, t_, F))
	on(['seed'], t_ + " in ('symbols', 'pack', 'cells')")
	on(['imagefrom', 'fit', 'imagescale'], img)
	bd = "(%s == 'cells' or (%s and me.par.%ssymbol.eval() not in ('in2', 'in3', 'mix')))" % (t_, sym, F)
	on(['border'], bd)
	on(['bordercolorr'], "%s and me.par.%sborder > 0" % (bd, F))
	reorder(pg, [F + 'border', F + 'bordercolor'], F + 'rotaterandom')

STYLES = ['line', 'double', 'dashed', 'symbols']
pg = page('Stroke')
toggle(pg, 'Stroke', 'Stroke', True)
menu(pg, 'Strokestyle', 'Style', STYLES, ['Line', 'Double', 'Dashed', 'Symbols'], 'line')
num(pg, 'f', 'Strokewidth', 'Width', 8.0, 0.0, 80.0, (True, False))
num(pg, 'f', 'Strokegap', 'Double Gap', 12.0, 0.0, 80.0, (True, False))
menu(pg, 'Strokealign', 'Align', ['center', 'inside', 'outside'], ['Center', 'Inside', 'Outside'], 'center')
rgba(pg, 'Strokecolor', 'Color', (0.96, 0.96, 0.94, 1.0))
num(pg, 'f', 'Wobble', 'Wobble', 0.0, 0.0, 40.0, (True, False))
num(pg, 'f', 'Wobblesize', 'Wobble Size', 60.0, 5.0, 300.0, (True, False))
num(pg, 'i', 'Wobbleseed', 'Wobble Seed', 1, 0, 100, (True, False))
num(pg, 'f', 'Strokespacing', 'Spacing', 50.0, 4.0, 300.0, (True, False))
num(pg, 'f', 'Dashlength', 'Dash Length', 0.55, 0.0, 1.0, (True, True))
num(pg, 'f', 'Strokeoffset', 'Travel', 0.0, -1.0, 1.0)
menu(pg, 'Strokesymbol', 'Symbol', SYMS, SYML, 'dot')
num(pg, 'f', 'Strokesize', 'Symbol Size', 30.0, 1.0, 200.0, (True, False))
num(pg, 'f', 'Strokerotate', 'Symbol Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Symborder', 'Symbol Border Width', 0.0, 0.0, 30.0, (True, False))
rgba(pg, 'Symbordercolor', 'Symbol Border Color', (1.0, 0.36, 0.96, 1.0))
toggle(pg, 'Strokefollow', 'Symbols Follow Edge', True)
toggle(pg, 'Stroketint', 'Tint Input Symbols', False)
num(pg, 'f', 'Drawstart', 'Draw Start', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Drawend', 'Draw End', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Drawoffset', 'Draw Offset', 0.0, -1.0, 1.0)
ss_ = "me.par.Strokestyle == 'symbols'"
enable(comp.par.Strokewidth, "me.par.Strokestyle != 'symbols'")
for n_ in ('Strokespacing', 'Strokeoffset'):
	enable(getattr(comp.par, n_), "me.par.Strokestyle.eval() in ('dashed', 'symbols')")
enable(comp.par.Dashlength, "me.par.Strokestyle == 'dashed'")
for n_ in ('Strokesymbol', 'Strokesize', 'Strokerotate', 'Strokefollow'):
	enable(getattr(comp.par, n_), ss_)
bd = ss_ + " and me.par.Strokesymbol.eval() not in ('in2', 'in3', 'mix')"
enable(comp.par.Symborder, bd)
enable(comp.par.Symbordercolorr, bd + ' and me.par.Symborder > 0')
reorder(pg, ['Symborder', 'Symbordercolor'], 'Strokerotate')
enable(comp.par.Stroketint, ss_ + " and me.par.Strokesymbol.eval() in ('in2', 'in3', 'mix')")
enable(comp.par.Strokegap, "me.par.Strokestyle == 'double'")
for n_ in ('Wobblesize', 'Wobbleseed'):
	enable(getattr(comp.par, n_), 'me.par.Wobble > 0')

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1920, 1080))
enable(p, "me.par.Outres == 'custom'")
rgba(pg, 'Bgcolor', 'Background', (0.0, 0.0, 0.0, 0.0))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'fillGEN · Módulo 78 · GEN')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Código
# ---------------------------------------------------------------------------
UTIL = '''# util de fillGEN: lienzo, texto encajado en el lienzo y medidas de la forma.
import numpy as np

def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def _font(t, comp):
	f = str(comp.par.Font.eval()).strip() or 'Arial'
	if t.par.font.eval() != f:
		t.par.font = f
	names = list(t.par.typeface.menuNames)
	want = str(comp.par.Typeface.eval()).strip()
	if names and want not in names:
		want = next((n for n in ('Bold', 'Regular') if n in names), names[0])
	if want and t.par.typeface.eval() != want:
		t.par.typeface = want

def fit_text(comp):
	"""Mide la tinta en text_measure y deja text_src con el texto lo más grande que cabe a Size (como mucho 1)."""
	m, t, meta = comp.op('text_measure'), comp.op('text_src'), comp.op('shape_meta')
	txt = str(comp.par.Text.eval())
	W, H = canvas(comp)
	for o in (m, t):
		_font(o, comp)
		o.par.text = txt
	tr = float(comp.par.Tracking.eval())
	fs, ink = 200.0, None
	for _ in range(5):
		m.par.fontsizex = fs
		m.par.trackingx = tr * fs
		m.cook(force=True)
		a = m.numpyArray(delayed=False)
		on = a[..., -1] > (0.5 if a.dtype != np.uint8 else 127)
		ys, xs = np.nonzero(on.any(axis=1))[0], np.nonzero(on.any(axis=0))[0]
		if not len(ys):
			break
		if xs[0] < 2 or xs[-1] > a.shape[1] - 3 or ys[0] < 2 or ys[-1] > a.shape[0] - 3:
			fs *= 0.5          # se sale: más pequeño
			continue
		ink = ((xs[-1] - xs[0] + 1) / fs, (ys[-1] - ys[0] + 1) / fs)
		break
	if ink is None:
		t.par.text = ''
		vals = (0.5, 0.5)
	else:
		t.cook(force=True)
		w, h = t.width, t.height       # la licencia puede dejarlo por debajo del lienzo pedido
		s = min(float(comp.par.Size.eval()), 1.0)
		f = min(s * (w - 4) / ink[0], s * (h - 4) / ink[1])
		t.par.fontsizex = f
		t.par.trackingx = tr * f
		vals = (0.5 * ink[0] * f / h / s, 0.5 * ink[1] * f / h / s)
	for i, v in enumerate(vals):
		if str(meta[i, 1]) != '%.5f' % v:
			meta[i, 1] = '%.5f' % v

def extent(comp):
	"""medio ancho y medio alto de la forma, en altos de lienzo"""
	W, H = canvas(comp)
	s = float(comp.par.Size.eval())
	src = comp.par.Source.eval()
	meta = comp.op('shape_meta')
	if src == 'text':
		return s * float(meta[0, 1]), s * float(meta[1, 1])
	if src == 'input':
		i = comp.op('shape_src')
		k = min(W / max(i.width, 1), H / max(i.height, 1))
		return s * 0.5 * i.width * k / H, s * 0.5 * i.height * k / H
	return s * 0.5 * min(W, H) / H, s * 0.5 * min(W, H) / H

def passes(comp):
	"""siembra + saltos de N/2 a 1 + uno más de 1 + distancia"""
	return int(max(canvas(comp)) - 1).bit_length() + 3

# --- piezas y contornos (CPU) -------------------------------------------------------------------------------------------
import time
import cv2
SMALL = 540          # lado corto máximo de la lectura
PN = 512             # puntos por contorno en poly
ROWS_EDGE, ROWS = 64, 128
PACK_N = 2048
ST = {}              # resultados; se rehacen solos al abrir el proyecto

def small(comp):
	W, H = canvas(comp)
	k = min(1.0, SMALL / max(min(W, H), 1))
	return max(int(round(W * k)), 2), max(int(round(H * k)), 2)

def layer_mode(comp, i):
	F = 'F%d' % i
	if not comp.par[F + 'on'].eval():
		return ''
	t = comp.par[F + 'type'].eval()
	return 'pack' if t == 'pack' else ('rows' if t == 'symbols' and comp.par[F + 'layout'].eval() == 'contour' else '')

def edge_needed(comp):
	p = comp.par
	return bool(p.Stroke.eval()) and (p.Strokestyle.eval() in ('dashed', 'symbols') or p.Drawend.eval() - p.Drawstart.eval() < 1.0)

def needed(comp):
	return edge_needed(comp) or any(layer_mode(comp, i) for i in range(1, 5))

def uses(comp, name):
	"""¿alguna capa o el trazo leen esa entrada? Si no, no se cocina"""
	for i in range(1, 5):
		F = 'F%d' % i
		if comp.par[F + 'on'].eval():
			t = comp.par[F + 'type'].eval()
			if t == 'image' and comp.par[F + 'imagefrom'].eval() == name:
				return 1
			if t in ('symbols', 'pack') and comp.par[F + 'symbol'].eval() in (name, 'mix'):
				return 1
	p = comp.par
	return int(bool(p.Stroke.eval()) and p.Strokestyle.eval() == 'symbols' and p.Strokesymbol.eval() in (name, 'mix'))

def level_loops(a, k, L, room=0.0):
	"""contornos de la distancia L (px de salida), ajustados a subpíxel; de mayor a menor"""
	m = (a[..., 0] > L).astype(np.uint8)
	loops, _ = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
	out = []
	for c in loops:
		if len(c) < 6:
			continue
		c = c[:, 0]
		if room > 0.0:                             # sin sitio para otra fila sin pisarse
			x, y, w, h = cv2.boundingRect(c)
			if float(a[y:y + h, x:x + w, 0].max()) - L < room:
				continue
		f = a[c[:, 1], c[:, 0]]
		p = (c + 0.5) / k
		v = p - f[:, 1:3]
		n = v / np.maximum(np.hypot(v[:, 0], v[:, 1]), 1e-4)[:, None]
		q = p + n * np.clip(L - f[:, 0], -2.0 / k, 2.0 / k)[:, None]
		# suavizado corto: quita la escalera de la rejilla
		q = (np.roll(q, 2, 0) + 2 * np.roll(q, 1, 0) + 3 * q + 2 * np.roll(q, -1, 0) + np.roll(q, -2, 0)) / 9.0
		area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])
		if area > 0:
			q, c = q[::-1], c[::-1]                # sentido horario
		cx = (q[:, 0].min() + q[:, 0].max()) / 2.0
		j = int(np.argmax(q[:, 1] - 0.02 * np.abs(q[:, 0] - cx)))      # empieza arriba, cerca del centro
		q, c = np.roll(q, -j, 0), np.roll(c, -j, 0)
		z = np.concatenate([q, q[:1]])
		s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(z, axis=0).T))])
		if s[-1] > 4.0:
			out.append((z, s, c))
	out.sort(key=lambda o: -o[1][-1])
	return out

def write_loops(loops, poly, row0, nmax, shape):
	"""contornos a poly y, para cada píxel, el punto de contorno más cercano: fila · 65536 + posición (0-65535)"""
	mp = np.full(shape, -1.0, np.float32)
	loops = loops[:nmax]
	if not loops:
		return mp
	img = np.ones(shape, np.uint8)
	val = np.zeros(shape, np.float32)
	for r, (z, s, c) in enumerate(loops):
		t = np.linspace(0.0, s[-1], PN)
		poly[row0 + r, :, 0] = np.interp(t, s, z[:, 0])
		poly[row0 + r, :, 1] = np.interp(t, s, z[:, 1])
		poly[row0 + r, :, 2] = s[-1]
		img[c[:, 1], c[:, 0]] = 0
		val[c[:, 1], c[:, 0]] = r * 65536.0 + np.round(s[:-1] / s[-1] * 65535.0)
	_, lab = cv2.distanceTransformWithLabels(img, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
	ys, xs = np.nonzero(img == 0)
	table = np.zeros(int(lab.max()) + 1, np.float32)
	table[lab[ys, xs]] = val[ys, xs]
	return table[lab]

def pack(d, k, rmax, rmin, seed):
	"""círculos sin solape, de grandes a pequeños. d = hueco libre (px de salida) en la rejilla pequeña"""
	rng = np.random.RandomState(seed)
	d = d.copy()
	H, W = d.shape
	out = []
	xg, yg = ((np.arange(n, dtype=np.float32) + 0.5) / k for n in (W, H))
	st = 2 if min(H, W) > 300 else 1          # los centros se buscan en uno de cada dos puntos; el hueco se lee exacto
	g = d[::st, ::st]                          # vista: se actualiza con d
	level = min(rmax, float(g.max()))
	while level >= rmin and len(out) < PACK_N:
		f = np.flatnonzero(g >= level)
		if not len(f):
			level = min(level * 0.9, float(g.max()))
			continue
		f = f[rng.randint(0, len(f), 96)]
		ys, xs = f // g.shape[1] * st, f % g.shape[1] * st
		for y, x in zip(ys.tolist(), xs.tolist()):
			r = min(float(d[y, x]), rmax)              # d ya descuenta los círculos puestos
			if r < level:
				continue
			px, py = (x + 0.5) / k, (y + 0.5) / k
			out.append((px, py, r))
			if len(out) >= PACK_N:
				break
			R = (r + level * 1.12 + 1.0) * k + 2       # más lejos no queda ningún hueco que esto reduzca
			x0, x1 = max(int(px * k - R), 0), min(int(px * k + R) + 2, W)
			y0, y1 = max(int(py * k - R), 0), min(int(py * k + R) + 2, H)
			dx = xg[x0:x1] - px
			dy = yg[y0:y1] - py
			e = np.sqrt(dx * dx + (dy * dy)[:, None]) - r
			v = d[y0:y1, x0:x1]
			np.minimum(v, e, out=v)
	return out

def pack_map(cs, k, shape):
	mp = np.full(shape, -1.0, np.float32)
	for grow in (1.5, 1.0):
		for j, (x, y, r) in enumerate(cs):
			c = (int(round(x * k * 16 - 8)), int(round(y * k * 16 - 8)))
			cv2.circle(mp, c, int(round((r * grow * k + 1.0) * 16)), float(j), -1, cv2.LINE_8, 4)
	return mp

def tick(comp):
	"""una vez por frame, solo si algo lo necesita (needed)"""
	f = comp.op('field')
	U = min(f.width, f.height) / 1080.0
	key, S = [], ST
	if edge_needed(comp):
		key.append(('edge',))
	for i in range(1, 5):
		m = layer_mode(comp, i)
		q = lambda n: comp.par['F%d%s' % (i, n)].eval()
		if m == 'pack':
			key.append((i, m, round(q('margin') * U, 3), round(q('maxsize') * U, 3), round(q('minsize') * U, 3), int(q('seed'))))
		elif m:
			key.append((i, m, round(q('margin') * U, 3), round(max(q('spacing') * U, 4.0), 3)))
	src = (f.totalCooks, f.width, f.height)
	if S.get('src') == src and S.get('key') == key:
		return
	now = time.perf_counter()
	if now < S.get('next', 0.0):
		return
	fs = comp.op('field_small')
	fs.cook(force=True)
	src = (f.totalCooks, f.width, f.height)
	a = fs.numpyArray(delayed=False)
	if a is None:
		return
	shape = a.shape[:2]
	k = shape[1] / float(f.width)
	fresh = S.get('src') != src or S.get('shape') != shape
	if fresh:
		S['parts'] = {}
	parts, old = {}, S.get('parts', {})
	poly = S.get('poly')
	if poly is None:
		poly = S['poly'] = np.zeros((ROWS_EDGE + 4 * ROWS, PN, 4), np.float32)
		S['pack'] = np.zeros((4, PACK_N, 4), np.float32)
	if fresh or S.get('layers') is None:
		S['layers'] = np.full(shape + (4,), -1.0, np.float32)
		S['edge'] = np.full(shape + (4,), -1.0, np.float32)
	for t in key:
		slot = t[0]
		parts[slot] = t
		if old.get(slot) == t:
			continue
		if slot == 'edge':
			S['edge'][..., 0] = write_loops(level_loops(a, k, 0.0), poly, 0, ROWS_EDGE, shape)
			continue
		if t[1] == 'pack':
			cs = pack(a[..., 0] - t[2], k, max(t[3], t[4]) * 0.5, max(t[4] * 0.5, 1.5), t[5])
			S['pack'][slot - 1] = 0.0
			if cs:
				S['pack'][slot - 1, :len(cs), :3] = cs
			S['layers'][..., slot - 1] = pack_map(cs, k, shape)
			S['n%d' % slot] = len(cs)
		else:
			loops, L, top = [], t[2] + t[3] * 0.5, float(a[..., 0].max())
			while L < top and len(loops) < ROWS and L < 9e3:
				loops += level_loops(a, k, L, 0.45 * t[3] if loops else 0.0)
				L += t[3]
			S['layers'][..., slot - 1] = write_loops(loops, poly, ROWS_EDGE + (slot - 1) * ROWS, ROWS, shape)
	S.update(src=src, key=key, parts=parts, shape=shape)
	for n in ('layer_map', 'edge_map', 'poly', 'pack_data'):
		comp.op(n).cook(force=True)
	S['cost'] = time.perf_counter() - now
	S['next'] = time.perf_counter() + (4.0 * S['cost'] if S['cost'] > 0.004 else 0.0)     # con entrada en movimiento, a saltos
'''

PEXEC = '''# Vuelve a encajar el texto cuando cambia algo que le afecta.
NAMES = ('Text', 'Font', 'Typeface', 'Tracking', 'Size', 'Source', 'Outres', 'Outsize1', 'Outsize2')

def fit():
	c = me.parent()
	if c.par.Source.eval() == 'text':
		c.op('util').module.fit_text(c)

def onValueChange(par, prev):
	if par.name in NAMES:
		fit()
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

RESEXEC = '''# El lienzo del proyecto ha cambiado de tamaño: el texto se encaja otra vez.
def onValueChange(channel, sampleIndex, val, prev):
	c = me.parent()
	if c.par.Source.eval() == 'text':
		c.op('util').module.fit_text(c)
	return

def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return
'''

SCRIPT = '''# Datos calculados en util.tick.
import numpy as np
KEY = '%s'

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	a = scriptOp.parent().op('util').module.ST.get(KEY)
	scriptOp.copyNumpyArray(a if a is not None else np.full((2, 2, 4), -1.0, np.float32))
	return
'''

FRAME = '''# Rehace las piezas y contornos cuando cambia la forma. Solo activo si alguna capa o el trazo los usan.
def onFrameStart(frame):
	c = me.parent()
	c.op('util').module.tick(c)
	return

def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''

SMALLF = '''// fillGEN: el campo de distancia, a menos resolución, para leerlo desde Python.
out vec4 fragColor;
void main() { fragColor = texture(sTD2DInputs[0], vUV.st); }
'''

GEOM = '''float Seg(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, e = b - a; return length(q - e * clamp(dot(q, e) / dot(e, e), 0.0, 1.0)); }
float Box(vec2 p, vec2 b) { vec2 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }

// polígono o estrella de n puntas; ri = radio de los vértices interiores
float Star(vec2 p, float n, float ri, float R) {
	float an = PI / n;
	float a = mod(atan(p.x, p.y) + an, 2.0 * an) - an;
	vec2 q = length(p) * vec2(abs(sin(a)), cos(a));
	vec2 v0 = vec2(0.0, R), v1 = ri * vec2(sin(an), cos(an));
	float d = Seg(q, v0, v1);
	vec2 e = v1 - v0, w = q - v0;
	return (e.x * w.y - e.y * w.x) < 0.0 ? -d : d;
}

float Heart(vec2 p) {
	p.x = abs(p.x);
	if (p.y + p.x > 1.0) return length(p - vec2(0.25, 0.75)) - sqrt(2.0) / 4.0;
	vec2 a = p - vec2(0.0, 1.0);
	vec2 b = p - 0.5 * max(p.x + p.y, 0.0);
	return sqrt(min(dot(a, a), dot(b, b))) * sign(p.x - p.y);
}

'''

MASK = '''// fillGEN: la forma como cobertura 0..1 (0.5 = borde), ya con tamaño, giro y posición.
uniform vec4 uT;    // Size, Rotate (rad), Position X, Position Y
uniform vec4 uM;    // Source (0 text, 1 figure, 2 input), Input Mask, Threshold, 0
uniform vec4 uF;    // Figure, Sides, Inner, Round
out vec4 fragColor;
const float PI = 3.14159265;

//GEOM
float Figure(vec2 p) {
	int f = int(uF.x + 0.5);
	float n = uF.y, k = uF.z, r = uF.w * 0.35;
	if (f == 0) return length(p) - 1.0;
	if (f == 7) return abs(length(p) - (1.0 + k) * 0.5) - (1.0 - k) * 0.5;
	if (f == 1) return Box(p, vec2(1.0 - r)) - r;
	if (f == 5) return (Heart(p / 1.66 * (1.0 + r) + vec2(0.0, 0.55)) * 1.66 / (1.0 + r)) - r * 0.6;
	if (f == 6) {
		float t = mix(0.1, 0.6, k);
		float rr = r * t;
		vec2 q = abs(p);
		if (q.y > q.x) q = q.yx;
		return Box(q, vec2(1.0 - rr, t - rr)) - rr;
	}
	if (f == 2) n = 3.0;
	float ri = f == 4 ? k : cos(PI / n);
	// redondeo: figura encogida que se vuelve a engordar lo mismo
	float s = 1.0 - r;
	if (f == 2) p.y += 0.25;
	return Star(p, n, ri * s, s) - r * (f == 4 ? 0.35 : 0.7);
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = (vUV.st - 0.5) * res - 0.5 * res * uT.zw;
	float cs = cos(uT.y), sn = sin(uT.y);
	p = vec2(cs * p.x + sn * p.y, -sn * p.x + cs * p.y);
	float size = max(uT.x, 1e-3), c = 0.0;
	if (uM.x < 0.5) {
		vec2 uv = p / max(size, 1.0) / res + 0.5;
		if (all(greaterThan(uv, vec2(0.0))) && all(lessThan(uv, vec2(1.0)))) c = texture(sTD2DInputs[0], uv).a;
	} else if (uM.x < 1.5) {
		float R = 0.5 * min(res.x, res.y) * size;
		c = clamp(0.5 - Figure(p / R) * R, 0.0, 1.0);
	} else {
		vec2 ir = uTD2DInfos[1].res.zw;
		float k = min(res.x / ir.x, res.y / ir.y) * size;
		vec2 uv = p / k / ir + 0.5;
		float fr = clamp(0.5 - Box(p, 0.5 * k * ir), 0.0, 1.0);      // borde de la propia imagen, suavizado
		if (fr > 0.0) {
			vec4 t = texture(sTD2DInputs[1], uv);
			float l = dot(t.rgb, vec3(0.2126, 0.7152, 0.0722));
			float v = uM.y < 0.5 ? t.a : (uM.y < 1.5 ? l : t.a - l);
			// el umbral pasa a 0.5 sin perder el degradado del borde
			c = v < uM.z ? 0.5 * v / uM.z : 0.5 + 0.5 * (v - uM.z) / (1.0 - uM.z);
			c = min(c, fr);
		}
	}
	fragColor = vec4(c, 0.0, 0.0, 1.0);
}
'''

FIELD = '''// fillGEN: distancia al borde por jump flooding, varias pasadas en el mismo operador.
//   pasada 0: puntos del borde con precisión de subpíxel · siguientes: saltos N/2 … 1, 1 · última: distancia
//   salida: (distancia en px, + dentro; punto del borde más cercano x, y; 1 si hay borde)
uniform vec4 uP;    // nº de pasadas
out vec4 fragColor;

float C(ivec2 q, ivec2 r) { return texelFetch(sTD2DInputs[1], clamp(q, ivec2(0), r - 1), 0).r - 0.5; }

void main() {
	ivec2 r = ivec2(uTDOutputInfo.res.zw + 0.5);
	ivec2 q = ivec2(gl_FragCoord.xy);
	vec2 pc = vec2(q) + 0.5;
	int N = int(uP.x + 0.5);
	if (uTDPass == 0) {
		float c = C(q, r);
		float l = C(q - ivec2(1, 0), r), e = C(q + ivec2(1, 0), r), d = C(q - ivec2(0, 1), r), u = C(q + ivec2(0, 1), r);
		// siembra el píxel del par que está más cerca del borde (los dos, si empatan)
		float m = abs(c) - 1e-4;
		bool s = c >= 0.0;
		if (((l >= 0.0) != s && abs(l) >= m) || ((e >= 0.0) != s && abs(e) >= m) ||
			((d >= 0.0) != s && abs(d) >= m) || ((u >= 0.0) != s && abs(u) >= m)) {
			vec2 g = vec2(e - l, u - d);
			float L = max(length(g), 1e-5);
			float slope = mix(0.5 * L, 1.0, smoothstep(0.7, 0.95, L));    // borde nítido = 1 px; borde difuminado, su pendiente
			vec2 o = -g / L * clamp(c / max(slope, 1e-4), -1.0, 1.0);
			fragColor = vec4(0.0, pc + o, 1.0);
		} else fragColor = vec4(0.0);
		return;
	}
	if (uTDPass < N - 1) {
		int st = 1 << max(N - 3 - uTDPass, 0);
		vec4 best = vec4(0.0);
		float bd = 1e20;
		for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
			ivec2 n = q + ivec2(x, y) * st;
			if (any(lessThan(n, ivec2(0))) || any(greaterThanEqual(n, r))) continue;
			vec4 t = texelFetch(sTD2DInputs[0], n, 0);
			if (t.w < 0.5) continue;
			vec2 v = t.yz - pc;
			float dd = dot(v, v);
			if (dd < bd) { bd = dd; best = t; }
		}
		fragColor = best;
		return;
	}
	vec4 t = texelFetch(sTD2DInputs[0], q, 0);
	float sg = C(q, r) >= 0.0 ? 1.0 : -1.0;
	fragColor = t.w > 0.5 ? vec4(sg * distance(t.yz, pc), t.yz, 1.0) : vec4(sg * 1e4, pc, 0.0);
}
'''

FILL = '''// fillGEN: capas de relleno y trazo a partir de la distancia al borde. Medidas en px de un lienzo de 1080 de lado corto.
uniform vec4 uT;    // Position X, Position Y, medio ancho y medio alto de la forma (en altos de lienzo)
uniform vec4 uA1; uniform vec4 uA2; uniform vec4 uA3; uniform vec4 uA4;   // tipo (0 = apagada), Opacity, Margin, Alternate
uniform vec4 uB1; uniform vec4 uB2; uniform vec4 uB3; uniform vec4 uB4;   // Color Mode, ángulo (rad), Repeat, Offset
uniform vec4 uD1; uniform vec4 uD2; uniform vec4 uD3; uniform vec4 uD4;   // Spacing, Width, Offset, Pattern
uniform vec4 uE1; uniform vec4 uE2; uniform vec4 uE3; uniform vec4 uE4;   // Angle (rad), Wave Amount, Wave Length, Irregularity
uniform vec4 uH1; uniform vec4 uH2; uniform vec4 uH3; uniform vec4 uH4;   // Bend, Bend Size, Tint, 0
uniform vec4 uL1; uniform vec4 uL2; uniform vec4 uL3; uniform vec4 uL4;   // Symbol, Symbol Size, Size Random, Layout
uniform vec4 uQ1; uniform vec4 uQ2; uniform vec4 uQ3; uniform vec4 uQ4;   // Symbol Rotate (rad), Rotate Random, Seed, At the Edge
uniform vec4 uV1; uniform vec4 uV2; uniform vec4 uV3; uniform vec4 uV4;   // Gap, Image, Image Fit, Image Scale
uniform vec4 uM1; uniform vec4 uM2; uniform vec4 uM3; uniform vec4 uM4;   // Border Width
uniform vec4 uO1; uniform vec4 uO2; uniform vec4 uO3; uniform vec4 uO4;   // Border Color
uniform vec4 uJ1; uniform vec4 uJ2; uniform vec4 uJ3; uniform vec4 uJ4;   // Color A
uniform vec4 uK1; uniform vec4 uK2; uniform vec4 uK3; uniform vec4 uK4;   // Color B
uniform vec4 uS;    // Stroke on, Width, Align, Style
uniform vec4 uSc;
uniform vec4 uW;    // Double Gap, Wobble, Wobble Size, Wobble Seed
uniform vec4 uX;    // Spacing, Dash Length, Travel, Symbol
uniform vec4 uY;    // Symbol Size, Symbol Rotate (rad), Follow, Tint
uniform vec4 uSm;   // Symbol Border Width
uniform vec4 uSo;   // Symbol Border Color
uniform vec4 uZ;    // Draw Start, Draw End, Draw Offset, 1 = hace falta el recorrido del borde
uniform vec4 uBg;
out vec4 fragColor;
const float PI = 3.14159265, TAU = 6.2831853;
const float PN = 512.0;

//GEOM
float gD, gMax, gU;     // distancia al borde, profundidad máxima (px), px de salida por px de 1080
vec2 gP, gN, gExt;      // posición desde el centro de la forma, dirección hacia dentro, medio tamaño (px)

vec4 Pre(vec4 c) { return vec4(c.rgb * c.a, c.a); }

// color del punto p (px desde el centro de la forma) a distancia d del borde; rnd = azar de la pieza
vec4 PaintAt(vec4 B, vec4 a, vec4 b, vec2 p, float d, float rnd) {
	int m = int(B.x + 0.5);
	if (m == 0) return Pre(a);
	if (m == 4) return Pre(mix(a, b, rnd));
	float t;
	if (m == 1) {
		vec2 n = vec2(cos(B.y), sin(B.y));
		t = dot(p, n) / max(dot(abs(n), gExt), 1.0) * 0.5 + 0.5;
	} else if (m == 2) t = length(p) / max(max(gExt.x, gExt.y), 1.0);
	else t = clamp(d / max(gMax, 1.0), 0.0, 1.0);
	t = t * B.z + B.w;
	t = 1.0 - abs(fract(t * 0.5) * 2.0 - 1.0);    // ida y vuelta: sin saltos al repetir o desplazar
	return Pre(mix(a, b, t));
}
vec4 Paint(vec4 B, vec4 a, vec4 b) { return PaintAt(B, a, b, gP, gD, 0.0); }

uint Hs(uvec2 v) { v = v * 1664525u + 1013904223u; v.x += v.y * 1664525u; v.y += v.x * 1664525u; v ^= v >> 16u; v.x += v.y * 1664525u; return v.x ^ (v.x >> 16u); }
float Rn(ivec2 i, int s) { return float(Hs(uvec2(i + 32768) + uvec2(s * 7919, s * 104729)) & 65535u) / 65535.0; }
vec2 Rot(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x - s * p.y, s * p.x + c * p.y); }
void Over(inout vec4 dst, vec4 src) { dst = src + dst * (1.0 - src.a); }

vec4 Tex(int which, vec2 uv, float pxPerTexel) {
	float lod = max(-log2(max(pxPerTexel, 1e-4)), 0.0);
	return which == 0 ? textureLod(sTD2DInputs[2], uv, lod) : textureLod(sTD2DInputs[3], uv, lod);
}
vec2 TexRes(int which) { return which == 0 ? uTD2DInfos[2].res.zw : uTD2DInfos[3].res.zw; }

// un símbolo de radio r (px) visto desde q (px desde su centro, ya girado)
// bw, bc = grosor (px) y color del borde, hacia dentro: no cambia el tamaño ni pisa a la pieza vecina
vec4 Sym(int kind, vec2 q, float r, vec4 paint, bool tint, float rnd, float bw, vec4 bc) {
	if (r < 0.3) return vec4(0.0);
	if (kind >= 7) {
		int w = kind == 7 ? 0 : (kind == 8 ? 1 : (rnd < 0.5 ? 0 : 1));
		vec2 ir = TexRes(w);
		if (ir.x > 2.5) {
			vec2 h = ir / max(ir.x, ir.y) * r * 0.9;
			float c = clamp(0.5 - Box(q, h), 0.0, 1.0);
			if (c <= 0.0) return vec4(0.0);
			vec4 t = Tex(w, clamp(q / h * 0.5 + 0.5, 0.0, 1.0), 2.0 * h.x / ir.x) * c;
			return tint ? paint * t.a : t;
		}
		kind = 0;                                      // sin cable: un punto
	}
	vec2 p = q / r;
	float d;
	if (kind == 0) d = length(p) - 1.0;
	else if (kind == 1) d = Box(p, vec2(0.76));
	else if (kind == 2) d = Star(p + vec2(0.0, 0.1), 3.0, 0.5, 1.0);
	else if (kind == 3) d = Star(p, 5.0, 0.42, 1.0);
	else if (kind == 4) d = Heart(p / 1.6 + vec2(0.0, 0.55)) * 1.6;
	else if (kind == 5) { vec2 a = abs(p); if (a.y > a.x) a = a.yx; d = Box(a, vec2(0.92, 0.3)); }
	else d = abs(length(p) - 0.78) - 0.22;
	if (bw > 0.0) paint = mix(paint, Pre(bc), clamp(d * r + bw + 0.5, 0.0, 1.0) * min(bw, 1.0));
	return paint * clamp(0.5 - d * r, 0.0, 1.0) * min(r, 1.0);
}

vec4 FieldAt(vec2 px) {
	ivec2 r = textureSize(sTD2DInputs[0], 0);
	return texelFetch(sTD2DInputs[0], clamp(ivec2(floor(px)), ivec2(0), r - 1), 0);
}

// punto del contorno de la fila row en la posición s (0..1); z = longitud
vec3 Poly(int row, float s) {
	float x = clamp(s, 0.0, 1.0) * (PN - 1.0);
	int i = min(int(x), int(PN) - 2);
	return mix(texelFetch(sTD2DInputs[6], ivec2(i, row), 0).xyz, texelFetch(sTD2DInputs[6], ivec2(i + 1, row), 0).xyz, x - float(i));
}
vec2 PolyT(int row, float s) {
	float e = 1.5 / (PN - 1.0);
	vec2 t = Poly(row, fract(s + e)).xy - Poly(row, fract(s - e + 1.0)).xy;
	return t / max(length(t), 1e-4);
}

// línea del periodo S (px) en la coordenada u, con pendiente g: x = cobertura de las pares, y = de las impares
vec2 Line(float u, float S, float w, float off, float g) {
	float f = u / S - off;
	float i = floor(f), e = abs(f - i - 0.5) * S, h = 0.5 * w * S;
	float side = f - i > 0.5 ? 1.0 : -1.0;
	float k = clamp(h, 0.0, 1.0);                   // Width 0 = nada
	float c0 = clamp((h - e) / g + 0.5, 0.0, 1.0) * k;
	float c1 = clamp((h - (S - e)) / g + 0.5, 0.0, 1.0) * k;
	bool odd = mod(i, 2.0) > 0.5;
	return odd ? vec2(c1, c0) : vec2(c0, c1);
}

vec4 Symbols(int li, vec4 A, vec4 B, vec4 D, vec4 E, vec4 H, vec4 L, vec4 Q, vec4 ca, vec4 cb, vec2 px, float bw, vec4 bc) {
	float S = max(D.x * gU, 4.0), mg = A.z * gU;
	int kind = int(L.x + 0.5), lay = int(L.w + 0.5), sd = int(Q.z + 0.5);
	bool tint = H.z > 0.5;
	vec4 col = vec4(0.0);
	if (lay == 2) {                                    // filas que siguen el contorno
		float v = texelFetch(sTD2DInputs[4], ivec2(vUV.st * vec2(textureSize(sTD2DInputs[4], 0))), 0)[li];
		if (v < 0.0) return col;
		int id = int(v / 65536.0);
		int row = 64 + 128 * li + id;
		float total = Poly(row, 0.0).z, arc = (v - float(id) * 65536.0) / 65535.0 * total;
		float n = max(floor(total / S + 0.5), 1.0), sp = total / n;
		float k0 = floor(arc / sp - D.z);
		for (int j = -1; j <= 1; j++) {
			float k = k0 + float(j);
			if (n < 3.0 && abs(float(j)) >= n) continue;
			float s = fract((k + 0.5 + D.z) / n);
			ivec2 h = ivec2(int(mod(k, n)), id);
			float r = 0.5 * S * L.y * (1.0 - L.z * Rn(h, sd + 3));
			vec2 c = Poly(row, s).xy, t = PolyT(row, s);
			float a = atan(t.y, t.x) + Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
			float rnd = Rn(h, sd + 5);
			Over(col, Sym(kind, Rot(px - c, -a), r, PaintAt(B, ca, cb, c - px + gP, FieldAt(c).x, rnd), tint, Rn(h, sd + 6), bw, bc));
		}
		return col;
	}
	vec2 p = Rot(gP, -E.x) / S - vec2(D.z, 0.0);
	ivec2 i0 = ivec2(floor(p));
	for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
		ivec2 h = i0 + ivec2(x, y);
		vec2 j = lay == 1 ? (vec2(Rn(h, sd + 1), Rn(h, sd + 2)) - 0.5) * 0.8 * E.w : vec2(0.0);
		vec2 q = Rot(p - vec2(h) - 0.5 - j, E.x) * S;      // px desde el centro del símbolo, en ejes de la pantalla
		float r = 0.5 * S * L.y * (1.0 - L.z * Rn(h, sd + 3));
		if (dot(q, q) > (r * 1.5 + 2.0) * (r * 1.5 + 2.0)) continue;
		float dc = FieldAt(px - q).x;
		if (Q.w > 0.5) {                                 // encogido hasta caber; si queda muy pequeño, fuera
			float r2 = min(r, dc - mg);
			if (r2 < 0.3 * r) continue;
			r = r2;
		}
		float a = Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
		Over(col, Sym(kind, Rot(q, -a), r, PaintAt(B, ca, cb, gP - q, dc, Rn(h, sd + 5)), tint, Rn(h, sd + 6), bw, bc));
	}
	return col;
}

vec4 Pack(int li, vec4 B, vec4 H, vec4 L, vec4 Q, vec4 V, vec4 ca, vec4 cb, vec2 px, float bw, vec4 bc) {
	float v = texelFetch(sTD2DInputs[4], ivec2(vUV.st * vec2(textureSize(sTD2DInputs[4], 0))), 0)[li];
	if (v < -0.5) return vec4(0.0);
	int id = int(v + 0.5), sd = int(Q.z + 0.5);
	vec4 c = texelFetch(sTD2DInputs[7], ivec2(id, li), 0);
	ivec2 h = ivec2(id, 77);
	float a = Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
	float r = max(c.z - 0.5 * V.x * gU, 0.0) * min(L.y / 0.7, 1.0);
	return Sym(int(L.x + 0.5), Rot(px - c.xy, -a), r, PaintAt(B, ca, cb, c.xy - px + gP, FieldAt(c.xy).x, Rn(h, sd + 5)), H.z > 0.5, Rn(h, sd + 6), bw, bc);
}

vec4 Cells(vec4 A, vec4 B, vec4 D, vec4 E, vec4 Q, vec4 V, vec4 ca, vec4 cb, vec2 px, float bw, vec4 bc) {
	float S = max(D.x * gU, 4.0);
	int sd = int(Q.z + 0.5);
	vec2 p = Rot(gP, -E.x) / S - vec2(D.z, 0.0);
	ivec2 i0 = ivec2(floor(p)), best = i0;
	vec2 bv = vec2(0.0);
	float bd = 1e9;
	for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
		ivec2 h = i0 + ivec2(x, y);
		vec2 v = vec2(h) + 0.5 + (vec2(Rn(h, sd + 1), Rn(h, sd + 2)) - 0.5) * E.w - p;
		float d = dot(v, v);
		if (d < bd) { bd = d; bv = v; best = h; }
	}
	float e = 1e9;                                     // distancia al borde de la celda
	for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
		ivec2 h = best + ivec2(x, y);
		if (h == best) continue;
		vec2 v = vec2(h) + 0.5 + (vec2(Rn(h, sd + 1), Rn(h, sd + 2)) - 0.5) * E.w - p;
		vec2 w = v - bv;
		e = min(e, dot(0.5 * (v + bv), w) / max(length(w), 1e-5));
	}
	float g = 0.5 * V.x * gU;
	float c = g > 0.0 ? clamp(e * S - g + 0.5, 0.0, 1.0) : 1.0;
	vec2 q = Rot(bv, E.x) * S;                         // hacia el centro de la celda
	vec4 paint = PaintAt(B, ca, cb, gP + q, max(FieldAt(px + q).x, 0.0), Rn(best, sd + 5));
	if (bw > 0.0) {                                    // también donde la forma corta la celda
		float in_ = min(e * S - g, gD - A.z * gU);
		paint = mix(paint, Pre(bc), clamp(bw - in_ + 0.5, 0.0, 1.0) * min(bw, 1.0));
	}
	return paint * c;
}

vec4 Image(vec4 E, vec4 V, vec4 ca) {
	int w = int(V.y + 0.5), fit = int(V.z + 0.5);
	vec2 ir = TexRes(w);
	if (ir.x < 2.5) return Pre(ca);                    // sin cable: Color A
	vec2 b = 2.0 * gExt;
	vec2 k = b / ir;
	vec2 sz = (fit == 0 ? ir * max(k.x, k.y) : (fit == 2 ? b : ir * min(k.x, k.y))) * max(V.w, 0.01);
	vec2 q = Rot(gP, -E.x);
	vec2 uv = q / sz + 0.5;
	float c = 1.0;
	if (fit == 3) uv = fract(uv);
	else c = clamp(0.5 - Box(q, 0.5 * sz), 0.0, 1.0);
	return Tex(w, clamp(uv, 0.0, 1.0), sz.x / ir.x) * c;
}

vec4 Layer(int li, vec4 A, vec4 B, vec4 D, vec4 E, vec4 H, vec4 L, vec4 Q, vec4 V, vec4 ca, vec4 cb, vec2 px, float bw, vec4 bc) {
	if (A.x < 0.5) return vec4(0.0);
	float cov = clamp(gD - A.z * gU + 0.5, 0.0, 1.0) * A.y;
	if (cov <= 0.0) return vec4(0.0);
	if (A.x < 1.5) return Paint(B, ca, cb) * cov;
	if (A.x > 6.5) return Image(E, V, ca) * cov;
	if (A.x > 5.5) return Cells(A, B, D, E, Q, V, ca, cb, px, bw, bc) * cov;
	if (A.x > 4.5) return Pack(li, B, H, L, Q, V, ca, cb, px, bw, bc) * cov;
	if (A.x > 3.5) return Symbols(li, A, B, D, E, H, L, Q, ca, cb, px, bw, bc) * cov;
	float S = max(D.x * gU, 2.0);
	vec2 c;
	if (A.x < 2.5) {
		c = Line(gD - A.z * gU, S, D.y, D.z, 1.0);
	} else {
		vec2 n = vec2(cos(E.x), sin(E.x)), t = vec2(-n.y, n.x);
		float bs = max(H.y * gU, 1.0), ex = exp(-max(gD, 0.0) / bs);
		float bend = H.x * bs * ex;
		vec2 gb = -H.x * ex * gN;                      // gradiente de la curva
		float u = dot(gP, n) + bend;
		vec2 g = n + gb;
		if (D.w > 1.5) {
			float k = 6.2831853 / max(E.z * gU, 1.0), v = dot(gP, t);
			u += E.y * gU * sin(v * k);
			g += t * E.y * gU * k * cos(v * k);
		}
		c = Line(u, S, D.y, D.z, max(length(g), 0.05));
		if (D.w > 0.5 && D.w < 1.5) {
			vec2 c2 = Line(dot(gP, t) + bend, S, D.y, D.z, max(length(t + gb), 0.05));
			c = vec2(min(c.x + c.y, 1.0), min(c2.x + c2.y, 1.0));
			c.x *= 1.0 - c.y;                          // rejilla: la segunda dirección pasa por encima
		}
	}
	if (A.w > 0.5) return (Pre(ca) * c.x + Pre(cb) * c.y) * cov;
	return Paint(B, ca, cb) * min(c.x + c.y, 1.0) * cov;
}

float Noise(vec2 p, int s) {
	ivec2 i = ivec2(floor(p));
	vec2 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(mix(Rn(i, s), Rn(i + ivec2(1, 0), s), f.x), mix(Rn(i + ivec2(0, 1), s), Rn(i + ivec2(1, 1), s), f.x), f.y) * 2.0 - 1.0;
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec4 fd = texelFetch(sTD2DInputs[0], ivec2(gl_FragCoord.xy), 0);
	gU = min(res.x, res.y) / 1080.0;
	gD = fd.x;
	gMax = min(texelFetch(sTD2DInputs[1], ivec2(0), 0).x, 1e4);
	gP = (vUV.st - 0.5) * res - 0.5 * res * uT.xy;
	gExt = uT.zw * res.y;
	vec2 px = vUV.st * res;
	vec2 v = (px - fd.yz) * sign(gD);
	gN = length(v) > 1e-3 ? normalize(v) : vec2(0.0);
	vec4 col = Pre(uBg);
	Over(col, Layer(0, uA1, uB1, uD1, uE1, uH1, uL1, uQ1, uV1, uJ1, uK1, px, uM1.x * gU, uO1));
	Over(col, Layer(1, uA2, uB2, uD2, uE2, uH2, uL2, uQ2, uV2, uJ2, uK2, px, uM2.x * gU, uO2));
	Over(col, Layer(2, uA3, uB3, uD3, uE3, uH3, uL3, uQ3, uV3, uJ3, uK3, px, uM3.x * gU, uO3));
	Over(col, Layer(3, uA4, uB4, uD4, uE4, uH4, uL4, uQ4, uV4, uJ4, uK4, px, uM4.x * gU, uO4));
	int style = int(uS.w + 0.5);
	float reach = (style == 3 ? 2.2 * uY.x : 2.0 * (uS.y + uW.x)) * gU + uW.y * gU + 3.0;
	if (uS.x > 0.5 && fd.w > 0.5 && abs(gD) < reach) {
		float wob = 0.0;
		if (uW.y > 0.0) {                              // el ruido se lee en el borde: el grosor no cambia
			vec2 q = fd.yz / max(uW.z * gU, 1.0);
			int s = int(uW.w + 0.5);
			wob = uW.y * gU * (Noise(q, s) * 0.7 + Noise(q * 2.3 + 17.0, s + 1) * 0.3);
		}
		// recorrido del borde: fila del contorno, posición en px y longitud
		int row = -1;
		float arc = 0.0, total = 1.0;
		if (uZ.w > 0.5) {
			float m = texelFetch(sTD2DInputs[5], clamp(ivec2(fd.yz / res * vec2(textureSize(sTD2DInputs[5], 0))), ivec2(0), textureSize(sTD2DInputs[5], 0) - 1), 0).x;
			if (m >= 0.0) {
				row = int(m / 65536.0);
				float s = (m - float(row) * 65536.0) / 65535.0;
				vec3 c = Poly(row, s);
				total = max(c.z, 1.0);
				arc = s * total + clamp(dot(fd.yz - c.xy, PolyT(row, s)), -4.0, 4.0);
			}
		}
		float len = uZ.y - uZ.x, from = uZ.x + uZ.z;
		float sp = uX.x * gU, n = max(floor(total / max(sp, 2.0) + 0.5), 1.0);
		sp = total / n;
		if (style == 3) {
			if (row >= 0) {
				float r = 0.5 * uY.x * gU, k0 = floor(arc / sp - uX.z);
				float off = uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? r : -r);
				vec4 sc = vec4(0.0);
				for (int j = -2; j <= 2; j++) {
					float k = k0 + float(j);
					if (n < 5.0 && abs(float(j)) * 2.0 > n) continue;
					float s = fract((k + 0.5 + uX.z) / n);
					if (len < 1.0 && fract(s - from) >= len) continue;
					vec2 t = PolyT(row, s);
					vec2 c = Poly(row, s).xy + vec2(t.y, -t.x) * (off + wob);     // sentido horario: dentro, a la derecha
					float a = uY.y + (uY.z > 0.5 ? atan(t.y, t.x) : 0.0);
					Over(sc, Sym(int(uX.w + 0.5), Rot(px - c, -a), r, Pre(uSc), uY.w > 0.5, Rn(ivec2(int(mod(k, n)), row), 9), uSm.x * gU, uSo));
				}
				Over(col, sc);
			}
		} else if (uS.y > 0.0) {
			float h = 0.5 * uS.y * gU, gap = style == 1 ? 0.5 * uW.x * gU + h : 0.0;
			float tt = gap + h;
			float x = gD - (uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? tt : -tt)) + wob;
			float c = clamp(h - abs(abs(x) - gap) + 0.5, 0.0, 1.0) * clamp(2.0 * h, 0.0, 1.0);
			if (style == 2) {
				if (row < 0) c = 0.0;
				else if (uX.y < 1.0) {
					float f = fract(arc / sp - uX.z);
					c *= clamp((0.5 * uX.y - abs(f - 0.5)) * sp + 0.5, 0.0, 1.0) * min(uX.y * sp, 1.0);
				}
			}
			if (len < 1.0) {
				float f = fract(arc / total - from);
				float e = f < len ? min(f, len - f) : -min(f - len, 1.0 - f);
				c *= row < 0 || len <= 0.0 ? 0.0 : clamp(e * total + 0.5, 0.0, 1.0);
			}
			Over(col, Pre(uSc) * c);
		}
	}
	fragColor = TDOutputSwizzle(col);
}
'''

OUTMASK = '''// fillGEN: máscara de la forma.
out vec4 fragColor;
void main() {
	float c = clamp(texelFetch(sTD2DInputs[0], ivec2(gl_FragCoord.xy), 0).x + 0.5, 0.0, 1.0);
	fragColor = TDOutputSwizzle(vec4(c));
}
'''

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def glsl(name, shader, x, y, inputs, unis, fmt, optype=glslTOP):
	g = make(optype, name, x, y)
	for i, s in enumerate(inputs):
		connect(g, i, s)
	d = code(name + '_shader', shader, x, y + 150, 'glsl')
	d.dock = g
	for o in list(g.docked):
		if o is not d:
			o.destroy()
	setpar(g, 'pixeldat', name + '_shader')
	setpar(g, 'outputresolution', 'custom')
	setexpr(g, 'resolutionw', U + 'canvas(parent())[0]')
	setexpr(g, 'resolutionh', U + 'canvas(parent())[1]')
	setpar(g, 'format', fmt)
	g.seq.vec.numBlocks = max(1, len(unis))
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			q = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			q.mode = ParMode.CONSTANT
			q.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)
	return g

U = "op('util').module."
P = 'parent().par.'
idx = lambda par, names_: '{}.index({}{}.eval())'.format(names_, P, par)
rad = lambda par: 'math.radians(' + P + par + ')'
four = lambda par: tuple(P + par + c for c in 'rgba')

code('util', UTIL, 0, 300)
meta = make(tableDAT, 'shape_meta', 175, 300)
if meta.numRows != 2 or meta.numCols != 2:
	meta.clear()
	meta.appendRow(['halfw', 0.5])
	meta.appendRow(['halfh', 0.5])

for n_, x_, y_ in (('text_src', 0, 0), ('text_measure', 0, 450)):
	t = make(textTOP, n_, x_, y_)
	for k_, v_ in (('outputresolution', 'custom'), ('fontautosize', 'nofit'), ('fontsizexunit', 'pixels'), ('keepfontratio', True),
				   ('alignx', 'center'), ('aligny', 'center'), ('alignxmode', 'bbox'), ('alignymode', 'bbox'), ('wordwrap', False),
				   ('borderspace1', 0), ('borderspace2', 0), ('bgalpha', 0), ('fontalpha', 1), ('fontcolorr', 1), ('fontcolorg', 1),
				   ('fontcolorb', 1), ('dispmethod', 'polygon'), ('format', 'rgba8fixed')):
		setpar(t, k_, v_)
m = comp.op('text_measure')
setpar(m, 'resolutionw', 1280)
setpar(m, 'resolutionh', 512)
t = comp.op('text_src')
setexpr(t, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(t, 'resolutionh', U + 'canvas(parent())[1]')
comp.par.Font.menuSource = "me.op('text_src').par.font"
comp.par.Typeface.menuSource = "me.op('text_src').par.typeface"

fe = make(constantTOP, 'empty', -350, -250)      # 2 × 2 = entrada sin cable (lo mira el shader)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 2), ('resolutionh', 2), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', -175, -125)
inp.par.label = 'Shape'
connect(inp, 0, fe)
sw = make(switchTOP, 'shape_src', 0, -125)
connect(sw, 0, fe)
connect(sw, 1, inp)
setexpr(sw, 'index', "int(parent().par.Source.eval() == 'input')")

extra = []
for k_, y_, lab in ((2, -400, 'Symbol / Image A'), (3, -525, 'Symbol / Image B')):
	it = make(inTOP, 'in%d' % k_, -175, y_)
	it.par.label = lab
	connect(it, 0, fe)
	q = make(switchTOP, 'use_in%d' % k_, 0, y_)
	connect(q, 0, fe)
	connect(q, 1, it)
	setexpr(q, 'index', U + "uses(parent(), 'in%d')" % k_)
	extra.append(q)
ms = glsl('shape_mask', MASK.replace('//GEOM', GEOM), 200, 0, [t, sw], [
	('uT', (P + 'Size', rad('Rotate'), P + 'Posx', P + 'Posy')),
	('uM', (idx('Source', SRC), idx('Maskfrom', ['alpha', 'luma', 'dark']), P + 'Threshold')),
	('uF', (idx('Figure', FIGS), P + 'Sides', P + 'Inner', P + 'Round')),
], 'mono16float')
setpar(ms, 'inputfiltertype', 'linear')
fl = glsl('field', FIELD, 400, 0, [ms, ms], [('uP', (U + 'passes(parent())',))], 'rgba32float')
setexpr(fl, 'npasses', U + 'passes(parent())')
sm = glsl('field_small', SMALLF, 600, 125, [fl], [], 'rgba32float')
setexpr(sm, 'resolutionw', U + 'small(parent())[0]')
setexpr(sm, 'resolutionh', U + 'small(parent())[1]')
setpar(sm, 'inputfiltertype', 'nearest')
maps = []
for n_, key_, y_ in (('layer_map', 'layers', -400), ('edge_map', 'edge', -525), ('poly', 'poly', -650), ('pack_data', 'pack', -775)):
	o = make(scriptTOP, n_, 400, y_)
	d = code(n_ + '_script', SCRIPT % key_, 575, y_)
	d.dock = o
	for q in list(o.docked):
		if q is not d:
			q.destroy()
	setpar(o, 'callbacks', n_ + '_script')
	maps.append(o)
dp = make(analyzeTOP, 'depth_max', 600, -125)
connect(dp, 0, fl)
setpar(dp, 'op', 'maximum')
setpar(dp, 'analyzechannel', 'independent')
unis = [('uT', (P + 'Posx', P + 'Posy', U + 'extent(parent())[0]', U + 'extent(parent())[1]'))]
for i in range(1, 5):
	F = 'F%d' % i
	unis += [
		('uA%d' % i, ('(1 + %s) * int(%s%son)' % (idx(F + 'type', TYPES), P, F), P + F + 'opacity', P + F + 'margin',
					  'int(%s%salternate)' % (P, F))),
		('uB%d' % i, (idx(F + 'colormode', GRADS), rad(F + 'gradangle'), P + F + 'gradrepeat', P + F + 'gradoffset')),
		('uD%d' % i, (P + F + 'spacing', P + F + 'width', P + F + 'offset', idx(F + 'pattern', PATS))),
		('uE%d' % i, (rad(F + 'angle'), P + F + 'waveamount', P + F + 'wavelength', P + F + 'irregular')),
		('uH%d' % i, (P + F + 'bend', P + F + 'bendsize', 'int(%s%stint)' % (P, F))),
		('uJ%d' % i, four(F + 'colora')),
		('uL%d' % i, (idx(F + 'symbol', SYMS), P + F + 'size', P + F + 'sizerandom', idx(F + 'layout', LAYS))),
		('uQ%d' % i, (rad(F + 'rotate'), P + F + 'rotaterandom', P + F + 'seed', "int(%s%sedge.eval() == 'fit')" % (P, F))),
		('uV%d' % i, (P + F + 'gap', "int(%s%simagefrom.eval() == 'in3')" % (P, F), idx(F + 'fit', FITS), P + F + 'imagescale')), ('uK%d' % i, four(F + 'colorb')),
		('uM%d' % i, (P + F + 'border',)), ('uO%d' % i, four(F + 'bordercolor')),
	]
unis += [
	('uS', ('int(' + P + 'Stroke)', P + 'Strokewidth', idx('Strokealign', ['center', 'inside', 'outside']),
			idx('Strokestyle', STYLES))),
	('uSc', four('Strokecolor')),
	('uW', (P + 'Strokegap', P + 'Wobble', P + 'Wobblesize', P + 'Wobbleseed')),
	('uX', (P + 'Strokespacing', P + 'Dashlength', P + 'Strokeoffset', idx('Strokesymbol', SYMS))),
	('uY', (P + 'Strokesize', rad('Strokerotate'), 'int(' + P + 'Strokefollow)', 'int(' + P + 'Stroketint)')),
	('uSm', (P + 'Symborder',)), ('uSo', four('Symbordercolor')),
	('uZ', (P + 'Drawstart', P + 'Drawend', P + 'Drawoffset', 'int(' + U + 'edge_needed(parent()))')),
	('uBg', four('Bgcolor')),
]
fg = glsl('fill', FILL.replace('//GEOM', GEOM), 800, 0, [fl, dp] + extra + maps, unis, 'rgba8fixed', glslmultiTOP)
setpar(fg, 'inputfiltertype', 'mipmap')
om = glsl('mask_out', OUTMASK, 800, -250, [fl], [], 'rgba8fixed')
no = make(nullTOP, 'null_out', 1000, 0)
connect(no, 0, fg)
o1 = make(outTOP, 'out1', 1175, 0)
connect(o1, 0, no)
o1.par.label = 'Image'
o2 = make(outTOP, 'out2', 1175, -250)
connect(o2, 0, om)
o2.par.label = 'Shape Mask'

pe = make(parameterexecuteDAT, 'param_exec', 350, 300)
pe.text = PEXEC
for n_, v_ in (('op', '..'), ('pars', '*'), ('valuechange', True), ('onpulse', False), ('custom', True), ('builtin', False),
			   ('active', True)):
	setpar(pe, n_, v_)
rc = make(constantCHOP, 'canvas_size', 525, 300)
rc.seq.const.numBlocks = 2
for n_, c_ in enumerate('wh'):
	setpar(rc, 'const%dname' % n_, c_)
	setexpr(rc, 'const%dvalue' % n_, U + 'canvas(parent())[%d]' % n_)
ce = make(chopexecuteDAT, 'canvas_exec', 700, 300)
ce.text = RESEXEC
for n_, v_ in (('chop', 'canvas_size'), ('valuechange', True), ('offtoon', False), ('ontooff', False), ('active', True)):
	setpar(ce, n_, v_)

fx = make(executeDAT, 'frame_exec', 875, 300)
fx.text = FRAME
setpar(fx, 'active', True)
setexpr(fx, 'framestart', U + 'needed(parent())')
comp.par.opviewer = './out1'
comp.viewer = True
comp.op('util').module.fit_text(comp)
print('build2: hecho')

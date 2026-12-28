# fillGEN — build5: módulo completo 1.1. Sustituye a build1, 2 y 3: es el único que hay que ejecutar (build4 = export).
# Ejecutar DENTRO del COMP (Text DAT build5 → Run Script). Idempotente; conserva los valores del panel.
#
#   text_src / in1 → shape_mask (cobertura de la forma) → field (distancia al borde, jump flooding) → fill (4 capas y trazo)
#     → out1 · mask_out → out2. depth_max = profundidad máxima. in2 / in3 = símbolos o imagen.
#   Rejilla y azar de símbolos, celdas e imagen: enteros en el shader. Pack, filas que siguen el contorno y longitud del borde:
#   util.tick lee field_small y los calcula en CPU solo si cambia la forma o un ajuste suyo → layer_map (qué pieza o fila toca a
#   cada píxel, un canal por capa), edge_map (borde), poly (contornos remuestreados), pack_data (círculos).
#   Movimiento: las funciones de util que leen los uniforms de fill (sin movimiento no se lee el reloj). Tamaño, giro y posición
#   modulados se aplican en fill, no en la forma: ni la distancia ni las piezas se vuelven a calcular.
#   null_beats = reloj (libclock); in4 → am_* (audiomod) → Audio + Modulate de 6 slots.
#   Medidas en px de un lienzo de 1080 de lado corto.

comp = me.parent()
VERSION = '1.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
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
	old = None if new else str(p.eval())            # al ampliar el menú, TD conserva la posición y no el nombre
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if old not in names:
		p.val = default
	elif p.mode == ParMode.CONSTANT and p.eval() != old:
		p.val = old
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
		print('build5: AVISO, no pude ordenar la página {}: {}'.format(pg.name, e))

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
GRADS = ['flat', 'linear', 'radial', 'edge', 'random', 'alternate']
# el orden es el de Sym en el shader
SYMS = ['dot', 'square', 'triangle', 'diamond', 'hexagon', 'star', 'sparkle', 'burst', 'flower', 'heart', 'cross',
	'asterisk', 'ring', 'frame', 'pill', 'half', 'quarter', 'moon', 'drop', 'leaf', 'arrow', 'chevron', 'bolt', 'wavy', 'checker',
	'stripes', 'target', 'dots', 'in2', 'in3', 'mix']
SYML = ['Dot', 'Square', 'Triangle', 'Diamond', 'Hexagon', 'Star', 'Sparkle', 'Burst', 'Flower', 'Heart', 'Cross',
	'Asterisk', 'Ring', 'Frame', 'Pill', 'Half Circle', 'Quarter Circle', 'Moon', 'Drop', 'Leaf', 'Arrow', 'Chevron',
	'Bolt', 'Wavy Square', 'Checkerboard (2 colors)', 'Stripes (2 colors)', 'Target (2 colors)', 'Dots (2 colors)', 'Input 2', 'Input 3',
	'Mix 2 + 3']
PATSYM = ('checker', 'stripes', 'target', 'dots')
LAYS = ['grid', 'random', 'contour', 'spine']
EDGES = ['cut', 'fit', 'over']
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
	num(pg, 'f', F + 'margin', 'Margin (negative = outside)', 0.0, -200.0, 100.0)
	menu(pg, F + 'colormode', 'Color Mode', GRADS, ['Flat', 'Linear', 'Radial', 'Edge to Center', 'Random per Piece', 'Alternate Pieces A / B'], grad)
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
	menu(pg, F + 'layout', 'Layout', LAYS, ['Grid', 'Random', 'Follow Contour', 'Center Line'], 'grid')
	num(pg, 'f', F + 'size', 'Symbol Size', 0.7, 0.0, 4.0, (True, True))
	num(pg, 'f', F + 'overlap', 'Overlap', 0.0, 0.0, 0.95, (True, True))
	toggle(pg, F + 'follow', 'Size Follows Shape Width', False)
	num(pg, 'f', F + 'sizewave', 'Size Wave', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'sizewaves', 'Waves along the Path', 1.0, 0.1, 12.0, (True, False))
	num(pg, 'f', F + 'sizewaveflow', 'Size Wave Flow (/beat)', 0.0, -1.0, 1.0)
	num(pg, 'f', F + 'sizerandom', 'Size Random', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'rotate', 'Symbol Rotate (deg)', 0.0, -180.0, 180.0)
	num(pg, 'f', F + 'rotaterandom', 'Rotate Random', 0.0, 0.0, 1.0, (True, True))
	num(pg, 'f', F + 'border', 'Border Width', 0.0, 0.0, 30.0, (True, False))
	rgba(pg, F + 'bordercolor', 'Border Color', (0.96, 0.96, 0.94, 1.0))
	rgba(pg, F + 'patcolor', 'Second Color', (0.0, 0.0, 0.0, 1.0))
	menu(pg, F + 'edge', 'At the Edge', EDGES, ['Cut', 'Shrink to Fit', 'Go Over the Edge'], 'cut')
	toggle(pg, F + 'tint', 'Tint Input Symbols', False)
	num(pg, 'f', F + 'maxsize', 'Pack Max Size', 160.0, 8.0, 800.0, (True, False))
	num(pg, 'f', F + 'minsize', 'Pack Min Size', 14.0, 6.0, 200.0, (True, False))
	num(pg, 'f', F + 'gap', 'Gap', 5.0, 0.0, 60.0, (True, False))
	num(pg, 'f', F + 'irregular', 'Irregularity', 0.8, 0.0, 1.0, (True, True))
	num(pg, 'i', F + 'seed', 'Seed', 1, 0, 100, (True, False))
	menu(pg, F + 'imagefrom', 'Image', ['in2', 'in3'], ['Input 2', 'Input 3'], 'in2')
	menu(pg, F + 'fit', 'Image Fit', FITS, ['Cover', 'Contain', 'Stretch', 'Tile'], 'cover')
	num(pg, 'f', F + 'imagescale', 'Image Scale', 1.0, 0.05, 4.0, (True, False))
	num(pg, 'f', F + 'flow', 'Flow (/beat)', 0.0, -2.0, 2.0)
	num(pg, 'f', F + 'gradflow', 'Gradient Flow (/beat)', 0.0, -1.0, 1.0)
	num(pg, 'f', F + 'spin', 'Spin (deg/beat)', 0.0, -90.0, 90.0)
	num(pg, 'f', F + 'pulse', 'Pulse Amount', 0.0, -1.0, 1.0)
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
	on(['angle'], "%s in ('lines', 'cells', 'image') or (%s == 'symbols' and me.par.%slayout.eval() in ('grid', 'random'))" % (t_, t_, F))
	on(['bendsize'], "%s == 'lines' and me.par.%sbend != 0" % (t_, F))
	on(['waveamount', 'wavelength'], "%s == 'lines' and me.par.%spattern == 'waves'" % (t_, F))
	on(['symbol', 'size', 'rotate', 'rotaterandom'], sym)
	on(['layout', 'sizerandom'], t_ + " == 'symbols'")
	on(['edge'], sym)
	on(['overlap'], t_ + " == 'symbols'")
	on(['follow'], "%s == 'symbols' and me.par.%slayout == 'spine'" % (t_, F))
	wv_ = "%s == 'symbols' and me.par.%slayout.eval() in ('contour', 'spine')" % (t_, F)
	on(['sizewave'], wv_)
	on(['sizewaves', 'sizewaveflow'], wv_ + ' and me.par.%ssizewave > 0' % F)
	on(['patcolorr'], "%s and me.par.%ssymbol.eval() in %r" % (sym, F, PATSYM))
	on(['tint'], "%s and me.par.%ssymbol.eval() in ('in2', 'in3', 'mix')" % (sym, F))
	on(['maxsize', 'minsize'], t_ + " == 'pack'")
	on(['gap'], t_ + " in ('pack', 'cells')")
	on(['irregular'], "%s == 'cells' or (%s == 'symbols' and me.par.%slayout == 'random')" % (t_, t_, F))
	on(['seed'], t_ + " in ('symbols', 'pack', 'cells')")
	on(['imagefrom', 'fit', 'imagescale'], img)
	on(['flow'], "%s in ('contour', 'lines', 'symbols', 'cells') or (%s and me.par.%sfit == 'tile')" % (t_, img, F))
	on(['gradflow'], "me.par.%scolormode.eval() in ('linear', 'radial', 'edge') and not %s and not %s" % (F, alt, img))
	on(['spin'], t_ + " not in ('color', 'contour')")
	bd = "(%s == 'cells' or (%s and me.par.%ssymbol.eval() not in ('in2', 'in3', 'mix')))" % (t_, sym, F)
	on(['border'], bd)
	on(['bordercolorr'], "%s and me.par.%sborder > 0" % (bd, F))
	reorder(pg, [F + 'overlap', F + 'follow', F + 'sizewave', F + 'sizewaves', F + 'sizewaveflow'], F + 'sizerandom')
	reorder(pg, [F + 'border', F + 'bordercolor'], F + 'rotaterandom')
	reorder(pg, [F + 'patcolor'], F + 'symbol')

EV = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
EVL = ['1/4', '1/2', '1', '2', '4', '8', '16', '32']
ON = (['off', 'beat', 'hit'], ['Off', 'Beats', 'Audio Hit'])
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
rgba(pg, 'Strokepattern', 'Second Color', (0.0, 0.0, 0.0, 1.0))
enable(comp.par.Strokepatternr, "me.par.Strokestyle == 'symbols' and me.par.Strokesymbol.eval() in %r" % (PATSYM,))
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
num(pg, 'f', 'Strokeflow', 'Travel Flow (/beat)', 0.0, -4.0, 4.0)
num(pg, 'f', 'Drawflow', 'Draw Flow (turns/beat)', 0.0, -1.0, 1.0)
num(pg, 'f', 'Strokepulse', 'Pulse Amount', 0.0, -1.0, 4.0)
menu(pg, 'Wobbleevery', 'Wobble Change (beats)', ['off'] + EV, ['Off'] + EVL, 'off')
enable(comp.par.Strokeflow, "me.par.Strokestyle.eval() in ('dashed', 'symbols')")
enable(comp.par.Drawflow, 'me.par.Drawend - me.par.Drawstart < 1')
enable(comp.par.Wobbleevery, 'me.par.Wobble > 0')
bd = ss_ + " and me.par.Strokesymbol.eval() not in ('in2', 'in3', 'mix')"
enable(comp.par.Symborder, bd)
enable(comp.par.Symbordercolorr, bd + ' and me.par.Symborder > 0')
reorder(pg, ['Symborder', 'Symbordercolor'], 'Strokerotate')
enable(comp.par.Stroketint, ss_ + " and me.par.Strokesymbol.eval() in ('in2', 'in3', 'mix')")
enable(comp.par.Strokegap, "me.par.Strokestyle == 'double'")
for n_ in ('Wobblesize', 'Wobbleseed'):
	enable(getattr(comp.par, n_), 'me.par.Wobble > 0')

FROM = ['bottom', 'top', 'left', 'right', 'angle', 'center', 'edge', 'random']
pg = page('Fill Amount')
num(pg, 'f', 'Fillamount', 'Fill Amount', 1.0, 0.0, 1.0, (True, True))
menu(pg, 'Fillfrom', 'Fill From', FROM, ['Bottom', 'Top', 'Left', 'Right', 'Angle', 'Center', 'Edge', 'Random'], 'bottom')
num(pg, 'f', 'Fillangle', 'Fill Angle (deg)', 45.0, -180.0, 180.0)
menu(pg, 'Fillpieces', 'Symbols and Cells', ['cut', 'pieces'], ['Cut at the Level', 'Piece by Piece'], 'cut')
toggle(pg, 'Fillstroke', 'Fill Stroke Too', False)
num(pg, 'f', 'Fillsoft', 'Edge Softness', 0.0, 0.0, 200.0, (True, False))
num(pg, 'f', 'Fillwave', 'Liquid Wave', 0.0, 0.0, 100.0, (True, False))
num(pg, 'f', 'Fillwavelength', 'Wave / Random Size', 220.0, 20.0, 800.0, (True, False))
num(pg, 'f', 'Fillwaveflow', 'Wave Flow (/beat)', 0.25, -2.0, 2.0)
menu(pg, 'Refill', 'Refill On', ON[0], ON[1], 'off')
menu(pg, 'Refillmode', 'Refill Mode', ['fill', 'both', 'empty'], ['Fill', 'Fill and Empty', 'Empty'], 'fill')
menu(pg, 'Refillevery', 'Refill Every (beats)', EV, EVL, '4')
num(pg, 'f', 'Refilltime', 'Refill Time (of interval)', 0.75, 0.02, 1.0, (True, True))
enable(comp.par.Fillangle, "me.par.Fillfrom == 'angle'")
wv = "me.par.Fillfrom.eval() in ('bottom', 'top', 'left', 'right', 'angle')"
enable(comp.par.Fillwave, wv)
enable(comp.par.Fillwavelength, "me.par.Fillfrom == 'random' or (me.par.Fillwave > 0 and %s)" % wv)
enable(comp.par.Fillwaveflow, "me.par.Fillwave > 0 and " + wv)
for n_ in ('Refillmode', 'Refillevery', 'Refilltime'):
	enable(getattr(comp.par, n_), "me.par.Refill != 'off'")

pg = page('Motion')
menu(pg, 'Pulseon', 'Pulse On', ON[0], ON[1], 'beat')
menu(pg, 'Pulseevery', 'Pulse Every (beats)', EV, EVL, '1')
num(pg, 'f', 'Pulsedecay', 'Pulse Decay (of interval)', 0.7, 0.05, 1.0, (True, True))
menu(pg, 'Cycle', 'Change Fill', ON[0], ON[1], 'off')
menu(pg, 'Cycleevery', 'Change Every (beats)', EV, EVL, '4')
menu(pg, 'Cycleorder', 'Change Order', ['sequence', 'random'], ['Sequence', 'Random'], 'sequence')
toggle(pg, 'Cyclekeep', 'Keep Fill 1', True)
menu(pg, 'Shuffle', 'Shuffle', ON[0], ON[1], 'off')
menu(pg, 'Shuffleevery', 'Shuffle Every (beats)', EV, EVL, '1')
for n_ in ('Pulseevery', 'Pulsedecay'):
	enable(getattr(comp.par, n_), "me.par.Pulseon != 'off'")
for n_ in ('Cycleevery', 'Cycleorder', 'Cyclekeep'):
	enable(getattr(comp.par, n_), "me.par.Cycle != 'off'")
enable(comp.par.Shuffleevery, "me.par.Shuffle != 'off'")

pg = page('Tempo')
toggle(pg, 'Animate', 'Animate', True)
menu(pg, 'Sync', 'Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (seconds)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
if getattr(comp.par, 'Resync', None) is None:
	pg.appendPulse('Resync', label='Resync')
enable(comp.par.Bpm, "me.par.Sync == 'manual'")

pg = page('Output')
toggle(pg, 'Trimsymbols', 'Trim Empty Margins of Inputs 2 / 3', True)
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
print('build5: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Código
# ---------------------------------------------------------------------------
UTIL = '''# util de fillGEN: lienzo, texto encajado, medidas de la forma, movimiento (lo que leen los uniforms) y piezas.
import math
import numpy as np

def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def am(comp):
	return comp.op('audiomod').module

def _slots(comp):
	"""pares que lleva algún slot de Modulate; None = aún no se sabe"""
	try:
		m, p = am(comp), comp.par
		keys = [p['M%dtarget' % i].eval() for i in range(1, 7) if p['M%dsrc' % i].eval() != 'off']
		return frozenset(q.name for q in comp.customPars if q.name.lower() in keys and m.mod_slot(comp, q.name))
	except Exception:
		return None

SL = tdu.Dependency(_slots(me.parent()))          # lo pone al día param_exec al cambiar un slot

def val(comp, name):
	"""el par, o su Modulate. Sin slot no se pregunta a audiomod (son muchas lecturas por frame)"""
	a = SL.val
	if a is not None and name not in a:
		p = comp.par
		return p[name].eval()
	return am(comp).val(comp, name)

def raw(comp, name):
	"""el par sin su Modulate"""
	p = comp.par
	return float(p[name].eval())

def layer(fn):
	"""una capa apagada no calcula su movimiento"""
	def g(comp, i):
		p = comp.par
		return fn(comp, i) if p['F%don' % i].eval() else 0
	return g

def st_size(comp):
	"""tamaño al que se dibuja la forma. Lo que añade Modulate se aplica después, en fill: con un slot, el mayor que pide (hasta 1)"""
	a = SL.val
	i = 0 if a is not None and 'Size' not in a else am(comp).mod_slot(comp, 'Size')
	if i and am(comp).modded(comp, 'Size'):
		return min(max(raw(comp, 'M%dmin' % i), raw(comp, 'M%dmax' % i), 0.05), 1.0)
	return max(raw(comp, 'Size'), 0.001)

# --- reloj y movimiento -------------------------------------------------------------------------------------------------
def rate(comp):
	if not comp.par.Animate.eval():
		return 0.0
	mode = comp.par.Sync.eval()
	if mode == 'manual':
		return max(comp.par.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0

def bps(comp):
	return rate(comp)

def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0

def event(comp, every, hit):
	"""(nº de disparo, fase en intervalos de Every). Con golpe: su número y el tiempo desde él; sin audio, beats"""
	ev = max(float(every), 0.0625)
	if hit and am(comp).hits_live(comp):
		since = am(comp).hit_age(comp) * rate(comp)
		return am(comp).hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k

def smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)

def rnd(k, salt):
	h = (int(k) * 374761393 + int(salt) * 668265263) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)

def flow(comp, base, speed, wrap=1024.0):
	"""base + beats × speed; sin velocidad no se lee el reloj"""
	return base if not speed else math.fmod(base + math.fmod(beats(comp) * speed, wrap), wrap)

def env(comp):
	mode = comp.par.Pulseon.eval()
	if mode == 'off':
		return 0.0
	k, ph = event(comp, comp.par.Pulseevery.eval(), mode == 'hit')
	return max(0.0, 1.0 - ph / max(comp.par.Pulsedecay.eval(), 0.05)) ** 2

def pulsed(comp, v, amount):
	return v if not amount else v * max(0.0, 1.0 + amount * env(comp))

def z(comp):
	return val(comp, 'Size') / st_size(comp)

def rot(comp):
	return math.radians(val(comp, 'Rotate') - raw(comp, 'Rotate'))

# por capa
def ltype(comp, i):
	"""0 = no se ve; si no, 1 + tipo. Change Fill enseña una sola de las capas encendidas"""
	F = 'F%d' % i
	if not comp.par[F + 'on'].eval():
		return 0
	mode = comp.par.Cycle.eval()
	if mode != 'off':
		first = 2 if comp.par.Cyclekeep.eval() else 1
		on = [j for j in range(first, 5) if comp.par['F%don' % j].eval()]
		if i >= first and len(on) > 1:
			k = event(comp, comp.par.Cycleevery.eval(), mode == 'hit')[0]
			n = len(on)
			if comp.par.Cycleorder.eval() == 'random':
				# cada disparo salta 1 .. n-1 puestos: nunca repite la misma
				st = ST.setdefault('cyc', {'k': k, 'i': 0})
				if st['k'] != k:
					st['i'] = (st['i'] + 1 + int(rnd(k, 5) * (n - 1))) % n
					st['k'] = k
				cur = on[st['i'] % n]
			else:
				cur = on[k % n]
			if i != cur:
				return 0
	return 1 + comp.par[F + 'type'].menuIndex

@layer
def lopacity(comp, i):
	F = 'F%d' % i
	v = comp.par[F + 'opacity'].eval()
	return min(pulsed(comp, v, comp.par[F + 'pulse'].eval()), 1.0) if comp.par[F + 'type'].eval() == 'color' else v

@layer
def lgrad(comp, i):
	F = 'F%d' % i
	return flow(comp, comp.par[F + 'gradoffset'].eval(), comp.par[F + 'gradflow'].eval())

@layer
def loffset(comp, i):
	F = 'F%d' % i
	return flow(comp, comp.par[F + 'offset'].eval(), comp.par[F + 'flow'].eval())

@layer
def lwidth(comp, i):
	F = 'F%d' % i
	return min(pulsed(comp, comp.par[F + 'width'].eval(), comp.par[F + 'pulse'].eval()), 1.0)

@layer
def langle(comp, i):
	F = 'F%d' % i
	a = comp.par[F + 'angle'].eval()
	if comp.par[F + 'type'].eval() in ('lines', 'cells', 'image'):
		a = flow(comp, a, comp.par[F + 'spin'].eval(), 360.0)
	return math.radians(a)

@layer
def lsize(comp, i):
	F = 'F%d' % i
	v = comp.par[F + 'size'].eval()
	cap = 6.0
	if comp.par[F + 'type'].eval() == 'pack':          # 0,7 o más = tocando a las vecinas; el pulso puede pasarse un poco
		v, cap = min(v / 0.7, 1.0), 1.4
	return min(pulsed(comp, v, comp.par[F + 'pulse'].eval()), cap)

@layer
def lrotate(comp, i):
	F = 'F%d' % i
	return math.radians(flow(comp, comp.par[F + 'rotate'].eval(), comp.par[F + 'spin'].eval(), 360.0))

def shuffled(comp):
	mode = comp.par.Shuffle.eval()
	return 0 if mode == 'off' else 11 * (1 + event(comp, comp.par.Shuffleevery.eval(), mode == 'hit')[0] % 4096)

@layer
def lwave(comp, i):
	F = 'F%d' % i
	return flow(comp, 0.0, comp.par[F + 'sizewaveflow'].eval()) if comp.par[F + 'sizewave'].eval() > 0 else 0.0

@layer
def lseed(comp, i):
	return int(comp.par['F%dseed' % i].eval()) + shuffled(comp)

@layer
def lgap(comp, i):
	"""en Cells el pulso abre o cierra las juntas"""
	F = 'F%d' % i
	v, a = comp.par[F + 'gap'].eval(), comp.par[F + 'pulse'].eval()
	if a and comp.par[F + 'type'].eval() == 'cells':
		return max(v - a * env(comp) * 0.5 * comp.par[F + 'spacing'].eval(), 0.0)
	return v

@layer
def lscale(comp, i):
	F = 'F%d' % i
	return pulsed(comp, comp.par[F + 'imagescale'].eval(), comp.par[F + 'pulse'].eval())

# trazo
def swidth(comp):
	return pulsed(comp, comp.par.Strokewidth.eval(), comp.par.Strokepulse.eval())

def ssize(comp):
	return pulsed(comp, comp.par.Strokesize.eval(), comp.par.Strokepulse.eval())

def travel(comp):
	return flow(comp, comp.par.Strokeoffset.eval(), comp.par.Strokeflow.eval())

def drawoff(comp):
	return flow(comp, comp.par.Drawoffset.eval(), comp.par.Drawflow.eval(), 1.0)

def wseed(comp):
	v, e = int(comp.par.Wobbleseed.eval()), comp.par.Wobbleevery.eval()
	return v if e == 'off' else v + 3 * (event(comp, e, False)[0] % 4096)

# Fill Amount
def amount(comp):
	a = comp.par.Fillamount.eval()
	mode = comp.par.Refill.eval()
	if mode == 'off':
		return a
	k, ph = event(comp, comp.par.Refillevery.eval(), mode == 'hit')
	x = min(ph / max(comp.par.Refilltime.eval(), 0.02), 1.0)
	m = comp.par.Refillmode.eval()
	if m == 'both':
		x = 1.0 - abs(2.0 * x - 1.0)
	elif m == 'empty':
		x = 1.0 - x
	return a * smooth(x)

def fillangle(comp):
	"""hacia dónde sube el nivel"""
	f = comp.par.Fillfrom.eval()
	return math.radians({'bottom': 90.0, 'top': -90.0, 'left': 0.0, 'right': 180.0}.get(f, comp.par.Fillangle.eval()))

def wavephase(comp):
	if comp.par.Fillwave.eval() <= 0.0 or not 0.0 < amount(comp) < 1.0:
		return 0.0
	return flow(comp, 0.0, comp.par.Fillwaveflow.eval())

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
		s = min(st_size(comp), 1.0)
		f = min(s * (w - 4) / ink[0], s * (h - 4) / ink[1])
		f = float('%.6g' % f)          # la precisión con que se guarda: al reabrir, la misma letra y el mismo Pack
		t.par.fontsizex = f
		t.par.trackingx = float('%.6g' % (tr * f))
		vals = (0.5 * ink[0] * f / h / s, 0.5 * ink[1] * f / h / s)
	for i, v in enumerate(vals):
		if str(meta[i, 1]) != '%.5f' % v:
			meta[i, 1] = '%.5f' % v

def extent(comp):
	"""medio ancho y medio alto de la forma, en altos de lienzo"""
	W, H = canvas(comp)
	s = st_size(comp)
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
	if t == 'pack':
		return 'pack'
	return {'contour': 'rows', 'spine': 'spine'}.get(comp.par[F + 'layout'].eval(), '') if t == 'symbols' else ''

def edge_needed(comp):
	p = comp.par
	if not p.Stroke.eval():
		return False
	if p.Strokestyle.eval() in ('dashed', 'symbols') or am(comp).modded(comp, 'Drawend') or am(comp).modded(comp, 'Drawstart'):
		return True
	return raw(comp, 'Drawend') - raw(comp, 'Drawstart') < 1.0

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

def write_rows(rows, S, i):
	"""caminos de la capa i: puntos a poly; a chains, por fila, (distancia al borde, longitud, cerrado, nº de filas) y 16 círculos
	que envuelven cada tramo (así el shader descarta de golpe los que no llegan al píxel)"""
	r0, poly, ch = ROWS_EDGE + i * ROWS, S['poly'], S['chains']
	ch[r0:r0 + ROWS] = 0.0
	rows = rows[:ROWS]
	ch[r0, 0, 3] = len(rows)
	for r, (L, closed, z, s) in enumerate(rows):
		t = np.linspace(0.0, s[-1], PN)
		q = np.stack([np.interp(t, s, z[:, 0]), np.interp(t, s, z[:, 1])], 1)
		poly[r0 + r, :, :2], poly[r0 + r, :, 2] = q, s[-1]
		ch[r0 + r, 0, :3] = (L, s[-1], float(closed))
		for c in range(16):
			p = q[c * 511 // 16:(c + 1) * 511 // 16 + 2]
			m = (p.min(0) + p.max(0)) / 2.0
			ch[r0 + r, 1 + c, :3] = (m[0], m[1], float(np.hypot(*(p - m).T).max()))

def _arc(z):
	return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(z, axis=0).T))])

def _trace(sk):
	"""esqueleto de 1 px → tramos [nudo inicial, nudo final, puntos] entre extremos y cruces; un anillo suelto da nudos None"""
	P = set(zip(*[v.tolist() for v in np.nonzero(sk)]))
	def nb(p):
		y, x = p
		o = [q for q in ((y, x + 1), (y + 1, x), (y, x - 1), (y - 1, x)) if q in P]
		for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):          # en diagonal, solo si no hay paso recto
			if (y + a, x + b) in P and (y + a, x) not in P and (y, x + b) not in P:
				o.append((y + a, x + b))
		return o
	N = {p: nb(p) for p in P}
	nodes = [p for p in P if len(N[p]) != 2]
	seen, out = set(), []
	for n in sorted(nodes):
		for q in N[n]:
			if (n, q) in seen:
				continue
			path, a, b = [n, q], n, q
			while len(N[b]) == 2:
				c = N[b][0] if N[b][0] != a else N[b][1]
				path.append(c)
				a, b = b, c
			seen.update(((n, q), (b, a)))
			out.append([n, b, path])
	used = set(p for e in out for p in e[2])
	for p in sorted(P):
		if p in used or len(N[p]) != 2:
			continue
		path, a, b = [p, N[p][0]], p, N[p][0]
		while b != p:
			c = N[b][0] if N[b][0] != a else N[b][1]
			path.append(c)
			a, b = b, c
		used.update(path)
		out.append([None, None, path])
	return out

def spine(a, k):
	"""líneas por el centro del trazo de la forma: [(0, cerrada, puntos en px, longitudes)], de izquierda a derecha"""
	st = 2 if min(a.shape[:2]) > 300 else 1
	d = np.pad(a[::st, ::st, 0], 1, constant_values=-1.0)
	u = st / k                                     # px de salida por punto
	m = (d > 0).astype(np.uint8)
	sk = cv2.ximgproc.thinning(m * 255)
	nc, lab = cv2.connectedComponents(m)
	H, W = d.shape
	def at(p):
		y, x = int(round(p[0])), int(round(p[1]))
		return float(d[y, x]) / u if 0 <= y < H and 0 <= x < W else -1.0
	groups = {}
	for e in _trace(sk):
		groups.setdefault(int(lab[e[2][0]]), []).append(e)
	res = []
	for g in range(1, nc):
		ys, xs = np.nonzero(lab == g)
		R = float(d[ys, xs].max()) / u
		if R < 1.5:
			continue
		E = groups.get(g, [])
		rad = lambda n: max(at(n), 1.0)
		# cruces muy juntos = uno solo
		par = {}
		def root(n):
			while par.get(n, n) != n:
				n = par[n]
			return n
		def degs():
			c = {}
			for e in E:
				if e[0] is not None:
					for n in (root(e[0]), root(e[1])):
						c[n] = c.get(n, 0) + 1
			return c
		for _ in range(2):
			c, keep = degs(), []
			for e in E:
				if e[0] is not None and c[root(e[0])] > 1 and c[root(e[1])] > 1 and root(e[0]) != root(e[1]) and len(e[2]) < 0.6 * rad(e[0]):
					par[root(e[0])] = root(e[1])
				else:
					keep.append(e)
			E, c = keep, degs()
			# las ramitas que van a las esquinas del trazo, fuera
			E = [e for e in E if e[0] is None or not (min(c.get(root(e[0]), 0), c.get(root(e[1]), 0)) == 1 and
				max(c.get(root(e[0]), 0), c.get(root(e[1]), 0)) > 1 and
				_arc(np.array(e[2], float))[-1] < 1.5 * max(rad(e[0]), rad(e[1])))]
		c = degs()
		# en cada cruce se unen los dos tramos más enfrentados
		ends = {}
		for i, e in enumerate(E):
			if e[0] is not None:
				for w in (0, 1):
					q = np.array(e[2] if w == 0 else e[2][::-1], float)
					v = q[min(int(rad(e[w]) * 1.2) + 3, len(q) - 1)] - q[0]
					ends.setdefault(root(e[w]), []).append((i, w, v / max(np.hypot(*v), 1e-6)))
		link = {}
		for L in ends.values():
			pr = sorted((float(np.dot(p[2], q[2])), p[:2], q[:2]) for x, p in enumerate(L) for q in L[x + 1:])
			for dt, p, q in pr:
				if dt < (-0.5 if len(L) > 2 else 2.0) and p not in link and q not in link:
					link[p], link[q] = q, p
		paths, done = [], set()
		def walk(i, w):
			z, a0 = [], (i, w)
			while True:
				done.add(i)
				q = E[i][2] if w == 0 else E[i][2][::-1]
				z += q if not z else q[1:]
				last = (i, 1 - w)
				nx = link.get(last)
				if nx is None or nx[0] in done:
					return z, a0, last, nx is not None and nx == a0
				i, w = nx
		for only_free in (True, False):
			for i, e in enumerate(E):
				if i in done:
					continue
				if e[0] is None:
					done.add(i)
					paths.append((e[2], True, False, False))
					continue
				for w in (0, 1):
					if i not in done and (not only_free or (i, w) not in link):
						z, p, q, cl = walk(i, w)
						free = lambda t: c.get(root(E[t[0]][t[1]]), 0) == 1
						paths.append((z, cl, free(p), free(q)))
		got = []
		for z, closed, f0, f1 in paths:
			z = np.array(z, float)
			if len(z) < 4:
				continue
			n = max(int(0.5 * R), 3)
			ker = np.hanning(2 * n + 3)[1:-1]
			ker /= ker.sum()
			if closed:
				z = z[:-1]
				n = min(n, len(z) - 1)
				ker = np.hanning(2 * n + 3)[1:-1]
				ker /= ker.sum()
				q = np.concatenate([z[-n:], z, z[:n]])
			else:
				n = min(n, len(z) - 1)
				ker = np.hanning(2 * n + 3)[1:-1]
				ker /= ker.sum()
				q = np.concatenate([2 * z[0] - z[n:0:-1], z, 2 * z[-1] - z[-2:-n - 2:-1]])
			z = np.stack([np.convolve(q[:, j], ker, 'valid') for j in (0, 1)], 1)
			if closed:
				z = np.concatenate([z, z[:1]])
			else:                                   # hasta el final del trazo
				for w, fr in ((0, f0), (1, f1)):
					if fr:
						q = z if w else z[::-1]
						v = q[-1] - q[max(len(q) - 1 - max(int(0.7 * R), 3), 0)]
						v /= max(np.hypot(*v), 1e-6)
						t = 0
						while t < 2.5 * R and at(q[-1] + v * (t + 1)) > 0:
							t += 1
						if t:
							q = np.concatenate([q, q[-1] + v * np.arange(1, t + 1)[:, None]])
						z = q if w else q[::-1]
			got.append((z, closed))
		if sum(_arc(z)[-1] for z, _ in got) < 1.2 * R:          # compacta (círculo, cuadrado): su eje más largo
			o = np.array([ys.mean(), xs.mean()])
			w, v = np.linalg.eigh(np.cov(np.stack([ys, xs])) + np.eye(2) * 1e-6)
			v = v[:, 1] if w[1] > 1.15 * w[0] else np.array([0.0, 1.0])
			ext = []
			for sg in (-1, 1):
				t = 0
				while at(o + v * sg * (t + 1)) > 0:
					t += 1
				ext.append(o + v * sg * t)
			got = [(np.linspace(ext[0], ext[1], 64), False)]
		got.sort(key=lambda t: -_arc(t[0])[-1])
		for z, closed in got:
			q = np.stack([((z[:, 1] - 1) * st + 0.5) / k, ((z[:, 0] - 1) * st + 0.5) / k], 1)
			if closed:
				q = q[:-1]
				if np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]) > 0:
					q = q[::-1]
				q = np.roll(q, -int(np.argmax(q[:, 1])), 0)
				q = np.concatenate([q, q[:1]])
			else:                                   # empieza arriba; si va en horizontal, a la izquierda
				v = q[-1] - q[0]
				if (v[1] > 0 if abs(v[1]) > 0.3 * abs(v[0]) else v[0] < 0):
					q = q[::-1]
			s = _arc(q)
			if s[-1] > 2.0:
				res.append((float(xs.mean()), (0.0, closed, q, s)))
	res.sort(key=lambda t: t[0])
	return [t[1] for t in res]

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
			key.append((i, m, round(q('margin') * U, 3), round(q('maxsize') * U, 3), round(q('minsize') * U, 3), int(q('seed')) + shuffled(comp) % 88))
		elif m == 'spine':
			key.append((i, m))
		elif m:
			key.append((i, m, round(q('margin') * U, 3), round(max(max(q('spacing') * U, 4.0) * (1.0 - q('overlap')), 2.0), 3)))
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
		S['parts'], S['hold'] = {}, {}
	parts, old = {}, S.get('parts', {})
	poly = S.get('poly')
	if poly is None:
		poly = S['poly'] = np.zeros((ROWS_EDGE + 4 * ROWS, PN, 4), np.float32)
		S['pack'] = np.zeros((4, PACK_N, 4), np.float32)
		S['chains'] = np.zeros((ROWS_EDGE + 4 * ROWS, 17, 4), np.float32)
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
			hold = S['hold']                       # colocaciones ya calculadas: Shuffle da vueltas a 8
			if t not in hold:
				cs = pack(a[..., 0] - t[2], k, max(t[3], t[4]) * 0.5, max(t[4] * 0.5, 1.5), t[5])
				if len(hold) >= 16:
					hold.pop(next(iter(hold)))
				hold[t] = (cs, pack_map(cs, k, shape))
			cs, cm = hold[t]
			S['pack'][slot - 1] = 0.0
			if cs:
				S['pack'][slot - 1, :len(cs), :3] = cs
			S['layers'][..., slot - 1] = cm
			S['n%d' % slot] = len(cs)
		elif t[1] == 'spine':
			write_rows(spine(a, k), S, slot - 1)
		else:
			loops, L, top = [], t[2] + t[3] * 0.5, float(a[..., 0].max())
			while L < top and len(loops) < ROWS and L < 9e3:
				loops += [(L, True, z, s) for z, s, _ in level_loops(a, k, L, 0.45 * t[3] if loops else 0.0)]
				L += t[3]
			write_rows(loops, S, slot - 1)
	S.update(src=src, key=key, parts=parts, shape=shape)
	for n in ('layer_map', 'edge_map', 'poly', 'pack_data', 'chains'):
		comp.op(n).cook(force=True)
	S['cost'] = time.perf_counter() - now
	S['next'] = time.perf_counter() + (4.0 * S['cost'] if S['cost'] > 0.004 else 0.0)     # con entrada en movimiento, a saltos
'''

PEXEC = '''# Vuelve a encajar el texto cuando cambia algo que le afecta.
NAMES = ('Text', 'Font', 'Typeface', 'Tracking', 'Size', 'Source', 'Outres', 'Outsize1', 'Outsize2', 'Audio')

def fit():
	c = me.parent()
	if c.par.Source.eval() == 'text':
		c.op('util').module.fit_text(c)

def onValueChange(par, prev):
	if par.name in NAMES or (par.name[:1] == 'M' and par.name[1:2].isdigit() and par.name[2:] in ('target', 'src', 'min', 'max')):
		if par.name[2:] in ('target', 'src'):
			u = me.parent().op('util').module
			u.SL.val = u._slots(me.parent())
		fit()
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	c = me.parent()
	if par.name == 'Resync':
		if c.par.Sync.eval() == 'timeline':
			c.op('libclock').module.resync()
		else:
			c.op('beat_speed').par.resetpulse.pulse()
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
uniform vec4 uH1; uniform vec4 uH2; uniform vec4 uH3; uniform vec4 uH4;   // Bend, Bend Size, Tint, Size Follows Shape Width
uniform vec4 uL1; uniform vec4 uL2; uniform vec4 uL3; uniform vec4 uL4;   // Symbol, Symbol Size, Size Random, Layout
uniform vec4 uQ1; uniform vec4 uQ2; uniform vec4 uQ3; uniform vec4 uQ4;   // Symbol Rotate (rad), Rotate Random, Seed, At the Edge
uniform vec4 uV1; uniform vec4 uV2; uniform vec4 uV3; uniform vec4 uV4;   // Gap, Image, Image Fit, Image Scale
uniform vec4 uM1; uniform vec4 uM2; uniform vec4 uM3; uniform vec4 uM4;   // Border Width
uniform vec4 uO1; uniform vec4 uO2; uniform vec4 uO3; uniform vec4 uO4;   // Border Color
uniform vec4 uP1; uniform vec4 uP2; uniform vec4 uP3; uniform vec4 uP4;   // Overlap, Size Wave, Waves, fase
uniform vec4 uR1; uniform vec4 uR2; uniform vec4 uR3; uniform vec4 uR4;   // Second Color
uniform vec4 uSp;   // Second Color de los símbolos del trazo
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
uniform vec4 uG;    // movimiento sobre la forma ya medida: escala, giro (rad), Position X, Position Y
uniform vec4 uN;    // Fill Amount, desde (0-4 dirección, 5 centro, 6 borde, 7 azar), ángulo (rad), 1 = pieza a pieza
uniform vec4 uNb;   // Softness, Wave, Wave Length, fase de la ola
uniform vec4 uNc;   // Fill Stroke Too, semilla, Trim
uniform vec4 uBg;
out vec4 fragColor;
const float PI = 3.14159265, TAU = 6.2831853;
const float PN = 512.0;

//GEOM
float gD, gMax, gU;     // distancia al borde, profundidad máxima (px), px de salida por px de 1080
vec2 gP, gN, gExt;      // posición desde el centro de la forma, dirección hacia dentro, medio tamaño (px)

float gZ = 1.0;         // px de pantalla por px de la forma
float AA(float x) { return clamp(x * gZ + 0.5, 0.0, 1.0); }

vec4 Pre(vec4 c) { return vec4(c.rgb * c.a, c.a); }

// color del punto p (px desde el centro de la forma) a distancia d del borde; rnd = azar de la pieza
vec4 PaintAt(vec4 B, vec4 a, vec4 b, vec2 p, float d, float rnd) {
	int m = int(B.x + 0.5);
	if (m == 0) return Pre(a);
	if (m == 4) return Pre(mix(a, b, rnd));
	if (m == 5) return Pre(rnd < 0.5 ? a : b);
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
void Under(inout vec4 dst, vec4 src) { dst += src * (1.0 - dst.a); }       // de delante hacia atrás
float Alt(vec4 B, int i, float rnd) { return B.x > 4.5 ? float(i & 1) : rnd; }

float Noise(vec2 p, int s) {
	ivec2 i = ivec2(floor(p));
	vec2 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(mix(Rn(i, s), Rn(i + ivec2(1, 0), s), f.x), mix(Rn(i + ivec2(0, 1), s), Rn(i + ivec2(1, 1), s), f.x), f.y) * 2.0 - 1.0;
}

// orden de llenado del punto p: x = 0 (primero) .. 1 (último), y = px que ocupa ese recorrido
vec2 Order(vec2 p, float d) {
	int m = int(uN.y + 0.5);
	if (m == 5) { float R = max(length(gExt), 1.0); return vec2(length(p) / R, R); }
	if (m == 6) { float R = max(gMax, 1.0); return vec2(clamp(d / R, 0.0, 1.0), R); }
	float L = max(uNb.z * gU, 4.0);
	if (m == 7) return vec2(clamp(Noise(p / L * 3.0 + 50.0, int(uNc.y + 0.5)) * 0.62 + 0.5, 0.0, 1.0), L * 0.4);
	vec2 n = vec2(cos(uN.z), sin(uN.z));
	float R = 2.0 * max(dot(abs(n), gExt), 1.0), v = dot(p, vec2(-n.y, n.x)) / L;
	float w = uNb.y * gU * (0.7 * sin(TAU * (v + uNb.w)) + 0.3 * sin(TAU * (v * 1.7 - uNb.w)));
	return vec2(dot(p, n) / R + 0.5 + w / R, R);
}
// lo que se ve del punto
float Level(vec2 p, float d) {
	if (uN.x >= 0.9999) return 1.0;
	if (uN.x <= 0.0001) return 0.0;
	vec2 o = Order(p, d);
	int m = int(uN.y + 0.5);
	float sf = max(uNb.x * gU, 1.0 / gZ), mg = (0.5 * sf + (m < 5 ? uNb.y * gU : 0.0) + 1.0) / o.y;
	return clamp((mix(-mg, 1.0 + mg, uN.x) - o.x) * o.y / sf + 0.5, 0.0, 1.0);
}
// tamaño de una pieza entera con centro en p: crece al llegarle el nivel
float Grow(vec2 p, float d, float rnd) {
	if (uN.w < 0.5 || uN.x >= 0.9999) return 1.0;
	if (uN.x <= 0.0001) return 0.0;
	float t = uN.y > 6.5 ? rnd : clamp(Order(p, d).x, 0.0, 1.0);
	float k = clamp((uN.x * 1.15 - t) / 0.15, 0.0, 1.0);
	return k * k * (3.0 - 2.0 * k);
}

vec4 Tex(int which, vec2 uv, float pxPerTexel) {
	float lod = max(-log2(max(pxPerTexel * gZ, 1e-4)), 0.0);
	return which == 0 ? textureLod(sTD2DInputs[2], uv, lod) : textureLod(sTD2DInputs[3], uv, lod);
}
vec2 TexRes(int which) { return which == 0 ? uTD2DInfos[2].res.zw : uTD2DInfos[3].res.zw; }

float Bolt(vec2 p) {
	const vec2 v[6] = vec2[6](vec2(0.2, 1.0), vec2(-0.6, -0.12), vec2(-0.05, -0.12), vec2(-0.2, -1.0), vec2(0.6, 0.16), vec2(0.05, 0.16));
	float d = 1e9, s = 1.0;
	for (int i = 0, j = 5; i < 6; j = i, i++) {
		d = min(d, Seg(p, v[i], v[j]));
		vec2 e = v[j] - v[i], w = p - v[i];
		bvec3 c = bvec3(p.y >= v[i].y, p.y < v[j].y, e.x * w.y > e.y * w.x);
		if (all(c) || all(not(c))) s = -s;
	}
	return s * d;
}
float Wave2(float x, float c) { return (abs(fract(x / (2.0 * c)) - 0.5) - 0.25) * 2.0 * c; }     // > 0 en un tramo c de cada dos

const int KIN = 28;                                    // desde aquí: Input 2, Input 3, Mix
float SymReach(int kind) { return kind >= KIN ? 1.35 : 1.15; }

float SymD(int k, vec2 p) {
	vec2 a = abs(p);
	if (k == 0) return length(p) - 1.0;
	if (k == 1) return Box(p, vec2(0.76));
	if (k == 2) return Star(p + vec2(0.0, 0.1), 3.0, 0.5, 1.0);
	if (k == 3) return (a.x / 0.72 + a.y - 1.0) * 0.584;
	if (k == 4) return Star(p, 6.0, 0.8660254, 1.0);
	if (k == 5) return Star(p, 5.0, 0.42, 1.0);
	if (k == 6) return Star(p, 4.0, 0.3, 1.0);
	if (k == 7) return Star(p, 12.0, 0.72, 1.0);
	if (k == 8) return (length(p) - 0.72 - 0.28 * cos(5.0 * atan(p.x, p.y))) * 0.65;
	if (k == 9) return Heart(p / 1.6 + vec2(0.0, 0.55)) * 1.6;
	if (k == 10) { if (a.y > a.x) a = a.yx; return Box(a, vec2(0.92, 0.3)); }
	if (k == 11) return min(Box(p, vec2(0.17, 0.96)), min(Box(Rot(p, PI / 3.0), vec2(0.17, 0.96)), Box(Rot(p, -PI / 3.0), vec2(0.17, 0.96))));
	if (k == 12) return abs(length(p) - 0.78) - 0.22;
	if (k == 13) return max(Box(p, vec2(0.76)), -Box(p, vec2(0.48)));
	if (k == 14) return length(vec2(p.x - clamp(p.x, -0.55, 0.55), p.y)) - 0.45;
	if (k == 15) { p.y += 0.45; return max(length(p) - 1.0, -p.y); }
	if (k == 16) { p += 0.55; return max(length(p) - 1.45, max(-p.x, -p.y)); }
	if (k == 17) return max(length(p) - 1.0, 0.82 - length(p - vec2(0.45, 0.0)));
	if (k == 18) {
		vec2 q = vec2(a.x, p.y + 0.42);
		float b = 0.4085, c = 0.9128, h = 1.42, t = dot(q, vec2(-b, c));
		return t < 0.0 ? length(q) - 0.58 : (t > c * h ? length(q - vec2(0.0, h)) : dot(q, vec2(c, b)) - 0.58);
	}
	if (k == 19) return length(vec2(a.x + 0.75, a.y)) - 1.25;
	if (k == 20) return min(Box(p + vec2(0.4, 0.0), vec2(0.5, 0.2)), max(-p.x - 0.02, dot(vec2(p.x - 0.97, a.y), vec2(0.593, 0.805))));
	if (k == 21) return Seg(vec2(p.x, a.y), vec2(0.5, 0.0), vec2(-0.25, 0.7)) - 0.22;
	if (k == 22) return Bolt(p);
	if (k == 23) return Box(vec2(p.x + 0.055 * sin(p.y * 24.8), p.y + 0.055 * sin(p.x * 24.8)), vec2(0.76)) * 0.6;
	if (k == 26) return length(p) - 1.0;
	return Box(p, vec2(0.76));
}

// un símbolo de radio r (px) visto desde q (px desde su centro, ya girado); pc = segundo color de los que llevan dibujo
// bw, bc = grosor (px) y color del borde, hacia dentro: no cambia el tamaño ni pisa a la pieza vecina
vec4 Sym(int kind, vec2 q, float r, vec4 paint, vec4 pc, bool tint, float rnd, float bw, vec4 bc) {
	if (r < 0.3) return vec4(0.0);
	if (kind >= KIN) {
		int w = kind == KIN ? 0 : (kind == KIN + 1 ? 1 : (rnd < 0.5 ? 0 : 1));
		vec2 ir = TexRes(w);
		if (ir.x > 2.5) {
			vec4 b = texelFetch(sTD2DInputs[9], ivec2(w, 0), 0);
			vec2 h = ir / max(ir.x, ir.y) * r * 0.9, uv = q / h * 0.5 + 0.5;
			float k = 2.0 * h.x / ir.x, c;             // px por punto de la imagen
			if (uNc.z > 0.5 && b.w > 0.5) {            // solo la zona con dibujo, a la medida de los demás símbolos
				k = 1.08 * r / b.z;
				uv = (b.xy + q / k) / ir;
				vec2 e = (0.5 - abs(uv - 0.5)) * ir * k;
				c = AA(min(e.x, e.y));
			} else c = AA(-Box(q, h));
			if (c <= 0.0) return vec4(0.0);
			vec4 t = Tex(w, clamp(uv, 0.0, 1.0), k) * c;
			return tint ? paint * t.a : t;
		}
		kind = 0;                                      // sin cable: un punto
	}
	vec2 p = q / r;
	float d = SymD(kind, p);
	if (kind >= 24) {
		float m;
		if (kind == 24) {
			float x = AA(Wave2(p.x, 0.38) * r), y = AA(Wave2(p.y, 0.38) * r);
			m = x * y + (1.0 - x) * (1.0 - y);
		} else if (kind == 25) m = AA(Wave2(p.y, 0.304) * r);
		else if (kind == 26) m = AA(Wave2(length(p) + 0.1, 0.2) * r);
		else m = AA((length(mod(p + 0.76, 0.5067) - 0.2533) - 0.15) * r);
		paint = mix(paint, Pre(pc), m);
	}
	if (bw > 0.0) paint = mix(paint, Pre(bc), AA(d * r + bw) * min(bw, 1.0));
	return paint * AA(-d * r) * min(r, 1.0);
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
	float c0 = AA((h - e) / g) * k;
	float c1 = AA((h - (S - e)) / g) * k;
	bool odd = mod(i, 2.0) > 0.5;
	return odd ? vec2(c1, c0) : vec2(c0, c1);
}

vec2 PathT(int row, float s, bool closed) {
	if (closed) return PolyT(row, s);
	float e = 1.5 / (PN - 1.0);
	vec2 t = Poly(row, min(s + e, 1.0)).xy - Poly(row, max(s - e, 0.0)).xy;
	return t / max(length(t), 1e-4);
}

// piezas a lo largo de los caminos de la capa (Follow Contour, Center Line). De la última a la primera: la de delante tapa
vec4 Chain(int li, vec4 B, vec4 D, vec4 H, vec4 L, vec4 Q, vec4 O, vec4 ca, vec4 cb, vec4 pc, vec2 px, float bw, vec4 bc) {
	bool spine = L.w > 2.5, follow = spine && H.w > 0.5, tint = H.z > 0.5;
	float S = max(D.x * gU, 4.0), Sp = max(S * (1.0 - O.x), 1.0);
	float base = (follow ? gMax : 0.5 * S) * L.y;
	int kind = int(L.x + 0.5), sd = int(Q.z + 0.5), r0 = 64 + 128 * li;
	float reach = base * SymReach(kind) + 2.0;
	vec4 col = vec4(0.0);
	for (int row = int(texelFetch(sTD2DInputs[8], ivec2(0, r0), 0).w + 0.5) - 1; row >= 0; row--) {
		vec4 head = texelFetch(sTD2DInputs[8], ivec2(0, r0 + row), 0);
		if (!spine && abs(gD - head.x) > reach) continue;          // toda la fila está a la misma distancia del borde
		bool closed = head.z > 0.5;
		float n = max(floor(head.y / Sp + 0.5), 1.0), f0 = D.z + 0.5, f = fract(f0);
		for (int c = 15; c >= 0; c--) {
			vec4 b = texelFetch(sTD2DInputs[8], ivec2(1 + c, r0 + row), 0);
			if (distance(px, b.xy) > b.z + reach) continue;
			int lo = max(int(ceil(float(c) / 16.0 * n - f)), 0), hi = min(int(ceil(float(c + 1) / 16.0 * n - f)), int(n)) - 1;
			for (int m = hi; m >= lo; m--) {
				float s = (float(m) + f) / n;
				vec2 q = px - Poly(r0 + row, s).xy;
				if (dot(q, q) > reach * reach) continue;
				int k = int(mod(float(m) - floor(f0), n));
				ivec2 h = ivec2(k, row);
				float dc = FieldAt(px - q).x;
				float r = (follow ? max(dc, 0.0) * L.y : base) * (1.0 - L.z * Rn(h, sd + 3));
				r *= 1.0 - O.y * (0.5 + 0.5 * cos(TAU * (O.z * s - O.w)));
				if (!closed) r *= clamp(min(s, 1.0 - s) * n * 2.0, 0.0, 1.0);      // en las puntas nacen y desaparecen
				r *= Grow(gP - q, dc, Rn(h, sd + 7));
				vec2 t = PathT(r0 + row, s, closed);
				float a = atan(t.y, t.x) + Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
				Under(col, Sym(kind, Rot(q, -a), r, PaintAt(B, ca, cb, gP - q, dc, Alt(B, k, Rn(h, sd + 5))), pc, tint, Rn(h, sd + 6), bw, bc));
				if (col.a > 0.998) return col;
			}
		}
	}
	return col;
}

vec4 Symbols(int li, vec4 A, vec4 B, vec4 D, vec4 E, vec4 H, vec4 L, vec4 Q, vec4 O, vec4 ca, vec4 cb, vec4 pc, vec2 px, float bw, vec4 bc) {
	if (L.w > 1.5) return Chain(li, B, D, H, L, Q, O, ca, cb, pc, px, bw, bc);
	float S = max(D.x * gU, 4.0), Sp = max(S * (1.0 - O.x), 1.0), mg = A.z * gU;
	int kind = int(L.x + 0.5), sd = int(Q.z + 0.5);
	bool tint = H.z > 0.5;
	vec4 col = vec4(0.0);
	vec2 p = Rot(gP, -E.x) / Sp - vec2(D.z, 0.0);
	ivec2 i0 = ivec2(floor(p));
	// cuántas vecinas pueden llegar al píxel
	float jit = L.w > 0.5 ? 0.4 * E.w * 1.0 : 0.0, sr = SymReach(kind);
	float rm = min(0.5 * S * L.y, (7.5 - jit) * Sp / sr - 2.0);
	int nb = clamp(int(ceil((rm * sr + 2.0) / Sp + 0.5 + jit)) - 1, 0, 7);
	for (int y = nb; y >= -nb; y--) for (int x = nb; x >= -nb; x--) {
		ivec2 h = i0 + ivec2(x, y);
		vec2 j = L.w > 0.5 ? (vec2(Rn(h, sd + 1), Rn(h, sd + 2)) - 0.5) * 0.8 * E.w : vec2(0.0);
		vec2 q = Rot(p - vec2(h) - 0.5 - j, E.x) * Sp;     // px desde el centro del símbolo, en ejes de la pantalla
		float r = rm * (1.0 - L.z * Rn(h, sd + 3));
		if (dot(q, q) > (r * sr + 2.0) * (r * sr + 2.0)) continue;
		float dc = FieldAt(px - q).x;
		if (Q.w > 1.5) { if (dc <= mg) continue; }         // entero si su centro está dentro
		else if (Q.w > 0.5) {                            // encogido hasta caber; si queda muy pequeño, fuera
			float r2 = min(r, dc - mg);
			if (r2 < 0.3 * r) continue;
			r = r2;
		}
		r *= Grow(gP - q, dc, Rn(h, sd + 7));
		float a = Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
		Under(col, Sym(kind, Rot(q, -a), r, PaintAt(B, ca, cb, gP - q, dc, Alt(B, h.x + h.y, Rn(h, sd + 5))), pc, tint, Rn(h, sd + 6), bw, bc));
		if (col.a > 0.998) return col;
	}
	return col;
}

vec4 Pack(int li, vec4 B, vec4 H, vec4 L, vec4 Q, vec4 V, vec4 ca, vec4 cb, vec4 pc, vec2 px, float bw, vec4 bc) {
	float v = texelFetch(sTD2DInputs[4], clamp(ivec2(px / uTDOutputInfo.res.zw * vec2(textureSize(sTD2DInputs[4], 0))), ivec2(0), textureSize(sTD2DInputs[4], 0) - 1), 0)[li];
	if (v < -0.5) return vec4(0.0);
	int id = int(v + 0.5), sd = int(Q.z + 0.5);
	vec4 c = texelFetch(sTD2DInputs[7], ivec2(id, li), 0);
	ivec2 h = ivec2(id, 77);
	float a = Q.x + Q.y * TAU * (Rn(h, sd + 4) - 0.5);
	float dc = FieldAt(c.xy).x;
	float r = max(c.z - 0.5 * V.x * gU, 0.0) * L.y * Grow(c.xy - px + gP, dc, Rn(h, sd + 7));
	return Sym(int(L.x + 0.5), Rot(px - c.xy, -a), r, PaintAt(B, ca, cb, c.xy - px + gP, dc, Alt(B, id, Rn(h, sd + 5))), pc, H.z > 0.5, Rn(h, sd + 6), bw, bc);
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
	vec2 q = Rot(bv, E.x) * S;                         // hacia el centro de la celda
	float dc = max(FieldAt(px + q).x, 0.0), k = Grow(gP + q, dc, Rn(best, sd + 7));
	if (k <= 0.0) return vec4(0.0);
	float g = 0.5 * V.x * gU + (1.0 - k) * 0.6 * S;
	float c = g > 0.0 ? AA(e * S - g) : 1.0;
	vec4 paint = PaintAt(B, ca, cb, gP + q, dc, Rn(best, sd + 5));
	if (bw > 0.0) {                                    // también donde la forma corta la celda
		float in_ = min(e * S - g, gD - A.z * gU);
		paint = mix(paint, Pre(bc), AA(bw - in_) * min(bw, 1.0));
	}
	return paint * c;
}

vec4 Image(vec4 D, vec4 E, vec4 V, vec4 ca) {
	int w = int(V.y + 0.5), fit = int(V.z + 0.5);
	vec2 ir = TexRes(w);
	if (ir.x < 2.5) return Pre(ca);                    // sin cable: Color A
	vec2 b = 2.0 * gExt;
	vec2 k = b / ir;
	vec2 sz = (fit == 0 ? ir * max(k.x, k.y) : (fit == 2 ? b : ir * min(k.x, k.y))) * max(V.w, 0.01);
	vec2 q = Rot(gP, -E.x);
	vec2 uv = q / sz + 0.5;
	float c = 1.0;
	if (fit == 3) uv = fract(uv - vec2(D.z, 0.0));
	else c = AA(-Box(q, 0.5 * sz));
	return Tex(w, clamp(uv, 0.0, 1.0), sz.x / ir.x) * c;
}

vec4 Layer(int li, vec4 A, vec4 B, vec4 D, vec4 E, vec4 H, vec4 L, vec4 Q, vec4 V, vec4 O, vec4 ca, vec4 cb, vec4 pc, vec2 px, float bw, vec4 bc) {
	if (A.x < 0.5) return vec4(0.0);
	bool over = Q.w > 1.5 && A.x > 3.5 && A.x < 5.5;     // Go Over the Edge: las piezas no se cortan
	float cov = (over ? 1.0 : AA(gD - A.z * gU)) * A.y;
	if (uN.w < 0.5 || A.x < 3.5 || A.x > 6.5) cov *= Level(gP, gD);     // Color, Contour, Lines e Image siempre se cortan al nivel
	if (cov <= 0.0) return vec4(0.0);
	if (A.x < 1.5) return Paint(B, ca, cb) * cov;
	if (A.x > 6.5) return Image(D, E, V, ca) * cov;
	if (A.x > 5.5) return Cells(A, B, D, E, Q, V, ca, cb, px, bw, bc) * cov;
	if (A.x > 4.5) return Pack(li, B, H, L, Q, V, ca, cb, pc, px, bw, bc) * cov;
	if (A.x > 3.5) return Symbols(li, A, B, D, E, H, L, Q, O, ca, cb, pc, px, bw, bc) * cov;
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


void main() {
	vec2 res = uTDOutputInfo.res.zw;
	// del píxel de la salida al punto de la forma ya medida
	gZ = max(uG.x, 1e-3);
	vec2 px = Rot(vUV.st * res - 0.5 * res * (1.0 + uG.zw), -uG.y) / gZ + 0.5 * res * (1.0 + uT.xy);
	if (uG.x < 1e-3 || any(lessThan(px, vec2(0.0))) || any(greaterThanEqual(px, res))) {
		fragColor = TDOutputSwizzle(Pre(uBg));
		return;
	}
	vec4 fd = FieldAt(px);
	fd.x = textureLod(sTD2DInputs[0], px / res, 0.0).x;
	gU = min(res.x, res.y) / 1080.0;
	gD = fd.x;
	gMax = min(texelFetch(sTD2DInputs[1], ivec2(0), 0).x, 1e4);
	gP = px - 0.5 * res * (1.0 + uT.xy);
	gExt = uT.zw * res.y;
	vec2 v = (px - fd.yz) * sign(gD);
	gN = length(v) > 1e-3 ? normalize(v) : vec2(0.0);
	vec4 col = Pre(uBg);
	Over(col, Layer(0, uA1, uB1, uD1, uE1, uH1, uL1, uQ1, uV1, uP1, uJ1, uK1, uR1, px, uM1.x * gU, uO1));
	Over(col, Layer(1, uA2, uB2, uD2, uE2, uH2, uL2, uQ2, uV2, uP2, uJ2, uK2, uR2, px, uM2.x * gU, uO2));
	Over(col, Layer(2, uA3, uB3, uD3, uE3, uH3, uL3, uQ3, uV3, uP3, uJ3, uK3, uR3, px, uM3.x * gU, uO3));
	Over(col, Layer(3, uA4, uB4, uD4, uE4, uH4, uL4, uQ4, uV4, uP4, uJ4, uK4, uR4, px, uM4.x * gU, uO4));
	int style = int(uS.w + 0.5);
	float lv = uNc.x > 0.5 ? Level(gP, gD) : 1.0;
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
					Over(sc, Sym(int(uX.w + 0.5), Rot(px - c, -a), r, Pre(uSc), uSp, uY.w > 0.5, Rn(ivec2(int(mod(k, n)), row), 9), uSm.x * gU, uSo));
				}
				Over(col, sc * lv);
			}
		} else if (uS.y > 0.0) {
			float h = 0.5 * uS.y * gU, gap = style == 1 ? 0.5 * uW.x * gU + h : 0.0;
			float tt = gap + h;
			float x = gD - (uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? tt : -tt)) + wob;
			float c = AA(h - abs(abs(x) - gap)) * clamp(2.0 * h, 0.0, 1.0);
			if (style == 2) {
				if (row < 0) c = 0.0;
				else if (uX.y < 1.0) {
					float f = fract(arc / sp - uX.z);
					c *= AA((0.5 * uX.y - abs(f - 0.5)) * sp) * min(uX.y * sp, 1.0);
				}
			}
			if (len < 1.0) {
				float f = fract(arc / total - from);
				float e = f < len ? min(f, len - f) : -min(f - len, 1.0 - f);
				c *= row < 0 || len <= 0.0 ? 0.0 : AA(e * total);
			}
			Over(col, Pre(uSc) * c * lv);
		}
	}
	fragColor = TDOutputSwizzle(col);
}
'''

BOXES = '''// fillGEN: dónde hay dibujo en in2 (píxel 0) e in3 (píxel 1). xy = centro, z = radio que lo envuelve (px de la entrada), w = 1 si
// sobra margen. Con el radio, un símbolo que gira no cambia de tamaño.
out vec4 fragColor;
const int N = 96;
float Al(int w, vec2 uv, float lod) { return w == 0 ? textureLod(sTD2DInputs[0], uv, lod).a : textureLod(sTD2DInputs[1], uv, lod).a; }
void main() {
	int w = int(gl_FragCoord.x);
	vec2 ir = w == 0 ? uTD2DInfos[0].res.zw : uTD2DInfos[1].res.zw;
	fragColor = vec4(0.0);
	if (ir.x < 2.5) return;
	float lod = max(log2(max(ir.x, ir.y) / float(N)), 0.0);
	vec2 lo = vec2(1e9), hi = vec2(-1e9);
	for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
		vec2 uv = (vec2(x, y) + 0.5) / float(N);
		if (Al(w, uv, lod) > 0.04) { lo = min(lo, uv); hi = max(hi, uv); }
	}
	if (hi.x < lo.x) return;
	vec2 cell = 0.5 * ir / float(N);
	vec2 c = 0.5 * (lo + hi) * ir;
	float R = 0.0;
	for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
		vec2 uv = (vec2(x, y) + 0.5) / float(N);
		if (Al(w, uv, lod) > 0.04) R = max(R, distance(uv * ir, c));
	}
	bool full = all(greaterThan(hi - lo, vec2(0.97)));
	fragColor = vec4(c, max(R + 0.5 * length(cell), 1.0), full ? 0.0 : 1.0);
}
'''

OUTMASK = '''// fillGEN: máscara de la forma, con el mismo movimiento que la imagen.
uniform vec4 uT;    // Position X, Position Y medidas
uniform vec4 uG;    // escala, giro (rad), Position X, Position Y
out vec4 fragColor;
void main() {
	vec2 res = uTDOutputInfo.res.zw;
	float z = max(uG.x, 1e-3), c = cos(uG.y), s = sin(uG.y);
	vec2 o = vUV.st * res - 0.5 * res * (1.0 + uG.zw);
	vec2 px = vec2(c * o.x + s * o.y, -s * o.x + c * o.y) / z + 0.5 * res * (1.0 + uT.xy);
	float m = 0.0;
	if (uG.x >= 1e-3 && all(greaterThanEqual(px, vec2(0.0))) && all(lessThan(px, res)))
		m = clamp(textureLod(sTD2DInputs[0], px / res, 0.0).x * z + 0.5, 0.0, 1.0);
	fragColor = TDOutputSwizzle(vec4(m));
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

LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''

AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''

amd = code('audiomod', AUDIOMOD, 1050, 475)        # antes que nada: util lee por él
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
	('uT', (U + 'st_size(parent())', 'math.radians(' + U + "raw(parent(), 'Rotate'))", U + "raw(parent(), 'Posx')", U + "raw(parent(), 'Posy')")),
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
for n_, key_, y_ in (('layer_map', 'layers', -400), ('edge_map', 'edge', -525), ('poly', 'poly', -650), ('pack_data', 'pack', -775),
					 ('chains', 'chains', -900)):
	o = make(scriptTOP, n_, 400, y_)
	d = code(n_ + '_script', SCRIPT % key_, 575, y_)
	d.dock = o
	for q in list(o.docked):
		if q is not d:
			q.destroy()
	setpar(o, 'callbacks', n_ + '_script')
	maps.append(o)
bx_ = glsl('symbol_box', BOXES, 200, -400, extra, [], 'rgba32float')      # 2 × 1: zona con dibujo de in2 e in3
for n_, v_ in (('resolutionw', 2), ('resolutionh', 1)):
	getattr(bx_.par, n_).mode = ParMode.CONSTANT
	setpar(bx_, n_, v_)
setpar(bx_, 'inputfiltertype', 'mipmap')
dp = make(analyzeTOP, 'depth_max', 600, -125)
connect(dp, 0, fl)
setpar(dp, 'op', 'maximum')
setpar(dp, 'analyzechannel', 'independent')
POS0 = (U + "raw(parent(), 'Posx')", U + "raw(parent(), 'Posy')")
MOV = ('uG', (U + 'z(parent())', U + 'rot(parent())', P + 'Posx', P + 'Posy'))
L_ = lambda fn, i: U + '%s(parent(), %d)' % (fn, i)
unis = [MOV, ('uT', POS0 + ( U + 'extent(parent())[0]', U + 'extent(parent())[1]'))]
for i in range(1, 5):
	F = 'F%d' % i
	unis += [
		('uA%d' % i, (L_('ltype', i), L_('lopacity', i), P + F + 'margin',
					  'int(%s%salternate)' % (P, F))),
		('uB%d' % i, (idx(F + 'colormode', GRADS), rad(F + 'gradangle'), P + F + 'gradrepeat', L_('lgrad', i))),
		('uD%d' % i, (P + F + 'spacing', L_('lwidth', i), L_('loffset', i), idx(F + 'pattern', PATS))),
		('uE%d' % i, (L_('langle', i), P + F + 'waveamount', P + F + 'wavelength', P + F + 'irregular')),
		('uH%d' % i, (P + F + 'bend', P + F + 'bendsize', 'int(%s%stint)' % (P, F), 'int(%s%sfollow)' % (P, F))),
		('uP%d' % i, (P + F + 'overlap', P + F + 'sizewave', P + F + 'sizewaves', L_('lwave', i))), ('uR%d' % i, four(F + 'patcolor')),
		('uJ%d' % i, four(F + 'colora')),
		('uL%d' % i, (idx(F + 'symbol', SYMS), L_('lsize', i), P + F + 'sizerandom', idx(F + 'layout', LAYS))),
		('uQ%d' % i, (L_('lrotate', i), P + F + 'rotaterandom', L_('lseed', i), idx(F + 'edge', EDGES))),
		('uV%d' % i, (L_('lgap', i), "int(%s%simagefrom.eval() == 'in3')" % (P, F), idx(F + 'fit', FITS), L_('lscale', i))), ('uK%d' % i, four(F + 'colorb')),
		('uM%d' % i, (P + F + 'border',)), ('uO%d' % i, four(F + 'bordercolor')),
	]
unis += [
	('uS', ('int(' + P + 'Stroke)', U + 'swidth(parent())', idx('Strokealign', ['center', 'inside', 'outside']),
			idx('Strokestyle', STYLES))),
	('uSc', four('Strokecolor')),
	('uW', (P + 'Strokegap', P + 'Wobble', P + 'Wobblesize', U + 'wseed(parent())')),
	('uX', (P + 'Strokespacing', P + 'Dashlength', U + 'travel(parent())', idx('Strokesymbol', SYMS))),
	('uY', (U + 'ssize(parent())', rad('Strokerotate'), 'int(' + P + 'Strokefollow)', 'int(' + P + 'Stroketint)')),
	('uSm', (P + 'Symborder',)), ('uSo', four('Symbordercolor')), ('uSp', four('Strokepattern')),
	('uZ', (P + 'Drawstart', P + 'Drawend', U + 'drawoff(parent())', 'int(' + U + 'edge_needed(parent()))')),
	('uN', (U + 'amount(parent())', idx('Fillfrom', FROM), U + 'fillangle(parent())', "int(parent().par.Fillpieces.eval() == 'pieces')")),
	('uNb', (P + 'Fillsoft', P + 'Fillwave', P + 'Fillwavelength', U + 'wavephase(parent())')),
	('uNc', ('int(' + P + 'Fillstroke)', U + 'shuffled(parent())', 'int(' + P + 'Trimsymbols)')),
	('uBg', four('Bgcolor')),
]
fg = glsl('fill', FILL.replace('//GEOM', GEOM), 800, 0, [fl, dp] + extra + maps + [bx_], unis, 'rgba8fixed', glslmultiTOP)
setpar(fg, 'inputfiltertype', 'mipmap')
om = glsl('mask_out', OUTMASK, 800, -250, [fl], [MOV, ('uT', POS0)], 'rgba8fixed')
setpar(om, 'inputfiltertype', 'linear')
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
for n_, v_ in (('op', '..'), ('pars', '*'), ('valuechange', True), ('onpulse', True), ('custom', True), ('builtin', False),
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
# reloj
def chop_in(dst, k_, src):
	if not dst.inputConnectors[k_].connections:
		dst.inputConnectors[k_].connect(src)
br = make(constantCHOP, 'beat_rate', 0, 600)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, 600)
chop_in(bs, 0, br)
code('libclock', LIBCLOCK, 525, 725)
bl = make(constantCHOP, 'beat_lib', 175, 725)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', 350, 600)
chop_in(bw, 0, bs)
chop_in(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, 600)
chop_in(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

# audio y Modulate. Fuera: lo que obliga a rehacer texto o piezas en CPU y los ajustes del propio movimiento
TGT = [(n.lower(), l, n) for n, l in (('Size', 'Shape · Size'), ('Rotate', 'Shape · Rotate'), ('Fillamount', 'Fill Amount · Fill Amount'),
	('F2size', 'Fill 2 · Symbol Size'), ('F2width', 'Fill 2 · Line Width'), ('Strokewidth', 'Stroke · Width'), ('Posx', 'Shape · Position X'),
	('Posy', 'Shape · Position Y'))]
OUT_ = ['Tracking', 'Strokeflow', 'Drawflow', 'Fillwaveflow', 'Refilltime'] + ['F%d%s' % (i, n) for i in range(1, 5)
	for n in ('maxsize', 'minsize', 'flow', 'gradflow', 'spin', 'sizewaveflow')]
amd.module.install(comp, {'auto_targets': True, 'input': 'in4', 'targets': TGT, 'int_ok': ('Sides',), 'no_pages': ('Motion',),
	'no_pars': OUT_, 'defaults': ['size', 'rotate', 'fillamount', 'f2size', 'f2width', 'strokewidth'], 'pos': (0, 1000)})
util_ = comp.op('util').module
util_.SL.val = util_._slots(comp)
try:
	order = ['Shape', 'Fill 1', 'Fill 2', 'Fill 3', 'Fill 4', 'Stroke', 'Fill Amount', 'Motion', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)

comp.par.opviewer = './out1'
comp.viewer = True
comp.op('util').module.fit_text(comp)
print('build5: hecho')

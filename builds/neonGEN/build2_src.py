# neonGEN — build2: color, halo y pared (fase 2). Ejecutar DENTRO del COMP tras build1. Idempotente; respeta los valores.
#
#   render1 (16f) → glow_near → glow_wide → glow_spill (Blur TOP con pre-shrink) → comp (GLSL Multi: pared + halo + tubos)
#   → over1 (sobre la fuente atenuada) → null_out → out1. El color de cada tubo se elige en el vertex shader.

comp = me.parent()
VERSION = '0.2.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
TUBE_V = r'''__TUBE_V__'''
TUBE_P = r'''__TUBE_P__'''
COMP_P = r'''__COMP_P__'''

PALETTES = [('single', 'Single Color'), ('red', 'Neon Red'), ('blue', 'Argon Blue'), ('pink', 'Pink'), ('green', 'Green'),
			('yellow', 'Yellow'), ('turquoise', 'Turquoise'), ('violet', 'Violet'), ('warm', 'Warm White'), ('cool', 'Cool White'),
			('classic', 'Classic Mix'), ('custom', 'Custom')]
PATTERNS = [('letter', 'Per Letter / Shape'), ('tube', 'Per Tube'), ('gradient', 'Gradient'), ('random', 'Random')]
WALLS = [('off', 'Off (transparent)'), ('flat', 'Flat'), ('brick', 'Brick'), ('concrete', 'Concrete')]

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = par.create(optype, name)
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
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.default = default
	if new:
		p.val = default
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	ps = pg.appendRGB(name, label=label) if p0 is None else list(p0.tuplet)
	for p, v in zip(ps, vals):
		p.default = v
		if p0 is None:
			p.val = v

pg = page('Color')
menu(pg, 'Palette', 'Palette', PALETTES, 'single')
menu(pg, 'Pattern', 'Pattern', PATTERNS, 'letter')
num(pg, 'i', 'Colorcount', 'Custom Colors', 3, 1, 4, (True, True))
for k, v in ((2, (0.10, 0.36, 1.0)), (3, (1.0, 0.74, 0.08)), (4, (0.12, 1.0, 0.36))):
	rgb(pg, 'Color%d' % k, 'Color %d' % k, v)
pg.sort('Palette', 'Pattern', 'Colorcount', 'Color', 'Color2', 'Color3', 'Color4', 'Brightness')
comp.par.Pattern.enableExpr = "me.par.Palette in ('classic', 'custom')"
comp.par.Colorr.label = 'Color'
for n_ in ('Colorr', 'Colorg', 'Colorb'):
	getattr(comp.par, n_).enableExpr = "me.par.Palette in ('single', 'custom')"
for n_ in ['Colorcount'] + ['Color%d%s' % (k, c) for k in (2, 3, 4) for c in 'rgb']:
	getattr(comp.par, n_).enableExpr = "me.par.Palette == 'custom'"

pg = page('Glow')
num(pg, 'f', 'Glowamount', 'Glow Amount', 0.8, 0.0, 3.0, (True, False))
num(pg, 'f', 'Glowsize', 'Glow Size (px)', 12.0, 1.0, 60.0, (True, False))
num(pg, 'f', 'Haloamount', 'Halo Amount', 0.4, 0.0, 3.0, (True, False))
num(pg, 'f', 'Halosize', 'Halo Size (px)', 48.0, 4.0, 200.0, (True, False))

pg = page('Wall')
menu(pg, 'Wall', 'Wall', WALLS, 'off')
rgb(pg, 'Wallcolor', 'Wall Color', (0.42, 0.24, 0.19))
num(pg, 'f', 'Ambient', 'Ambient Light', 0.18, 0.0, 1.0, (True, False))
num(pg, 'f', 'Spill', 'Light Spill', 2.0, 0.0, 4.0, (True, False))
num(pg, 'f', 'Bricksize', 'Brick Size (px)', 90.0, 20.0, 300.0, (True, False))
num(pg, 'f', 'Relief', 'Relief', 0.6, 0.0, 1.0, (True, True))
for n_ in ('Wallcolorr', 'Wallcolorg', 'Wallcolorb', 'Ambient', 'Spill', 'Relief'):
	getattr(comp.par, n_).enableExpr = "me.par.Wall != 'off'"
comp.par.Bricksize.enableExpr = "me.par.Wall == 'brick'"
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Color', 'Glow', 'Wall', 'Preview', 'About')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

code('engine', ENGINE, 0, 400)
code('ctl', CTL, 175, 400)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('tube_pixel', TUBE_P, 700, 500, 'glsl')
code('comp_pixel', COMP_P, 875, 500, 'glsl')

P = 'parent().par.'

def vecs(o, items):
	o.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(o, 'vec%dname' % i, uname)
		for cn, e in zip('xyzw', exprs):
			setexpr(o, 'vec%dvalue%s' % (i, cn), e)

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

def col(n):
	return (P + n + 'r', P + n + 'g', P + n + 'b')

vecs(comp.op('tube_mat'), (
	('uRes', ("op('in1').width", "op('in1').height", "float(op('n_data')['npts'])")),
	('uTube', (P + 'Width',)),
	('uCol', ('1', '1', '1', P + 'Brightness')),
	('uCore', (P + 'Coresize', P + 'Corewhite')),
	('uPal', (idx('Palette', PALETTES), idx('Pattern', PATTERNS), P + 'Colorcount')),
	('uC0', col('Color')), ('uC1', col('Color2')), ('uC2', col('Color3')), ('uC3', col('Color4')),
))

rd = comp.op('render1')
setpar(rd, 'format', 'rgba16float')

H = "op('in1').height / 720.0"
prev = rd
# (nombre, pre-shrink, radio en px a 720 de alto, x)
for name, shrink, radius, x in (('glow_near', 2, P + 'Glowsize', 700), ('glow_wide', 4, P + 'Halosize', 875),
								('glow_spill', 8, P + 'Halosize * 2.5', 1050)):
	b = make(blurTOP, name, x, -300)
	connect(b, 0, prev)
	setpar(b, 'preshrink', shrink)
	setpar(b, 'format', 'rgba16float')
	setexpr(b, 'size', 'max(1, int({} * {} / {}))'.format(radius, H, shrink))
	prev = b

c = make(glslmultiTOP, 'comp', 875, -125)
for d in list(c.docked):
	if d.name != 'comp_pixel':
		d.destroy()
setpar(c, 'pixeldat', 'comp_pixel')
for i, n_ in enumerate(('render1', 'glow_near', 'glow_wide', 'glow_spill')):
	connect(c, i, comp.op(n_))
setpar(c, 'outputresolution', 'custom')
setexpr(c, 'resolutionw', "op('in1').width")
setexpr(c, 'resolutionh', "op('in1').height")
setpar(c, 'format', 'rgba8fixed')
# el halo de un tubo fino se diluye con el radio: la ganancia lo compensa (radio / grosor)
vecs(c, (
	('uGlow', ('{0}Glowamount * (0.6 + 1.2 * {0}Glowsize / max({0}Width, 1))'.format(P),
			   '{0}Haloamount * (0.6 + 0.9 * {0}Halosize / max({0}Width, 1))'.format(P),
			   '{0}Spill * (0.6 + 1.2 * {0}Halosize / max({0}Width, 1))'.format(P), P + 'Ambient')),
	('uWall', (idx('Wall', WALLS), P + 'Bricksize', P + 'Relief')),
	('uWallCol', col('Wallcolor')),
	('uRes', ("op('in1').width", "op('in1').height")),
))

ov = comp.op('over1')
ov.inputConnectors[0].disconnect()
ov.inputConnectors[1].disconnect()
ov.inputConnectors[0].connect(comp.op('src_dim'))      # la fuente atenuada, por encima de la pared
ov.inputConnectors[1].connect(c)
ov.nodeX, ov.nodeY = 1225, -125
comp.op('null_out').nodeX = 1400
comp.op('out1').nodeX = 1575

mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
mod.retrace(comp)
print('build2: hecho')

# garlandGEN — build2: render en GPU (fase 2). Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) tras build1. Idempotente.
#
#   ctl.publish() → bulb_data (1024 × 12) y cable_data (1024 × 128), Script TOP 32f, solo al cambiar el trazado
#   cable_geo (Rectangle instanciado: una instancia = un tramo) + cable_mat (cápsula en px, sin cámara)
#   bulb_geo  (Rectangle instanciado: una instancia = una bombilla) + bulb_mat (SDF: casquillo, cristal, núcleo, glow)
#   render1 (Render TOP, premultiplicado, fondo alpha 0) → over2 (sobre trace + fuente atenuada) → null_out → out1
#   Las bombillas dibujan encima del cable (drawpriority). Todos los ajustes visuales son uniforms: no recalculan nada.

comp = me.parent()
VERSION = '0.2.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
PREVIEW = r'''__PREVIEW__'''
DATA_CB = r'''__DATA_CB__'''
CABLE_V = r'''__CABLE_V__'''
CABLE_P = r'''__CABLE_P__'''
BULB_V = r'''__BULB_V__'''
BULB_P = r'''__BULB_P__'''

SHAPES = [('globe', 'Globe'), ('mini', 'Mini'), ('candle', 'Candle'), ('drop', 'Drop'), ('cone', 'Cone (C9)'),
		  ('star', 'Star'), ('square', 'Square LED'), ('diamond', 'Diamond'), ('mixed', 'Mixed')]
PALETTES = [('warm', 'Warm White'), ('cool', 'Cool White'), ('white', 'White'), ('silver', 'Silver'),
			('classic', 'Classic Multicolor'), ('pastel', 'Pastel'), ('custom', 'Custom')]
PATTERNS = [('random', 'Random'), ('sequence', 'Sequence'), ('strand', 'Per Strand'), ('gradient', 'Gradient')]
ORIENTS = [('hang', 'Hang (gravity)'), ('normal', 'Outward'), ('along', 'Along Path'), ('random', 'Random')]
CUSTOM = [(1.0, 0.10, 0.08), (0.10, 0.90, 0.20), (0.15, 0.30, 1.0), (1.0, 0.80, 0.10), (1.0, 0.20, 0.85), (0.10, 0.90, 1.0)]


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

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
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

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		p.min = p.normMin = 0.0
		p.max = p.normMax = 1.0
		if new:
			p.val = v
	return ps[0]

def enable(p, expr):
	for sub in p.tuplet:
		sub.enableExpr = expr

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------
for old in ('Showcable', 'Showbulbs', 'Bulbsize'):          # la vista previa 2D de la fase 1 ya no dibuja luces
	p = getattr(comp.par, old, None)
	if p is not None:
		try:
			p.destroy()
		except Exception as e:
			print('build2: AVISO, no pude quitar', old, e)

pg = page('Lights')
num(pg, 'f', 'Size', 'Size (px)', 14.0, 2.0, 80.0, (True, False))
num(pg, 'f', 'Sizevar', 'Size Variation', 0.15, 0.0, 1.0, (True, True))
menu(pg, 'Shape', 'Shape', [s[0] for s in SHAPES], [s[1] for s in SHAPES], 'globe')
menu(pg, 'Orient', 'Orientation', [s[0] for s in ORIENTS], [s[1] for s in ORIENTS], 'hang')
toggle(pg, 'Socket', 'Socket', True)
rgb(pg, 'Socketcolor', 'Socket Color', (0.05, 0.22, 0.10))
enable(comp.par.Socketcolorr, 'me.par.Socket')

pg = page('Color')
menu(pg, 'Palette', 'Palette', [s[0] for s in PALETTES], [s[1] for s in PALETTES], 'classic')
menu(pg, 'Pattern', 'Pattern', [s[0] for s in PATTERNS], [s[1] for s in PATTERNS], 'random')
num(pg, 'i', 'Colorcount', 'Custom Colors', 3, 1, 6, (True, True))
for k in range(6):
	rgb(pg, 'Color%d' % (k + 1), 'Color %d' % (k + 1), CUSTOM[k])
num(pg, 'f', 'Saturation', 'Saturation', 1.0, 0.0, 1.0, (True, False))
num(pg, 'f', 'Brightness', 'Brightness', 1.0, 0.0, 2.0, (True, False))
for nm in ['Colorcount'] + ['Color%d' % (k + 1) + 'r' for k in range(6)]:
	getattr(comp.par, nm).enableExpr = "me.par.Palette == 'custom'"

pg = page('Glow')
num(pg, 'f', 'Glowsize', 'Glow Size', 2.5, 0.0, 8.0, (True, False))
num(pg, 'f', 'Glowamount', 'Glow Amount', 0.8, 0.0, 2.0, (True, False))
num(pg, 'f', 'Corewhite', 'Core White', 0.6, 0.0, 1.0, (True, True))
num(pg, 'f', 'Glass', 'Glass Highlight', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Offlevel', 'Unlit Glass', 0.12, 0.0, 1.0, (True, True))

pg = page('Cable')
num(pg, 'f', 'Cablewidth', 'Cable Width (px)', 3.0, 0.5, 30.0, (True, False))
rgb(pg, 'Cablecolor', 'Cable Color', (0.04, 0.28, 0.10))
num(pg, 'f', 'Cableopacity', 'Cable Opacity', 1.0, 0.0, 1.0, (True, True))
for nm, d in (('Sag', 0.2), ('Sagvar', 0.3), ('Gravity', 0.0), ('Follow', 0.0), ('Linksag', 0.35), ('Segments', 8)):
	pass

pg = page('Preview')
num(pg, 'f', 'Sourceopacity', 'Source Opacity', 0.15, 0.0, 1.0, (True, True))
comp.par.Sourceopacity.default = 0.15
comp.par.Showtrace.default = False
comp.par.Showtrace.val = False

try:
	order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Código, datos y render
# ---------------------------------------------------------------------------------------------------------------
code('engine', ENGINE, 0, 400)
code('ctl', CTL, 0, 250)
code('preview_cb', PREVIEW, 175, 150)
code('data_cb', DATA_CB, 175, 500)
for n_, t_, x_ in (('cable_vertex', CABLE_V, 350), ('cable_pixel', CABLE_P, 525), ('bulb_vertex', BULB_V, 700), ('bulb_pixel', BULB_P, 875)):
	code(n_, t_, x_, 650, 'glsl')

nd = make(constantCHOP, 'n_data', 350, 500)
setpar(nd, 'const0name', 'nbulbs')
setpar(nd, 'const1name', 'ncable')

for name, x in (('bulb_data', 350), ('cable_data', 525)):
	st = make(scriptTOP, name, x, 350)
	setpar(st, 'callbacks', 'data_cb')
	setpar(st, 'outputresolution', 'custom')
	setpar(st, 'resolutionw', 1024)
	setpar(st, 'resolutionh', 12 if name == 'bulb_data' else 128)
	setpar(st, 'format', 'rgba32float')
	setpar(st, 'inputfiltertype', 'nearest')
	st.viewer = False

P = 'parent().par.'
RES = ("op('in1').width", "op('in1').height")

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)
		setpar(m, 'sampler%dfilter' % i, 'nearest')

def undock(o, keep):
	for d in list(o.docked):
		if d not in keep:
			d.destroy()

def idx(par, names):
	return '{!r}.index({}{}.eval())'.format(names, P, par)

def mat(name, vdat, pdat, x):
	m = make(glslMAT, name, x, 200)
	setpar(m, 'vdat', vdat)
	setpar(m, 'pdat', pdat)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'depthtest', False)
	setpar(m, 'depthwriting', False)
	setpar(m, 'cullface', 'neither')
	return m

def geo(name, matname, count_expr, prio, x):
	g = make(geometryCOMP, name, x, 50)
	for o in list(g.children):
		if o.name != 'quad':
			o.destroy()
	q = make(rectangleSOP, 'quad', 0, 0, parent=g)
	setpar(q, 'sizex', 1.0)
	setpar(q, 'sizey', 1.0)
	q.render = q.display = True
	setpar(g, 'material', matname)
	setpar(g, 'instancing', True)
	setpar(g, 'instancecountmode', 'manual')
	setexpr(g, 'numinstances', count_expr)
	setpar(g, 'drawpriority', prio)
	return g

cm = mat('cable_mat', 'cable_vertex', 'cable_pixel', 350)
samplers(cm, [('sCable', 'cable_data')])
uniforms(cm, [
	('uRes', RES),
	('uCab', (P + 'Cablewidth', "max(float(op('n_data')['ncable']) - 1, 0)")),
	('uCabCol', (P + 'Cablecolorr', P + 'Cablecolorg', P + 'Cablecolorb', P + 'Cableopacity')),
])
undock(cm, [])
bm = mat('bulb_mat', 'bulb_vertex', 'bulb_pixel', 700)
samplers(bm, [('sA', 'bulb_data'), ('sB', 'bulb_data')])
uniforms(bm, [
	('uRes', RES + ("op('n_data')['nbulbs']",)),
	('uL1', (P + 'Size', P + 'Sizevar', P + 'Glowsize', idx('Orient', [s[0] for s in ORIENTS]))),
	('uL2', ('math.radians(' + P + 'Gravity)', idx('Shape', [s[0] for s in SHAPES]), idx('Palette', [s[0] for s in PALETTES]),
			 idx('Pattern', [s[0] for s in PATTERNS]))),
	('uL3', (P + 'Colorcount', P + 'Brightness', P + 'Seed', P + 'Saturation')),
] + [('uC%d' % k, (P + 'Color%dr' % (k + 1), P + 'Color%dg' % (k + 1), P + 'Color%db' % (k + 1), '1')) for k in range(6)] + [
	('uGlow', (P + 'Glowamount', P + 'Corewhite', P + 'Glass', P + 'Offlevel')),
	('uSock', (P + 'Socketcolorr', P + 'Socketcolorg', P + 'Socketcolorb', 'int(' + P + 'Socket)')),
])
cg = geo('cable_geo', 'cable_mat', "max(int(op('n_data')['ncable']) - 1, 1)", 1, 350)
bg = geo('bulb_geo', 'bulb_mat', "max(int(op('n_data')['nbulbs']), 1)", 0, 700)

cam = make(cameraCOMP, 'cam1', 875, 0)
rd = make(renderTOP, 'render1', 1050, 0)
setpar(rd, 'geometry', 'cable_geo bulb_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'antialias', 'aa1')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])

ov2 = make(compositeTOP, 'over2', 1225, 0)
setpar(ov2, 'operand', 'over')
connect(ov2, 0, rd)
connect(ov2, 1, comp.op('over1'))
connect(comp.op('null_out'), 0, ov2)
comp.op('null_out').nodeX = 1400
comp.op('out1').nodeX = 1575
comp.op('over1').nodeX = 1050
comp.op('over1').nodeY = -250

print('build2: hecho')
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
try:
	mod.retrace(comp)
except Exception as e:
	print('build2: AVISO, primer trazado:', e)

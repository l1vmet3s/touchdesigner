# garlandGEN — build7: realismo (bombillas, luz y cable), con lo aprendido en neonGEN. Ejecutar DENTRO del COMP tras
# build6. Idempotente; respeta los valores.
#
#   render1 (16f, 2 buffers: lo que se ve / la luz emitida) → render_emit → glow_near → glow_wide → glow_spill
#   comp (GLSL Multi: pared + halo + guirnalda) → over2 (guía y fuente encima) → null_out → out1

comp = me.parent()
VERSION = '1.1.0'

ENGINE = r'''__ENGINE__'''
BULB_V = r'''__BULB_V__'''
BULB_P = r'''__BULB_P__'''
CABLE_V = r'''__CABLE_V__'''
CABLE_P = r'''__CABLE_P__'''
COMP_P = r'''__COMP_P__'''

FINISHES = [('clear', 'Clear (filament)'), ('frosted', 'Frosted'), ('led', 'LED')]
WALLS = [('off', 'Off (transparent)'), ('flat', 'Flat'), ('brick', 'Brick'), ('concrete', 'Concrete')]
P = 'parent().par.'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.val = val

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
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

def num(pg, name, label, default, lo, hi, clamp=(False, False)):
	p, new = _get(name, lambda: pg.appendFloat(name, label=label))
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default

pg = page('Lights')
menu(pg, 'Finish', 'Bulb Finish', FINISHES, 'clear')
num(pg, 'Tilt', 'Tilt Jitter', 0.35, 0.0, 1.5, (True, False))
pg = page('Glow')
num(pg, 'Haloamount', 'Halo Amount', 0.5, 0.0, 3.0, (True, False))
num(pg, 'Halosize', 'Halo Size (px)', 48.0, 4.0, 200.0, (True, False))
pg = page('Wall')
menu(pg, 'Wall', 'Wall', WALLS, 'off')
if getattr(comp.par, 'Wallcolorr', None) is None:
	for p, v in zip(pg.appendRGB('Wallcolor', label='Wall Color'), (0.42, 0.24, 0.19)):
		p.default = p.val = v
num(pg, 'Ambient', 'Ambient Light', 0.18, 0.0, 1.0, (True, False))
num(pg, 'Spill', 'Light Spill', 2.0, 0.0, 4.0, (True, False))
num(pg, 'Bricksize', 'Brick Size (px)', 90.0, 20.0, 300.0, (True, False))
num(pg, 'Relief', 'Relief', 0.6, 0.0, 1.0, (True, True))
for n_ in ('Wallcolorr', 'Wallcolorg', 'Wallcolorb', 'Ambient', 'Spill', 'Relief'):
	getattr(comp.par, n_).enableExpr = "me.par.Wall != 'off'"
comp.par.Bricksize.enableExpr = "me.par.Wall == 'brick'"
order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Wall', 'Animate', 'Hits', 'Audio', 'Modulate', 'Preview', 'About']
have = [x.name for x in comp.customPages]
comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

comp.op('engine').text = ENGINE
for name, txt in (('bulb_vertex', BULB_V), ('bulb_pixel', BULB_P), ('cable_vertex', CABLE_V), ('cable_pixel', CABLE_P)):
	comp.op(name).text = txt
d = make(textDAT, 'comp_pixel', 875, 500)
d.par.language = 'glsl'
d.text = COMP_P

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

def add_vec(o, name, exprs):
	names = [o.par['vec%dname' % i].eval() for i in range(o.seq.vec.numBlocks)]
	if name in names:
		i = names.index(name)
	else:
		i = len(names) if names != [''] else 0
		o.seq.vec.numBlocks = i + 1
		setpar(o, 'vec%dname' % i, name)
	for cn, e in zip('xyzw', exprs):
		setexpr(o, 'vec%dvalue%s' % (i, cn), e)

add_vec(comp.op('bulb_mat'), 'uReal', (P + 'Tilt', idx('Finish', FINISHES)))

rd = comp.op('render1')
setpar(rd, 'format', 'rgba16float')
setpar(rd, 'numcolorbufs', 2)
setpar(rd, 'allowbufblending', True)

em = make(renderselectTOP, 'render_emit', 1050, -300)
setpar(em, 'top', 'render1')
setpar(em, 'bufferindex', 1)

prev = em
# (nombre, pre-shrink, radio en px, x)
for name, shrink, radius, x in (('glow_near', 2, P + 'Glowsize * ' + P + 'Size', 1225), ('glow_wide', 4, P + 'Halosize', 1400),
								('glow_spill', 8, P + 'Halosize * 2.5', 1575)):
	b = make(blurTOP, name, x, -300)
	connect(b, 0, prev)
	setpar(b, 'preshrink', shrink)
	setpar(b, 'format', 'rgba16float')
	setexpr(b, 'size', 'max(1, int({} / {}))'.format(radius, shrink))
	prev = b

c = make(glslmultiTOP, 'comp', 1225, -125)
for o in list(c.docked):
	if o.name != 'comp_pixel':
		o.destroy()
setpar(c, 'pixeldat', 'comp_pixel')
for i, n_ in enumerate(('render1', 'glow_near', 'glow_wide', 'glow_spill')):
	connect(c, i, comp.op(n_))
setpar(c, 'outputresolution', 'custom')
setexpr(c, 'resolutionw', "op('in1').width")
setexpr(c, 'resolutionh', "op('in1').height")
setpar(c, 'format', 'rgba8fixed')
# la luz de un punto se diluye con el radio del desenfoque: la ganancia lo compensa
add_vec(c, 'uGlow', ('{0}Glowamount * (0.4 + 0.45 * {0}Glowsize)'.format(P),
					 '{0}Haloamount * (0.8 + 0.45 * {0}Halosize / max({0}Size, 1))'.format(P),
					 '{0}Spill * (1.0 + 0.6 * {0}Halosize / max({0}Size, 1))'.format(P), P + 'Ambient'))
add_vec(c, 'uWall', (idx('Wall', WALLS), P + 'Bricksize', P + 'Relief'))
add_vec(c, 'uWallCol', (P + 'Wallcolorr', P + 'Wallcolorg', P + 'Wallcolorb'))
add_vec(c, 'uRes', ("op('in1').width", "op('in1').height"))

ov2 = comp.op('over2')
for ic in ov2.inputConnectors[:2]:
	ic.disconnect()
ov2.inputConnectors[0].connect(comp.op('over1'))       # guía y fuente atenuada, por encima de la pared
ov2.inputConnectors[1].connect(c)
ov2.nodeX, ov2.nodeY = 1400, 0
comp.op('over1').nodeY = -150
comp.op('null_out').nodeX = 1575
comp.op('out1').nodeX = 1750

comp.op('audiomod').module.route(comp)                 # Modulate sobre las expresiones nuevas
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
mod.retrace(comp)
print('build7: hecho')

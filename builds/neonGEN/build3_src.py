# neonGEN — build3: cortes, herrajes y doble línea (fase 3). Ejecutar DENTRO del COMP tras build2. Idempotente.
#
#   engine: parte los trazos en tubos (Tube Length / Gap), añade saltos pintados, electrodos, soportes y cables
#   → hw_data (Script TOP 1024 × 32) → hw_geo + hw_mat → render_hw → comp (bajo los tubos, fuera del halo)

comp = me.parent()
VERSION = '0.3.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
DATA_CB = r'''__DATA_CB__'''
TUBE_V = r'''__TUBE_V__'''
COMP_P = r'''__COMP_P__'''
HW_V = r'''__HW_V__'''
HW_P = r'''__HW_P__'''

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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

pg = page('Tubes')
num(pg, 'f', 'Tubelength', 'Tube Length (px, 0 = off)', 260.0, 0.0, 1200.0, (True, False))
num(pg, 'f', 'Gap', 'Cut Gap (px)', 18.0, 4.0, 80.0, (True, False))
menu(pg, 'Cutstyle', 'Cut Style', [('paint', 'Painted Black'), ('gap', 'Gap')], 'paint')
toggle(pg, 'Openloops', 'Open Closed Loops', True)
toggle(pg, 'Double', 'Double Line', False)
num(pg, 'f', 'Doublegap', 'Double Offset (px)', 20.0, 4.0, 80.0, (True, False))
toggle(pg, 'Doublecolor', 'Double Second Color', True)
for n_ in ('Doublegap', 'Doublecolor'):
	getattr(comp.par, n_).enableExpr = 'me.par.Double'

pg = page('Mount')
toggle(pg, 'Caps', 'Electrodes', True)
toggle(pg, 'Jumps', 'Painted Jumps', True)
num(pg, 'f', 'Maxjump', 'Max Jump (px)', 70.0, 0.0, 300.0, (True, False))
toggle(pg, 'Supports', 'Supports', True)
num(pg, 'f', 'Supportspacing', 'Support Spacing (px)', 140.0, 30.0, 600.0, (True, False))
menu(pg, 'Cables', 'Cables', [('off', 'Off'), ('links', 'Between Letters'), ('drop', 'To Floor'), ('both', 'Both')], 'links')
num(pg, 'f', 'Cablesag', 'Cable Sag', 0.25, 0.0, 1.0, (True, False))
num(pg, 'f', 'Cablewidth', 'Cable Width (px)', 3.0, 0.5, 20.0, (True, False))
comp.par.Maxjump.enableExpr = 'me.par.Jumps'
comp.par.Supportspacing.enableExpr = 'me.par.Supports'
comp.par.Cablesag.enableExpr = "me.par.Cables in ('links', 'both')"
comp.par.Cablewidth.enableExpr = "me.par.Cables != 'off'"
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Mount', 'Color', 'Glow', 'Wall', 'Preview', 'About')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

code('engine', ENGINE, 0, 400)
code('ctl', CTL, 175, 400)
code('data_cb', DATA_CB, 350, 500)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('comp_pixel', COMP_P, 875, 500, 'glsl')
code('hw_vertex', HW_V, 1050, 500, 'glsl')
code('hw_pixel', HW_P, 1225, 500, 'glsl')

P = 'parent().par.'
setpar(comp.op('n_data'), 'const1name', 'nhw')

st = make(scriptTOP, 'hw_data', 350, -450)
for d in list(st.docked):
	d.destroy()
setpar(st, 'callbacks', 'data_cb')
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1024), ('resolutionh', 32), ('format', 'rgba32float'),
			   ('inputfiltertype', 'nearest')):
	setpar(st, n_, v_)
st.viewer = False

m = make(glslMAT, 'hw_mat', 525, -450)
for d in list(m.docked):
	d.destroy()
for n_, v_ in (('vdat', 'hw_vertex'), ('pdat', 'hw_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
			   ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(m, n_, v_)
m.seq.sampler.numBlocks = 1
setpar(m, 'sampler0name', 'sHw')
setpar(m, 'sampler0top', 'hw_data')
setpar(m, 'sampler0filter', 'nearest')

def vecs(o, items):
	o.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(o, 'vec%dname' % i, uname)
		for cn, e in zip('xyzw', exprs):
			setexpr(o, 'vec%dvalue%s' % (i, cn), e)

vecs(m, (('uRes', ("op('in1').width", "op('in1').height", "float(op('n_data')['nhw'])")),
		 ('uHw', (P + 'Width', P + 'Cablewidth'))))

tm = comp.op('tube_mat')
names = [getattr(tm.par, 'vec%dname' % i).eval() for i in range(tm.seq.vec.numBlocks)]
i = names.index('uDouble') if 'uDouble' in names else tm.seq.vec.numBlocks
tm.seq.vec.numBlocks = max(i + 1, tm.seq.vec.numBlocks)
setpar(tm, 'vec%dname' % i, 'uDouble')
setexpr(tm, 'vec%dvaluex' % i, 'int(' + P + 'Doublecolor)')

g = make(geometryCOMP, 'hw_geo', 700, -450)
for o in list(g.children):
	if o.name != 'quad':
		o.destroy()
q = make(rectangleSOP, 'quad', 0, 0, parent=g)
setpar(q, 'sizex', 1.0)
setpar(q, 'sizey', 1.0)
q.render = q.display = True
setpar(g, 'material', 'hw_mat')
setpar(g, 'instancing', True)
setpar(g, 'instancecountmode', 'manual')
setexpr(g, 'numinstances', "max(int(op('n_data')['nhw']), 1)")

rd = make(renderTOP, 'render_hw', 875, -450)
for n_, v_ in (('geometry', 'hw_geo'), ('camera', 'cam1'), ('lights', ''), ('bgcolora', 0.0), ('antialias', 'aa1'),
			   ('outputresolution', 'custom')):
	setpar(rd, n_, v_)
setexpr(rd, 'resolutionw', "op('in1').width")
setexpr(rd, 'resolutionh', "op('in1').height")
c = comp.op('comp')
if len(c.inputConnectors[4].connections if len(c.inputConnectors) > 4 else []) == 0:
	rd.outputConnectors[0].connect(c)

mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, hw=None, tried=False)
mod.retrace(comp)
print('build3: hecho', [x.owner.name for cn in c.inputConnectors for x in cn.connections])

# neonGEN — build1: trazado y tubos encendidos (fase 1). Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente.
#
#   in1 (imagen) → ctl.retrace(): engine saca los trazos y los ordena → tube_data (Script TOP 1024 × 128, 32f)
#   tube_geo (Rectangle instanciado: una instancia = un tramo) + tube_mat (cápsula, mezcla por máximo)
#   render1 (fondo alpha 0) → over1 (sobre la fuente atenuada) → null_out → out1. Quieto no recalcula nada.

comp = me.parent()
VERSION = '0.1.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
WATCH = r'''__WATCH__'''
PEXEC = r'''__PEXEC__'''
DATA_CB = r'''__DATA_CB__'''
TUBE_V = r'''__TUBE_V__'''
TUBE_P = r'''__TUBE_P__'''


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------
pg = page('Trace')
menu(pg, 'Mode', 'Mode', [('silhouette', 'Silhouette'), ('edges', 'Edges'), ('centerline', 'Centerline'),
						  ('levels', 'Levels'), ('concentric', 'Concentric')], 'centerline')
menu(pg, 'Source', 'Source Channel', [('auto', 'Auto'), ('alpha', 'Alpha'), ('luma', 'Luma')], 'auto')
num(pg, 'f', 'Threshold', 'Threshold', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Invert', 'Invert', False)
num(pg, 'f', 'Blur', 'Blur (px)', 1.0, 0.0, 12.0, (True, False))
num(pg, 'i', 'Levels', 'Levels', 4, 2, 8, (True, True))
num(pg, 'i', 'Rings', 'Rings', 2, 1, 12, (True, True))
num(pg, 'f', 'Ringstep', 'Ring Step (px)', 28.0, 3.0, 120.0, (True, False))
num(pg, 'f', 'Edgelow', 'Edge Low', 0.15, 0.0, 1.0, (True, True))
num(pg, 'f', 'Edgehigh', 'Edge High', 0.4, 0.0, 1.0, (True, True))
num(pg, 'f', 'Minlen', 'Min Length (px)', 14.0, 0.0, 400.0, (True, False))
num(pg, 'f', 'Simplify', 'Simplify (px)', 2.0, 0.0, 20.0, (True, False))
num(pg, 'i', 'Smooth', 'Smooth', 3, 0, 5, (True, True))
num(pg, 'f', 'Cornerangle', 'Corner Angle', 60.0, 10.0, 170.0, (True, True))
num(pg, 'i', 'Traceres', 'Trace Resolution', 1024, 256, 2048, (True, True))
toggle(pg, 'Auto', 'Auto Retrace', True)
toggle(pg, 'Freeze', 'Freeze', False)
_get('Retrace', lambda: pg.appendPulse('Retrace', label='Retrace'))
p, _ = _get('Status', lambda: pg.appendStr('Status', label='Status'))
p.readOnly = True
comp.par.Threshold.enableExpr = "me.par.Mode != 'edges' and me.par.Mode != 'levels'"
comp.par.Levels.enableExpr = "me.par.Mode == 'levels'"
for n_ in ('Rings', 'Ringstep'):
	getattr(comp.par, n_).enableExpr = "me.par.Mode == 'concentric'"
for n_ in ('Edgelow', 'Edgehigh'):
	getattr(comp.par, n_).enableExpr = "me.par.Mode == 'edges'"

pg = page('Circuit')
menu(pg, 'Start', 'Start Point', [(n, n.title()) for n in ('topleft', 'top', 'topright', 'left', 'center', 'right',
	 'bottomleft', 'bottom', 'bottomright', 'random')], 'topleft')
menu(pg, 'Direction', 'Direction', [('cw', 'Clockwise'), ('ccw', 'Counter-clockwise')], 'cw')
num(pg, 'i', 'Seed', 'Seed', 1, 0, 9999, (True, False))

pg = page('Tubes')
num(pg, 'f', 'Width', 'Tube Width (px)', 11.0, 1.0, 40.0, (True, False))
num(pg, 'f', 'Coresize', 'Core Size', 0.45, 0.0, 1.0, (True, True))
num(pg, 'f', 'Corewhite', 'Core White', 0.85, 0.0, 1.0, (True, True))

pg = page('Color')
p0 = getattr(comp.par, 'Colorr', None)
ps = pg.appendRGB('Color', label='Color') if p0 is None else list(p0.tuplet)
for p, v in zip(ps, (1.0, 0.12, 0.55)):
	p.default = v
	if p0 is None:
		p.val = v
num(pg, 'f', 'Brightness', 'Brightness', 1.0, 0.0, 2.0, (True, False))

pg = page('Preview')
toggle(pg, 'Showsource', 'Show Source', False)
num(pg, 'f', 'Sourceopacity', 'Source Opacity', 0.25, 0.0, 1.0, (True, True))

pg = page('About')
for name, val in (('Version', VERSION), ('Module', 'neonGEN · Módulo 74 · GEN'), ('Docs', 'docs/modulos/neonGEN_documentacion.md')):
	p, _ = _get(name, lambda: pg.appendStr(name, label=name))
	p.readOnly = False
	p.val = p.default = val
	p.readOnly = True
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Color', 'Preview', 'About')

# ---------------------------------------------------------------------------------------------------------------
# 2. Código y red
# ---------------------------------------------------------------------------------------------------------------
code('engine', ENGINE, 0, 400)
code('ctl', CTL, 175, 400)
code('data_cb', DATA_CB, 350, 500)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('tube_pixel', TUBE_P, 700, 500, 'glsl')

fe = make(constantTOP, 'fill_empty', -175, -125)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1280), ('resolutionh', 720), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', 0, -125)
inp.par.label = 'Image'
connect(inp, 0, fe)          # sin cable desde fuera, la entrada es el vacío transparente

nd = make(constantCHOP, 'n_data', 525, 250)
setpar(nd, 'const0name', 'npts')

st = make(scriptTOP, 'tube_data', 350, 350)
for d in list(st.docked):
	d.destroy()
setpar(st, 'callbacks', 'data_cb')
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1024), ('resolutionh', 128), ('format', 'rgba32float'),
			   ('inputfiltertype', 'nearest')):
	setpar(st, n_, v_)
st.viewer = False

m = make(glslMAT, 'tube_mat', 350, 200)
for d in list(m.docked):
	d.destroy()
for n_, v_ in (('vdat', 'tube_vertex'), ('pdat', 'tube_pixel'), ('blending', True), ('blendop', 'maximum'), ('blendopa', 'maximum'),
			   ('srcblend', 'one'), ('destblend', 'one'), ('srcblenda', 'one'), ('destblenda', 'one'), ('depthtest', False),
			   ('depthwriting', False), ('cullface', 'neither')):
	setpar(m, n_, v_)
m.seq.sampler.numBlocks = 1
setpar(m, 'sampler0name', 'sTube')
setpar(m, 'sampler0top', 'tube_data')
setpar(m, 'sampler0filter', 'nearest')
P = 'parent().par.'
items = (
	('uRes', ("op('in1').width", "op('in1').height", "float(op('n_data')['npts'])")),
	('uTube', (P + 'Width',)),
	('uCol', (P + 'Colorr', P + 'Colorg', P + 'Colorb', P + 'Brightness')),
	('uCore', (P + 'Coresize', P + 'Corewhite')),
)
m.seq.vec.numBlocks = len(items)
for i, (uname, exprs) in enumerate(items):
	setpar(m, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(m, 'vec%dvalue%s' % (i, cn), e)

g = make(geometryCOMP, 'tube_geo', 350, 50)
for o in list(g.children):
	if o.name != 'quad':
		o.destroy()
q = make(rectangleSOP, 'quad', 0, 0, parent=g)
setpar(q, 'sizex', 1.0)
setpar(q, 'sizey', 1.0)
q.render = q.display = True
setpar(g, 'material', 'tube_mat')
setpar(g, 'instancing', True)
setpar(g, 'instancecountmode', 'manual')
setexpr(g, 'numinstances', "max(int(op('n_data')['npts']) - 1, 1)")

make(cameraCOMP, 'cam1', 525, 50)
rd = make(renderTOP, 'render1', 525, -125)
for n_, v_ in (('geometry', 'tube_geo'), ('camera', 'cam1'), ('lights', ''), ('bgcolora', 0.0), ('antialias', 'aa1'),
			   ('outputresolution', 'custom')):
	setpar(rd, n_, v_)
setexpr(rd, 'resolutionw', "op('in1').width")
setexpr(rd, 'resolutionh', "op('in1').height")

sd = make(levelTOP, 'src_dim', 525, -250)
connect(sd, 0, inp)
setexpr(sd, 'opacity', 'parent().par.Showsource * parent().par.Sourceopacity')
ov = make(compositeTOP, 'over1', 700, -125)
setpar(ov, 'operand', 'over')
connect(ov, 0, rd)
connect(ov, 1, sd)
no = make(nullTOP, 'null_out', 875, -125)
connect(no, 0, ov)
o = make(outTOP, 'out1', 1050, -125)
connect(o, 0, no)
o.par.label = 'Neon'

wt = make(executeDAT, 'watch', 0, 250)
wt.par.language = 'python'
wt.text = WATCH
setpar(wt, 'framestart', True)
setpar(wt, 'active', True)

pe = make(parameterexecuteDAT, 'pexec', 175, 250)
pe.par.language = 'python'
pe.text = PEXEC
for n_, v_ in (('op', '..'), ('pars', '*'), ('valuechange', True), ('onpulse', True)):
	setpar(pe, n_, v_)

comp.par.opviewer = './out1'
comp.viewer = True
comp.op('ctl').module.STATE.update(res=None, tex=None, tried=False)
comp.op('ctl').module.retrace(comp)
print('build1: hecho')

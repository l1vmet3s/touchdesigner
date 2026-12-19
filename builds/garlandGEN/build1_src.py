# garlandGEN — build1: motor de trazado (fase 1). Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente.
#
#   in1 (imagen: typeGEN, shapeGEN, una foto…) → ctl.retrace(): cv2 saca contornos (Silhouette) o bordes (Edges), los
#   limpia, los ordena en un circuito y reparte las bombillas y el cable (engine). Se traza solo al cambiar la entrada
#   (Auto), un par o Retrace: no hay trabajo por frame.
#   preview (Script TOP, cv2) dibuja trazo + cable + bombillas de colores → over1 (sobre in1 atenuada) → null_out → out1.
#   Fase 1 = el motor y su vista previa; la fase 2 pone el render en GPU (cable, formas de bombilla, glow).

comp = me.parent()
VERSION = '0.1.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
PREVIEW = r'''__PREVIEW__'''
WATCH = r'''__WATCH__'''
PEXEC = r'''__PEXEC__'''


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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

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
pg = page('Trace')
menu(pg, 'Mode', 'Mode', ['silhouette', 'edges'], ['Silhouette', 'Edges'], 'silhouette')
menu(pg, 'Source', 'Source Channel', ['auto', 'alpha', 'luma'], ['Auto', 'Alpha', 'Luma'], 'auto')
num(pg, 'f', 'Threshold', 'Threshold', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Invert', 'Invert', False)
num(pg, 'f', 'Blur', 'Blur (px)', 1.0, 0.0, 12.0, (True, False))
num(pg, 'f', 'Edgelow', 'Edge Low', 0.15, 0.0, 1.0, (True, True))
num(pg, 'f', 'Edgehigh', 'Edge High', 0.4, 0.0, 1.0, (True, True))
num(pg, 'f', 'Minlen', 'Min Length (px)', 20.0, 0.0, 400.0, (True, False))
num(pg, 'f', 'Simplify', 'Simplify (px)', 1.5, 0.0, 20.0, (True, False))
num(pg, 'i', 'Smooth', 'Smooth', 2, 0, 5, (True, True))
num(pg, 'f', 'Cornerangle', 'Corner Angle', 50.0, 10.0, 170.0, (True, True))
num(pg, 'i', 'Traceres', 'Trace Resolution', 1024, 256, 2048, (True, True))
toggle(pg, 'Auto', 'Auto Retrace', True)
toggle(pg, 'Freeze', 'Freeze', False)
pulse(pg, 'Retrace', 'Retrace')
p = text(pg, 'Status', 'Status', '')
p.readOnly = True
enable(comp.par.Threshold, "me.par.Mode == 'silhouette'")
enable(comp.par.Edgelow, "me.par.Mode == 'edges'")
enable(comp.par.Edgehigh, "me.par.Mode == 'edges'")

pg = page('Circuit')
menu(pg, 'Join', 'Join', ['separate', 'chained', 'loop'], ['Separate', 'Chained', 'Single Loop'], 'chained')
menu(pg, 'Start', 'Start Point',
	 ['topleft', 'top', 'topright', 'left', 'center', 'right', 'bottomleft', 'bottom', 'bottomright', 'random'],
	 ['Top Left', 'Top', 'Top Right', 'Left', 'Center', 'Right', 'Bottom Left', 'Bottom', 'Bottom Right', 'Random'], 'topleft')
menu(pg, 'Direction', 'Direction', ['cw', 'ccw'], ['Clockwise', 'Counter-clockwise'], 'cw')
num(pg, 'i', 'Seed', 'Seed', 1, 0, 9999, (True, False))

pg = page('Lights')
num(pg, 'f', 'Spacing', 'Spacing (px)', 40.0, 6.0, 200.0, (True, False))
num(pg, 'f', 'Jitter', 'Spacing Jitter', 0.0, 0.0, 1.0, (True, True))
toggle(pg, 'Snapcorners', 'Snap to Corners', True)
num(pg, 'i', 'Maxbulbs', 'Max Bulbs', 3000, 50, 6000, (True, True))

pg = page('Cable')
num(pg, 'f', 'Sag', 'Sag', 0.2, 0.0, 1.0, (True, False))
num(pg, 'f', 'Sagvar', 'Sag Variation', 0.3, 0.0, 1.0, (True, True))
num(pg, 'f', 'Gravity', 'Gravity Angle (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Follow', 'Follow Contour', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Linksag', 'Link Sag', 0.35, 0.0, 1.0, (True, False))
num(pg, 'i', 'Segments', 'Curve Segments', 8, 2, 24, (True, True))

pg = page('Preview')
toggle(pg, 'Showsource', 'Show Source', True)
num(pg, 'f', 'Sourceopacity', 'Source Opacity', 0.25, 0.0, 1.0, (True, True))
toggle(pg, 'Showtrace', 'Show Trace', True)
toggle(pg, 'Showcable', 'Show Cable', True)
toggle(pg, 'Showbulbs', 'Show Bulbs', True)
num(pg, 'f', 'Bulbsize', 'Bulb Size (px)', 6.0, 2.0, 40.0, (True, False))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'garlandGEN · Módulo 70 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/garlandGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Trace', 'Circuit', 'Lights', 'Cable', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Código y red
# ---------------------------------------------------------------------------------------------------------------
code('engine', ENGINE, 0, 400)
code('ctl', CTL, 0, 250)

fe = make(constantTOP, 'fill_empty', -350, -125)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 1280), ('resolutionh', 720), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(fe, n_, v_)
inp = make(inTOP, 'in1', -175, -125)
inp.par.label = 'Image'
connect(inp, 0, fe)          # sin cable desde fuera, la entrada es el vacío transparente

pv = make(scriptTOP, 'preview', 175, 0)
cb = code('preview_cb', PREVIEW, 175, 150)
cb.dock = pv
for o in list(pv.docked):
	if o is not cb:
		o.destroy()
setpar(pv, 'callbacks', 'preview_cb')
setpar(pv, 'outputresolution', 'custom')
setexpr(pv, 'resolutionw', "op('in1').width")
setexpr(pv, 'resolutionh', "op('in1').height")
setpar(pv, 'format', 'rgba8fixed')

sd = make(levelTOP, 'src_dim', 175, -125)
connect(sd, 0, inp)
setexpr(sd, 'opacity', 'parent().par.Showsource * parent().par.Sourceopacity')

ov = make(compositeTOP, 'over1', 350, 0)
setpar(ov, 'operand', 'over')
connect(ov, 0, pv)
connect(ov, 1, sd)

no = make(nullTOP, 'null_out', 525, 0)
connect(no, 0, ov)
o = make(outTOP, 'out1', 700, 0)
connect(o, 0, no)
o.par.label = 'Garland'

wt = make(executeDAT, 'watch', -175, 250)
wt.par.language = 'python'
wt.text = WATCH
setpar(wt, 'framestart', True)
setexpr(wt, 'active', 'parent().par.Auto')

pe = make(parameterexecuteDAT, 'pexec', -175, 400)
pe.par.language = 'python'
pe.text = PEXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)

comp.par.opviewer = './out1'
comp.viewer = True
print('build1: hecho')
if comp.par.Retrace is not None:
	comp.op('ctl').module.STATE.update(res=None, tried=False)
	try:
		comp.op('ctl').module.retrace(comp)
	except Exception as e:
		print('build1: AVISO, primer trazado:', e)

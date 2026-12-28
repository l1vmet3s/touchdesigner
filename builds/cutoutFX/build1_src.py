# cutoutFX — build1: motor. Foto fija de una persona por in1 → la persona sobre fondo transparente.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta con assemble.py (build1_src.py + engine.py). El modelo (modnet16.bin, en esta carpeta) se guarda en
# el VFS del COMP y viaja en el .tox: si aún no está dentro, el build pide el archivo (o lo toma de MODEL_FILE).
#
#   in1 → photo ┬→ thumb (64 × 64: solo para saber si la foto ha cambiado)
#               └ (lectura única) → engine, en un hilo → cut (Script TOP) → premult → null_fx → cross1 → switch1 → out1
#                                                                        └→ mask → null_mask → out2
comp = me.parent()
VERSION = '0.1.0'
MODEL_FILE = globals().get('MODEL_FILE', '')

ENGINE = '''@@ENGINE@@'''

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.name, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.name, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.name, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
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

def dat(name, x, y, txt):
	d = make(textDAT, name, x, y)
	setpar(d, 'language', 'python')
	d.text = txt
	return d

def page(name):
	return next((x for x in comp.customPages if x.name == name), None) or comp.appendCustomPage(name)

def par(name, create, default=None, **kw):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = create()[0]
	for k, v in kw.items():
		setattr(p, k, v)
	if default is not None:
		p.default = default
		if new:
			p.val = default
	return p

# 1. Parámetros
pg = page('Cutout')
par('Drywet', lambda: pg.appendFloat('Drywet', label='Dry/Wet'), 1.0, min=0, max=1, normMin=0, normMax=1, clampMin=True, clampMax=True)
par('Bypass', lambda: pg.appendToggle('Bypass', label='Bypass'), False)
par('Auto', lambda: pg.appendToggle('Auto', label='Cut on New Photo'), True, startSection=True)
par('Cut', lambda: pg.appendPulse('Cut', label='Cut Now'))
par('Status', lambda: pg.appendStr('Status', label='Status'), '', readOnly=True)
pg = page('About')
for n, v in (('Version', VERSION), ('Module', 'cutoutFX · Módulo 76 · FX'), ('Docs', 'docs/modulos/cutoutFX_documentacion.md'),
			 ('Model', 'MODNet (Ke et al.), Apache License 2.0, github.com/ZHKKKe/MODNet')):
	p = par(n, lambda: pg.appendStr(n, label=n), readOnly=False)
	p.val = p.default = v
	p.readOnly = True

# 2. Modelo en el VFS
if not any(f.name == 'modnet16.bin' for f in comp.vfs):
	path = MODEL_FILE or ui.chooseFile(load=True, fileTypes=['bin'], title='modnet16.bin')
	if path:
		with open(str(path), 'rb') as fh:
			comp.vfs.addByteArray(bytearray(fh.read()), 'modnet16.bin')

# 3. Red
i1 = make(inTOP, 'in1', 0, 0)
i1.par.label = 'Photo'
ph = make(nullTOP, 'photo', 175, 0)
connect(ph, 0, i1)
th = make(resolutionTOP, 'thumb', 350, 150)
connect(th, 0, ph)
for n, v in (('outputresolution', 'custom'), ('resolutionw', 64), ('resolutionh', 64), ('outputaspect', 'resolution')):
	setpar(th, n, v)

dat('engine', 0, -300, ENGINE)
ct = make(scriptTOP, 'cut', 350, 0)
cb = dat('cut_code', 350, -300, "def onCook(scriptOp):\n\tme.parent().op('engine').module.draw(scriptOp, me.parent())\n\treturn\n")
setpar(ct, 'callbacks', 'cut_code')
for d in list(ct.docked):
	if d.name != 'cut_code':
		d.destroy()

PRE = 'out vec4 fragColor;\nvoid main() {\n\tvec4 c = texture(sTD2DInputs[0], vUV.st);\n\tfragColor = TDOutputSwizzle(%s);\n}\n'
def glsl(name, x, y, expr):
	g = make(glslTOP, name, x, y)
	connect(g, 0, ct)
	c = make(textDAT, name + '_code', x, y - 300)
	setpar(c, 'language', 'glsl')
	c.text = PRE % expr
	setpar(g, 'pixeldat', c.name)
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	return g
g = glsl('premult', 525, 0, 'vec4(c.rgb * c.a, c.a)')
m = glsl('mask', 525, -150, 'vec4(vec3(c.a), 1.0)')
nf = make(nullTOP, 'null_fx', 700, 0)
connect(nf, 0, g)
nm = make(nullTOP, 'null_mask', 700, -150)
connect(nm, 0, m)
cr = make(crossTOP, 'cross1', 875, 0)
connect(cr, 0, ph)
connect(cr, 1, nf)
setexpr(cr, 'cross', 'parent().par.Drywet')
# La salida toma el tamaño del recorte: mientras se calcula la foto siguiente, la anterior no se estira
setpar(cr, 'outputresolution', 'custom')
setexpr(cr, 'resolutionw', "op('cut').width")
setexpr(cr, 'resolutionh', "op('cut').height")
setpar(cr, 'outputaspect', 'resolution')
sw = make(switchTOP, 'switch1', 1050, 0)
connect(sw, 0, cr)
connect(sw, 1, ph)
setexpr(sw, 'index', 'int(parent().par.Bypass)')
for n, src, x, y, lab in (('out1', sw, 1225, 0, 'Image'), ('out2', nm, 1225, -150, 'Mask')):
	o = make(outTOP, n, x, y)
	connect(o, 0, src)
	o.par.label = lab

# 4. Vigilancia y botón
tk = make(executeDAT, 'tick', 0, -150)
tk.text = '''def onStart():
	return
def onCreate():
	return
def onExit():
	return
def onFrameStart(frame):
	me.parent().op('engine').module.tick(me.parent())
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
setpar(tk, 'framestart', True)
setpar(tk, 'active', True)
pe = make(parameterexecuteDAT, 'panel', 175, -150)
pe.text = '''def onValueChange(par, prev):
	return
def onPulse(par):
	me.parent().op('engine').module.cut(me.parent())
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
for n, v in (('op', '..'), ('pars', 'Cut'), ('valuechange', False), ('onpulse', True), ('custom', True), ('builtin', False), ('active', True)):
	setpar(pe, n, v)
comp.par.opviewer = './out1'
comp.viewer = True
comp.showCustomOnly = True
print('build1: hecho, modelo en el VFS:', [(f.name, f.size) for f in comp.vfs])

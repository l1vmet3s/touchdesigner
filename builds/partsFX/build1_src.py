# partsFX — build1: motor. Foto de una persona por in1 → máscaras suaves de 10 partes (fase 1: se ven en colores).
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta con assemble.py (build1_src.py + engine.py). Los modelos (parts16.bin, en esta carpeta) se guardan en
# el VFS del COMP y viajan en el .tox: si aún no están dentro, el build pide el archivo (o lo toma de MODEL_FILE).
#
#   in1 → photo ┬→ thumb (64 × 64: solo para saber si la foto ha cambiado)
#               └ (lectura única) → engine, en un hilo → parts0-2 (Script TOP) → view / mask → cross1 → switch1 → out1, out2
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
NAMES = ['background', 'hair', 'face', 'body', 'clothes', 'accessories', 'eyes', 'brows', 'nose', 'mouth']
LABELS = ['Background', 'Hair', 'Face Skin', 'Body Skin', 'Clothes', 'Accessories', 'Eyes', 'Eyebrows', 'Nose', 'Mouth']
pg = page('Parts')
par('Drywet', lambda: pg.appendFloat('Drywet', label='Dry/Wet'), 1.0, min=0, max=1, normMin=0, normMax=1, clampMin=True, clampMax=True)
par('Bypass', lambda: pg.appendToggle('Bypass', label='Bypass'), False)
par('Auto', lambda: pg.appendToggle('Auto', label='Detect on New Photo'), True, startSection=True)
par('Detect', lambda: pg.appendPulse('Detect', label='Detect Now'))
par('Status', lambda: pg.appendStr('Status', label='Status'), '', readOnly=True)
par('View', lambda: pg.appendMenu('View', label='View'), 'all', menuNames=['all', 'one'], menuLabels=['All Parts', 'One Part'], startSection=True)
par('Part', lambda: pg.appendMenu('Part', label='Part'), 'hair', menuNames=NAMES, menuLabels=LABELS)
comp.par.Part.enableExpr = "me.par.View == 'one'"
pg = page('About')
for n, v in (('Version', VERSION), ('Module', 'partsFX · Módulo 77 · FX'), ('Docs', 'docs/modulos/partsFX_documentacion.md'),
			 ('Model', 'MediaPipe Multiclass Segmentation + Face Landmarker (Google), Apache License 2.0')):
	p = par(n, lambda: pg.appendStr(n, label=n), readOnly=False)
	p.val = p.default = v
	p.readOnly = True

# 2. Modelos en el VFS
if not any(f.name == 'parts16.bin' for f in comp.vfs):
	path = MODEL_FILE or ui.chooseFile(load=True, fileTypes=['bin'], title='parts16.bin')
	if path:
		with open(str(path), 'rb') as fh:
			comp.vfs.addByteArray(bytearray(fh.read()), 'parts16.bin')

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
sc = []
for i in range(3):
	t = make(scriptTOP, 'parts%d' % i, 350, -150 * (i + 1))
	cb = dat('parts%d_code' % i, 175, -300 - 150 * i,
		"def onCook(scriptOp):\n\tme.parent().op('engine').module.draw(scriptOp, me.parent(), %d)\n\treturn\n" % i)
	setpar(t, 'callbacks', cb.name)
	for d in list(t.docked):
		if d.name != cb.name:
			d.destroy()
	sc.append(t)

GL = '''out vec4 fragColor;
uniform vec2 uView;      // x: 0 todas / 1 una sola; y: parte
void main() {
	vec4 src = texture(sTD2DInputs[0], vUV.st);
	vec4 a = texture(sTD2DInputs[1], vUV.st), b = texture(sTD2DInputs[2], vUV.st), c = texture(sTD2DInputs[3], vUV.st);
	float w[12] = float[12](a.r, a.g, a.b, a.a, b.r, b.g, b.b, b.a, c.r, c.g, c.b, c.a);
	float m = w[int(uView.y)];
#ifdef MASK
	fragColor = TDOutputSwizzle(vec4(vec3(uView.x > .5 ? m : 1. - w[0]), 1.));
#else
	vec3 K[10] = vec3[10](vec3(.10), vec3(1., .22, .22), vec3(.98, .82, .24), vec3(.24, .78, .36), vec3(.27, .47, 1.),
		vec3(.9, .3, .9), vec3(0., 1., 1.), vec3(1.), vec3(1., .55, 0.), vec3(.65, 0., .25));
	vec3 col = vec3(0.);
	for (int i = 0; i < 10; i++) col += K[i] * w[i];
	col = mix(src.rgb, col, .7);
	if (uView.x > .5) col = mix(src.rgb * .15, src.rgb, m);
	fragColor = TDOutputSwizzle(vec4(col, 1.));
#endif
}
'''
def glsl(name, x, y, txt):
	g = make(glslmultiTOP, name, x, y)
	for k, o in enumerate([ph] + sc):
		connect(g, k, o)
	c = make(textDAT, name + '_code', x, y - 150)
	setpar(c, 'language', 'glsl')
	c.text = txt
	setpar(g, 'pixeldat', c.name)
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	setpar(g, 'vec0name', 'uView')
	setexpr(g, 'vec0valuex', 'parent().par.View.menuIndex')
	setexpr(g, 'vec0valuey', 'parent().par.Part.menuIndex')
	return g
g = glsl('view', 525, 0, GL)
m = glsl('mask', 525, -300, '#define MASK\n' + GL)
nf = make(nullTOP, 'null_fx', 700, 0)
connect(nf, 0, g)
nm = make(nullTOP, 'null_mask', 700, -300)
connect(nm, 0, m)
cr = make(crossTOP, 'cross1', 875, 0)
connect(cr, 0, ph)
connect(cr, 1, nf)
setexpr(cr, 'cross', 'parent().par.Drywet')
sw = make(switchTOP, 'switch1', 1050, 0)
connect(sw, 0, cr)
connect(sw, 1, ph)
setexpr(sw, 'index', 'int(parent().par.Bypass)')
for n, src, x, y, lab in (('out1', sw, 1225, 0, 'Image'), ('out2', nm, 1225, -300, 'Mask')):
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
	me.parent().op('engine').module.detect(me.parent())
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
for n, v in (('op', '..'), ('pars', 'Detect'), ('valuechange', False), ('onpulse', True), ('custom', True), ('builtin', False), ('active', True)):
	setpar(pe, n, v)
comp.par.opviewer = './out1'
comp.viewer = True
comp.showCustomOnly = True
print('build1: hecho, modelo en el VFS:', [(f.name, f.size) for f in comp.vfs])

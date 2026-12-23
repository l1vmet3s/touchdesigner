# logoGEN — build1: un solo logo, con Trim y tinte de 1 a 3 colores, sobre fondo transparente
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   mv_load (Movie File In, premultiplica) → switch_logo (sin logo: blank) → crop_trim (margen transparente fuera) → fit_logo (lienzo, Fit Best)
#     → glsl_tint → out1
#   util.load (al cambiar File) mide una vez la caja del logo y su tono más oscuro y más claro → tab_logo

comp = me.parent()
VERSION = '1.0.0'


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


def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o


def connect(dst, src):
	dst.inputConnectors[0].disconnect()
	dst.inputConnectors[0].connect(src)


# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)


def add(create, name, default, label):
	"""Devuelve el par (o el primero del grupo); solo pone el valor si es nuevo."""
	new = not comp.pars(name + '*')
	if new:
		create(name, label=label)
	ps = sorted(comp.pars(name, name + '[rgb12]'), key=lambda p: p.vecIndex)
	vals = default if isinstance(default, (list, tuple)) else [default]
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]


pg = page('Logo')
add(pg.appendFile, 'File', '', 'File')
add(pg.appendPulse, 'Reload', 0, 'Reload')
add(pg.appendToggle, 'Trim', True, 'Trim')

pg = page('Color')
new = not comp.pars('Colors')
m = pg.appendMenu('Colors', label='Colors')[0] if new else comp.par.Colors
m.menuNames, m.menuLabels = ['1', '2', '3'], ['1', '2', '3']
m.default = '1'
if new:  # el valor, siempre después de las opciones
	m.val = '1'
add(pg.appendRGB, 'Colora', (0.05, 0.2, 0.9), 'Color 1')
add(pg.appendRGB, 'Colorb', (1.0, 0.45, 0.0), 'Color 2')
add(pg.appendRGB, 'Colorc', (1.0, 1.0, 1.0), 'Color 3')
p = add(pg.appendFloat, 'Balance', 0.0, 'Balance')
p.min = p.normMin = -1.0
p.max = p.normMax = 1.0
p.clampMin = p.clampMax = True
p = add(pg.appendFloat, 'Tintamount', 0.0, 'Tint Amount')
p.clampMin = p.clampMax = True
for n in ('Colorbr', 'Colorbg', 'Colorbb', 'Balance'):
	comp.par[n].enableExpr = "me.par.Colors != '1'"
for n in ('Colorcr', 'Colorcg', 'Colorcb'):
	comp.par[n].enableExpr = "me.par.Colors == '3'"

pg = page('Output')
m = comp.par.Outres if comp.pars('Outres') else add(pg.appendMenu, 'Outres', 'project', 'Output Resolution')
m.menuNames, m.menuLabels = ['project', 'custom'], ['Project', 'Custom']
m.default = 'project'
add(pg.appendInt, 'Outsize', (1920, 1080), 'Resolution') if comp.pars('Outsize*') else \
	pg.appendInt('Outsize', label='Resolution', size=2)
for p, v in zip((comp.par.Outsize1, comp.par.Outsize2), (1920, 1080)):
	if p.default == 0:
		p.val = v
	p.default = v
	p.min, p.clampMin = 1, True
	p.enableExpr = "me.par.Outres == 'custom'"

pg = page('About')
for n, label, val in (('Status', 'Status', ''), ('Version', 'Version', VERSION)):
	p = comp.par[n] if comp.pars(n) else pg.appendStr(n, label=label)[0]
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

# ---------------------------------------------------------------------------
# 2. Util: carga, medida y lienzo
# ---------------------------------------------------------------------------
UTIL = '''# util de logoGEN: carga el logo, mide su caja y sus tonos, y da el tamaño del lienzo
import os
import numpy as np


def canvas(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080


def write(comp, ok, box=(0, 0, 1, 1), lo=0.0, hi=1.0, status=''):
	t = comp.op('tab_logo')
	t.clear()
	for row in zip(('ok', 'x0', 'y0', 'x1', 'y1', 'lo', 'hi'), (ok,) + tuple(box) + (lo, hi)):
		t.appendRow(row)
	comp.par.Status.readOnly = False
	comp.par.Status = status
	comp.par.Status.readOnly = True


def load(comp):
	path = comp.par.File.eval().strip()
	mv = comp.op('mv_load')
	mv.par.file = ''
	if not path:
		write(comp, 0, status='No file')
		return
	full = path if os.path.isabs(path) else os.path.join(project.folder, path)
	if not os.path.isfile(full):
		write(comp, 0, status='File not found')
		return
	mv.par.file = path
	mv.par.reloadpulse.pulse()
	mv.cook(force=True)
	a = mv.numpyArray(delayed=False)
	if a is None or mv.errors():
		write(comp, 0, status='Cannot read this file')
		return
	scale = 1.0 / 255.0 if a.dtype == np.uint8 else 1.0
	h, w = a.shape[:2]
	alpha = a[..., 3] * scale if a.shape[2] == 4 else np.ones((h, w), np.float32)
	mask = alpha > 0.02
	if not mask.any():
		write(comp, 1, status='The image is fully transparent')
		return
	ys = np.flatnonzero(mask.any(axis=1))
	xs = np.flatnonzero(mask.any(axis=0))
	box = (xs[0] / w, ys[0] / h, (xs[-1] + 1) / w, (ys[-1] + 1) / h)
	# tono más oscuro y más claro del logo, solo en los píxeles sólidos (la entrada está premultiplicada)
	solid = alpha > 0.5
	if not solid.any():
		solid = mask
	rgb = a[..., :3][solid].astype(np.float32) * scale / alpha[solid][:, None]
	lum = np.clip(rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32), 0, 1)
	lo, hi = np.percentile(lum, (1, 99))
	write(comp, 1, box, float(lo), float(hi), '{} x {}'.format(w, h))
'''

SHADER = '''// logoGEN: tinte de 1 a 3 colores según la claridad del logo. Entrada y salida premultiplicadas.
uniform vec4 uColor1;
uniform vec4 uColor2;
uniform vec4 uColor3;
uniform vec4 uTint;    // colores, amount, balance, hay logo
uniform vec4 uRange;   // tono más oscuro, tono más claro

out vec4 fragColor;

void main()
{
	vec4 c = texture(sTD2DInputs[0], vUV.st) * uTint.w;
	vec3 rgb = c.rgb / max(c.a, 1e-5);

	float lum = dot(rgb, vec3(0.2126, 0.7152, 0.0722));
	float span = uRange.y - uRange.x;
	// un logo de un solo tono se queda entero en el Color 1
	float t = span > 0.02 ? clamp((lum - uRange.x) / span, 0.0, 1.0) : 0.0;
	t = pow(t, exp2(-2.0 * uTint.z));

	vec3 tint = uColor1.rgb;
	if (uTint.x > 2.5)
		tint = t < 0.5 ? mix(uColor1.rgb, uColor2.rgb, t * 2.0) : mix(uColor2.rgb, uColor3.rgb, t * 2.0 - 1.0);
	else if (uTint.x > 1.5)
		tint = mix(uColor1.rgb, uColor2.rgb, t);

	rgb = mix(rgb, tint, uTint.y);
	fragColor = TDOutputSwizzle(vec4(rgb * c.a, c.a));
}
'''

CALLBACKS = '''# recarga al cambiar el archivo
def onValueChange(par, prev):
	if par.name == 'File':
		op('util').module.load(parent())
	return

def onValuesChanged(changes):
	for c in changes:
		onValueChange(c.par, c.prev)
	return

def onPulse(par):
	if par.name == 'Reload':
		op('util').module.load(parent())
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

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
util = make(textDAT, 'util', 0, -150)
util.text = UTIL
setpar(util, 'language', 'python')

tab = make(tableDAT, 'tab_logo', 175, -150)

pe = make(parameterexecuteDAT, 'param_exec', 350, -150)
pe.text = CALLBACKS
for n, v in (('op', '..'), ('pars', 'File Reload'), ('custom', True), ('builtin', False),
		('valuechange', True), ('onpulse', True), ('active', True)):
	setpar(pe, n, v)

mv = make(moviefileinTOP, 'mv_load', 0, 0)
setpar(mv, 'premultrgbbyalpha', 'on')
setpar(mv, 'loadingerrorimage', 'zero')

util.module.load(comp)

# sin logo, la red lee un píxel transparente y mv_load no cocina (un Movie File In sin archivo da aviso)
blank = make(constantTOP, 'blank', 0, -300)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('alpha', 0),
		('colorr', 0), ('colorg', 0), ('colorb', 0)):
	setpar(blank, n_, v_)
sw = make(switchTOP, 'switch_logo', 175, 0)
sw.inputConnectors[0].disconnect()
sw.setInputs([blank, mv])
setexpr(sw, 'index', "int(op('tab_logo')['ok', 1])")

cr = make(cropTOP, 'crop_trim', 350, 0)
connect(cr, sw)
for n, key, full in (('cropleft', 'x0', 0), ('cropright', 'x1', 1), ('cropbottom', 'y0', 0), ('croptop', 'y1', 1)):
	setpar(cr, n + 'unit', 'fraction')
	setexpr(cr, n, "float(op('tab_logo')['{}', 1]) if parent().par.Trim else {}".format(key, full))

fit = make(fitTOP, 'fit_logo', 525, 0)
connect(fit, cr)
setpar(fit, 'fit', 'fitbest')
setpar(fit, 'outputresolution', 'custom')
setexpr(fit, 'resolutionw', "op('util').module.canvas(parent())[0]")
setexpr(fit, 'resolutionh', "op('util').module.canvas(parent())[1]")
setpar(fit, 'inputfiltertype', 'mipmap')
setpar(fit, 'bgcolora', 0)

gl = make(glslTOP, 'glsl_tint', 700, 0)
connect(gl, fit)
pix = gl.par.pixeldat.eval()
pix.text = SHADER
UNIS = (
	('uColor1', ['parent().par.Colora' + k for k in 'rgb']),
	('uColor2', ['parent().par.Colorb' + k for k in 'rgb']),
	('uColor3', ['parent().par.Colorc' + k for k in 'rgb']),
	('uTint', ['int(parent().par.Colors.eval())', 'parent().par.Tintamount', 'parent().par.Balance',
		"int(op('tab_logo')['ok', 1])"]),
	('uRange', ["float(op('tab_logo')['lo', 1])", "float(op('tab_logo')['hi', 1])"]),
)
gl.seq.vec.numBlocks = len(UNIS)
for i, (name, exprs) in enumerate(UNIS):
	setpar(gl, 'vec%dname' % i, name)
	for axis, expr in zip('xyzw', exprs):
		setexpr(gl, 'vec%dvalue%s' % (i, axis), expr)

out = make(outTOP, 'out1', 875, 0)
connect(out, gl)
out.display = out.render = True
comp.par.opviewer = './out1'
comp.viewer = True

print('build1: hecho', VERSION, '| errores:', comp.errors(recurse=True) or 'ninguno')
